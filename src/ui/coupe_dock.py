"""Panneau « Coupe » : la coupe du terrain sous la détection sélectionnée (2026-12-12).

La validation se fait sur le canevas de QGIS, détection après détection : le panneau vit donc dans la
fenêtre de QGIS (ancré en bas), pas dans l'assistant, et suit la sélection. Pour la détection sélectionnée
il montre ce que l'image d'un indice ne dit pas : le profil du terrain en travers d'elle, son emprise, la
ligne de sol (le terrain tel qu'il serait sans elle), ses mesures, la part du trait où le sol a vraiment
été touché, et, à la demande, les points sol du nuage. Les trois verdicts du formulaire s'y donnent d'un
clic, et « Suivante » passe à la détection d'après.

Le dessin est fait au pinceau (comme le profil des scores) plutôt qu'avec le canevas de profil de QGIS :
celui-ci ne sait montrer ni l'emprise, ni la ligne de sol, ni une bande de qualité alignée sur la coupe.
Le profil d'élévation natif reste disponible pour tracer une coupe libre (le projet livré y est prêt).

Les calculs sont dans les modules purs :mod:`app.services.coupe` et :mod:`app.services.relief_detections`.
Les couleurs suivent le thème de QGIS (palette), jamais celles de l'assistant. Qt5/Qt6 : énumérés scopés.
"""
from __future__ import annotations

import itertools
import logging
import math
from dataclasses import replace
from pathlib import Path
from typing import List, Optional, Tuple

from qgis.PyQt.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, QSizeF, Qt, QTimer, pyqtSignal
from qgis.PyQt.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QKeySequence,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
    QPolygonF,
    QRegion,
)
from qgis.PyQt.QtWidgets import (
    QAction,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QShortcut,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QToolButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from ..app.services import comparaison as cmp_
from ..app.services import coupe as cp
from ..app.services import coupe_mesures as cm
from ..app.services import coupe_releve as cr
from ..app.services import coupe_sources as cs
from ..app.services import relief_detections as rd
from ..app.services import vue_3d as v3
from ..app.services.place_libre import Occupation
from . import coupe_ecritures as ce
from .theme import eclaircir
from .widgets.bandeau_mesures import BandeauMesures
from .widgets.barre_titre import BarreDeTitre
from .widgets.bande_comparaison import BandeComparaison, trait_de_coupe
from .widgets.etiquette_elidee import EtiquetteElidee

logger = logging.getLogger("archeologia_pipeline")

TITRE = "Coupe"
NOM_OBJET = "ArcheologiaCoupeDock"
NOM_ACTION = "ArcheologiaCoupeAction"           # l'action de ``main.py`` (menu et barre d'outils), cochée panneau visible
#: Sol absent → rouge ; puis du plus clair (peu de points) au plus foncé.
CLE_SOURIS_3D = "archeologia/coupe/souris_3d"   # QgsSettings : la souris de la démonstration dans la vue 3D
CLE_ENCHAINER = "archeologia/coupe/enchainer"   # QgsSettings : « Passer à la suivante après le verdict »
DELAI_ENCHAINER_MS = 250                        # le temps de voir le bouton du verdict s'enfoncer
OPACITE_DISCRET = 165                           # graduations, légendes : ≈ 4,6:1 sur le fond (120 donnait 3,6:1)
MARGE_AXE = 60                                  # à gauche du dessin : « +20,00 m » y tient sous les deux Qt
LARGEUR_LEGENDE_NUAGE = 500                     # zone de dessin plus étroite : pas de légende des classes du nuage
LARGEUR_GESTES = 270                            # la colonne des verdicts : « ✓ Peut-être » en gras y tient sous Qt6
FINESSE_NUAGE_M = 0.05     # écart entre points sous lequel le nuage est lu en entier
CLE_TRAIT = "__trait__"                         # la donnée de l'entrée « Trait tracé sur la carte » de la liste
CLE_COUCHE = "couche:"                          # préfixe de la clé d'un terrain qui est une couche d'altitude du projet
PARCOURS_MAX = 20000                            # au-delà, une couche de l'utilisateur ne se parcourt pas (grille, cadastre…)
VIDE_SELECTION_COUCHE = "Sélectionnez un objet de cette couche sur la carte pour voir sa coupe."
VIDE_TRAIT_COURT = "Trait trop court pour une coupe : tracez-le plus long."
VIDE_TRAIT = "Tracez un trait sur la carte : « Tracer une coupe », puis les points du trait et un clic droit."
AIDE_DIRECTION = "Direction de la coupe libre, en degrés depuis le nord : 0 = du nord au sud, 90 = d'ouest en est."
HAUTEUR_IMAGE = 60                              # la carte sous le trait : la même hauteur quelle que soit la bande
POIGNEE_LARGE, POIGNEE_HAUT = 11, 22            # où se saisit le bout de la ligne de cote (un pied), au bas du tracé
PLACE_DE_LA_COTE = 20                           # la bande laissée sous la courbe pour cette ligne
HAUTEUR_IMAGE_MIN = 26                          # dans un panneau très bas, elle cède la place à la courbe
COULEURS_DENSITE = ("#c62828", "#cfe3f3", "#9cc5e6", "#5f9fd3", "#2f78b7", "#124f86")


def _code(touche) -> int:
    """Le code d'une touche : ``Qt.Key`` est un entier sous Qt5, un énuméré sous Qt6."""
    return int(getattr(touche, "value", touche))


_TOUCHES_VERDICT = dict(zip((_code(Qt.Key.Key_O), _code(Qt.Key.Key_P), _code(Qt.Key.Key_N)), cp.VERDICTS))
_TOUCHES_RAISON = dict(zip((_code(Qt.Key.Key_M), _code(Qt.Key.Key_V), _code(Qt.Key.Key_A), _code(Qt.Key.Key_R),
                             _code(Qt.Key.Key_X)), (v for _t, v, _e in cp.RAISONS)))
_TOUCHES_ENTREE = (_code(Qt.Key.Key_Return), _code(Qt.Key.Key_Enter))
_MODIFICATEURS_EXCLUS = (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
                         | Qt.KeyboardModifier.MetaModifier)


def _nombre(v: float, decimales: int = 1) -> str:
    return f"{v:.{decimales}f}".replace(".", ",")


def _ecart(v: float) -> str:
    """« +0,41 », « −0,20 », « 0 » : un écart au sol."""
    if abs(v) < 0.005:
        return "0"
    return f"{'+' if v > 0 else '−'}{_nombre(abs(v), 2)}"


# ── Le dessin de la coupe ────────────────────────────────────────────────────────────────────────────


class ProfilWidget(QWidget):
    _sans_entete = False
    _cadre_de_la_cote = None                        # où est écrite la largeur de la structure, au dernier dessin
    """Dessine un :class:`coupe.Profil` : courbe du terrain, emprise de la détection, ligne de sol, points
    sol du nuage, bande « points sol par m² ». Le survol émet la distance le long du trait (−1 en sortant)."""

    survol = pyqtSignal(float)
    dit = pyqtSignal(str, str)                      # (niveau, texte) pour la ligne d'état : export, marques
    marques_changees = pyqtSignal()                 # les marques ne sont plus les mêmes, quelle qu'en soit la raison
    marquee = pyqtSignal()                          # l'utilisateur a posé ou retiré une marque
    pieds = pyqtSignal(float, float)                # un pied de la structure est tiré : les deux, à chaque pas
    pieds_poses = pyqtSignal(float, float)          # … puis lâché
    supprimer = pyqtSignal()                        # « Supprimer la coupe tracée », au clic droit
    revenir = pyqtSignal()                          # le bouton « Revenir au contour », dans le dessin
    premiere = pyqtSignal()                         # « Montrer la première coupe », sous le message d'accueil
    exportable = pyqtSignal(bool)                   # une coupe est-elle dessinée ? (le bouton « Exporter » suit)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._profil: Optional[cp.Profil] = None
        self._points: List[Tuple[float, float, str]] = []       # (distance, altitude, couleur de sa classe)
        self._couleur = QColor("#b05a00")
        self._message = cp.VIDE_SELECTION
        self._bande_absente = ""
        self._i_survol: Optional[int] = None
        self._redresse = False
        self._export = ("", None, "", "", None)     # structure, détection, coupe, en-tête, dossier du traitement
        self._consigne = ""                         # le clic attendu, écrit dans le dessin (jamais dans un export)
        self.resolution = 0.5                       # du terrain : pour réajuster la ligne de sol pendant le geste
        self._releve: Optional[cr.Releve] = None    # la mesure demandée, dessinée sur la coupe
        self._pied_tenu: Optional[int] = None       # le pied que l'utilisateur tire : 0 côté A, 1 côté B
        self._pied_survole: Optional[int] = None
        self._marques: List[int] = []               # échantillons marqués d'un clic, de A à B
        self._exag = 0                              # exagération des hauteurs imposée ; 0 = ajustée au dessin
        self._fantome = None                        # le profil type des « oui » : distances centrées, valeurs, légende
        self._comparees: List[cmp_.Coupe] = []      # les coupes comparées ; ``_courante`` : le style de celle affichée
        self._appui = False                         # aucune coupe affichée : ``_profil`` est celui d'une coupe comparée
        self._courante: Optional[int] = None
        self._cale, self._vue = "structure", "superposees"
        self._image: Optional[QImage] = None        # la carte sous le trait
        self.largeur_de_la_carte = cm.CARTE_SANS_BANDE_M        # et le terrain qu'elle montre, en mètres
        self.designation = ""                       # l'objet montré, tel que la comparaison le nomme
        self.etiquettes: list = []                  # (quoi, cadre) des étiquettes du dernier dessin, posées hors de la courbe
        self.trait_a_supprimer = False              # la coupe montrée est celle d'un trait tracé
        self._echec_du_dessin = ""                  # la dernière erreur de dessin écrite au journal
        self._en_export = False                     # un export dessine en plus les barres d'échelle
        self.mot_emprise = "détection"              # ce qui est écrit sur l'emprise : « détection », « objet »
        # « Effacer les marques » : montré dès qu'il y en a une (retour de l'utilisateur, 2026-12-19). Posé
        # par-dessus le dessin, au bout droit de la rangée des numéros, déjà réservée : rien ne bouge.
        self._bouton_effacer = QToolButton(self)
        self._bouton_effacer.setText("✕ " + cp.EFFACER_MARQUES)
        self._bouton_effacer.setToolTip("Retire toutes les marques posées sur la coupe (un clic sur une marque n'en retire qu'une)")
        self._bouton_effacer.setCursor(Qt.CursorShape.ArrowCursor)
        self._bouton_effacer.setFocusPolicy(Qt.FocusPolicy.NoFocus)        # les touches restent au panneau
        self._bouton_effacer.clicked.connect(lambda _c=False: self._effacer_les_marques())
        self._bouton_effacer.hide()
        # « Revenir au contour » : paraît dès qu'un pied est déplacé, dans la même rangée réservée (demande de
        # l'utilisateur, 2026-12-23 : l'entrée de menu ne se trouvait pas).
        self.contour: Optional[Tuple[float, float]] = None      # les bords de la détection ; ``None`` sur un trait tracé
        self._bouton_revenir = QToolButton(self)
        self._bouton_revenir.setCursor(Qt.CursorShape.ArrowCursor)
        self._bouton_revenir.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._bouton_revenir.clicked.connect(lambda _c=False: self.revenir.emit())
        self._bouton_revenir.hide()
        # Sous « Sélectionnez une détection… » : le geste qui montre une coupe sans rien chercher (demande de
        # l'utilisateur, 2026-12-22). Dans le dessin vide : il n'occupe la place de rien.
        self._bouton_premiere = QPushButton(cp.MONTRER_LA_PREMIERE, self)
        self._bouton_premiere.setCursor(Qt.CursorShape.ArrowCursor)
        self._bouton_premiere.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._bouton_premiere.clicked.connect(lambda _c=False: self.premiere.emit())
        self._bouton_premiere.hide()
        self._propose_la_premiere = False
        self.setMouseTracking(True)
        self.setMinimumSize(320, 130)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    # -- données
    def montrer(self, profil: cp.Profil, couleur: QColor, points: Optional[list] = None, bande_absente: str = "",
                image: Optional[QImage] = None) -> None:
        marques = cp.marques_gardees(self._marques, self._profil, profil)   # même coupe redessinée : elles restent
        self._appui = False
        self._profil, self._couleur, self._points = profil, QColor(couleur), list(points or [])
        self._image = image
        self._poser_les_marques(marques, dire=marques != self._marques)
        self._bande_absente, self._message, self._i_survol = bande_absente, "", None
        self._pied_tenu = self._pied_survole = None
        self._propose_la_premiere = False
        self._placer_le_bouton_premiere()
        self.update()
        self.exportable.emit(self.a_une_coupe())

    def retirer_la_pente(self, oui: bool) -> None:
        self._redresse = bool(oui)
        self.update()

    def pente_retiree(self) -> bool:
        return self._redresse and self._profil is not None and self._de_reference().sol is not None

    def _de_reference(self) -> cp.Profil:
        """La coupe et sa ligne de sol. Sans ligne de sol mais comparée à d'autres, sa pente d'ensemble : une seule
        coupe trop courte empêchait de retirer la pente de toutes (signalé par l'utilisateur, 2026-12-23)."""
        return cm.pour_comparer(self._profil) if any(k.style != self._courante for k in self._visibles()) else self._profil

    def en_ecarts(self) -> bool:
        """Le dessin montre des écarts au sol, pas des altitudes (pente retirée, ou coupes empilées)."""
        return self.pente_retiree() or (self._profil is not None and self._profil.en_ecarts)

    def regler_hauteurs(self, exageration: int) -> None:
        """Exagération des hauteurs : 0 = ajustée au dessin ; sinon imposée (1 = sans exagération)."""
        self._exag = int(exageration)
        self.update()

    def comparer_a(self, coupes, courante: Optional[int], cale: str, vue: str) -> None:
        """Les coupes comparées à dessiner avec celle montrée ; ``courante`` : le style de celle montrée si elle
        en fait partie (elle prend alors sa couleur et n'est pas dessinée deux fois)."""
        self._comparees, self._courante, self._cale, self._vue = list(coupes), courante, cale, vue
        self._s_appuyer()
        self._placer_le_bouton_effacer()
        self._placer_le_bouton_premiere()
        self.update()
        self.exportable.emit(self.a_une_coupe() or self._en_grille() or self._appui)

    def _s_appuyer(self) -> None:
        """Sans coupe affichée (trait supprimé, rien de sélectionné), les coupes comparées restent dessinées : la
        première visible sert de repère aux autres (retour de l'utilisateur, 2026-12-23 : la carte les montrait
        encore, le dessin était vide). Le reste du panneau n'en sait rien : :meth:`profil` rend ``None``."""
        if self._appui:
            self._profil, self._appui, self._i_survol = None, False, None
        repere = next((c for c in self._visibles() if c.profil.mesure), None)
        if self._profil is None and repere is not None and not self._en_grille():
            # Ce qui ne vaut que pour elle (densité, voile de bande, orientation) ne se lirait pas à sa place.
            self._profil = replace(repere.profil, densite=[], enveloppe=None, orientation="")
            self._courante, self._appui = repere.style, True
            self._points, self._image, self._bande_absente = [(d, z, repere.couleur) for d, z in repere.nuage], None, ""

    def profil_de_repere(self) -> Optional[cp.Profil]:
        """La coupe d'après laquelle se lisent les distances du dessin : celle affichée, sinon une coupe comparée."""
        return self._profil

    def _visibles(self) -> list:
        return [c for c in self._comparees if c.visible]

    def _en_grille(self) -> bool:
        """« Côte à côte » : chaque coupe comparée dans son cadre, à la place de la coupe montrée."""
        return self._vue == "cote" and bool(self._visibles())

    def _series(self) -> list:
        """``(coupe, [(distance depuis le point A de la coupe montrée, valeur)])`` des autres coupes comparées."""
        if self._profil is None or not self._profil.mesure:
            return []
        c = cmp_.calage(self._profil, self._cale)
        return [(k, [(c + d, v) for d, v in cmp_.serie(k.profil, self._cale, self.en_ecarts())])
                for k in self._visibles() if k.style != self._courante]

    def _nuages_compares(self) -> list:
        """``(coupe, [(distance depuis A de la coupe montrée, valeur)])`` : le nuage des autres coupes comparées."""
        if self._profil is None or not self._profil.mesure:
            return []
        c = cmp_.calage(self._profil, self._cale)
        return [(k, [(c + d, v) for d, v in cmp_.nuage_aligne(k.profil, k.nuage, self._cale, self.en_ecarts())])
                for k in self._visibles() if k.style != self._courante and k.nuage]

    @staticmethod
    def _semer(p, points, couleur, X, Y, bas: float, haut: float) -> None:
        """Les points d'un nuage, d'une seule couleur, dans le cadre."""
        teinte = QColor(couleur)
        teinte.setAlpha(130)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(teinte)
        for d, z in points:
            if bas <= z <= haut:
                p.drawEllipse(QPointF(X(d), Y(z)), 1.3, 1.3)
        p.setBrush(Qt.BrushStyle.NoBrush)

    def _domaine(self) -> Tuple[float, float]:
        """Les distances montrées : la coupe, élargie à celles qui la dépassent d'un côté ou de l'autre."""
        de, a = 0.0, self._profil.longueur if self._profil is not None else 1.0
        for _k, serie in self._series():
            if serie:
                de, a = min(de, serie[0][0]), max(a, serie[-1][0])
        return de, a if a > de else de + 1.0

    def comparer(self, fantome) -> None:
        """Le profil type, dessiné en gris derrière la coupe montrée ; ``None`` le retire."""
        self._fantome = fantome
        self.update()

    def comparaison(self):
        return self._fantome

    def affiche(self) -> Optional[cp.Profil]:
        """Le profil tel qu'il est dessiné (pente retirée ou non) ; ``None`` sans coupe."""
        return self._affiche() if self._profil is not None and not self._appui else None

    def demander(self, consigne: str) -> None:
        """Écrit dans le dessin le clic attendu ; vide : l'efface."""
        self._consigne = consigne
        self.update()

    def _affiche(self) -> cp.Profil:
        """Ce qui est dessiné : le profil, ou ses écarts à la ligne de sol quand la pente est retirée."""
        return cp.redresse(self._de_reference()) if self._redresse else self._profil

    def _points_affiches(self) -> list:
        pr = self._de_reference() if self._profil is not None else None
        if not self.pente_retiree() or not pr.longueur:
            return self._points
        s0, s1 = pr.sol[0], pr.sol[-1]
        return [(d, z - (s0 + (s1 - s0) * d / pr.longueur), c) for d, z, c in self._points]

    def dire(self, message: str, proposer_la_premiere: bool = False) -> None:
        """État vide : un message à la place de la coupe, et au besoin le bouton qui montre la première."""
        self._propose_la_premiere, self._appui = proposer_la_premiere, False
        self._profil, self._points, self._message, self._i_survol = None, [], message, None
        self._marques = []
        self.marques_changees.emit()
        self._consigne = ""
        self._releve = self._pied_tenu = self._pied_survole = None
        self._bouton_effacer.hide()
        self._bouton_revenir.hide()
        self._placer_le_bouton_premiere()
        self.update()
        self.exportable.emit(False)

    def profil(self) -> Optional[cp.Profil]:
        return None if self._appui else self._profil

    def largeur_du_trace(self) -> int:
        de, a = self._domaine()
        return int(self._zone().width() * (self._profil.longueur if self._profil is not None else a - de) / (a - de))

    def poser_l_image(self, image: Optional[QImage]) -> None:
        """Remplace la carte sous le trait, sans rien recalculer de la coupe."""
        self._image = image
        self.update()

    def image_sous_la_coupe(self) -> Optional[QImage]:
        return self._image

    def decrire(self, structure: str, fid, coupe: str, entete: str, dossier=None) -> None:
        """Ce qu'un export dira de la coupe : le nom de fichier proposé et la ligne écrite au-dessus."""
        self._export = (structure, fid, coupe, entete, dossier)

    # -- exporter (clic droit)
    def a_une_coupe(self) -> bool:
        return self._profil is not None and self._profil.mesure and not self._appui

    def montre_une_comparaison(self) -> bool:
        """Le dessin porte d'autres coupes que celle affichée : son image est celle de la comparaison."""
        return self._en_grille() or self._appui or any(c.style != self._courante for c in self._visibles())

    def _nom_propose(self, extension: str) -> str:
        structure, fid, coupe, *_reste = self._export
        return f"{cmp_.NOM_DE_FICHIER}.{extension}" if self.montre_une_comparaison() else cp.nom_d_export(structure, fid, coupe, extension)

    def menu_export(self) -> QMenu:
        """Le menu d'export, le même au clic droit et sous le bouton « Exporter » du panneau."""
        if getattr(self, "_menu_export", None) is None:
            menu = QMenu(self)
            eclaircir(menu)
            images = menu.addMenu("En image")
            eclaircir(images)
            for ext, libelle, _filtre in cp.FORMATS_EXPORT:
                images.addAction(libelle).triggered.connect(lambda _c=False, e=ext: self.exporter(e))
            images.addAction(cp.COPIER_IMAGE).triggered.connect(lambda _c=False: self.copier_l_image())
            self.menu_valeurs = menu.addMenu("En tableau ou en dessin")
            eclaircir(self.menu_valeurs)
            self.actions_valeurs = [self.menu_valeurs.addAction(libelle) for _ext, libelle, _filtre in cm.FORMATS_VALEURS]
            for action, (ext, *_reste) in zip(self.actions_valeurs, cm.FORMATS_VALEURS):
                action.triggered.connect(lambda _c=False, e=ext: self.exporter_valeurs(e))
            self._menu_export = menu
        return self._menu_export

    def copier_l_image(self) -> None:
        if self.a_une_coupe():
            QApplication.clipboard().setPixmap(self.image())
            self.dit.emit("info", "Image de la coupe copiée : collez-la dans un document.")

    def contextMenuEvent(self, event):  # noqa: N802 — Qt
        if not self.a_une_coupe() and not self.montre_une_comparaison():
            return
        menu = QMenu(self)
        eclaircir(menu)
        menu.addActions(self.menu_export().actions())
        if self._marques:
            menu.addSeparator()
            menu.addAction(f"{cp.EFFACER_MARQUES} ({len(self._marques)})").triggered.connect(
                lambda _c=False: self._effacer_les_marques())
        if self.trait_a_supprimer:
            menu.addSeparator()
            menu.addAction("Supprimer la coupe tracée").triggered.connect(lambda _c=False: self.supprimer.emit())
        menu.exec(event.globalPos())

    # -- marques
    def marques(self) -> List[int]:
        return list(self._marques)

    def _poser_les_marques(self, marques: List[int], dire: bool = True) -> None:
        self._marques = list(marques)
        self.marques_changees.emit()                # même liste sur une autre coupe : elles ont changé de place
        self._placer_le_bouton_effacer()
        self.update()
        if dire:
            self.dit.emit("info", cp.texte_des_marques(self._profil, self._marques) if self._profil is not None else "")

    def _effacer_les_marques(self) -> None:
        self._poser_les_marques([])
        self.marquee.emit()

    def _placer_le_bouton_effacer(self) -> None:
        """Le bouton « Effacer les marques » : montré s'il y a des marques, au bout droit de leur rangée."""
        self._bouton_effacer.setVisible(bool(self._marques) and self._profil is not None and not self._en_grille())
        if self._marques:
            self._bouton_effacer.adjustSize()
            self._bouton_effacer.move(int(self._zone().right()) - self._bouton_effacer.width(), 2)
        self._placer_le_bouton_revenir()

    def pieds_deplaces(self) -> bool:
        """Les mesures sont prises entre des pieds donnés par l'utilisateur, pas aux bords de la détection."""
        pr = self._profil
        return (pr is not None and pr.mesure and not self._appui and not pr.en_ecarts and pr.emprise() is not None
                and pr.emprise() != self.contour)

    def pied_tenu(self) -> bool:
        return self._pied_tenu is not None

    def _placer_le_bouton_revenir(self) -> None:
        """À droite de la rangée des marques, avant « Effacer les marques » s'il y est."""
        montre = self.pieds_deplaces() and not self._en_grille()
        self._bouton_revenir.setVisible(montre)
        if montre:
            self._bouton_revenir.setText("↺ " + (cr.REVENIR_AU_CONTOUR if self.contour is not None else cm.OUBLIER_LA_STRUCTURE))
            self._bouton_revenir.setToolTip("Remet les deux poignées aux bords de la détection" if self.contour is not None
                                            else "Oublie les deux pieds donnés sur ce trait")
            self._bouton_revenir.adjustSize()
            droite = self._bouton_effacer.x() - 6 if self._marques else int(self._zone().right())
            self._bouton_revenir.move(droite - self._bouton_revenir.width(), 2)

    def _placer_le_bouton_premiere(self) -> None:
        """Le bouton « Montrer la première coupe » : au centre, juste sous le message."""
        self._bouton_premiere.setVisible(self._propose_la_premiere and self._profil is None and not self._en_grille())
        self._bouton_premiere.adjustSize()
        self._bouton_premiere.move((self.width() - self._bouton_premiere.width()) // 2, self.height() // 2 + 6)

    def resizeEvent(self, evenement):  # noqa: N802 — Qt
        super().resizeEvent(evenement)
        self._placer_le_bouton_effacer()
        self._placer_le_bouton_premiere()

    def _indice_a(self, x: float) -> Optional[int]:
        """L'échantillon le plus proche de l'abscisse ``x`` du dessin ; ``None`` hors du tracé."""
        zone = self._zone()
        if self._profil is None or not self._profil.mesure or self._en_grille() or not (zone.left() <= x <= zone.right()):
            return None
        de, a = self._domaine()
        d = de + (x - zone.left()) / zone.width() * (a - de)
        if not -1e-6 <= d <= self._profil.longueur + 1e-6:       # au-delà de la coupe montrée : une autre, plus longue
            return None
        return min(range(len(self._profil.distances)), key=lambda k: abs(self._profil.distances[k] - d))

    def mousePressEvent(self, event):  # noqa: N802 — Qt
        """Clic gauche : une marque sur l'échantillon visé ; sur une marque (à 6 px près), la retire."""
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)
        x = event.pos().x()
        self._pied_tenu = self._pied_a(x, event.pos().y())
        if self._pied_tenu is not None:
            self._i_survol = None
            return
        i = self._indice_a(x)
        if i is None:
            return
        if self._appui:
            self.dit.emit("alerte", "Pour poser une marque, montrez une coupe : le dessin n'a que les coupes comparées.")
            return
        X = self._echelle()[4]
        proche = min(self._marques, key=lambda m: abs(X(self._profil.distances[m]) - x), default=None)
        if proche is not None and abs(X(self._profil.distances[proche]) - x) <= 6:
            i = proche
        marques, refus = cp.basculer_marque(self._marques, i)
        if refus:
            self.dit.emit("alerte", refus)
            return
        self._poser_les_marques(marques)
        self.marquee.emit()

    # -- pieds de la structure
    def _pied_a(self, x: float, y: float) -> Optional[int]:
        """Le pied dont la poignée est sous le point ``(x, y)`` du dessin."""
        if self._profil is None or self._appui or self._profil.en_ecarts or self._en_grille():
            return None
        emprise, zone = self._profil.emprise(), self._zone()
        if emprise is None or not zone.bottom() - POIGNEE_HAUT - 4 <= y <= zone.bottom() + 6:
            return None
        X = self._echelle()[4]
        ecarts = [abs(X(d) - x) for d in emprise]
        proche = 0 if ecarts[0] <= ecarts[1] else 1
        return proche if ecarts[proche] <= POIGNEE_LARGE / 2 + 5 else None

    def _tirer_le_pied(self, x: float) -> None:
        emprise, bornes = self._profil.emprise(), cr.bornes_des_pieds(self._profil, self.resolution)
        if emprise is None or bornes is None:
            return
        zone = self._zone()
        de, a = self._domaine()
        d = de + (x - zone.left()) / zone.width() * (a - de)
        d = min(self._profil.distances, key=lambda v: abs(v - d))
        pas = self._profil.longueur / max(len(self._profil.distances) - 1, 1)
        pieds = cr.deplacer(emprise, self._pied_tenu, d, bornes, pas)
        if pieds != emprise:
            self._profil = cr.avec_pieds(self._profil, *pieds, self.resolution)
            self._placer_le_bouton_revenir()
            self.update()
            self.pieds.emit(*pieds)

    def mouseReleaseEvent(self, event):  # noqa: N802 — Qt
        if self._pied_tenu is None or event.button() != Qt.MouseButton.LeftButton:
            return super().mouseReleaseEvent(event)
        self._pied_tenu = None
        emprise = self._profil.emprise() if self._profil is not None else None
        if emprise is not None:
            self.pieds_poses.emit(*emprise)

    def montrer_le_releve(self, releve: Optional[cr.Releve]) -> None:
        """La mesure à dessiner sur la coupe ; ``None`` : aucune."""
        self._releve = releve
        self.update()

    def _entete(self) -> str:
        if self._sans_entete:
            return ""
        if not self.montre_une_comparaison():
            return self._export[3]
        visibles = self._visibles()                 # la coupe affichée sans être comparée est dessinée avec elles
        n = len(visibles) + (not self._en_grille() and self._courante is None)
        return f"Comparaison de {n} coupes, aux mêmes échelles" if n > 1 else visibles[0].libelle

    def _legende(self) -> list:
        """``(trait, nom)`` de chaque courbe d'un export ; vide sans comparaison, et côte à côte (chaque cadre
        porte son nom)."""
        if self._sans_entete or self._en_grille() or not self._visibles():
            return []
        # Les mesures, les pieds et la zone colorée sont ceux d'une seule coupe : la légende dit laquelle.
        affichee = " (coupe affichée)" if self.montre_une_comparaison() and not self._appui else ""
        lignes = [(trait_de_coupe(c.style), c.libelle + (affichee if c.style == self._courante else "")) for c in self._visibles()]
        if self._courante is None:
            structure, fid, coupe, *_reste = self._export
            nom = f"{self.designation or f'{structure} n° {fid}'} · {coupe}" if fid is not None else structure
            emprise = self._profil is not None and self._profil.emprise() is not None       # la structure est dans sa couleur
            lignes.insert(0, (QPen(self._couleur if emprise else self.palette().color(QPalette.ColorRole.Text), 2.4), nom + affichee))
        return lignes

    def _hauteur_entete(self) -> int:
        return self._hauteur_du_titre() + len(self._legende()) * (QFontMetrics(self.font()).height() + 3)

    def _hauteur_du_titre(self) -> int:
        """L'en-tête d'un export, sur plusieurs lignes si la coupe est étroite : son nom et son sens sont à la fin."""
        if not self._entete():
            return 0
        police = QFont(self.font())
        police.setBold(True)
        cadre = QRect(0, 0, max(self.width() - 20, 40), 1000)
        return QFontMetrics(police).boundingRect(cadre, int(Qt.TextFlag.TextWordWrap), self._entete()).height() + 12

    def _peindre_l_export(self, p: QPainter) -> None:
        """L'en-tête (la détection, la coupe et son sens), puis la coupe telle qu'à l'écran, sans le survol."""
        fond = self.palette().color(QPalette.ColorRole.Base)
        haut = self._hauteur_entete()
        p.fillRect(QRectF(0, 0, self.width(), self.height() + haut), fond)
        if haut:
            police = QFont(self.font())
            police.setBold(True)
            p.setFont(police)
            p.setPen(self.palette().color(QPalette.ColorRole.Text))
            fm = QFontMetrics(self.font())
            p.drawText(QRectF(10, 4, self.width() - 20, self._hauteur_du_titre() - 4),
                       int(Qt.AlignmentFlag.AlignLeft) | int(Qt.AlignmentFlag.AlignVCenter) | int(Qt.TextFlag.TextWordWrap), self._entete())
            p.setFont(self.font())
            for rang, (crayon, nom) in enumerate(self._legende()):
                y = self._hauteur_du_titre() + rang * (fm.height() + 3)
                p.setPen(crayon)
                p.drawLine(QPointF(12, y + fm.height() / 2), QPointF(44, y + fm.height() / 2))
                p.setPen(self.palette().color(QPalette.ColorRole.Text))
                p.drawText(QRectF(52, y, self.width() - 62, fm.height()), int(Qt.AlignmentFlag.AlignVCenter), nom)
        survol, self._i_survol = self._i_survol, None
        self._en_export = True
        montres = [b for b in (self._bouton_effacer, self._bouton_revenir) if b.isVisible()]
        for bouton in montres:                      # un bouton du panneau n'a rien à faire dans le fichier exporté
            bouton.hide()
        try:
            self.render(p, QPoint(0, haut), QRegion(), QWidget.RenderFlag.DrawChildren)
        finally:
            self._i_survol, self._en_export = survol, False
            for bouton in montres:
                bouton.show()

    def image_de_la_comparaison(self, vue: str) -> QPixmap:
        """Les coupes comparées seules, superposées ou côte à côte ; le dessin affiché est rendu tel quel."""
        noms = ("_profil", "_points", "_image", "_bande_absente", "_appui", "_courante", "_vue", "_fantome", "_marques", "_releve", "_consigne", "_i_survol")
        garde = {n: getattr(self, n) for n in noms}
        try:
            self._profil, self._appui, self._vue, self._fantome, self._image = None, False, vue, None, None
            self._marques, self._releve, self._consigne, self._courante = [], None, "", None
            self._s_appuyer()
            return self.image_de_planche(820, 300)  # sans en-tête : la planche porte déjà le titre et la légende
        finally:
            for nom, valeur in garde.items():
                setattr(self, nom, valeur)
            self.update()

    def image_de_planche(self, largeur: int, hauteur: int) -> QPixmap:
        """La coupe montrée pour une page : sans l'en-tête (la page nomme la coupe), à une taille qui ne dépend pas
        de celle du panneau, et sur fond blanc même dans un QGIS sombre."""
        taille, papier = self.size(), QPalette(self.palette())
        # Rendue ensuite telle quelle, ou de nouveau héritée du panneau : elle suit alors le thème de QGIS.
        avant = QPalette(self.palette()) if self.testAttribute(Qt.WidgetAttribute.WA_SetPalette) else QPalette()
        for role, teinte in ((QPalette.ColorRole.Base, "#ffffff"), (QPalette.ColorRole.Text, "#141414"),
                             (QPalette.ColorRole.Highlight, "#1f6fb5")):
            papier.setColor(role, QColor(teinte))
        try:
            self._sans_entete = True
            self.setPalette(papier)
            self.resize(largeur, hauteur)
            return self.image()
        finally:
            self._sans_entete = False
            self.setPalette(avant)
            self.resize(taille)

    def image(self, echelle: int = 2) -> QPixmap:
        """La coupe et son en-tête, en double résolution."""
        largeur, hauteur = self.width(), self.height() + self._hauteur_entete()
        pm = QPixmap(largeur * echelle, hauteur * echelle)
        pm.setDevicePixelRatio(echelle)
        pm.fill(self.palette().color(QPalette.ColorRole.Base))
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._peindre_l_export(p)
        p.end()
        return pm

    def _ecrire(self, chemin: str, extension: str) -> bool:
        """Écrit la coupe dans ``chemin`` : PNG en double résolution, SVG et PDF en vectoriel, à la taille
        de l'écran (même résolution que le widget : le texte garde la place que le dessin lui a faite)."""
        largeur, hauteur = self.width(), self.height() + self._hauteur_entete()
        dpi = max(int(self.logicalDpiX()), 1)
        if extension == "png":
            return self.image().save(chemin, "PNG")
        if extension == "svg":
            from qgis.PyQt.QtSvg import QSvgGenerator

            appareil = QSvgGenerator()
            appareil.setFileName(chemin)
            appareil.setResolution(dpi)
            appareil.setSize(QSize(largeur, hauteur))
            appareil.setViewBox(QRectF(0, 0, largeur, hauteur))
            appareil.setTitle(self._entete() or "Coupe")
        else:
            from qgis.PyQt.QtCore import QMarginsF
            from qgis.PyQt.QtGui import QPageLayout, QPageSize, QPdfWriter

            appareil = QPdfWriter(chemin)
            appareil.setResolution(dpi)
            appareil.setTitle(self._entete() or "Coupe")
            appareil.setPageLayout(QPageLayout(
                QPageSize(QSizeF(largeur * 72 / dpi, hauteur * 72 / dpi), QPageSize.Unit.Point),
                QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0)))
        p = QPainter()
        if not p.begin(appareil):
            return False
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._peindre_l_export(p)
        return p.end()

    def exporter(self, extension: str) -> None:
        """Demande où écrire la coupe, puis l'écrit ; l'issue va à la ligne d'état du panneau."""
        from qgis.core import QgsSettings

        dossier, quoi = self._export[4], "Comparaison" if self.montre_une_comparaison() else "Coupe"
        filtre = next(f for e, _l, f in cp.FORMATS_EXPORT if e == extension)
        depart = QgsSettings().value(cp.CLE_DOSSIER_EXPORT, "", type=str) or (str(dossier) if dossier else str(Path.home()))
        chemin, _f = QFileDialog.getSaveFileName(self, f"Exporter la {quoi.lower()}", str(Path(depart) / self._nom_propose(extension)), filtre)
        if not chemin:
            return
        chemin = cp.avec_extension(chemin, extension)
        try:
            ok = self._ecrire(chemin, extension)
        except Exception as e:  # noqa: BLE001 — un export raté ne doit pas fermer le panneau
            logger.warning(f"Coupe non exportée ({e})")
            ok = False
        if ok:
            QgsSettings().setValue(cp.CLE_DOSSIER_EXPORT, str(Path(chemin).parent))
            self.dit.emit("info", f"{quoi} exportée : {Path(chemin).name}")
        else:
            self.dit.emit("erreur", f"La coupe n'a pas pu être écrite dans {chemin}.")

    def exporter_valeurs(self, extension: str) -> None:
        """Écrit les valeurs de la coupe : un tableau CSV, ou le dessin en DXF (à l'exagération affichée)."""
        from qgis.core import QgsSettings

        if not self.a_une_coupe():
            return
        structure, fid, coupe, _entete, dossier = self._export
        filtre = next(f for e, _l, f in cm.FORMATS_VALEURS if e == extension)
        depart = QgsSettings().value(cp.CLE_DOSSIER_EXPORT, "", type=str) or (str(dossier) if dossier else str(Path.home()))
        chemin, _f = QFileDialog.getSaveFileName(self, "Exporter la coupe",
                                                 str(Path(depart) / cp.nom_d_export(structure, fid, coupe, extension)), filtre)
        if not chemin:
            return
        chemin, nature = cp.avec_extension(chemin, extension), ""
        try:
            if extension == "csv":
                Path(chemin).write_text(cm.csv_du_profil(self._profil), encoding="utf-8-sig")
            else:
                exag = self._echelle()[3]
                exag, montre = exag if self._exag else 1.0, self._affiche()
                Path(chemin).write_text(cm.dxf_du_profil(montre, exag, " - ".join(m for m in (self.designation or structure, coupe) if m),
                                                         self.en_ecarts()), encoding="ascii")
                nature = f" ({cm.nature_du_dessin(montre, exag, self.en_ecarts())})"
        except Exception as e:  # noqa: BLE001 — un export raté ne doit pas fermer le panneau
            logger.warning(f"Coupe non exportée ({e})")
            self.dit.emit("erreur", f"La coupe n'a pas pu être écrite dans {chemin}.")
            return
        QgsSettings().setValue(cp.CLE_DOSSIER_EXPORT, str(Path(chemin).parent))
        self.dit.emit("info", f"Coupe exportée : {Path(chemin).name}{nature}")

    # -- géométrie du dessin
    def _hauteur_image(self) -> int:
        return max(HAUTEUR_IMAGE_MIN, min(HAUTEUR_IMAGE, self.height() // 4))

    def _zone(self) -> QRectF:
        fm = QFontMetrics(self.font())
        bande = 16 if (self._profil is not None and (self._profil.densite or self._bande_absente)) else 0
        image = self._hauteur_image() + 4 if self._image is not None else 0
        # La rangée des marques, au-dessus du tracé : toujours réservée, pour que la première marque posée ne
        # fasse pas descendre la courbe (retour de l'utilisateur, 2026-12-19).
        rangee = fm.height() + 6
        return QRectF(MARGE_AXE, 8 + rangee, max(self.width() - MARGE_AXE - 14, 10),
                      max(self.height() - 8 - rangee - fm.height() - 8 - bande - image, 10))

    def _echelle(self):
        zone = self._zone()
        de, a = self._domaine()
        etendue_d = a - de
        utile = zone.width() * (self._profil.longueur or 1.0) / etendue_d       # la largeur que la coupe montrée occupe
        bas, haut, exag = cp.exageration(self._affiche(), utile, zone.height())
        points = self._points_affiches()
        impose = cm.plage_a_exageration(self._affiche(), utile, zone.height(), self._exag) if self._exag else None
        # Ce qui doit rester dans le cadre en plus du terrain : les points du nuage, la coupe de comparaison
        # (retour de l'utilisateur, 2026-12-19 : un profil type plus haut que la détection sortait par le haut).
        zs = [z for _d, z, _c in points] + [v for _d, v in self._fantome_dessine() if v == v]
        zs += [v for _k, serie in (*self._series(), *self._nuages_compares()) for _d, v in serie if v == v]
        if impose is not None:                            # exagération choisie : la plage en découle, le dessin est rogné
            bas, haut, exag = impose[0], impose[1], float(self._exag)
        elif zs and self._profil.longueur:
            etendue = max(max(zs) - min(zs), haut - bas, 0.5)
            # En haut, la même marge que pour le terrain (15 %) : la place du mot écrit sur l'emprise. Plusieurs classes
            # du nuage : celle de leur légende en plus, sous ce mot.
            tete = 0.15
            if len({c for _d, _z, c in points}) > 1:
                part_haute = min((2 * QFontMetrics(self.font()).height() + 8) / zone.height(), 0.4)
                tete = max(tete, 1.25 * part_haute / (1 - part_haute))
            bas, haut = min(bas, min(zs) - 0.05 * etendue), max(haut, max(zs) + tete * etendue)
            exag = (zone.height() / (haut - bas)) / (zone.width() / etendue_d)
        if impose is None and not self._profil.en_ecarts:       # la ligne de cote ne passe jamais sur le fond d'un creux ;
            part = min(PLACE_DE_LA_COTE, zone.height() / 5) / zone.height()     # réservée même sans pieds : les donner
            tous = [z for z in self._affiche().altitudes if z == z] + [v for _k, serie in self._series() for _d, v in serie if v == v]
            fond = min(tous, default=bas)           # ne fait rien bouger ; les coupes comparées comptent aussi
            # En haut, le mot écrit sur la détection tient au-dessus de la courbe, même dans un dessin bas.
            tete = min(QFontMetrics(self.font()).height() + 4, zone.height() / 4) / zone.height()
            sommet = max(tous, default=haut)
            place = (sommet - fond) / (1 - part - tete)
            haut = max(haut, sommet + place * tete)
            bas = min(bas, (fond - haut * part) / (1 - part))
            exag = (zone.height() / (haut - bas)) / (zone.width() / etendue_d)
        return (zone, bas, haut, exag,
                lambda d: zone.left() + (d - de) / etendue_d * zone.width(),
                lambda z: zone.bottom() - (z - bas) / (haut - bas) * zone.height())

    def _fantome_dessine(self) -> list:
        """La coupe de comparaison dans le repère du dessin : ``(distance depuis A, valeur)``, sur la longueur
        du trait ; ``nan`` là où elle n'est pas mesurée. Centrée sur l'emprise ; en altitudes, posée sur la
        ligne de sol (à défaut, sur l'altitude médiane)."""
        if self._fantome is None or self._profil is None or self._appui:
            return []
        pr, (distances, valeurs, _legende) = self._affiche(), self._fantome
        c = cm.centre(pr)
        dedans = [(c + d, v) for d, v in zip(distances, valeurs) if 0 <= c + d <= pr.longueur]
        if self.en_ecarts():
            return dedans
        if pr.sol is not None:                      # couchée sur le versant : posée à plat, elle s'en écartait aux deux bouts
            return [(d, v + pr.sol_a(d)) for d, v in dedans]
        finis = sorted(z for z in pr.altitudes if z == z)
        decalage = finis[len(finis) // 2] if finis else 0.0
        return [(d, v + decalage) for d, v in dedans]

    # -- dessin
    def paintEvent(self, _event):  # noqa: N802 — Qt
        """Un dessin qui échoue rend son peintre : resté ouvert, il faisait planter QGIS au dessin suivant
        (banc de gestes au hasard, 2026-12-23)."""
        p = QPainter(self)
        try:
            self._peindre(p)
        except Exception as e:  # noqa: BLE001 — la coupe manque, QGIS reste
            if str(e) != self._echec_du_dessin:     # une fois par cause : un dessin se refait à chaque survol
                self._echec_du_dessin = str(e)
                logger.warning(f"Coupe non dessinée ({type(e).__name__} : {e})")
        finally:
            p.end()

    def _peindre(self, p) -> None:
        self._cadre_de_la_cote = None
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = self.palette()
        texte, fond = pal.color(QPalette.ColorRole.Text), pal.color(QPalette.ColorRole.Base)
        discret = QColor(texte)
        discret.setAlpha(OPACITE_DISCRET)
        p.fillRect(self.rect(), fond)
        if self._en_grille():
            self._peindre_la_grille(p, texte, discret)
            return
        if self._profil is None or not self._profil.mesure:
            p.setPen(discret)
            message = self._message or cp.VIDE_SANS_MNT if self._profil is None else "Le trait de coupe est entièrement sans donnée."
            cadre, place = QRectF(self.rect()).adjusted(16, 8, -16, -8), Qt.AlignmentFlag.AlignCenter
            if self._propose_la_premiere:            # le message au-dessus du milieu, son bouton dessous
                cadre.setBottom(self.height() // 2)
                place = Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom
            p.drawText(cadre, int(place) | int(Qt.TextFlag.TextWordWrap), message)
            return
        pr = self._affiche()                             # ce qui est dessiné : altitudes, ou écarts au sol
        retiree = self.en_ecarts()
        zone, bas, haut, exag, X, Y = self._echelle()
        fm = QFontMetrics(self.font())
        # Ce que les étiquettes ne doivent pas cacher : la courbe, celles qu'on lui compare, et la ligne de cote.
        occupe, self.etiquettes = Occupation(), []
        for serie in (list(zip(pr.distances, pr.altitudes)), *(s for _k, s in self._series()), self._fantome_dessine(),
                      *(list(zip(pr.distances, coupe)) for coupe in pr.empilees or ())):
            suite: list = []
            for d, z in (*serie, (0.0, math.nan)):
                if z == z:
                    suite.append((X(d), Y(z)))
                elif suite:
                    occupe.ligne(suite)
                    suite = []

        # Emprise de la détection : une bande dans sa couleur, sur toute la hauteur. Elle reste où la détection
        # est, même quand l'utilisateur déplace les pieds (sa demande, 2026-12-23) ; un trait tracé n'a que ses pieds.
        deplaces, pieds = self.pieds_deplaces(), None if self._appui else pr.emprise()
        emprise = self.contour if deplaces and self.contour is not None else pieds
        if emprise is not None:
            voile = self._teinte(fond)
            voile.setAlpha(38)
            p.fillRect(QRectF(X(emprise[0]), zone.top(), max(X(emprise[1]) - X(emprise[0]), 1.0), zone.height()), voile)
            p.setPen(texte)                          # dans la couleur du texte : celle de la couche, sur son voile, se lit mal
            if X(emprise[1]) - X(emprise[0]) > fm.horizontalAdvance(self.mot_emprise) + 8:
                p.drawText(QRectF(X(emprise[0]), zone.top() + 1, X(emprise[1]) - X(emprise[0]), fm.height()),
                           int(Qt.AlignmentFlag.AlignHCenter), self.mot_emprise)
                mot = fm.horizontalAdvance(self.mot_emprise)
                cadre_mot = QRectF((X(emprise[0]) + X(emprise[1]) - mot) / 2, zone.top() + 1, mot, fm.height())
                occupe.cadre(cadre_mot.x(), cadre_mot.y(), mot, fm.height())
                self.etiquettes.append(("emprise", cadre_mot))
        if pieds is not None and not pr.en_ecarts:
            occupe.cadre(X(pieds[0]), zone.bottom() - 17, X(pieds[1]) - X(pieds[0]), 17)

        # Graduations des altitudes.
        trait = QColor(texte)
        trait.setAlpha(34)
        visibles = [z for z in cp.graduations(bas, haut, 4) if bas <= z <= haut]
        for z in visibles:
            p.setPen(QPen(trait, 1))
            p.drawLine(QPointF(zone.left(), Y(z)), QPointF(zone.right(), Y(z)))
            p.setPen(discret)
            valeur = _ecart(z) if retiree else _nombre(z, 1 if haut - bas >= 2 else 2)
            if z == visibles[-1] and fm.horizontalAdvance(valeur + " m") <= zone.left() - 6:
                valeur += " m"                      # l'unité, une fois, sur la graduation du haut
            p.drawText(QRectF(0, Y(z) - fm.height() / 2, zone.left() - 6, fm.height()),
                       int(Qt.AlignmentFlag.AlignRight) | int(Qt.AlignmentFlag.AlignVCenter), valeur)
        p.setPen(QPen(discret, 1))
        p.drawLine(zone.bottomLeft(), zone.bottomRight())

        # Ligne de sol : le terrain tel qu'il serait sans la structure.
        if pr.sol is not None:
            p.setPen(QPen(discret, 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(X(pr.distances[0]), Y(pr.sol[0])), QPointF(X(pr.distances[-1]), Y(pr.sol[-1])))

        # Points du nuage, sous la courbe, dans la couleur de leur classe.
        points = self._points_affiches()
        # Comparées, chaque coupe a ses points, dans sa couleur : en couleurs de classes, on ne saurait à laquelle
        # ils appartiennent (retour de l'utilisateur, 2026-12-22 : seule la coupe montrée avait les siens).
        for k, semis in self._nuages_compares():
            self._semer(p, semis, k.couleur, X, Y, bas, haut)
        if points and self._courante is not None and self._series():
            self._semer(p, [(d, z) for d, z, _c in points if 0 <= d <= pr.longueur], cmp_.COULEURS[self._courante], X, Y, bas, haut)
            points = []
        if points:
            p.setPen(Qt.PenStyle.NoPen)
            courante = None
            for d, z, c in points:
                if c != courante:
                    courante = c
                    teinte = QColor(c)
                    teinte.setAlpha(150)
                    p.setBrush(teinte)
                if 0 <= d <= pr.longueur and bas <= z <= haut:
                    p.drawEllipse(QPointF(X(d), Y(z)), 1.3, 1.3)
            p.setBrush(Qt.BrushStyle.NoBrush)

        p.save()
        p.setClipRect(zone.adjusted(0, -1, 0, 1))       # une exagération imposée peut sortir du cadre
        # Coupe en bande : le plus bas et le plus haut de la bande, en voile derrière la moyenne.
        if pr.enveloppe is not None:
            voile_bande = QColor(texte)
            voile_bande.setAlpha(34)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(voile_bande)
            haut_b, bas_b = QPolygonF(), []
            for d, b, h in zip(pr.distances, pr.enveloppe[0], pr.enveloppe[1]):
                if b == b and h == h:
                    haut_b.append(QPointF(X(d), Y(h)))
                    bas_b.append(QPointF(X(d), Y(b)))
                elif len(haut_b):
                    for pt in reversed(bas_b):
                        haut_b.append(pt)
                    p.drawPolygon(haut_b)
                    haut_b, bas_b = QPolygonF(), []
            if len(haut_b):
                for pt in reversed(bas_b):
                    haut_b.append(pt)
                p.drawPolygon(haut_b)
            p.setBrush(Qt.BrushStyle.NoBrush)
        # Coupes empilées : chacune en trait fin, la médiane par-dessus (le terrain, plus bas).
        if pr.empilees:
            fin = self._teinte(fond)
            fin.setAlpha(70)
            p.setPen(QPen(fin, 1))
            for coupe in pr.empilees:
                ligne = QPolygonF()
                for d, z in zip(pr.distances, coupe):
                    if z == z:
                        ligne.append(QPointF(X(d), Y(z)))
                    elif len(ligne):
                        p.drawPolyline(ligne)
                        ligne = QPolygonF()
                if len(ligne):
                    p.drawPolyline(ligne)
        # Coupe de comparaison : en tirets-points gris, centrée sur l'emprise (``_fantome_dessine``).
        if self._fantome is not None and not self._appui:
            p.setPen(QPen(discret, 1.6, Qt.PenStyle.DashDotLine))
            ligne = QPolygonF()
            for d, v in self._fantome_dessine():
                if v == v:
                    ligne.append(QPointF(X(d), Y(v)))
                elif len(ligne):
                    p.drawPolyline(ligne)
                    ligne = QPolygonF()
            if len(ligne):
                p.drawPolyline(ligne)

        # Les coupes comparées, chacune dans son style, sous la coupe montrée.
        for k, serie in self._series():
            p.setPen(trait_de_coupe(k.style, 2.0))
            self._ligne_brisee(p, serie, X, Y)

        # Le terrain : interrompu sur le sans donnée ; dans l'emprise, la couleur de la structure.
        def tracer(stylo: QPen, dans_emprise: bool) -> None:
            p.setPen(stylo)
            ligne = QPolygonF()
            for i, (d, z) in enumerate(zip(pr.distances, pr.altitudes)):
                garde = z == z and (not dans_emprise or (emprise[0] <= d <= emprise[1] if deplaces else pr.dedans[i]))
                if garde:
                    ligne.append(QPointF(X(d), Y(z)))
                elif len(ligne):
                    p.drawPolyline(ligne)
                    ligne = QPolygonF()
            if len(ligne):
                p.drawPolyline(ligne)

        if self._courante is not None:              # elle fait partie de la comparaison : son style, d'un bout à l'autre
            tracer(trait_de_coupe(self._courante, 2.0 if self._appui else 2.8), False)
        else:
            tracer(QPen(texte, 1.4), False)
            if cp.contraste(self._couleur.getRgb(), fond.getRgb()) < cp.CONTRASTE_MINIMAL:
                tracer(QPen(fond, 6.4), True)       # couleur de couche trop proche du fond : un liseré dessous
            tracer(QPen(self._teinte(fond), 2.4), True)
        p.restore()
        if self._fantome is not None and not self._appui:      # sa légende, en haut à gauche du tracé
            mot = "tirets-points : " + self._fantome[2]
            cadre_f = QRectF(zone.left() + 4, zone.top() + 2, min(fm.horizontalAdvance(mot) + 8, zone.width() - 8), fm.height())
            fond_f = QColor(fond)
            fond_f.setAlpha(204)
            p.fillRect(cadre_f, fond_f)
            p.setPen(discret)
            p.drawText(cadre_f, int(Qt.AlignmentFlag.AlignCenter), fm.elidedText(mot, Qt.TextElideMode.ElideRight, int(cadre_f.width()) - 4))
            occupe.cadre(cadre_f.x(), cadre_f.y(), cadre_f.width(), cadre_f.height())

        # « tirets : ligne de sol » : le mode d'emploi est dans le dessin, plus dans la ligne d'état. Au bout
        # droit de la ligne, sur un fond : la courbe passe souvent là.
        # Pas pour la pente d'ensemble d'un trait tracé (retiré à la demande de l'utilisateur, 2026-12-22) : l'axe
        # et l'infobulle la nomment déjà.
        largeur = fm.horizontalAdvance(cp.LEGENDE_SOL)
        if pr.sol is not None and not pr.sol_d_ensemble and zone.width() > 3 * largeur:
            y = Y(pr.sol[-1]) - fm.height() - 3
            if y < zone.top() + fm.height() + 6:    # sous la ligne, plutôt que dans la légende du haut
                y = Y(pr.sol[-1]) + 3
            cadre_sol = self._poser_l_etiquette(occupe, "ligne de sol", zone, largeur + 6, fm.height(), zone.right() - largeur - 8, y)
            fond_sol = QColor(fond)
            fond_sol.setAlpha(204)
            p.fillRect(cadre_sol, fond_sol)
            p.setPen(discret)
            p.drawText(cadre_sol, int(Qt.AlignmentFlag.AlignCenter), cp.LEGENDE_SOL)

        # Légende des classes du nuage présentes : en haut à droite, sur un fond qui laisse deviner la courbe.
        if points and zone.width() >= LARGEUR_LEGENDE_NUAGE:
            vues = {c for _d, _z, c in points}
            presentes = [(couleur, nom) for _code_las, nom, couleur in cp.CLASSES_NUAGE if couleur in vues]
            largeur = sum(14 + fm.horizontalAdvance(nom) + 10 for _c, nom in presentes)
            cadre = QRectF(zone.right() - largeur - 4, zone.top() + 2, largeur + 2, fm.height() + 4)
            if any(cadre.intersects(c) for n, c in self.etiquettes if n == "emprise"):      # sous le mot « détection »
                cadre.moveTop(zone.top() + fm.height() + 2)
            self.etiquettes.append(("classes du nuage", cadre))
            voile_fond = QColor(fond)
            voile_fond.setAlpha(204)
            p.fillRect(cadre, voile_fond)
            occupe.cadre(cadre.x(), cadre.y(), cadre.width(), cadre.height())
            x = cadre.left() + 6
            for couleur, nom in presentes:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(couleur))
                p.drawEllipse(QPointF(x + 4, cadre.center().y()), 4, 4)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(texte)
                p.drawText(QRectF(x + 12, cadre.top(), fm.horizontalAdvance(nom) + 2, cadre.height()),
                           int(Qt.AlignmentFlag.AlignVCenter), nom)
                x += 14 + fm.horizontalAdvance(nom) + 10

        # Axe des distances : A à gauche, B à droite, avec leur orientation.
        p.setPen(discret)
        y_axe = zone.bottom() + 3
        depuis, _fleche, vers = (pr.orientation.partition(" → ") if pr.orientation else ("", "", ""))
        fin = cm.lettre(len(pr.sommets) - 1) if pr.sommets else "B"     # trait en plusieurs clics : A, B, C… jusqu'au bout
        gauche, droite = f" · {depuis}" if depuis else "", f"{vers} · " if vers else ""
        grasse = QFont(self.font())
        grasse.setBold(True)
        fm_gras = QFontMetrics(grasse)
        for rang, d in enumerate((pr.sommets or [])[1:-1], start=1):  # chaque point intermédiaire : un fil et sa lettre
            p.setPen(QPen(discret, 1, Qt.PenStyle.DotLine))
            p.drawLine(QPointF(X(d), zone.top()), QPointF(X(d), zone.bottom()))
            cote_l = fm_gras.horizontalAdvance(cm.lettre(rang)) + 8
            cadre_l = QRectF(X(d) - cote_l / 2, zone.bottom() - fm.height() - PLACE_DE_LA_COTE, cote_l, fm.height())
            fond_l = QColor(fond)
            fond_l.setAlpha(220)
            p.fillRect(cadre_l, fond_l)
            p.setPen(texte)
            p.setFont(grasse)
            p.drawText(cadre_l, int(Qt.AlignmentFlag.AlignCenter), cm.lettre(rang))
            p.setFont(self.font())
        p.setPen(discret)
        # Les lettres des bouts : en gras, dans la couleur pleine du texte (demande de l'utilisateur, 2026-12-22) ;
        # leur orientation à côté, discrète.
        large_a, large_fin = fm_gras.horizontalAdvance("A"), fm_gras.horizontalAdvance(fin)
        p.setPen(texte)
        p.setFont(grasse)
        x_a, x_b = X(0.0), X(pr.longueur)           # les bouts du dessin, sauf si une coupe comparée le dépasse
        if not self._appui or self._cale == "a":    # sans coupe affichée, le point A n'est commun qu'aligné dessus
            p.drawText(QRectF(x_a, y_axe, large_a + 2, fm.height()), int(Qt.AlignmentFlag.AlignLeft), "A")
        if self._appui:                             # et l'étendue est celle du dessin, pas d'une des coupes
            x_a, x_b = zone.left(), zone.right()
        else:
            p.drawText(QRectF(x_b - large_fin - 2, y_axe, large_fin + 2, fm.height()), int(Qt.AlignmentFlag.AlignRight), fin)
        p.setFont(self.font())
        p.setPen(discret)
        # Coupe bien plus courte que celles qu'on lui compare : sans son orientation, la rangée n'a pas la place.
        etroite = x_b - x_a < 0.6 * zone.width()
        if not etroite and (self._i_survol is None or not self._series()):  # la lecture de plusieurs coupes prend toute la rangée
            p.drawText(QRectF(x_a + large_a, y_axe, zone.width() / 2, fm.height()), int(Qt.AlignmentFlag.AlignLeft), gauche)
            p.drawText(QRectF(x_b - zone.width() / 2, y_axe, zone.width() / 2 - large_fin, fm.height()), int(Qt.AlignmentFlag.AlignRight), droite)
        de, a = self._domaine() if self._appui else (0.0, pr.longueur)
        milieu = f"{_nombre(a - de, 0)} m · hauteurs × {cm.fois(exag)}"
        if pr.empilees:
            milieu += f" · {len(pr.empilees)} coupes empilées, médiane en gras"
        elif retiree:
            milieu += " · pente d'ensemble retirée" if pr.sol_d_ensemble else " · pente retirée"
        if pr.enveloppe is not None:
            milieu += " · moyenne de la bande"
        if len({c for _d, _z, c in points}) > 1:    # toutes les classes : la canopée fixe l'échelle, le terrain s'écrase
            milieu += " · échelle du nuage"
        if self._i_survol is not None:
            milieu = self._lecture(self._i_survol) if not self._series() else ""
            p.setPen(texte)
        elif self._pied_survole is not None or self._pied_tenu is not None:
            milieu = cr.TIRER_UN_PIED
            p.setPen(texte)
        cadre_milieu, place_milieu = QRectF(zone.left(), y_axe, zone.width(), fm.height()), Qt.AlignmentFlag.AlignHCenter
        demi = fm.horizontalAdvance(milieu) / 2
        if etroite and (x_a + large_a + 6 > zone.center().x() - demi or x_b - large_fin - 6 < zone.center().x() + demi):
            a_droite = zone.right() - x_b >= x_a - zone.left()      # à côté de B, ou de A : là où il reste de la place
            cadre_milieu = QRectF(x_b + 8, y_axe, zone.right() - x_b - 8, fm.height()) if a_droite else QRectF(zone.left(), y_axe, x_a - zone.left() - 8, fm.height())
            place_milieu = Qt.AlignmentFlag.AlignLeft if a_droite else Qt.AlignmentFlag.AlignRight
        p.drawText(cadre_milieu, int(place_milieu), fm.elidedText(milieu, Qt.TextElideMode.ElideRight, int(cadre_milieu.width())))

        # Bande « points sol par m² », alignée sur la coupe.
        y_bande = y_axe + fm.height() + 3
        if pr.densite:
            for de, a, v in pr.densite:
                rang = cp.classe_densite(v)
                rect = QRectF(X(de), y_bande, max(X(a) - X(de), 1.0), 10)
                if rang is None:
                    p.fillRect(rect, QColor(texte.red(), texte.green(), texte.blue(), 30))
                else:
                    p.fillRect(rect, QColor(COULEURS_DENSITE[rang]))
                if rang == 0:                       # aucun point sol : la forme le dit aussi, pas la seule teinte
                    p.fillRect(QRectF(rect.left(), y_bande - 3, rect.width(), 3), QColor(COULEURS_DENSITE[0]))
            p.setPen(discret)
            p.drawText(QRectF(0, y_bande - 2, zone.left() - 6, 14),
                       int(Qt.AlignmentFlag.AlignRight) | int(Qt.AlignmentFlag.AlignVCenter), "sol")
        elif self._bande_absente:
            p.setPen(discret)
            p.drawText(QRectF(zone.left(), y_bande - 3, zone.width(), 16), int(Qt.AlignmentFlag.AlignLeft), self._bande_absente)

        # La carte sous le trait : ce que l'image montre là où la coupe passe.
        if self._image is not None:
            y_image = y_bande + (14 if (pr.densite or self._bande_absente) else 0)
            h_image = self._hauteur_image()
            p.drawImage(QRectF(X(0.0), y_image, X(pr.longueur) - X(0.0), h_image), self._image)
            for couleur, motif in ((QColor(255, 255, 255, 170), Qt.PenStyle.SolidLine), (QColor(0, 0, 0, 200), Qt.PenStyle.DashLine)):
                p.setPen(QPen(couleur, 1, motif))   # la ligne de coupe, au milieu : lisible sur clair comme sur sombre
                p.drawLine(QPointF(X(0.0), y_image + h_image / 2), QPointF(X(pr.longueur), y_image + h_image / 2))
            p.setPen(discret)
            large = f"{self.largeur_de_la_carte} m"
            p.drawText(QRectF(0, y_image, zone.left() - 6, h_image),
                       int(Qt.AlignmentFlag.AlignRight) | int(Qt.AlignmentFlag.AlignVCenter),
                       f"carte\n{large}" if h_image >= 2 * fm.height() else large)

        for i in self._marques:                     # leurs fils, dessinés plus bas : ni barre ni valeur en travers
            occupe.ligne(((X(pr.distances[i]), zone.top()), (X(pr.distances[i]), zone.bottom())))
        if self._en_export and pr.longueur > 0 and haut > bas:
            self._dessiner_les_barres(p, zone, pr.longueur, haut - bas, X, fm, occupe)

        if self._releve is not None and self._releve.traits:
            self._dessiner_le_releve(p, zone, X, Y, fm, fond, occupe)
        # À l'export : seulement des pieds déplacés, et sans la flèche (les barres d'échelle sont à cette hauteur).
        if pieds is not None and not pr.en_ecarts and (deplaces or not self._en_export):
            self._dessiner_les_pieds(p, zone, X, Y, pr, pieds, fond)

        # Marques : un fil, un point sur la courbe, son numéro et sa valeur ; entre deux voisines, la cote.
        if self._marques:
            self._dessiner_les_marques(p, pr, zone, X, Y, fm, texte, fond, retiree, occupe)
        if self._appui and self._message and not self._en_export:      # ce que le dessin vide disait, dans la rangée des marques
            p.setPen(discret)
            p.drawText(QRectF(zone.left(), 2, zone.width(), fm.height()), int(Qt.AlignmentFlag.AlignHCenter),
                       fm.elidedText(self._message, Qt.TextElideMode.ElideRight, int(zone.width())))
        if self._consigne and not self._en_export:
            self._dessiner_la_consigne(p, pr, zone, X)

        # Survol : un fil vertical ; la lecture en clair prend la place de la légende de l'axe.
        if self._i_survol is not None:
            i = self._i_survol
            d, z = pr.distances[i], pr.altitudes[i]
            p.setPen(QPen(texte, 1, Qt.PenStyle.DotLine))
            p.drawLine(QPointF(X(d), zone.top()), QPointF(X(d), zone.bottom()))
            if z == z:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(texte)
                p.drawEllipse(QPointF(X(d), Y(z)), 3, 3)
                p.setBrush(Qt.BrushStyle.NoBrush)
            if self._series():
                self._lire_les_coupes(p, d, z, X, Y, zone, y_axe, fm_gras, texte, retiree)

    @staticmethod
    def _ligne_brisee(p, serie, X, Y) -> None:
        """Une courbe, interrompue là où elle n'est pas mesurée."""
        ligne = QPolygonF()
        for d, v in serie:
            if v == v:
                ligne.append(QPointF(X(d), Y(v)))
            elif len(ligne):
                p.drawPolyline(ligne)
                ligne = QPolygonF()
        if len(ligne):
            p.drawPolyline(ligne)

    def _lire_les_coupes(self, p, d, z, X, Y, zone, y_axe, fm_gras, texte, retiree) -> None:
        """Le survol, avec une comparaison : la valeur de chaque coupe à cet endroit, sous le dessin, chacune
        précédée de son numéro dans sa couleur ; un point sur chaque courbe."""
        def dit(v) -> str:
            return "—" if v is None or v != v else _ecart(v) if retiree else _nombre(v, 2)

        c = cmp_.calage(self._profil, self._cale)
        morceaux = [(str(self._courante + 1) if self._courante is not None else "cette coupe",
                     QColor(cmp_.COULEURS[self._courante]) if self._courante is not None else texte, dit(z))]
        for k, _serie in self._series():
            v = cmp_.valeur_a(k.profil, d - c + cmp_.calage(k.profil, self._cale), retiree)
            morceaux.append((str(k.numero), QColor(k.couleur), dit(v)))
            if v is not None:
                p.setPen(QPen(self.palette().color(QPalette.ColorRole.Base), 1.5))
                p.setBrush(QColor(k.couleur))
                p.drawEllipse(QPointF(X(d), Y(v)), 4, 4)
                p.setBrush(Qt.BrushStyle.NoBrush)
        fm = QFontMetrics(self.font())
        grasse = QFont(self.font())
        grasse.setBold(True)
        lettres = 2 * (fm_gras.horizontalAdvance("A") + 6)
        for debut, ecart, colle, unite in ((f"à {_nombre(d)} m de A", 14, 6, " m"), (f"à {_nombre(d)} m", 7, 3, "")):
            lus = [("·" if n == "cette coupe" and not unite else n, couleur, v if v == "—" else v + unite) for n, couleur, v in morceaux]
            largeur = fm.horizontalAdvance(debut) + sum(ecart + colle + fm_gras.horizontalAdvance(n) + fm.horizontalAdvance(v) for n, _c, v in lus)
            if largeur <= zone.width() - lettres:       # sinon, panneau étroit : la lecture courte (elle débordait sur « B »)
                break
        self.lecture_large = largeur
        x = max(zone.center().x() - largeur / 2, zone.left() + fm_gras.horizontalAdvance("A") + 6)
        p.fillRect(QRectF(x - 4, y_axe, largeur + 8, fm.height()), self.palette().color(QPalette.ColorRole.Base))     # les lettres d'une coupe courte
        p.setPen(texte)
        p.drawText(QPointF(x, y_axe + fm.ascent()), debut)
        x += fm.horizontalAdvance(debut)
        for nom, couleur, v in lus:
            x += ecart
            p.setFont(grasse)
            p.setPen(couleur)
            p.drawText(QPointF(x, y_axe + fm.ascent()), nom)
            x += fm_gras.horizontalAdvance(nom) + colle
            p.setFont(self.font())
            p.setPen(texte)
            p.drawText(QPointF(x, y_axe + fm.ascent()), v)
            x += fm.horizontalAdvance(v)

    def _peindre_la_grille(self, p, texte, discret) -> None:
        """« Côte à côte » : un cadre par coupe comparée, tous aux mêmes échelles, alignés sur le même point."""
        ecarts = self._redresse
        coupes = [(k, cmp_.serie(k.profil, self._cale, ecarts)) for k in self._visibles()]
        semis = {k.style: cmp_.nuage_aligne(k.profil, k.nuage, self._cale, ecarts) for k, _s in coupes}
        finis = [v for _k, s in coupes for _d, v in (*s, *semis[_k.style]) if v == v]
        if not finis:
            p.setPen(discret)
            p.drawText(QRectF(self.rect()), int(Qt.AlignmentFlag.AlignCenter),
                       "Des coupes empilées n'ont pas d'altitude : cochez « Retirer la pente » pour les comparer.")
            return
        fm = QFontMetrics(self.font())
        n = len(coupes)
        colonnes = n if n <= 3 else (n + 1) // 2
        rangees = (n + colonnes - 1) // colonnes
        large, haute = self.width() / colonnes, (self.height() - fm.height() - 6) / rangees
        de, a = min(s[0][0] for _k, s in coupes if s), max(s[-1][0] for _k, s in coupes if s)
        a = a if a > de else de + 1.0               # comme ``_domaine`` : jamais une largeur nulle
        etendue = max(max(finis) - min(finis), 0.5)
        bas, haut = min(finis) - 0.1 * etendue, max(finis) + 0.1 * etendue
        l_trace, h_trace = max(large - MARGE_AXE - 12, 10), max(haute - 2 * fm.height() - 10, 10)
        exag = (h_trace / (haut - bas)) / (l_trace / (a - de))
        if self._exag:                              # hauteurs imposées : la même plage pour tous, centrée sur les données
            demi, milieu = h_trace / (self._exag * l_trace / (a - de)) / 2, (min(finis) + max(finis)) / 2
            bas, haut, exag = milieu - demi, milieu + demi, float(self._exag)
        grasse = QFont(self.font())
        grasse.setBold(True)
        fm_grasse, etroits = QFontMetrics(grasse), cmp_.noms_a_l_etroit([k for k, _s in coupes])
        for rang, (k, s) in enumerate(coupes):
            zone = QRectF((rang % colonnes) * large + MARGE_AXE, (rang // colonnes) * haute + fm.height() + 6, l_trace, h_trace)

            def X(d, zone=zone):
                return zone.left() + (d - de) / (a - de) * zone.width()

            def Y(v, zone=zone):
                return zone.bottom() - (v - bas) / (haut - bas) * zone.height()

            leger = QColor(texte)
            leger.setAlpha(34)
            for v in (g for g in cp.graduations(bas, haut, 3) if bas <= g <= haut):
                p.setPen(QPen(leger, 1))
                p.drawLine(QPointF(zone.left(), Y(v)), QPointF(zone.right(), Y(v)))
                p.setPen(discret)
                p.drawText(QRectF(zone.left() - MARGE_AXE, Y(v) - fm.height() / 2, MARGE_AXE - 6, fm.height()),
                           int(Qt.AlignmentFlag.AlignRight) | int(Qt.AlignmentFlag.AlignVCenter), _ecart(v) if ecarts else _nombre(v, 1 if haut - bas >= 2 else 2))
            p.setPen(QPen(discret, 1))
            p.drawLine(zone.bottomLeft(), zone.bottomRight())
            p.save()
            p.setClipRect(zone.adjusted(0, -1, 0, 1))
            self._semer(p, semis[k.style], k.couleur, X, Y, bas, haut)
            p.setPen(trait_de_coupe(k.style))
            self._ligne_brisee(p, s, X, Y)
            p.restore()
            p.setFont(grasse)
            p.setPen(texte)
            suite = " (affichée)" if k.style == self._courante and not self._en_export and n > 1 else ""
            titre = next((t for t in (k.libelle + suite, etroits[rang] + suite) if fm_grasse.horizontalAdvance(t) <= zone.width()), etroits[rang])
            p.drawText(QRectF(zone.left(), zone.top() - fm.height() - 3, zone.width(), fm.height()), int(Qt.AlignmentFlag.AlignLeft),
                       fm_grasse.elidedText(titre, Qt.TextElideMode.ElideRight, int(zone.width())))
            p.setFont(self.font())
            p.setPen(discret)
            if not s:
                p.drawText(zone, int(Qt.AlignmentFlag.AlignCenter) | int(Qt.TextFlag.TextWordWrap), "coupes empilées : pas d'altitude")
            if s:
                depuis, _fleche, vers = k.profil.orientation.partition(" → ")
                longs, courts = (f"A · {depuis}" if depuis else "A", f"{vers} · B" if vers else "B"), ("A", "B")
                debut, fin = X(s[0][0]), X(s[-1][0])        # une coupe courte à côté d'une longue : les lettres seules
                for a_gauche, a_droite in (longs, courts):
                    if fm.horizontalAdvance(a_gauche) + fm.horizontalAdvance(a_droite) + 8 <= fin - debut:
                        p.drawText(QPointF(debut, zone.bottom() + fm.ascent() + 1), a_gauche)
                        p.drawText(QPointF(fin - fm.horizontalAdvance(a_droite), zone.bottom() + fm.ascent() + 1), a_droite)
                        break
        p.setPen(discret)
        p.drawText(QRectF(0, self.height() - fm.height() - 3, self.width(), fm.height()), int(Qt.AlignmentFlag.AlignHCenter),
                   f"mêmes échelles · {_nombre(a - de, 0)} m · hauteurs × {cm.fois(exag)}"
                   + (" · pente retirée" if ecarts else "")
                   + (" · " + cmp_.ABSENTE_DE_LA_VUE if self._courante is None and self.a_une_coupe() and not self._en_export else ""))

    def _dessiner_les_barres(self, p, zone, longueur: float, etendue: float, X, fm, occupe) -> None:
        """À l'export : une barre pour les distances, une pour les hauteurs, en équerre, en bas à gauche du tracé ou à
        la place libre la plus proche. Leurs mots sont au bout de chacune. Terrain accidenté : des barres plus courtes ;
        nulle part où les poser, aucune plutôt que sur la courbe (l'axe donne déjà la longueur et les hauteurs)."""
        demi, libre = fm.height() / 2, None
        dans = (zone.left() + 4, zone.top() + 2, zone.right() - 4, zone.bottom() - 2)
        for part_l, part_h in ((0.25, 0.5), (0.25, 0.25), (0.12, 0.25), (0.12, 0.12), (0.06, 0.06)):
            longue, haute = cm.barre(longueur, part_l), cm.barre(etendue, part_h)
            large, haut = X(longue) - X(0.0), haute / etendue * zone.height()
            mot_l, mot_h = cm.libelle_barre(longue), cm.libelle_barre(haute)
            place_l, place_h = fm.horizontalAdvance(mot_l) + 6, fm.horizontalAdvance(mot_h) + 6
            l_bloc, h_bloc = max(large + 4 + place_l, place_h), fm.height() + 2 + haut + demi
            for depart in (zone.left() + 8, zone.center().x() - l_bloc / 2, zone.right() - 8 - l_bloc):
                x, y = occupe.placer(l_bloc, h_bloc, depart, zone.bottom() - 6 - h_bloc, dans)
                if h_bloc < zone.height() - 4 and occupe.libre(x, y, l_bloc, h_bloc):
                    libre = (x, y)
                    break
            if libre is not None:
                break
        else:
            return
        x0, y1 = x + 2, y + fm.height() + 2
        y0 = y1 + haut
        texte = self.palette().color(QPalette.ColorRole.Text)
        p.setPen(QPen(texte, 2))
        p.drawLine(QPointF(x0, y0), QPointF(x0 + large, y0))
        p.drawLine(QPointF(x0, y0), QPointF(x0, y1))
        p.setPen(texte)
        for quoi, cadre, mot in (("barre des hauteurs", QRectF(x, y, place_h, fm.height()), mot_h),
                                 ("barre des distances", QRectF(x0 + large + 4, y0 - demi, place_l, fm.height()), mot_l)):
            p.drawText(cadre, int(Qt.AlignmentFlag.AlignLeft) | int(Qt.AlignmentFlag.AlignVCenter), mot)
            self.etiquettes.append((quoi, cadre))
        occupe.cadre(x, y, l_bloc, h_bloc)

    def _surlignage(self, role=QPalette.ColorRole.Highlight) -> QColor:
        """La couleur des mesures, la même quand une autre fenêtre (vue 3D, terrain voisin) est au premier plan :
        celle d'une fenêtre inactive se confond avec le fond d'un QGIS sombre."""
        return self.palette().color(QPalette.ColorGroup.Active, role)

    def _teinte(self, fond: QColor) -> QColor:
        """La couleur de la couche, éclaircie juste ce qu'il faut pour se lire sur un fond sombre."""
        return QColor(*cp.teinte_lisible(self._couleur.getRgb(), fond.getRgb()))

    def _dessiner_les_pieds(self, p, zone, X, Y, pr, pieds, fond) -> None:
        """La ligne de cote (choix de l'utilisateur parmi six dessins, 2026-12-23) : un fil du terrain à l'axe à
        chaque pied, une flèche double entre les deux, et la largeur. Chaque bout se tire."""
        couleur, y = self._surlignage(), zone.bottom() - 9
        xs = [X(d) for d in pieds]
        for k, d in enumerate(pieds):
            actif = k in (self._pied_tenu, self._pied_survole)
            z = pr.altitudes[min(range(len(pr.distances)), key=lambda i: abs(pr.distances[i] - d))]
            haut = min(max(Y(z), zone.top()), zone.bottom()) if z == z else zone.top()
            p.setPen(QPen(couleur, 2.6 if actif else 1.4))
            p.drawLine(QPointF(xs[k], haut), QPointF(xs[k], zone.bottom()))
            if actif:
                halo = QColor(couleur)
                halo.setAlpha(60)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(halo)
                p.drawEllipse(QPointF(xs[k], y), 12, 12)
                p.setBrush(Qt.BrushStyle.NoBrush)
        if self._en_export:
            return
        pointe = min(11.0, (xs[1] - xs[0]) / 2)
        p.setPen(QPen(couleur, 1.6))
        p.drawLine(QPointF(xs[0] + pointe, y), QPointF(xs[1] - pointe, y))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(couleur)
        for x, sens in ((xs[0], 1), (xs[1], -1)):
            p.drawPolygon(QPolygonF([QPointF(x, y), QPointF(x + sens * pointe, y - 5), QPointF(x + sens * pointe, y + 5)]))
        p.setBrush(Qt.BrushStyle.NoBrush)
        police = QFont(self.font())
        police.setBold(True)
        fm, mot = QFontMetrics(police), f"{_nombre(pieds[1] - pieds[0])} m"
        largeur = fm.horizontalAdvance(mot) + 10
        if xs[1] - xs[0] < largeur + 2 * pointe + 12:       # trop étroit : la flèche seule
            return
        cadre = QRectF((xs[0] + xs[1] - largeur) / 2, y - fm.height() / 2, largeur, fm.height())
        p.fillRect(cadre, fond)
        self._cadre_de_la_cote = cadre
        p.setPen(self.palette().color(QPalette.ColorRole.Text))
        p.setFont(police)
        p.drawText(cadre, int(Qt.AlignmentFlag.AlignCenter), mot)
        p.setFont(self.font())

    def _poser_l_etiquette(self, occupe, quoi: str, zone, largeur: float, hauteur: float, x: float, y: float) -> QRectF:
        """Le cadre d'une étiquette voulue en ``(x, y)`` : là, ou à la place libre la plus proche."""
        x, y = occupe.placer(largeur, hauteur, x, y, (zone.left() + 2, zone.top() + 2, zone.right() - 2, zone.bottom() - 2))
        occupe.cadre(x, y, largeur, hauteur)
        cadre = QRectF(x, y, largeur, hauteur)
        self.etiquettes.append((quoi, cadre))
        return cadre

    def _dessiner_le_releve(self, p, zone, X, Y, fm, fond, occupe) -> None:
        """La mesure demandée : ses traits, et sa valeur à côté."""
        vrai, redresse = self._de_reference(), self.pente_retiree() and not self._profil.en_ecarts
        s0, pente = (vrai.sol[0], (vrai.sol[-1] - vrai.sol[0]) / (vrai.longueur or 1.0)) if redresse else (0.0, 0.0)
        couleur = self._surlignage()
        p.save()
        p.setClipRect(zone)
        for stylo in (QPen(fond, 5), QPen(couleur, 2.4)):
            p.setPen(stylo)
            for trait in self._releve.traits:
                self._ligne_brisee(p, [(d, z - s0 - pente * d) for d, z in trait], X, Y)
        p.restore()
        for trait in self._releve.traits:
            occupe.ligne([(X(d), Y(z - s0 - pente * d)) for d, z in trait if z == z])
        (d0, z0), (d1, z1) = self._releve.traits[0][0], self._releve.traits[-1 if self._releve.cle == "flanc" else 0][-1]
        xm, ym = X((d0 + d1) / 2), Y((z0 + z1) / 2 - s0 - pente * (d0 + d1) / 2)
        police = QFont(self.font())
        police.setBold(True)
        mot = self._releve.valeur
        largeur = min(QFontMetrics(police).horizontalAdvance(mot) + 10, zone.width() - 8)
        x = xm + 8 if d0 == d1 else xm - largeur / 2
        cadre = self._poser_l_etiquette(occupe, "mesure", zone, largeur, fm.height() + 2, x,
                                        ym - (fm.height() / 2 if d0 == d1 else fm.height() + 6))
        voile = QColor(fond)
        voile.setAlpha(225)
        p.fillRect(cadre, voile)
        p.setFont(police)
        p.setPen(self.palette().color(QPalette.ColorRole.Text))
        p.drawText(cadre, int(Qt.AlignmentFlag.AlignCenter), mot)
        p.setFont(self.font())

    def _dessiner_la_consigne(self, p, pr, zone, X) -> None:
        """Le clic attendu, dans la rangée réservée aux marques : à la plus grande place libre, entre le numéro
        de la marque déjà posée et le bouton « Effacer les marques ». Rien ne bouge quand elle paraît."""
        police = QFont(self.font())
        police.setBold(True)
        fm = QFontMetrics(police)
        gauche, droite = zone.left(), zone.right()
        if self._marques:
            x = X(pr.distances[self._marques[0]])
            bouton = float(self._bouton_effacer.geometry().left()) - 8
            gauche, droite = max(((zone.left(), min(x - 14, bouton)), (x + 14, bouton)), key=lambda c: c[1] - c[0])
        largeur = min(fm.horizontalAdvance(self._consigne) + 20, droite - gauche)
        if largeur < 30:
            return
        cadre = QRectF((gauche + droite - largeur) / 2, 3, largeur, fm.height() + 6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._surlignage())
        p.drawRoundedRect(cadre, 4, 4)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(self._surlignage(QPalette.ColorRole.HighlightedText))
        p.setFont(police)
        p.drawText(cadre, int(Qt.AlignmentFlag.AlignCenter),
                   fm.elidedText(self._consigne, Qt.TextElideMode.ElideRight, int(largeur) - 8))
        p.setFont(self.font())

    def _sans_les_mots(self, x: float, haut: float, bas: float) -> list:
        """Un fil vertical en ``x``, interrompu devant « détection » et la largeur de la structure : il les rayait."""
        morceaux, y = [], haut
        mots = [c for n, c in self.etiquettes if n == "emprise"] + ([self._cadre_de_la_cote] if self._cadre_de_la_cote is not None else [])
        for cadre in sorted((c for c in mots if c.left() <= x <= c.right()), key=lambda c: c.top()):
            morceaux.append((y, max(y, cadre.top())))
            y = max(y, cadre.bottom())
        return [(a, b) for a, b in (*morceaux, (y, bas)) if b > a]

    def _dessiner_les_marques(self, p, pr, zone, X, Y, fm, texte, fond, retiree, occupe) -> None:
        voile = QColor(fond)
        voile.setAlpha(220)

        def etiquette(cadre: QRectF, mot: str, gras: bool = False) -> None:
            p.fillRect(cadre, voile)
            police = QFont(self.font())
            police.setBold(gras)
            p.setFont(police)
            p.setPen(texte)
            p.drawText(cadre, int(Qt.AlignmentFlag.AlignCenter), mot)
            p.setFont(self.font())

        # Chaque marque : son numéro dans la rangée réservée au-dessus du tracé (``_zone``), un fil pointillé
        # jusqu'à l'axe, un point sur la courbe et sa valeur : au-dessus du point, ou dessous quand elle
        # toucherait le mot « détection » en haut du tracé.
        y_numero = zone.top() - fm.height() - 3
        bas_rangee = zone.top()
        plafond = zone.top() + fm.height() + 2
        for i in self._marques:
            x, z = X(pr.distances[i]), pr.altitudes[i]
            p.setPen(QPen(texte, 1, Qt.PenStyle.DashLine))
            for y0, y1 in self._sans_les_mots(x, bas_rangee, zone.bottom()):
                p.drawLine(QPointF(x, y0), QPointF(x, y1))
            if z != z:
                continue
            p.setPen(QPen(fond, 1.5))
            p.setBrush(texte)
            p.drawEllipse(QPointF(x, Y(z)), 3.5, 3.5)
            p.setBrush(Qt.BrushStyle.NoBrush)
            valeur = (_ecart(z) if retiree else _nombre(z, 2)) + " m"
            largeur = fm.horizontalAdvance(valeur) + 8
            gauche = x + 6 if x + 6 + largeur <= zone.right() else x - 6 - largeur
            haut = Y(z) - fm.height() - 2 if Y(z) - fm.height() - 2 >= plafond else Y(z) + 4
            etiquette(self._poser_l_etiquette(occupe, "marque", zone, largeur, fm.height(), gauche, haut), valeur)
        # La rangée des numéros : entre deux voisins, un trait et la cote, lue sur ce qui est dessiné.
        y_trait = y_numero + fm.height() / 2
        for a, b in zip(self._marques, self._marques[1:]):
            xa, xb = X(pr.distances[a]), X(pr.distances[b])
            p.setPen(QPen(texte, 1))
            p.drawLine(QPointF(xa, y_trait), QPointF(xb, y_trait))
            cote = cp.cote_entre(pr, a, b, ecarts=retiree)
            for mot in (cote, cote.split(" · ")[0]):
                largeur = fm.horizontalAdvance(mot) + 8
                if largeur <= xb - xa - 24:            # la place des deux numéros
                    etiquette(QRectF((xa + xb - largeur) / 2, y_numero, largeur, fm.height()), mot)
                    break
        for k, i in enumerate(self._marques):
            numero = str(k + 1)
            cote = fm.horizontalAdvance(numero) + 8
            etiquette(QRectF(X(pr.distances[i]) - cote / 2, y_numero, cote, fm.height()), numero, gras=True)

    def _lecture(self, i: int) -> str:
        """« à 15,0 m de A · altitude 151,69 m · +0,41 m par rapport au sol · 10 points sol par m² »."""
        vrai = self._profil
        d, z = vrai.distances[i], vrai.altitudes[i]
        lecture = f"à {_nombre(d)} m de A"
        if z != z:
            return lecture + " · sans donnée"
        if vrai.en_ecarts:
            return lecture + f" · {_ecart(z)} m par rapport au sol (médiane des coupes)"
        lecture += f" · altitude {_nombre(z, 2)} m"
        ecart = vrai.ecart_au_sol(i)
        if ecart is not None:
            lecture += f" · {_ecart(ecart)} m par rapport " + ("à la pente d'ensemble" if vrai.sol_d_ensemble else "au sol")
        if vrai.densite:
            v = next((v for de, a, v in vrai.densite if de <= d <= a), None)
            lecture += (" · hors de la densité" if v is None else
                        f" · {_nombre(v, 0 if v >= 10 else 1)} point{'s' if v >= 2 else ''} sol par m²")
        return lecture

    def event(self, evenement):
        """L'infobulle (comment lire la coupe) ne s'ouvre que hors du tracé : dessus, c'est le survol qui lit."""
        if evenement.type() == QEvent.Type.ToolTip and self._profil is not None and self._zone().contains(
                QPointF(evenement.pos())):
            QToolTip.hideText()
            evenement.ignore()
            return True
        return super().event(evenement)

    # -- survol
    def mouseMoveEvent(self, event):  # noqa: N802 — Qt
        if self._profil is None or not self._profil.mesure:
            return
        zone = self._zone()
        x = event.pos().x()
        if self._pied_tenu is not None:
            self._tirer_le_pied(x)
            return
        pied = self._pied_a(x, event.pos().y())
        if pied != self._pied_survole:
            self._pied_survole = pied
            self.update()
        if pied is not None:
            self.setCursor(Qt.CursorShape.SizeHorCursor)
            if self._i_survol is not None:
                self._i_survol = None
                self.survol.emit(-1.0)
            return
        if not (zone.left() <= x <= zone.right()):
            self._quitter()
            return
        self.setCursor(Qt.CursorShape.ArrowCursor if self._appui else Qt.CursorShape.CrossCursor)     # un clic pose une marque
        i = self._indice_a(x)
        if i is None:
            self._quitter()
            return
        if i != self._i_survol:
            self._i_survol = i
            self.update()
            self.survol.emit(self._profil.distances[i])

    def leaveEvent(self, _event):  # noqa: N802 — Qt
        self._quitter()

    def _quitter(self) -> None:
        self.unsetCursor()
        if self._pied_survole is not None:
            self._pied_survole = None
            self.update()
        if self._i_survol is not None:
            self._i_survol = None
            self.update()
            self.survol.emit(-1.0)


# ── Le panneau ───────────────────────────────────────────────────────────────────────────────────────


def est_couche_de_detections(couche) -> bool:
    """Une couche de contours de détections d'un traitement du plugin : polygones sous ``livrable/detections``
    — ni axes, ni centres, ni zones de regroupement."""
    from qgis.core import QgsVectorLayer, QgsWkbTypes

    return (isinstance(couche, QgsVectorLayer) and couche.isValid()
            and couche.geometryType() == QgsWkbTypes.GeometryType.PolygonGeometry
            and cp.dossier_du_traitement(couche.source()) is not None and not cp.est_derivee(couche.source())
            and couche.fields().indexFromName("nb_detect") < 0)


def couches_de_detections(projet) -> list:
    """Les couches de détections du projet, dans l'ordre de l'arbre."""
    return [n.layer() for n in projet.layerTreeRoot().findLayers() if est_couche_de_detections(n.layer())]


def couches_de_l_utilisateur(projet) -> list:
    """Les autres couches que le panneau sait couper, dans l'ordre de l'arbre : polygones, lignes et points de
    l'archéologue (sites connus, relevés, polygones dessinés). Ni les détections, ni leurs axes et centres,
    ni les coupes gardées."""
    from qgis.core import QgsVectorLayer, QgsWkbTypes

    sortes = (QgsWkbTypes.GeometryType.PolygonGeometry, QgsWkbTypes.GeometryType.LineGeometry,
              QgsWkbTypes.GeometryType.PointGeometry)
    couches = []
    for noeud in projet.layerTreeRoot().findLayers():
        couche = noeud.layer()
        if (isinstance(couche, QgsVectorLayer) and couche.isValid() and couche.geometryType() in sortes
                and not est_couche_de_detections(couche) and not cp.est_derivee(couche.source())
                and couche.name() != cs.NOM_COUCHE_MESURES
                and cs.DOSSIER_MESURES not in [m.lower() for m in Path(couche.source().split("|")[0]).parts]):
            couches.append(couche)
    return couches


def _couleur_de(couche) -> QColor:
    """La couleur de la structure : celle du premier symbole de la légende de la couche."""
    try:
        symbole = couche.renderer().symbols(_contexte_de_rendu())[0]
        calque = symbole.symbolLayer(0)
        couleur = calque.strokeColor() if hasattr(calque, "strokeColor") else symbole.color()
        if couleur.isValid() and couleur.alpha() > 0:
            return QColor(couleur.red(), couleur.green(), couleur.blue())
    except Exception:  # noqa: BLE001 — couleur de repli
        pass
    return QColor("#b05a00")


def _contexte_de_rendu():
    from qgis.core import QgsRenderContext

    return QgsRenderContext()


def _crayonner(lisere, bande, couleur: QColor) -> None:
    """Le trait d'une coupe sur la carte, affichée ou comparée : les mêmes pointillés sur un liseré blanc, seule la
    couleur change (décision de l'utilisateur, 2026-12-23)."""
    lisere.setColor(QColor(255, 255, 255, 200))
    lisere.setWidth(4)
    bande.setColor(couleur)
    bande.setWidth(2)
    bande.setLineStyle(Qt.PenStyle.DashLine)


class CoupePanel(QWidget):
    """Le contenu du panneau. ``canevas`` : le canevas de QGIS (trait de coupe, cadrage, suivi de la
    sélection) ; ``None`` hors QGIS de bureau (rendu hors écran) : le panneau se pilote alors par
    :meth:`montrer_entite`."""

    def __init__(self, projet, canevas=None, parent=None):
        super().__init__(parent)
        self._projet, self._canevas = projet, canevas
        self._couche = None
        self._fid: Optional[int] = None
        self._segments: list = []
        self._i_coupe = 0
        self._i_compacte = 0                        # « Grand axe » ou « Petit axe » : gardé quand on passe par un tracé
        self._trait_dessine = 0                     # le rang du trait tracé dont le dessin porte les marques
        self._geometrie = None
        self._rasters: dict = {}                    # dossier du traitement → (MNT, Densité)
        self._nuages: dict = {}                     # dalle → QgsPointCloudLayer (jamais dans le projet)
        self._fids_visibles: dict = {}              # id de couche → identifiants affichés par la légende
        self._verdicts_donnes: dict = {}            # id de couche → identifiants qui ont un verdict
        self._cadre_du_lot = None                   # la carte au moment où « Celles visibles sur la carte » est choisi
        self._ecoutes: list = []                    # (signal d'une couche, geste) branchés, à rendre en partant
        self._couches_suivies: set = set()          # couches dont le style et les verdicts sont écoutés
        self._bande = None
        self._lisere = None                         # liseré blanc sous le trait de coupe de la carte
        self._emprise_bande = None                  # la bande moyennée par la coupe en bande, autour du trait
        self._tableau = None                        # la fenêtre « Tableau » de la comparaison : une seule, qui suit
        self._tableau_range = False                 # était-elle ouverte quand le panneau s'est rangé ?
        self._voisin = None                         # la fenêtre « Comparer au terrain voisin », et ses contours sur la carte
        self._voisins_sur_la_carte: list = []
        self._lisere_des_pieds = self._bande_des_pieds = None       # la ligne de cote des pieds déplacés, sur la carte
        self._marques_carte: list = []              # les marques de la coupe, sur la carte
        self._lettres: list = []                    # « A », « B »… aux points du trait sur la carte
        self._marqueur = None
        self._attributs: dict = {}
        self._points_gardes: dict = {}                # (dalle, trait, classes, distance) → points
        self._dalles_vues: dict = {}                # (traitement, kilomètre) → y a-t-il encore sa dalle ?
        self._nuage_ici = False                     # la coupe affichée a-t-elle un nuage ?
        self._plusieurs = False
        self._entite = None
        self._libre = False                         # coupe libre : direction et longueur choisies
        self._vue3d = None                          # ``vue_3d.Vue3D``, branchée par le dock
        self._selection_dessinee = True             # la carte dessine l'effet de sélection de QGIS
        self._couleur_selection = None              # couleur de sélection de la carte, rendue quand le panneau se range
        self._repere_3d = None
        self._ecoute = False                        # les touches de la carte sont-elles branchées ?
        self._vue_ouverte = False                   # la rangée de réglages 3D est-elle montrée ?
        self._message = None                        # (niveau, texte) du dernier geste : erreur, alerte ou info
        self._alertes: list = []                    # propres à la détection montrée
        self._faits: list = []
        self._mode = "detections"                   # ce qui est montré : « detections », « couche » ou « trait »
        self._terrain = None                        # ``coupe_sources.Terrain`` de l'objet montré
        self._mnt = self._densite = None
        self._dossier = None                        # dossier du traitement du terrain ; ``None`` : une couche d'altitude
        self._crs = None                            # système de coordonnées du terrain, donc du trait de coupe
        self._terrain_partiel = False
        self._terrain_impose = None                 # clé du terrain choisi dans « Modèle de terrain » ; ``None`` : le plus récent
        self._axe = None
        self._lineaire = False
        self._speciale = ""                         # « empilees » ou « long » : les deux coupes propres aux linéaires
        self._trait = None                          # le trait tracé : (points, système de coordonnées de la carte)
        self._trait_terrain: list = []              # le même, dans le système du terrain
        self._trait_montre: list = []               # les points du trait de la coupe affichée
        self._ordre, self._lot = "couche", "toutes"
        self._bande_m, self._tolerance = 0, 1.0
        self._rayon, self._largeur = cs.RAYON_POINT_M, cs.LARGEUR_LIGNE_M
        self._outil = self._outil_precedent = None
        self._volume = None
        self._trop_grande: set = set()              # couches de l'utilisateur trop grandes pour le parcours
        self._comparees: List[cmp_.Coupe] = []      # jusqu'à six coupes comparées (``comparaison``)
        self._en_main: Optional[int] = None         # pendant un choix sur la carte : la coupe comparée que les réglages changent
        self._coupes_survolees: dict = {}           # objet → ses coupes proposées, le temps d'un choix sur la carte
        self._prise = "grand"                       # ce qu'un objet choisi sur la carte apporte (``COUPES_PRISES``)
        self._cale_choisie: Optional[str] = None    # l'alignement choisi ; ``None`` : selon les coupes
        self._vue_comparee = "superposees"
        self._sur_la_carte: list = []               # leurs traits, numéros et points survolés sur la carte
        self._couche_cachee = False                 # la couche montrée est décochée dans l'arbre
        self._no_trait = self._traits_traces = 0    # « Trait 1 », « Trait 2 »… : le rang du trait montré, et du dernier tracé
        self._pieds: dict = {}                      # par coupe : (de, à), les pieds que l'utilisateur a donnés
        self._emprise_du_contour = None             # (de, à) sur la coupe montrée, avant ses pieds à lui
        self._mesure = ""                           # la mesure demandée dans « Mesurer ▾ », gardée d'un objet à l'autre
        self._a_redessiner = False                  # l'objet montré a changé de contour, ou a été supprimé
        self._mesure_guidee = False                 # une mesure attend les deux pieds de la structure
        self._position = None                       # part (0 à 1) du tracé où passe la coupe en travers ; ``None`` : une des trois proposées
        self._objet_montre = None                   # (couche, objet) montré : en changer efface le message du geste précédent
        self._verdicts: dict = {}                   # verdict → son bouton
        self._construire()
        if canevas is not None:
            canevas.selectionChanged.connect(self._selection_changee)
            # Les couches affichées changent (un autre fond coché) : la carte sous la coupe suit, une fois les
            # changements passés (cocher un groupe en émet plusieurs).
            self._minuteur_carte = QTimer(self)
            self._minuteur_carte.setSingleShot(True)
            self._minuteur_carte.setInterval(200)
            self._minuteur_carte.timeout.connect(self._rafraichir_la_carte_sous_la_coupe)
            canevas.layersChanged.connect(self._minuteur_carte.start)
        # Des méthodes du panneau, jamais des fonctions anonymes : Qt ne débranche pas celles-ci quand le panneau
        # est détruit, et le projet (qui lui survit) rappelait alors un panneau mort (``debrancher``).
        self._minuteur_rang = QTimer(self)
        self._minuteur_rang.setSingleShot(True)
        self._minuteur_rang.setInterval(150)
        self._minuteur_rang.timeout.connect(self._dire_le_rang)
        # « Passer à la suivante après le verdict » : un seul rendez-vous, que tout autre geste annule.
        self._minuteur_suite = QTimer(self)
        self._minuteur_suite.setSingleShot(True)
        self._minuteur_suite.setInterval(DELAI_ENCHAINER_MS)
        self._minuteur_suite.timeout.connect(self._enchainer_maintenant)
        # Un attribut ou un contour changé hors du panneau (annulation, table, formulaire, édition sur la carte).
        self._minuteur_relecture = QTimer(self)
        self._minuteur_relecture.setSingleShot(True)
        self._minuteur_relecture.setInterval(0)
        self._minuteur_relecture.timeout.connect(self._relire_les_attributs)
        self._minuteur_contour = QTimer(self)
        self._minuteur_contour.setSingleShot(True)
        self._minuteur_contour.setInterval(150)
        self._minuteur_contour.timeout.connect(self._relire_les_objets)
        projet.layersAdded.connect(self._couches_ajoutees)
        projet.layersRemoved.connect(self._couches_retirees)
        projet.cleared.connect(self._projet_vide)
        self._lister_couches()

    # -- construction
    def _construire(self) -> None:
        racine = QVBoxLayout(self)
        racine.setContentsMargins(8, 6, 8, 6)
        racine.setSpacing(4)
        self.barre_titre = BarreDeTitre(TITRE)      # ``CoupeDock`` en fait la barre de titre de son panneau
        self.barre_titre.ancrable(False)
        self.barre_titre.aide.connect(self._ouvrir_l_aide)
        self._titre = self.barre_titre.mesures      # ce que la coupe montre : fiabilité et mesures de la surface
        racine.addWidget(self.barre_titre)

        haut = QHBoxLayout()
        # Un seul geste : un bouton, pas un menu.
        self._bouton_tracer = QToolButton()
        self._bouton_tracer.setText("Tracer une coupe")
        self._bouton_tracer.setToolTip("Tracer un trait de coupe sur la carte, n'importe où sur un modèle de terrain : "
                                       "cliquez les points du trait, puis clic droit pour terminer")
        self._bouton_tracer.clicked.connect(lambda _c=False: self._prendre_l_outil())
        self._bouton_tracer.setEnabled(self._canevas is not None)
        haut.addWidget(self._bouton_tracer)
        # Toujours là, grisé sans trait montré : rien ne bouge, et il ne semble jamais viser une détection.
        self._bouton_supprimer = QToolButton()
        self._bouton_supprimer.setText("Supprimer")
        self._bouton_supprimer.setToolTip("Supprimer la coupe tracée : son trait quitte la carte. "
                                          "Les coupes gardées dans le projet et les coupes comparées restent")
        self._bouton_supprimer.clicked.connect(lambda _c=False: self.supprimer_le_trait())
        self._bouton_supprimer.setEnabled(False)
        haut.addWidget(self._bouton_supprimer)
        self._combo = QComboBox()
        self._combo.setToolTip("Ce que montre la coupe : une couche de détections (parcourue par « Précédente » et "
                               "« Suivante »), une autre couche du projet, ou le trait tracé sur la carte")
        self._combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self._combo.setMinimumWidth(110)            # à l'étroit, le nom de la couche cède la place aux coupes d'un tracé
        self._combo.setPlaceholderText("Choisir…")  # aucune couche à couper, et rien de choisi
        self._combo.currentIndexChanged.connect(self._couche_choisie)
        self._combo.activated.connect(self._structure_choisie)
        haut.addWidget(self._combo)
        haut.addStretch(1)
        # Les coupes proposées, à droite du titre : deux pour une structure compacte, trois pour un linéaire.
        self._ligne_coupes = QHBoxLayout()
        self._ligne_coupes.setSpacing(2)
        self._groupe_coupes = QButtonGroup(self)
        self._groupe_coupes.setExclusive(True)
        self._direction = QSpinBox()
        self._direction.setRange(0, 179)            # au degré : « Libre » reprend la coupe affichée telle quelle
        self._direction.setSingleStep(5)
        self._direction.setWrapping(True)
        self._direction.setPrefix("direction ")     # les champs de la coupe libre se nomment eux-mêmes
        self._direction.setSuffix(" °")
        self._direction.setValue(90)
        self._direction.setToolTip(AIDE_DIRECTION)
        self._longueur = QSpinBox()
        self._longueur.setRange(*cp.LONGUEURS_LIBRES)
        self._longueur.setSingleStep(10)
        self._longueur.setPrefix("longueur ")
        self._longueur.setSuffix(" m")
        self._longueur.setValue(80)
        for champ in (self._direction, self._longueur):
            champ.valueChanged.connect(lambda _v: self._tracer())
            champ.installEventFilter(self)
        for champ in (self._direction, self._longueur):   # posés sous la coupe, avec la glissière (``_construire_menus``)
            champ.setVisible(False)
        # Les boutons de coupe après les champs de la coupe libre : ancrés à droite, ils ne bougent pas quand
        # ces champs apparaissent (c'est le titre, élidé, qui leur cède la place).
        haut.addLayout(self._ligne_coupes)
        for k in range(3):                          # touches 1, 2, 3 : les coupes proposées ; L : la coupe libre
            self._raccourci(str(k + 1), lambda k=k: self._coupe_au_clavier(k))
        self._raccourci("L", lambda: self._coupe_au_clavier(-1))
        # Exporter la coupe : le menu du clic droit, à portée de bouton.
        self._bouton_export = QToolButton()
        self._bouton_export.setText(cp.BOUTON_EXPORT)
        self._bouton_export.setToolTip(cp.AIDE_EXPORT)
        self._bouton_export.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._bouton_export.setStyleSheet("QToolButton::menu-indicator { image: none; width: 0px; }")   # « ▾ » dans le texte : la flèche de Qt mordait sur le mot
        self._bouton_export.setEnabled(False)       # menu et état : branchés au dessin, plus bas
        self._bouton_comparer = QToolButton()
        self._bouton_comparer.setText(cmp_.BOUTON)
        self._bouton_comparer.setToolTip(cmp_.AIDE_BOUTON)
        self._bouton_comparer.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._bouton_comparer.clicked.connect(lambda _c=False: self._ajouter_a_la_comparaison())
        # Sa flèche : prendre plusieurs objets sans passer par « Suivante » (retour de l'utilisateur, 2026-12-22).
        menu = QMenu(self._bouton_comparer)
        eclaircir(menu)
        self._action_carte = menu.addAction(cmp_.SUR_LA_CARTE)
        self._action_carte.setEnabled(self._canevas is not None)
        self._action_carte.triggered.connect(lambda _c=False: self._choisir_sur_la_carte())
        self._action_selection = menu.addAction("Ajouter les objets sélectionnés")
        self._action_selection.triggered.connect(lambda _c=False: self._ajouter_la_selection())
        self._action_cet_objet = menu.addAction(cmp_.CET_OBJET)
        self._action_cet_objet.triggered.connect(lambda _c=False: self._ajouter_tout_l_objet())
        menu.addSeparator()
        self._choix(menu, cmp_.COUPES_PRISES, self._prise, lambda prise: setattr(self, "_prise", prise))
        menu.addSeparator()
        self._action_profil_type = menu.addAction("Forme habituelle des « oui » (profil type)")
        self._action_profil_type.setCheckable(True)
        self._action_profil_type.setToolTip("Dessine, derrière la coupe, la médiane des détections validées « oui » de la couche")
        self._action_profil_type.triggered.connect(self._profil_type_choisi)
        menu.setToolTipsVisible(True)
        menu.aboutToShow.connect(self._compter_la_selection)
        self._bouton_comparer.setMenu(menu)
        self._bouton_comparer.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        haut.addWidget(self._bouton_comparer)
        haut.addWidget(self._bouton_export)
        racine.addLayout(haut)

        corps = QHBoxLayout()
        corps.setSpacing(10)
        self._dessin = ProfilWidget()
        self._dessin.survol.connect(self._survol)
        self._dessin.dit.connect(self._dire)
        self._dessin.premiere.connect(self._montrer_la_premiere)
        self._dessin.marquee.connect(self._suivre_la_mesure)
        self._dessin.marques_changees.connect(self._montrer_les_marques)
        self._dessin.pieds.connect(lambda _de, _a: self._mesurer_la_coupe())
        self._dessin.pieds_poses.connect(self._pieds_poses)
        self._dessin.revenir.connect(self._revenir_au_contour)
        self._dessin.supprimer.connect(self.supprimer_le_trait)
        self._bouton_export.setMenu(self._dessin.menu_export())
        self._dessin.exportable.connect(self._bouton_export.setEnabled)
        corps.addWidget(self._dessin, 1)

        gestes = QVBoxLayout()
        gestes.setContentsMargins(0, 0, 0, 0)
        gestes.setSpacing(4)
        entete = QHBoxLayout()
        self._question = QLabel("Votre verdict : est-ce un vrai objet ?")
        entete.addWidget(self._question, 1)
        self._aide_touches = QPushButton("ⓘ")       # les raccourcis : au survol, et au clic
        self._aide_touches.setFlat(True)
        self._aide_touches.setFixedWidth(24)
        self._aide_touches.setCursor(Qt.CursorShape.PointingHandCursor)
        self._aide_touches.setFocusPolicy(Qt.FocusPolicy.NoFocus)   # ne prend pas la main aux touches
        self._aide_touches.setToolTip(cp.raccourcis_html())
        self._aide_touches.clicked.connect(lambda: QToolTip.showText(
            self._aide_touches.mapToGlobal(self._aide_touches.rect().bottomLeft()), cp.raccourcis_html(), self._aide_touches))
        entete.addWidget(self._aide_touches)
        gestes.addLayout(entete)
        ligne = QHBoxLayout()
        ligne.setSpacing(2)
        self._libelles: dict = {}
        for verdict, libelle, touche in zip(cp.VERDICTS, ("Oui", "Peut-être", "Non"), ("O", "P", "N")):
            b = QPushButton(libelle)
            b.setCheckable(True)
            b.setToolTip(f"Écrit « {verdict} » dans le champ « validation » de la détection (touche {touche}) ; "
                         "un second clic, ou la touche Suppr, l'efface")
            b.clicked.connect(lambda _coche=False, v=verdict: self._donner_verdict(v))
            b.installEventFilter(self)              # un double-clic donne le verdict, il ne l'efface pas aussitôt
            # Une touche donne un verdict, elle ne l'efface jamais : seuls le second clic et Suppr effacent.
            self._raccourci(touche, lambda v=verdict: self._donner_verdict(v, bascule=False))
            ligne.addWidget(b)
            self._verdicts[verdict], self._libelles[verdict] = b, libelle
        self._raccourci("Delete", self._effacer_verdict)
        gestes.addLayout(ligne)
        # Les compléments du verdict, tous facultatifs : la raison d'un « non », une autre nature, une note.
        self._raison = QComboBox()
        self._raison.addItem(cp.SANS_RAISON, None)
        for touche, valeur, exemples in cp.RAISONS:
            self._raison.addItem(cp.libelle_raison(touche, valeur), valeur)
            self._raison.setItemData(self._raison.count() - 1, exemples, Qt.ItemDataRole.ToolTipRole)
            self._raccourci(touche, lambda v=valeur: self._donner_raison(v))    # une touche : « non » et sa raison
        self._raison.setToolTip(cp.AIDE_RAISON)
        self._raison.activated.connect(lambda i: self._donner_raison(self._raison.itemData(i)))
        self._nature = QComboBox()
        self._nature.setToolTip(cp.AIDE_NATURE)
        self._nature.activated.connect(lambda i: self._donner_nature(self._nature.itemData(i)))
        for liste in (self._raison, self._nature):  # la colonne garde sa largeur, quel que soit le libellé
            liste.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            liste.setMinimumContentsLength(12)
            gestes.addWidget(liste)
        self._note = QLineEdit()
        self._note.setPlaceholderText(cp.NOTE_INDICATION)
        self._note.setMaxLength(cp.NOTE_MAX)
        self._note.setToolTip(cp.AIDE_NOTE)
        self._note.editingFinished.connect(self._ecrire_la_note)
        gestes.addWidget(self._note)
        self._note_cle, self._note_ecrite = None, None      # (couche, détection) de la note montrée, et son texte écrit
        self._oui_en_tout = 0                       # les « oui » de la couche, quand leurs planches s'écrivent
        self._a_quitter = None                      # (couche, détection) jugée, que « Passer à la suivante » va quitter
        self._natures: dict = {}                    # ce que « Autre nature » propose, par couche

        ligne = QHBoxLayout()
        ligne.setSpacing(2)
        self._precedente = QPushButton("◀ Précédente")
        self._precedente.clicked.connect(lambda: self._aller(-1))
        self._raccourci("Shift+Space", self._precedente.click)
        self._suivante = QPushButton("Suivante ▶")
        self._suivante.clicked.connect(lambda: self._aller(1))
        self._raccourci("Space", self._suivante.click)
        for touche in ("Return", "Enter"):          # les mêmes touches que depuis la carte
            self._raccourci(touche, self._entree)
            self._raccourci(f"Shift+{touche}", self._precedente.click)
        self._raccourci("Escape", self._echap)
        ligne.addWidget(self._precedente)
        ligne.addWidget(self._suivante)
        gestes.addLayout(ligne)
        ligne = QHBoxLayout()
        ligne.setSpacing(2)
        self._rang = QLabel("")
        self._rang.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ligne.addWidget(self._rang, 1)
        self._bouton_parcours = self._bouton_a_menu("Parcours ▾", "L'ordre dans lequel « Suivante » parcourt la couche, "
                                                    "et le lot de détections parcouru")
        menu = QMenu(self._bouton_parcours)
        eclaircir(menu)
        self._choix(menu, cm.ORDRES, self._ordre, self._ordre_choisi)
        menu.addSeparator()
        self._menu_lots = menu.addMenu(cm.titre_des_lots(self._lot))     # une seule entrée (demande du 2026-12-23)
        eclaircir(self._menu_lots)
        for a in self._choix(self._menu_lots, cm.LOTS, self._lot, self._lot_choisi):
            if a.data() in cm.TITRES_DES_LOTS:      # une ligne grisée en gras : « addSection » ne s'écrit pas sous Windows
                self._titre_de_menu(self._menu_lots, cm.TITRES_DES_LOTS[a.data()], avant=a)
        self._menu_lots.aboutToShow.connect(self._compter_les_lots)
        self._bouton_parcours.setMenu(menu)             # posé sous la coupe (``_construire_menus``) : ici, il rognait le compteur
        gestes.addLayout(ligne)
        self._passer = QCheckBox("Passer les détections déjà validées")
        self._passer.setChecked(True)
        self._passer.setToolTip("« Précédente » et « Suivante » sautent les détections qui ont déjà un verdict")
        gestes.addWidget(self._passer)
        self._enchainer = QCheckBox("Passer à la suivante après le verdict")
        self._enchainer.setToolTip("Après Oui, Peut-être ou Non, la détection suivante s'affiche d'elle-même ; "
                                   "« Précédente » permet de revenir sur un verdict")
        self._enchainer.setChecked(self._reglage(CLE_ENCHAINER, False))
        self._enchainer.toggled.connect(lambda oui: self._garder(CLE_ENCHAINER, oui))
        gestes.addWidget(self._enchainer)
        # « Voir le relief en 3D » : dans la colonne ; ses réglages n'apparaissent sous la coupe que vue ouverte.
        self._bouton_3d = QPushButton(v3.OUVRIR)
        self._infobulle_3d = v3.AIDE_OUVRIR
        self._bouton_3d.setToolTip(self._infobulle_3d)
        self._bouton_3d.clicked.connect(self._voir_3d)
        self._bouton_3d.setVisible(False)           # jusqu'à ce que le dock branche une vue (QGIS 3.42 et suivants)
        gestes.addWidget(self._bouton_3d)
        gestes.addStretch(1)
        # Ce qui ne sert qu'aux détections d'un traitement : caché devant une couche de l'utilisateur ou un trait.
        self._bloc_verdict = [self._question, self._aide_touches, *self._verdicts.values(), self._raison, self._nature,
                              self._note, self._passer, self._enchainer]
        conteneur = QWidget()
        conteneur.setLayout(gestes)
        conteneur.setFixedWidth(LARGEUR_GESTES)
        corps.addWidget(conteneur)
        racine.addLayout(corps, 1)
        self._bandeau = BandeauMesures()            # toujours là : aucune mesure ne fait bouger le reste
        racine.addWidget(self._bandeau)
        # Les coupes comparées : une barre sous le dessin, montrée dès la première ajoutée (le haut ne bouge pas).
        self._bande_comparaison = BandeComparaison()
        self._bande_comparaison.setVisible(False)
        self._bande_comparaison.bascule.connect(self._basculer_une_comparee)
        self._bande_comparaison.retiree.connect(self._retirer_une_comparee)
        self._bande_comparaison.videe.connect(self._vider_la_comparaison)
        self._bande_comparaison.cale.connect(self._cale_de_la_comparaison)
        self._bande_comparaison.vue.connect(self._vue_de_la_comparaison)
        self._bande_comparaison.tableau.connect(self._montrer_le_tableau)
        self._bande_comparaison.bouton_carte.setEnabled(self._canevas is not None)
        self._bande_comparaison.sur_la_carte.connect(lambda oui: self._choisir_sur_la_carte() if oui else self._fin_du_choix())
        racine.addWidget(self._bande_comparaison)

        # Sous la coupe : ce qu'on y montre, puis ce qu'il faut savoir pour la lire.
        bas = QHBoxLayout()
        bas.setSpacing(12)
        self._pente = QCheckBox("Retirer la pente")
        self._pente.setChecked(True)
        self._pente.setToolTip("Montre les hauteurs par rapport à la ligne de sol plutôt que les altitudes : sur un "
                               "versant, un relief de quelques décimètres redevient lisible")
        self._pente.toggled.connect(self._pente_changee)
        self._dessin.retirer_la_pente(True)
        bas.addWidget(self._pente)
        # « Trait de coupe » : une entrée cochée du menu « Affichage » (``_construire_menus``) ; sa place sous la
        # coupe est allée aux réglages de la coupe, réunis (retour de l'utilisateur, 2026-12-19).
        self._trait_case = QAction("Trait de coupe sur la carte", self)
        self._trait_case.setCheckable(True)
        self._trait_case.setChecked(True)
        self._trait_case.setToolTip("Montre le trait de coupe sur la carte et sur le relief de la vue 3D ; "
                                    "à décocher s'il gêne la lecture de la détection")
        self._trait_case.toggled.connect(self._trait_change)
        self._nuage = QComboBox()
        for cle, libelle in cp.NUAGES:
            self._nuage.addItem(libelle, cle)
        self._nuage.currentIndexChanged.connect(lambda _i: self._tracer())
        # Nuage montré : chaque trait le relit ; la glissière ne retrace alors qu'au relâcher.
        self._nuage.currentIndexChanged.connect(lambda _i: self._glissiere.setTracking(not self._nuage.currentData()))
        self._nuage.setMinimumWidth(100)
        bas.addWidget(self._nuage)
        self._construire_menus(bas)
        self._etat = EtiquetteElidee("")
        self._etat.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        bas.addWidget(self._etat, 1)
        self._composer_etat()
        # Tourner autour de la détection sans la souris de QGIS : boutons, et touches quand le panneau a la main.
        # Au bout de cette rangée, dont la ligne d'état cède la place : la rangée de la vue 3D resterait trop large.
        self._raccourcis_3d = []
        self._camera_3d = QWidget()
        groupe = QHBoxLayout(self._camera_3d)
        groupe.setContentsMargins(0, 0, 0, 0)
        groupe.setSpacing(2)
        for geste, libelle, touche, infobulle in v3.COMMANDES_CAMERA:
            b = QPushButton(libelle)
            b.setToolTip("Vue 3D — " + infobulle)
            if len(libelle) == 1:
                b.setFixedWidth(26)
            b.setAutoRepeat(geste != "dessus")
            b.clicked.connect(lambda _c=False, g=geste: self._bouger_3d(g))
            groupe.addWidget(b)
            raccourci = self._raccourci(touche, lambda g=geste: self._bouger_3d(g), repete=geste != "dessus")
            raccourci.setEnabled(False)             # vue fermée, les flèches restent aux listes et aux curseurs
            self._raccourcis_3d.append(raccourci)
        self._camera_3d.setVisible(False)
        bas.addWidget(self._camera_3d)
        racine.addLayout(bas)
        self._construire_barre_3d(racine)

    @staticmethod
    def _bouton_a_menu(texte: str, infobulle: str) -> QToolButton:
        bouton = QToolButton()
        bouton.setText(texte)
        bouton.setToolTip(infobulle)
        bouton.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        bouton.setStyleSheet("QToolButton::menu-indicator { image: none; width: 0px; }")   # « ▾ » dans le texte
        return bouton

    @staticmethod
    def _titre_de_menu(menu, texte: str, avant=None) -> None:
        """Un titre de groupe : une ligne grisée en gras (« addSection » ne s'écrit pas sous Windows)."""
        titre = QAction(texte, menu)
        titre.setEnabled(False)
        police = QFont(titre.font())
        police.setBold(True)
        titre.setFont(police)
        if menu.actions():
            menu.insertSeparator(avant) if avant is not None else menu.addSeparator()
        menu.insertAction(avant, titre) if avant is not None else menu.addAction(titre)

    @staticmethod
    def _choix(menu, choix, courant, action) -> list:
        """Des entrées exclusives dans ``menu`` : ``choix`` = (valeur, libellé) ; ``action(valeur)`` au clic."""
        try:                                        # Qt6 : QtGui ; Qt5 : QtWidgets
            from qgis.PyQt.QtGui import QActionGroup
        except ImportError:
            from qgis.PyQt.QtWidgets import QActionGroup
        groupe = QActionGroup(menu)
        actions = []
        for valeur, libelle in choix:
            a = menu.addAction(libelle)
            a.setCheckable(True)
            a.setChecked(valeur == courant)
            a.setData(valeur)
            groupe.addAction(a)
            a.triggered.connect(lambda _c=False, v=valeur: action(v))
            actions.append(a)
        return actions

    def _construire_menus(self, bas) -> None:
        """« Mesurer ▾ » et « Affichage ▾ », sous la coupe ; « Garder ▾ », en haut à droite. Un menu par intention
        (2026-12-23), et des menus plutôt que des boutons : la rangée garde sa largeur."""
        self._bouton_mesurer = self._bouton_a_menu("Mesurer ▾", "La mesure à écrire sous la coupe et à dessiner dessus")
        menu = QMenu(self._bouton_mesurer)
        menu.setToolTipsVisible(True)
        eclaircir(menu)
        self._actions_mesures = {}
        for cle, nom, _court in cr.MESURES:         # une seule liste, dans le même ordre pour toutes les structures
            a = menu.addAction(nom)
            a.setCheckable(True)
            a.setToolTip(cr.AIDES[cle])
            a.triggered.connect(lambda _c=False, c=cle: self._demander(c))
            self._actions_mesures[cle] = a
        menu.addSeparator()
        self._action_toutes = menu.addAction(cmp_.TOUTES_LES_COUPES)
        self._action_toutes.setToolTip(cmp_.AIDE_TOUTES)
        self._action_toutes.setEnabled(False)       # jusqu'à la première coupe ajoutée
        self._action_toutes.triggered.connect(lambda _c=False: self._montrer_le_tableau())
        self._action_contour = menu.addAction(cr.REVENIR_AU_CONTOUR)
        self._action_contour.setToolTip("Oublie les pieds que vous avez déplacés sur cette coupe")
        self._action_contour.triggered.connect(lambda _c=False: self._revenir_au_contour())
        self._action_contour.setEnabled(False)
        voisin = menu.addAction("Comparer au terrain voisin…")
        voisin.setToolTip("La même mesure sur huit emplacements autour, là où rien n'est détecté")
        voisin.triggered.connect(lambda _c=False: self._montrer_le_terrain_voisin())
        self._bouton_mesurer.setMenu(menu)
        bas.addWidget(self._bouton_mesurer)

        self._bouton_affichage = self._bouton_a_menu("Affichage ▾", "Ce que montre le dessin, et le terrain qu'il lit")
        menu = QMenu(self._bouton_affichage)
        eclaircir(menu)
        self._titre_de_menu(menu, "Le dessin")
        sous = menu.addMenu("Exagération des hauteurs")
        eclaircir(sous)
        self._choix(sous, [(e, cm.libelle_exageration(e)) for e in cm.EXAGERATIONS], 0, self._dessin.regler_hauteurs)
        menu.addAction(self._trait_case)
        # Décochée au départ (décision de l'utilisateur, 2026-12-23, après essai).
        self._marques_case = menu.addAction("Marques 1, 2, 3 sur la carte et en 3D")
        self._marques_case.setCheckable(True)
        self._marques_case.toggled.connect(lambda _oui: self._montrer_les_marques())
        self._action_image = menu.addAction("Carte sous la coupe")
        self._action_image.setCheckable(True)
        self._action_image.setToolTip(cm.AIDE_CARTE)
        self._action_image.toggled.connect(lambda _oui: self._tracer())
        self._titre_de_menu(menu, "Le terrain lu")
        sous = menu.addMenu("Largeur moyennée autour du trait")
        eclaircir(sous)
        self._actions_bande = self._choix(
            sous, [(b, "La ligne du trait seule" if b == 0 else f"Une bande de {b} m") for b in cm.BANDES_M], 0, self._bande_choisie)
        sous = menu.addMenu("Points du nuage : distance au trait")
        eclaircir(sous)
        self._choix(sous, [(t, cm.libelle_tolerance(t)) for t in cm.TOLERANCES_M], self._tolerance, self._tolerance_choisie)
        self._menu_terrain = menu.addMenu("Modèle de terrain")
        eclaircir(self._menu_terrain)
        self._menu_terrain.aboutToShow.connect(self._remplir_le_menu_terrain)
        sous = menu.addMenu("Couches de points et de lignes")
        eclaircir(sous)
        self._actions_rayon = self._choix(
            sous, [(r, f"Un point : disque de {r} m de rayon") for r in cs.RAYONS_M], int(self._rayon), self._rayon_choisi)
        sous.addSeparator()
        self._actions_largeur = self._choix(
            sous, [(v, f"Une ligne : ruban de {v} m de large") for v in cs.LARGEURS_M], int(self._largeur), self._largeur_choisie)
        self._bouton_affichage.setMenu(menu)
        bas.addWidget(self._bouton_affichage)
        bas.addWidget(self._bouton_parcours)
        # Les réglages de la coupe, réunis (retour de l'utilisateur, 2026-12-19 : « ce n'est pas logique que ce
        # paramètre soit séparé de ceux gérant la longueur de la coupe et l'angle ») : où elle passe le long du
        # tracé, sa direction, sa longueur. Sous la coupe, nommés, à largeurs fixes, juste avant la ligne
        # d'état, qui seule leur cède la place : aucun bouton ne bouge quand ils apparaissent.
        self._titre_glissiere = QLabel(cm.TITRE_GLISSIERE)
        self._glissiere = QSlider(Qt.Orientation.Horizontal)
        self._glissiere.setRange(0, 1000)
        self._glissiere.setPageStep(50)
        self._glissiere.setMinimumWidth(70)
        self._glissiere.setMaximumWidth(130)
        self._glissiere.valueChanged.connect(self._position_changee)
        self._ou = QLabel("")                        # « à 34 m » ; la longueur du tracé est dans l'infobulle
        self._ou.setFixedWidth(QFontMetrics(self._ou.font()).horizontalAdvance("à 0000 m") + 6)
        for element in (self._titre_glissiere, self._glissiere, self._ou):
            element.setToolTip(cm.AIDE_GLISSIERE)
            element.setVisible(False)
            bas.addWidget(element)
        for champ in (self._direction, self._longueur):
            bas.addWidget(champ)

        menu = self._dessin.menu_export()
        self._action_garder = garder = QAction("Dans le projet (couche « Coupes gardées »)", menu)
        garder.triggered.connect(lambda _c=False: self._garder_la_coupe())
        menu.insertAction(menu.actions()[0], garder)
        menu.insertSeparator(menu.actions()[1])
        menu = self._dessin.menu_valeurs
        menu.addSeparator()
        self._exports_comparaison = []
        for ext, libelle, _filtre in cmp_.FORMATS:
            action = menu.addAction(libelle)
            action.setEnabled(False)                # jusqu'à la première coupe ajoutée
            action.triggered.connect(lambda _c=False, e=ext: self._exporter_la_comparaison(e))
            self._exports_comparaison.append(action)
        menu = self._dessin.menu_export().addMenu("En planche PDF")
        eclaircir(menu)
        self._actions_planches = {}
        for cle, libelle in cm.FORMATS_PLANCHE:
            self._actions_planches[cle] = menu.addAction(libelle)
            self._actions_planches[cle].triggered.connect(lambda _c=False, c=cle: self._exporter_des_planches(c))
        self._planches_possibles()
        menu.aboutToShow.connect(self._planches_possibles)

    def _planches_possibles(self) -> None:
        """Ce qui peut s'écrire maintenant : une comparaison, la structure affichée, les validées d'une couche."""
        self._actions_planches["comparaison"].setEnabled(any(c.visible for c in self._comparees))
        self._actions_planches["une"].setEnabled(self._dessin.a_une_coupe())
        self._actions_planches["oui"].setEnabled(self._mode == "detections")
        for action in (self._action_garder, *self._dessin.actions_valeurs):     # la coupe affichée seule
            action.setEnabled(self._dessin.a_une_coupe())

    # -- réglages des menus
    def _ordre_choisi(self, ordre: str) -> None:
        self._ordre = ordre
        self._fids_visibles.clear()
        self._rang.setText(self._texte_du_rang())

    def _cadre_de_la_carte(self):
        """``(emprise, système)`` de la carte, ou ``None`` sans carte."""
        if self._canevas is None:
            return None
        return self._canevas.extent(), self._canevas.mapSettings().destinationCrs()

    def _compter_les_lots(self) -> None:
        """Le sous-menu s'ouvre : chaque lot dit combien il compte ; un lot vide est grisé."""
        if self._mode != "detections" or not self._couche_vivante():
            return
        compte = cm.compte_des_lots(self._fiches_de(self._couche, self._cadre_de_la_carte())[0])
        libelles = dict(cm.LOTS)
        for a in self._menu_lots.actions():
            if a.data() in compte:
                a.setText(f"{libelles[a.data()]} ({compte[a.data()]})")
                a.setEnabled(compte[a.data()] > 0 or a.data() == "toutes")

    def _revenir_a_toutes(self) -> None:
        """Le lot redevient « Toutes les détections affichées », coche du menu comprise."""
        for a in self._menu_lots.actions():
            if a.data() == "toutes":
                a.setChecked(True)
        self._lot_choisi("toutes")

    def _lot_choisi(self, lot: str) -> None:
        self._lot = lot
        if lot == "visibles":                       # la carte telle qu'elle est maintenant : « Suivante » la déplacera
            self._cadre_du_lot = self._cadre_de_la_carte()
        self._menu_lots.setTitle(cm.titre_des_lots(lot))
        self._fids_visibles.clear()
        self._rang.setText(self._texte_du_rang())
        if self._couche_vivante() and self._mode == "detections" and self._fid not in self._fids_de(self._couche):
            self._aller(1)                          # celle montrée n'est pas du lot : sa première, sans autre clic

    def _bande_choisie(self, largeur: int) -> None:
        self._bande_m = int(largeur)
        self._tracer()

    def _tolerance_choisie(self, tolerance: float) -> None:
        self._tolerance = float(tolerance)
        self._tracer()
        if not cp.classes_du_nuage(self._nuage.currentData()):
            self._dire("info", "Distance au trait retenue : elle servira quand les points du nuage seront montrés (liste sous la coupe).")

    def _rayon_choisi(self, rayon: int) -> None:
        self._rayon = float(rayon)
        self._actualiser()
        if not self._montre_des(points=True):
            self._dire("info", f"Rayon de {rayon} m retenu : il vaut pour vos couches de points, pas pour ce qui est affiché.")

    def _largeur_choisie(self, largeur: int) -> None:
        self._largeur = float(largeur)
        self._actualiser()
        if not self._montre_des(points=False):
            self._dire("info", f"Largeur de {largeur} m retenue : elle vaut pour vos couches de lignes, pas pour ce qui est affiché.")

    def _montre_des(self, points: bool) -> bool:
        """L'objet montré vient d'une couche de l'utilisateur, faite de points (sinon : de lignes)."""
        from qgis.core import QgsWkbTypes

        sorte = QgsWkbTypes.GeometryType.PointGeometry if points else QgsWkbTypes.GeometryType.LineGeometry
        return self._mode == "couche" and self._couche_vivante() and self._couche.geometryType() == sorte

    def _remplir_le_menu_terrain(self) -> None:
        self._menu_terrain.clear()
        if self._mode == "detections":              # rien à choisir : grisé, avec la raison, plutôt qu'un clic sans effet
            self._menu_terrain.addAction("Une détection se lit sur le terrain de son traitement").setEnabled(False)
            return
        terrains = [(None, cs.TERRAIN_AUTO)]
        for t in self._terrains():
            terrains.append((t.cle, ("Traitement : " if t.dossier else "Couche d'altitude : ") + t.libelle))
        if self._terrain_impose not in [cle for cle, _nom in terrains]:      # il a quitté le projet
            self._terrain_impose = None
        self._choix(self._menu_terrain, terrains, self._terrain_impose, self._terrain_choisi)
        for nom, raison in self._terrains_refuses:      # grisé avec sa raison, plutôt que des mesures fausses ou une absence
            self._menu_terrain.addAction(f"Couche d'altitude : {nom} ({raison})").setEnabled(False)

    def _terrain_choisi(self, cle) -> None:
        self._terrain_impose = cle
        self._actualiser()

    def _construire_barre_3d(self, racine) -> None:
        """Les réglages de la vue 3D, sous la coupe : une rangée montrée seulement tant que la vue est ouverte
        (fermée, elle prendrait sa hauteur au dessin pour des réglages sans effet)."""
        self._barre_3d = QWidget()
        ligne = QHBoxLayout(self._barre_3d)
        ligne.setContentsMargins(0, 0, 0, 0)
        ligne.setSpacing(8)
        self._ligne_3d = ligne
        ligne.addWidget(QLabel("Vue 3D :"))
        ligne.addWidget(QLabel("Hauteurs ×"))
        self._exag = QSlider(Qt.Orientation.Horizontal)
        self._exag.setRange(*v3.EXAGERATIONS)
        self._exag.setPageStep(1)
        self._exag.setFixedWidth(70)
        self._exag.setToolTip("Exagération des hauteurs dans la vue 3D : 1 = le relief réel")
        self._exag_valeur = QLabel("")
        self._exag_valeur.setMinimumWidth(16)
        ligne.addWidget(self._exag)
        ligne.addWidget(self._exag_valeur)
        self._habillage = QComboBox()
        for cle, libelle in v3.HABILLAGES:
            self._habillage.addItem(libelle, cle)
        # Les noms des images sont longs : la liste fermée garde sa largeur, la liste ouverte montre tout.
        self._habillage.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self._habillage.setMinimumContentsLength(14)
        ligne.addWidget(QLabel("Sur le relief :"))
        self._habillage.setToolTip("Ce qui est posé sur le relief : les couches cochées dans QGIS, le relief éclairé seul, "
                                   "la densité de points sol, ou l'une des images calculées par le traitement")
        ligne.addWidget(self._habillage)
        self._detections_3d = QCheckBox("Détections")
        self._detections_3d.setToolTip("Pose les contours des détections sur le relief")
        ligne.addWidget(self._detections_3d)
        self._souris_3d = QCheckBox("Souris : tourner autour de la détection")
        self._souris_3d.setToolTip(v3.AIDE_SOURIS)
        self._souris_3d.setChecked(self._reglage(CLE_SOURIS_3D, True))
        self._souris_3d.toggled.connect(lambda oui: self._garder(CLE_SOURIS_3D, oui))
        ligne.addWidget(self._souris_3d)
        self._soleil_titre = QLabel("Soleil :")
        ligne.addWidget(self._soleil_titre)
        self._soleil = QSlider(Qt.Orientation.Horizontal)
        self._soleil.setRange(0, 23)                # pas de 15°
        self._soleil.setPageStep(1)
        self._soleil.setFixedWidth(70)
        self._soleil_valeur = QLabel("")            # « sud-est » : la direction en clair, l'angle en infobulle
        ligne.addWidget(self._soleil)
        ligne.addWidget(self._soleil_valeur)
        ligne.addStretch(1)
        self._barre_3d.setVisible(False)
        racine.addWidget(self._barre_3d)

    def brancher_3d(self, vue) -> None:
        """Le dock donne la vue 3D à piloter : la barre de réglages apparaît, calée sur ses réglages."""
        self._vue3d = vue
        self._exag.setValue(int(round(vue.exageration)))
        self._soleil.setValue(int(round(vue.azimut / 15)) % 24)
        self._habillage.setCurrentIndex(max(self._habillage.findData(vue.habillage), 0))
        self._detections_3d.setChecked(vue.detections)
        vue.trait = self._trait_case.isChecked()
        vue.souris = self._souris_3d.isChecked()
        vue.sur_touche = self._touche_sur_la_carte  # O, P, N, Entrée tapés dans la vue 3D : comme sur la carte
        self._souris_3d.toggled.connect(self._regler_3d)
        self._exag.valueChanged.connect(self._regler_3d)
        self._soleil.valueChanged.connect(self._regler_3d)
        self._habillage.currentIndexChanged.connect(self._regler_3d)
        self._detections_3d.toggled.connect(self._regler_3d)
        self._minuteur_3d = QTimer(self)            # le repère du survol : pas plus d'un report toutes les 150 ms
        self._minuteur_3d.setSingleShot(True)
        self._minuteur_3d.setInterval(150)
        self._minuteur_3d.timeout.connect(lambda: self._tracer_3d(self._repere_3d))
        self._veille_3d = QTimer(self)              # la vue se ferme à la main : la rangée de réglages se replie
        self._veille_3d.setInterval(1000)
        self._veille_3d.timeout.connect(self._suivre_la_vue)
        self._bouton_3d.setVisible(True)
        self._regler_3d()
        self._suivre_la_vue()

    def _bouger_3d(self, geste: str) -> None:
        if self._vue3d is not None and self._vue_ouverte:
            self._vue3d.bouger(geste)

    def _suivre_la_vue(self) -> None:
        """La rangée de réglages et le libellé du bouton suivent l'état de la vue : ouverte ou non."""
        ouverte = self._vue3d is not None and self._vue3d.ouverte()
        if ouverte == self._vue_ouverte:
            return
        self._vue_ouverte = ouverte
        self._barre_3d.setVisible(ouverte)
        self._camera_3d.setVisible(ouverte)
        for raccourci in self._raccourcis_3d:
            raccourci.setEnabled(ouverte)
        self._bouton_3d.setText(v3.RECADRER if ouverte else v3.OUVRIR)
        self._infobulle_3d = v3.AIDE_RECADRER if ouverte else v3.AIDE_OUVRIR
        self._activer_gestes()

    def _regler_3d(self, *_a) -> None:
        """Un réglage de la barre a bougé : libellés, puis la vue si elle est ouverte."""
        vue = self._vue3d
        if vue is None:
            return
        habillage = self._habillage.currentData()
        if vue.ouverte() and v3.couche_de(habillage) is None and not v3.habillage_possible(habillage, vue.produits()):
            self._dire("alerte", v3.SANS_QUALITE)
            self._habillage.setCurrentIndex(self._habillage.findData("couches"))
            return
        azimut = self._soleil.value() * 15
        self._exag_valeur.setText(str(self._exag.value()))
        self._soleil_valeur.setText(v3.direction(azimut))
        self._soleil.setToolTip(f"Direction d'où vient la lumière du relief ombré : {azimut}° depuis le nord")
        for w in (self._soleil_titre, self._soleil, self._soleil_valeur):
            w.setVisible(habillage == "ombre")      # le soleil ne règle que le relief ombré
        if self._exag.value() != vue.exageration:
            vue.regler_exageration(self._exag.value())
        if azimut != vue.azimut:
            vue.regler_azimut(azimut)
        if habillage != vue.habillage:
            vue.regler_habillage(habillage)
        if self._detections_3d.isChecked() != vue.detections:
            vue.montrer_detections(self._detections_3d.isChecked())
        if self._trait_case.isChecked() != vue.trait:
            vue.montrer_trait(self._trait_case.isChecked())
        if self._souris_3d.isChecked() != vue.souris:
            vue.regler_souris(self._souris_3d.isChecked())

    def _remplir_habillages(self) -> None:
        """La liste des habillages suit le traitement de la couche montrée : les trois fixes, puis chacune
        de ses images calculées présentes dans le projet."""
        if self._vue3d is None:
            return
        sujet = self._sujet_3d()
        proposes = self._vue3d.habillages(sujet["couche"], sujet.get("terrain"))
        if proposes == [(self._habillage.itemData(i), self._habillage.itemText(i)) for i in range(self._habillage.count())]:
            return
        courant = self._habillage.currentData()
        self._habillage.blockSignals(True)
        self._habillage.clear()
        for cle, libelle in proposes:
            self._habillage.addItem(libelle, cle)
        self._habillage.setCurrentIndex(max(self._habillage.findData(courant), 0))
        self._habillage.blockSignals(False)
        fm = self._habillage.fontMetrics()         # la liste ouverte montre les noms entiers
        self._habillage.view().setMinimumWidth(max(fm.horizontalAdvance(libelle) for _c, libelle in proposes) + 36)
        if self._habillage.currentData() != courant:
            self._regler_3d()

    def _sujet_3d(self) -> dict:
        """Ce que la vue 3D montre (arguments de ``Vue3D.montrer``) : la détection, ou bien l'objet de l'utilisateur
        ou le trait tracé, par le terrain que la coupe lit."""
        if self._mode == "detections":
            return {"couche": self._couche if self._couche_vivante() else None, "entite": self._entite}
        points = self._trait_terrain if self._mode == "trait" else []
        bornes = ((min(x for x, _y in points), min(y for _x, y in points), max(x for x, _y in points), max(y for _x, y in points)) if points
                  else self._geometrie.bounds if self._geometrie is not None else None)
        return {"couche": None, "terrain": self._terrain, "emprise": bornes}

    def _suivre_en_3d(self) -> None:
        """La vue 3D ouverte se déplace sur ce que le panneau montre."""
        if self._vue3d is not None and self._vue3d.ouverte():
            if self._mode != "detections":          # une détection les a déjà remplis, avant sa coupe
                self._remplir_habillages()
            self._vue3d.montrer(**self._sujet_3d())
            i = self._habillage.findData(self._vue3d.habillage)      # image absente d'ici : la vue est revenue aux couches
            if i >= 0 and i != self._habillage.currentIndex():
                self._habillage.setCurrentIndex(i)

    def _refus_3d(self) -> Optional[str]:
        """Pourquoi « Voir le relief en 3D » ne peut rien faire ; ``None`` s'il le peut."""
        if self._mode != "detections":
            sujet = self._sujet_3d()
            if sujet["terrain"] is None or sujet["emprise"] is None:
                return v3.SANS_TRAIT if self._mode == "trait" else v3.SANS_OBJET
            return self._vue3d.possible(None, sujet["terrain"]) if self._vue3d is not None else None
        if not self._couche_vivante() or self._fid is None or self._entite is None:
            return v3.SANS_DETECTION
        return self._vue3d.possible(self._couche) if self._vue3d is not None else None

    def _voir_3d(self) -> None:
        if self._vue3d is None or self._refus_3d() is not None:
            return
        self._message = None
        self._remplir_habillages()
        # Vue déjà ouverte : le même bouton recadre (l'objet au centre, trois quarts, nord en haut).
        message = self._vue3d.montrer(**self._sujet_3d(), recadrer=self._vue3d.ouverte())
        if message:
            self._dire("erreur" if message == v3.ECHEC else "alerte", message)
            return
        self._suivre_la_vue()
        self._regler_3d()
        self._tracer_3d()

    def _reporter_en_3d(self) -> None:
        """Au plus un report par pas du minuteur : relancé à chaque mouvement, il n'aurait rien montré avant que la
        souris ne s'arrête."""
        if not self._minuteur_3d.isActive():
            self._minuteur_3d.start()

    def _cote_a_reporter(self) -> list:
        """La ligne de cote à montrer sur la carte et en 3D : dès qu'un pied est tenu ou déplacé. Pieds au contour,
        la détection dessinée la donne déjà."""
        montree = self._dessin.pieds_deplaces() or self._dessin.pied_tenu()
        return cr.cote_sur_la_carte(self._dessin.profil()) if montree else []

    def _montrer_la_cote(self) -> None:
        """La ligne de cote sur la carte, et sur la vue 3D : elle suit le geste."""
        lignes = self._cote_a_reporter()
        if self._vue3d is not None:
            self._reporter_en_3d()
        if self._canevas is None or (not lignes and self._bande_des_pieds is None):
            return
        from qgis.core import QgsGeometry, QgsWkbTypes
        from qgis.gui import QgsRubberBand

        if self._bande_des_pieds is None:
            self._lisere_des_pieds, self._bande_des_pieds = (QgsRubberBand(self._canevas, QgsWkbTypes.GeometryType.LineGeometry) for _ in range(2))
            for element, couleur, largeur in ((self._lisere_des_pieds, QColor(255, 255, 255, 220), 7), (self._bande_des_pieds, QColor(v3.COULEUR_DES_PIEDS), 3)):
                element.setColor(couleur)
                element.setWidth(largeur)
        trait = QgsGeometry.fromMultiPolylineXY([[self._vers_carte(x, y) for x, y in ligne] for ligne in lignes]) if lignes else None
        for element in (self._lisere_des_pieds, self._bande_des_pieds):
            element.reset(QgsWkbTypes.GeometryType.LineGeometry)
            element.setVisible(bool(lignes) and self._trait_case.isChecked())
            if trait is not None:
                element.setToGeometry(trait, None)

    def _points_marques(self) -> list:
        """``(point, point voisin)`` de chaque marque, dans le système du terrain et l'ordre de leurs numéros. Vide
        pour des coupes empilées : une marque n'y est pas un seul endroit."""
        profil = self._dessin.profil()
        if not self._marques_case.isChecked() or profil is None or len(profil.xy or ()) != len(profil.distances) or len(profil.distances) < 2:
            return []
        return [(tuple(profil.xy[i]), tuple(profil.xy[i + 1 if i + 1 < len(profil.xy) else i - 1])) for i in self._dessin.marques()]

    def _montrer_les_marques(self) -> None:
        """Les marques posées sur la coupe, au même endroit et sous le même numéro sur la carte et la vue 3D, si
        l'entrée « Marques 1, 2, 3 sur la carte et en 3D » est cochée."""
        if self._vue3d is not None:
            self._reporter_en_3d()
        if self._canevas is None:
            return
        points = self._points_marques() if self._trait_case.isChecked() else []
        if points:
            from .map_tools.lettre_item import MarqueDeCoupe

            while len(self._marques_carte) < len(points):
                self._marques_carte.append(MarqueDeCoupe(self._canevas))
        for k, marque in enumerate(self._marques_carte):
            if k < len(points):
                marque.placer(self._vers_carte(*points[k][0]), self._vers_carte(*points[k][1]), str(k + 1))
            else:
                marque.placer(None, None)

    def _tracer_3d(self, repere=None) -> None:
        """Le trait de coupe (et le point survolé) reporté sur le relief de la vue 3D, si elle est ouverte."""
        if self._vue3d is not None and self._vue3d.ouverte():
            une = len(self._trait_montre) >= 2 and (self._mode == "trait" or not self._speciale)   # ni « Empilées » ni « En long »
            self._vue3d.tracer(tuple(self._trait_montre) if une else None, repere, pieds=self._cote_a_reporter() if une else (),
                                marques=[ici for ici, _voisin in self._points_marques()] if une else ())

    def _trait_change(self, _oui: bool) -> None:
        """La case « Trait de coupe » : le trait quitte ou retrouve la carte et la vue 3D ; la coupe reste."""
        if self._bande is not None:
            self._bande.setVisible(self._trait_case.isChecked())
            self._lisere.setVisible(self._trait_case.isChecked())
            self._emprise_bande.setVisible(self._trait_case.isChecked())
            for lettre in self._lettres:
                lettre.setVisible(self._trait_case.isChecked() and lettre._bout is not None)
        self._montrer_la_cote()
        self._montrer_les_marques()
        self._montrer_les_comparees(self._comparee_affichee())
        self._regler_3d()

    def changeEvent(self, evenement):  # noqa: N802 — Qt
        """Changement de thème en cours de session : la ligne d'état reprend la couleur du texte."""
        super().changeEvent(evenement)
        if evenement.type() == QEvent.Type.PaletteChange and hasattr(self, "_etat"):
            self._composer_etat()

    def _dire(self, niveau: str, texte: str) -> None:
        """Le message d'un geste (``erreur``, ``alerte`` ou ``info``) : en tête de la ligne d'état, jusqu'au
        geste suivant de l'utilisateur. Un texte vide efface le message (marques toutes retirées)."""
        self._message = (niveau, texte) if texte else None
        self._composer_etat()

    def _composer_etat(self) -> None:
        """La ligne d'état : message du dernier geste, alertes de la détection, puis ses faits. Une alerte
        s'écrit dans la couleur pleine du texte, une erreur en gras ; le reste en gris. La couleur est relue
        à chaque fois : elle suit un changement de thème."""
        niveau, texte = cp.ligne_d_etat(self._message, [*self._alertes, *self._alertes_de_la_comparaison()], self._faits)
        couleur = self.palette().color(QPalette.ColorRole.Text)
        self._etat.setStyleSheet(
            f"color: rgba({couleur.red()}, {couleur.green()}, {couleur.blue()}, {170 if niveau == 'info' else 255});"
            + (" font-weight: bold;" if niveau == "erreur" else ""))
        self._etat.set_texte(texte)

    def _alertes_de_la_comparaison(self) -> list:
        """Ce que l'utilisateur a demandé et que le dessin de la comparaison ne montre pas. Relu à chaque fois : une
        coupe retirée ou une vue changée ne laisse rien de périmé."""
        visibles, dessin, alertes = [c for c in self._comparees if c.visible], self._dessin, []
        if not visibles:
            return alertes
        if dessin._en_grille():
            muets = [nom for nom, actif in (("la mesure demandée", dessin.a_une_coupe() and self._mesure and dessin.profil().emprise() is not None),
                                            ("la forme habituelle des « oui »", dessin.comparaison() is not None),
                                            ("la carte sous la coupe", dessin.a_une_coupe() and self._action_image.isChecked()),
                                            ("les marques", dessin.marques())) if actif]
            if muets:
                alertes.append(cmp_.hors_de_la_vue(muets))
        if not self._pente.isChecked() and cmp_.sans_altitude(visibles) and not (dessin.a_une_coupe() and dessin.profil().en_ecarts):
            alertes.append(cmp_.sans_altitude(visibles))
        if cp.classes_du_nuage(self._nuage.currentData()) and self._nuage.isEnabled():
            sans = [str(c.numero) for c in visibles if not c.nuage]
            if sans:
                alertes.append(f"Pas de points du nuage pour {'les coupes' if len(sans) > 1 else 'la coupe'} {', '.join(sans)}.")
        return alertes

    def _pente_changee(self, oui: bool) -> None:
        self._dessin.retirer_la_pente(oui)
        if self._dessin.a_une_coupe():
            self._tracer()
        else:                                       # les coupes comparées, sans coupe affichée
            self._poser_la_comparaison()

    def _regler_la_pente(self) -> None:
        """La case « Retirer la pente » : active dès qu'une des coupes dessinées a une pente à retirer."""
        profil = self._dessin.profil()
        self._pente.setEnabled((profil is not None and profil.sol is not None and not profil.en_ecarts)
                               or any(c.visible and not c.profil.en_ecarts and c.profil is not profil for c in self._comparees))

    @staticmethod
    def _reglage(cle: str, defaut: bool) -> bool:
        """Un choix du panneau gardé d'une session de QGIS à l'autre."""
        from qgis.core import QgsSettings

        return bool(QgsSettings().value(cle, defaut, type=bool))

    @staticmethod
    def _garder(cle: str, valeur: bool) -> None:
        from qgis.core import QgsSettings

        QgsSettings().setValue(cle, bool(valeur))

    def _entree(self) -> None:
        """La touche Entrée : la détection suivante ; pendant un choix sur la carte, elle le termine."""
        if hasattr(self._outil, "bandeau"):
            self._fin_du_choix()
        else:
            self._suivante.click()

    def _echap(self) -> None:
        """Échap : fin du choix sur la carte, ou du tracé, que la touche soit tapée sur la carte ou dans le panneau."""
        if hasattr(self._outil, "bandeau"):
            self._fin_du_choix()
        elif self._outil is not None:
            self._lacher_l_outil()
            self._dire("info", "")

    def eventFilter(self, objet, evenement):  # noqa: N802 — Qt
        """Entrée dans un champ de nombre valide ce nombre : elle passait à l'objet suivant (signalé par
        l'utilisateur, 2026-12-23, en réglant l'angle d'une coupe libre). Le second temps d'un double-clic sur un
        verdict est ignoré : il effaçait ce que le premier venait d'écrire."""
        if objet in self._verdicts.values():
            return evenement.type() == QEvent.Type.MouseButtonDblClick or super().eventFilter(objet, evenement)
        if evenement.type() == QEvent.Type.ShortcutOverride and int(evenement.key()) in _TOUCHES_ENTREE:
            evenement.accept()
            return True
        if evenement.type() == QEvent.Type.ShortcutOverride and (evenement.text().isalpha() or evenement.text() == " "):
            evenement.ignore()                      # O, P, N, L, Espace… : le champ n'en fait rien, le panneau si
            return True
        if evenement.type() == QEvent.Type.KeyPress and int(evenement.key()) in _TOUCHES_ENTREE:
            objet.interpretText()
            objet.selectAll()
            return True
        return super().eventFilter(objet, evenement)

    def _raccourci(self, touche: str, action, repete: bool = False):
        raccourci = QShortcut(QKeySequence(touche), self)
        raccourci.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        raccourci.setAutoRepeat(repete)             # une touche maintenue n'écrit pas en boucle
        raccourci.activated.connect(action)
        return raccourci

    # -- couches
    def _couches_ajoutees(self, _couches=None) -> None:
        """Au signal, la couche n'est pas encore dans l'arbre : la liste se refait au retour à la boucle d'événements."""
        QTimer.singleShot(0, self._lister_couches)

    def _couches_retirees(self, _identifiants=None) -> None:
        for cle in _identifiants or ():             # le même projet rouvert : mêmes identifiants, autres couches
            self._couches_suivies.discard(cle)
            self._trop_grande.discard(cle)
            for memoire in (self._fids_visibles, self._verdicts_donnes, self._natures):
                memoire.pop(cle, None)
        self._lister_couches()

    def _projet_vide(self) -> None:
        """Un autre projet : les coupes comparées, le trait tracé et le profil type de l'ancien n'y ont plus de sens."""
        try:
            self._lacher_l_outil()
            self._trait, self._terrain_impose = None, None
            self._no_trait = self._traits_traces = 0
            self._pieds.clear()
            self._rasters.clear()
            self._natures.clear()
            self._trop_grande.clear()
            self._objet_montre = None
            self._fermer_le_voisinage()
            if self._mode == "trait":
                self._mode = "detections"
            self._comparer(None)
            self._vider_la_comparaison()
            if self._lot == "visibles":             # le cadre était celui de l'ancien projet
                self._revenir_a_toutes()
            self._lister_couches()
        except RuntimeError:                        # panneau détruit (déchargement de l'extension)
            pass

    def debrancher(self) -> None:
        """L'extension se décharge : le panneau quitte les signaux du projet et de la carte, qui lui survivent.
        Sans cela, charger un projet après un rechargement de l'extension rappelait le panneau détruit
        (« wrapped C/C++ object of type QComboBox has been deleted », séance du 2026-12-22)."""
        for debranchement in (lambda: self._projet.layersAdded.disconnect(self._couches_ajoutees),
                              lambda: self._projet.layersRemoved.disconnect(self._couches_retirees),
                              lambda: self._projet.cleared.disconnect(self._projet_vide),
                              lambda: self._canevas.selectionChanged.disconnect(self._selection_changee),
                              lambda: self._canevas.layersChanged.disconnect(self._minuteur_carte.start)):
            try:
                debranchement()
            except (RuntimeError, TypeError, AttributeError):   # déjà débranché, objet détruit, pas de carte
                pass
        for signal, geste in self._ecoutes:
            try:
                signal.disconnect(geste)
            except (RuntimeError, TypeError):       # couche retirée du projet entre-temps
                pass
        self._ecoutes.clear()

    def _lister_couches(self) -> None:
        try:
            self._combo.count()
        except RuntimeError:                        # panneau détruit entre le signal et son traitement différé
            return
        detections, autres = couches_de_detections(self._projet), couches_de_l_utilisateur(self._projet)
        courante = self._couche.id() if self._couche_vivante() else None
        self._combo.blockSignals(True)
        self._combo.clear()
        for c in detections:
            self._combo.addItem(c.name(), c.id())
        if detections and autres:
            self._combo.insertSeparator(self._combo.count())
        for c in autres:
            self._combo.addItem(c.name(), c.id())
            self._combo.setItemData(self._combo.count() - 1, "Une couche du projet : la coupe et les mesures, sans verdict",
                                    Qt.ItemDataRole.ToolTipRole)
        # Toujours là, même sans trait : il mène au dessin vide qui dit comment en tracer un (demande du 2026-12-23).
        if self._combo.count():
            self._combo.insertSeparator(self._combo.count())
        self._combo.addItem(cs.NOM_TRAIT, CLE_TRAIT)
        cible = CLE_TRAIT if self._mode == "trait" else courante
        i = self._combo.findData(cible) if cible is not None else -1
        sans_couche = i < 0 and not detections and not autres
        # Explicite : avec un texte d'attente, Qt 6 ne choisit plus de lui-même la première entrée.
        self._combo.setCurrentIndex(i if i >= 0 or sans_couche else 0)
        self._combo.blockSignals(False)
        if sans_couche:
            self._couche, self._fid = None, None
            self._vider(cp.VIDE_AUCUNE_COUCHE)
        elif i < 0:
            self._couche_choisie(self._combo.currentIndex())

    def _couche_vivante(self) -> bool:
        try:
            return self._couche is not None and self._couche.isValid()
        except RuntimeError:                        # couche détruite côté C++
            self._couche = None
            return False

    def _couche_choisie(self, i: int) -> None:
        donnee = self._combo.itemData(i) if i >= 0 else None
        if donnee == CLE_TRAIT:
            self._mode = "trait"
            self._actualiser()
            return
        couche = self._projet.mapLayer(donnee) if donnee else None
        if couche is None:
            return
        self._couche = couche
        self._mode = "detections" if est_couche_de_detections(couche) else "couche"
        self._actualiser()

    def commencer(self) -> None:
        """Le panneau vient d'être ouvert par son icône : il montre aussitôt une détection de la structure
        courante (celle déjà sélectionnée, sinon la première à valider) et cadre la carte dessus."""
        if not self._couche_vivante():
            self._lister_couches()
        self._structure_choisie(self._combo.currentIndex())

    def _structure_choisie(self, _i: int) -> None:
        """L'utilisateur a choisi une structure dans la liste : sa première détection à valider se montre
        d'elle-même, sans clic sur « Suivante ». Une détection déjà sélectionnée dans la couche reste montrée,
        et la carte s'y cadre de la même façon. Une couche de l'utilisateur fait de même (retour du
        2026-12-19 : « ça doit switch directement »), sauf trop grande pour être parcourue : là, la coupe
        attend une sélection sur la carte."""
        if self._mode == "trait":
            self._actualiser()
            return
        if not self._couche_vivante():
            return
        if self._mode == "couche":
            self._fids_de(self._couche)             # dit si la couche est trop grande pour le parcours
            if self._couche.id() in self._trop_grande:
                self._actualiser()
                return
        if self._couche.selectedFeatureCount():
            if self._fid is None:                   # panneau tout juste ouvert : la sélection n'est pas encore lue
                self._actualiser()
            if self._fid is not None and self._canevas is not None:
                self._cadrer(self._couche, self._fid)
            return
        self._fid = None
        self._aller(1)

    def _selection_changee(self, couche) -> None:
        """La sélection a changé sur la carte : la coupe la suit, dans toute couche que le panneau sait couper."""
        if not self.isVisible():
            return
        i = self._combo.findData(couche.id()) if couche is not None else -1
        if i < 0:
            if couche is not None and cp.est_derivee(couche.source()) and couche.selectedFeatureCount():
                self._vider(cp.VIDE_DERIVEE)
            return
        if couche.selectedFeatureCount() == 0 and (couche is not self._couche or self._mode == "trait"):
            return
        self._couche = couche
        self._mode = "detections" if est_couche_de_detections(couche) else "couche"
        self._combo.blockSignals(True)
        self._combo.setCurrentIndex(i)
        self._combo.blockSignals(False)
        self._actualiser()

    # -- la détection montrée
    def montrer_entite(self, couche, fid: int) -> None:
        """Sélectionne ``fid`` dans ``couche`` et montre sa coupe (appel direct, sans canevas)."""
        self._couche = couche
        self._mode = "detections" if est_couche_de_detections(couche) else "couche"
        if self._combo.findData(couche.id()) < 0:   # couche ajoutée à l'instant
            self._lister_couches()
        i = self._combo.findData(couche.id())
        if i >= 0:
            self._combo.blockSignals(True)
            self._combo.setCurrentIndex(i)
            self._combo.blockSignals(False)
        couche.selectByIds([fid])
        # La carte ne signale rien pour un objet déjà sélectionné ou une couche décochée, ni sans carte.
        if self._canevas is None or self._objet_montre != (couche.id(), fid) or self._geometrie is None:
            self._actualiser()

    def _vider(self, message: str) -> None:
        self._fid, self._geometrie, self._segments, self._attributs, self._entite = None, None, [], {}, None
        self._axe, self._lineaire, self._volume, self._trait_terrain, self._trait_montre = None, False, None, [], []
        self._terrain, self._mnt, self._densite, self._dossier, self._terrain_partiel = None, None, None, None, False
        self._titrer("")
        self._alertes, self._faits = [], []
        self._composer_etat()
        self._dessin.setToolTip("")
        self._dessin.dire(message, proposer_la_premiere=message in (cp.VIDE_SELECTION, VIDE_SELECTION_COUCHE))
        self._sans_mesure()                         # une fois la coupe oubliée : avant, sa cote bleue restait sur la carte
        self._poser_la_comparaison()                # elle reste, même sans coupe montrée
        self._poser_boutons_de_coupe(False)
        self._activer_gestes()
        self._montrer_trait(None)

    def _actualiser(self) -> None:
        """Lit ce qui est à montrer (la sélection de la couche courante, ou le trait tracé), lui trouve un
        terrain et montre sa coupe."""
        self._coupes_survolees.clear()              # terrain, disque ou ruban ont pu changer
        if self.isVisible():                        # un projet ouvert panneau affiché remet le jaune plein de QGIS
            self._alleger_la_selection()
        if self._mode == "trait":
            self._actualiser_le_trait()
            return
        if not self._couche_vivante():
            self._vider(cp.VIDE_AUCUNE_COUCHE)
            return
        if self.isVisible():
            self._dessiner_la_selection(self._couche.selectedFeatureCount() > 1)
        detections = self._mode == "detections"
        if detections:                              # sinon une fois son terrain connu (``_suivre_en_3d``)
            self._remplir_habillages()
        ids = sorted(self._couche.selectedFeatureIds())
        if not ids:
            self._vider(cp.VIDE_SELECTION if detections else VIDE_SELECTION_COUCHE)
            return
        from qgis.core import QgsFeatureRequest

        entite = next(self._couche.getFeatures(QgsFeatureRequest(ids[0])), None)
        if entite is None or entite.geometry() is None or entite.geometry().isEmpty():
            self._vider(cp.VIDE_SELECTION if detections else VIDE_SELECTION_COUCHE)
            return
        if (self._couche.id(), ids[0]) != self._objet_montre and self._voisin is not None:
            self._fermer_le_voisinage()             # elle parlait de l'objet précédent
        meme = (self._couche.id(), ids[0]) == self._objet_montre and self._fid == ids[0]
        if (self._couche.id(), ids[0]) != self._objet_montre:    # un autre objet : le message du geste précédent s'en va,
            self._objet_montre, self._message = (self._couche.id(), ids[0]), None
            self._position = None                               # et la coupe en travers repart du milieu du tracé
        if detections:
            terrain, complet = self._terrain_du_dossier(cp.dossier_du_traitement(self._couche.source())), True
        else:
            terrain, complet = self._trouver_terrain(entite.geometry().boundingBox(), self._couche.crs())
        mnt, densite = self._ouvrir(terrain) if terrain is not None else (None, None)
        if mnt is None:
            self._vider(cp.VIDE_SANS_MNT if detections else cs.AUCUN_TERRAIN)   # pas de coupe ; verdict et parcours restent
            self._fid, self._entite = ids[0], entite
            self._attributs = self._attributs_de(entite, False, None)
            self._titrer(cp.titre(self._nom_de_l_objet(self._couche, self._fid), self._attributs) or self._designer(self._couche, self._fid))
            self._activer_gestes()
            return
        self._poser_le_terrain(terrain, mnt, densite, complet, self._couche.crs() if detections else None)
        self._fid = ids[0]
        self._entite = entite
        self._plusieurs = len(ids) > 1
        geometrie = self._dans_le_terrain(entite.geometry(), self._couche.crs())
        geometrie, axe, lineaire = self._forme(self._couche, geometrie)
        if geometrie is None:
            self._vider(VIDE_SELECTION_COUCHE)
            return
        self._geometrie, self._axe, self._lineaire = geometrie, axe, lineaire
        if not lineaire:
            self._speciale, self._position = "", None
        self._segments = self._segments_de(self._geometrie, axe, mnt)
        # Le même objet relu garde sa coupe. Sinon : celle qu'on regarde d'habitude sur une structure compacte, le milieu d'un tracé.
        voulue = self._i_coupe if meme else 1 if lineaire else self._i_compacte
        self._i_coupe = min(voulue, max(len(self._segments) - 1, 0))
        self._attributs = self._attributs_de(entite, lineaire, axe)
        self._volume = None
        if not lineaire:
            try:
                self._volume = cm.volume(mnt, self._geometrie)
            except Exception:  # noqa: BLE001 — pas de volume : la ligne d'état s'en passe
                pass
        if self._libre and self._segments:
            # La longueur de la coupe libre est gardée d'une détection à l'autre : devant une détection plus
            # grande, elle s'allonge pour la dépasser des deux côtés (sinon ni terrain autour, ni ligne de sol).
            c = self._geometrie.centroid if self._geometrie.contains(self._geometrie.centroid) \
                else self._geometrie.representative_point()
            besoin = cp.longueur_libre_minimale(self._geometrie, (c.x, c.y), self._direction.value())
            if self._longueur.value() < besoin:
                self._longueur.blockSignals(True)
                self._longueur.setValue(besoin)
                self._longueur.blockSignals(False)
        self._poser_boutons_de_coupe(lineaire)
        # Le nom de la structure est dans la liste, juste à gauche : le titre ne le répète pas.
        self._titrer(cp.titre(self._nom_de_l_objet(self._couche, self._fid), self._attributs, sol_d_abord=True))
        self._activer_gestes()
        self._suivre_en_3d()
        self._tracer()

    def _forme(self, couche, geometrie) -> tuple:
        """``(emprise, axe, linéaire)`` d'un objet : ce dont se déduisent ses coupes proposées."""
        if not est_couche_de_detections(couche):
            return cs.geometrie_de_coupe(geometrie, self._rayon, self._largeur)
        if not self._est_lineaire(couche):
            return geometrie, None, False
        try:
            from ..pipeline.cv.formes import axe as _axe

            return geometrie, _axe(geometrie), True
        except Exception:  # noqa: BLE001 — géométrie dégénérée : coupes d'une structure compacte
            return geometrie, None, False

    @staticmethod
    def _segments_de(geometrie, axe, mnt) -> list:
        return [cm.orienter(s, axe) for s in rd.coupes_d_une_emprise(geometrie, mnt.resolution, (mnt.origine_x, mnt.origine_y), axe=axe)]

    def _actualiser_le_trait(self) -> None:
        """Le trait tracé sur la carte : un terrain qui le couvre, puis son profil."""
        if self._trait is None:
            self._vider(VIDE_TRAIT)
            return
        from qgis.core import QgsCoordinateTransform, QgsPointXY, QgsRectangle

        points, crs_carte = self._trait
        rect = QgsRectangle(min(x for x, _y in points), min(y for _x, y in points),
                            max(x for x, _y in points), max(y for _x, y in points))
        terrain, complet = self._trouver_terrain(rect, crs_carte)
        mnt, densite = self._ouvrir(terrain) if terrain is not None else (None, None)
        if mnt is None:
            self._vider(cs.AUCUN_TERRAIN)
            return
        # Le même trait relu (panneau rouvert, autre terrain) garde ses marques ; un autre n'en a pas.
        garde = (self._dessin.profil(), self._dessin.marques()) if self._trait_dessine == self._no_trait else (None, [])
        self._vider("")
        self._trait_dessine = self._no_trait
        self._poser_le_terrain(terrain, mnt, densite, complet, None)
        vers = QgsCoordinateTransform(crs_carte, self._crs, self._projet)
        self._trait_terrain = [(q.x(), q.y()) for q in (vers.transform(QgsPointXY(x, y)) for x, y in points)]
        longueur = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(self._trait_terrain, self._trait_terrain[1:]))
        if longueur < 2 * mnt.resolution:
            self._vider(VIDE_TRAIT_COURT)
            return
        self._titrer(f"Trait de {_nombre(longueur, 0)} m" + (f" en {len(points) - 1} tronçons" if len(points) > 2 else ""))
        self._activer_gestes()
        self._suivre_en_3d()
        self._tracer()
        if garde[1] and self._dessin.profil() is not None:
            self._dessin._poser_les_marques(cp.marques_gardees(garde[1], garde[0], self._dessin.profil()), dire=False)

    # -- terrain
    def _terrain_du_dossier(self, dossier) -> Optional[cs.Terrain]:
        """Le terrain d'un traitement, tel que ses détections le désignent."""
        if dossier is None:
            return None
        return cs.Terrain(str(dossier), Path(dossier).name, (0.0, 0.0, 0.0, 0.0), dossier=str(dossier))

    def _ouvrir(self, terrain):
        """``(MNT, Densité)`` d'un terrain : les mosaïques de son traitement, ou la couche d'altitude seule."""
        if terrain.dossier is not None:
            return self._rasters_de(Path(terrain.dossier))
        if terrain.cle not in self._rasters:
            try:
                self._rasters[terrain.cle] = (rd.ouvrir(terrain.chemin), None)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"Coupe : couche d'altitude illisible ({e})")
                self._rasters[terrain.cle] = (None, None)
        return self._rasters[terrain.cle]

    def _vrais_metres(self, couche) -> Optional[float]:
        """Ce que valent sur le terrain, en mètres, 100 unités de ``couche`` mesurées en son centre (la direction qui
        s'écarte le plus) ; ``None`` sans système de coordonnées exploitable."""
        from qgis.core import QgsDistanceArea, QgsPointXY

        crs = couche.crs()
        if not crs.isValid() or not crs.ellipsoidAcronym():
            return None
        regle = QgsDistanceArea()
        regle.setSourceCrs(crs, self._projet.transformContext())
        if not regle.setEllipsoid(crs.ellipsoidAcronym()):
            return None
        c = couche.extent().center()
        try:
            lus = [regle.measureLine(c, QgsPointXY(c.x() + dx, c.y() + dy)) for dx, dy in ((100, 0), (0, 100))]
        except Exception as e:  # noqa: BLE001 — hors du domaine du système : on ne sait pas
            logger.warning(f"Coupe : échelle de « {couche.name()} » inconnue ({e})")
            return None
        return max(lus, key=lambda v: abs(v - 100))

    def _terrains(self) -> list:
        """Les terrains connus du projet : le modèle de terrain de chaque traitement présent, puis les couches
        d'altitude à une bande (prises seulement si l'utilisateur les choisit dans « Modèle de terrain »). Celles dont
        l'unité n'est pas un vrai mètre (degrés, pieds, Web Mercator) vont dans ``_terrains_refuses``, avec leur raison."""
        from qgis.core import QgsRasterLayer

        couches = list(self._projet.mapLayers().values())
        terrains, self._terrains_refuses = [], []
        for dossier in cs.dossiers_des_traitements([c.source() for c in couches]):
            mnt, _densite = self._rasters_de(dossier)
            if mnt is None:
                continue
            crs, date = cs.trace_du_traitement(dossier)
            terrains.append(cs.Terrain(str(dossier), dossier.name, cs.bornes_du_raster(mnt), crs, date, str(dossier)))
        for c in couches:
            if (isinstance(c, QgsRasterLayer) and c.isValid() and c.providerType() == "gdal" and c.bandCount() == 1
                    and cs.dossier_de_sortie(c.source()) is None):
                refus = "en degrés : il faut un terrain en mètres" if c.crs().isGeographic() else cs.refus_du_metre(self._vrais_metres(c))
                if refus:
                    self._terrains_refuses.append((c.name(), refus))
                    continue
                e = c.extent()
                terrains.append(cs.Terrain(CLE_COUCHE + c.id(), c.name(), (e.xMinimum(), e.yMinimum(), e.xMaximum(), e.yMaximum()),
                                           c.crs().authid() or c.crs().toWkt(), 0.0, None, c.source()))
        return terrains

    def _trouver_terrain(self, rect, crs):
        """``(terrain, couvre-t-il tout)`` pour l'emprise ``rect`` donnée dans ``crs``."""
        from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform

        candidats = [t for t in self._terrains() if t.dossier is not None or t.cle == self._terrain_impose]

        def bornes_dans(code: str):
            try:
                cible = QgsCoordinateReferenceSystem(code)
                r = rect if cible == crs or not crs.isValid() else QgsCoordinateTransform(crs, cible, self._projet).transformBoundingBox(rect)
                return r.xMinimum(), r.yMinimum(), r.xMaximum(), r.yMaximum()
            except Exception:  # noqa: BLE001 — conversion impossible : ce terrain n'est pas candidat
                return None

        return cs.choisir(candidats, bornes_dans, self._terrain_impose)

    def _poser_le_terrain(self, terrain, mnt, densite, complet: bool, crs=None) -> None:
        from qgis.core import QgsCoordinateReferenceSystem

        self._terrain, self._mnt, self._densite, self._terrain_partiel = terrain, mnt, densite, not complet
        self._dossier = Path(terrain.dossier) if terrain.dossier is not None else None
        self._crs = crs if crs is not None else QgsCoordinateReferenceSystem(terrain.crs)

    def _dans_le_terrain(self, geometrie, crs, cible=None):
        """La géométrie QGIS ``geometrie`` (dans ``crs``), en shapely dans le système du terrain (``cible`` : d'un
        autre que celui de la coupe affichée)."""
        from qgis.core import QgsCoordinateTransform, QgsGeometry
        from shapely import wkb

        g = QgsGeometry(geometrie)
        cible = cible if cible is not None else self._crs
        if cible is not None and crs.isValid() and cible.isValid() and crs != cible:
            g.transform(QgsCoordinateTransform(crs, cible, self._projet))
        return wkb.loads(bytes(g.asWkb()))

    def _est_lineaire(self, couche) -> bool:
        from ..app.services import contexte_gpkg
        from ..app.services.contexte_moderne import est_lineaire

        source = couche.source()
        gpkg = Path(source.split("|")[0])
        table = source.partition("layername=")[2].split("|")[0] or gpkg.stem
        det_dir = cp.dossier_du_traitement(source) / "livrable" / "detections"
        return est_lineaire(contexte_gpkg._structure(det_dir, gpkg, table))

    def _rasters_de(self, dossier):
        """``(MNT, Densité)`` du traitement, ouverts une fois par dossier (lecture seule)."""
        cle = str(dossier)
        if cle not in self._rasters:
            try:
                self._rasters[cle] = rd.rasters_du_traitement(dossier)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"Coupe : rasters du traitement illisibles ({e})")
                self._rasters[cle] = (None, None)
        return self._rasters[cle]

    def _attributs_de(self, entite, lineaire: bool, axe) -> dict:
        """Les attributs de l'objet ; sans champs de relief (traitement antérieur à leur mesure, couche de
        l'utilisateur), ils sont calculés à la volée par la même fonction (jamais écrits ici)."""
        champs = self._couche.fields()
        attributs = {}
        for nom in ("fiabilite", "validation", cp.CHAMP_RAISON, cp.CHAMP_NATURE, cp.CHAMP_NOTE, *rd.CHAMPS):
            if champs.indexFromName(nom) >= 0:
                v = entite[nom]
                attributs[nom] = None if v is None or str(v) == "NULL" else v
        if champs.indexFromName("relief_m") < 0 and self._mnt is not None and self._geometrie is not None:
            try:
                m = rd.mesurer(self._geometrie, lineaire, self._mnt, self._densite, (lambda _g: axe) if axe is not None else None)
                attributs.update({nom: getattr(m, nom) for nom in rd.CHAMPS})
            except Exception:  # noqa: BLE001 — pas de mesure : le titre s'en passe
                pass
        return attributs

    # -- coupes
    def _poser_boutons_de_coupe(self, lineaire: bool) -> None:
        for b in list(self._groupe_coupes.buttons()):
            self._groupe_coupes.removeButton(b)
            self._ligne_coupes.removeWidget(b)
            b.hide()                                # sans quoi le bouton retiré reste dessiné jusqu'à sa destruction
            b.setParent(None)
            b.deleteLater()
        for i in range(len(self._segments)):
            b = QPushButton(cp.nom_de_coupe(i, len(self._segments), lineaire))
            b.setToolTip(f"Touche {i + 1}")
            b.setCheckable(True)
            b.setChecked(i == self._i_coupe and not self._speciale and self._position is None)
            b.clicked.connect(lambda _coche=False, k=i: self._choisir_coupe(k))
            self._groupe_coupes.addButton(b, i)
            self._ligne_coupes.addWidget(b)
        if self._segments:
            b = QPushButton("Libre")
            b.setCheckable(True)
            b.setToolTip(f"Une coupe centrée sur {self._mot_objet()}, dans la direction et de la longueur de votre choix (touche L)")
            b.clicked.connect(lambda _coche=False: self._choisir_coupe(-1))
            self._groupe_coupes.addButton(b, len(self._segments))
            self._ligne_coupes.addWidget(b)
            if self._libre and not self._speciale:
                b.setChecked(True)
        if self._segments and lineaire and self._axe is not None:   # les deux lectures propres à un tracé
            for k, (sorte, nom, aide) in enumerate((("empilees", cm.NOM_EMPILEES, cm.AIDE_EMPILEES),
                                                    ("long", cm.NOM_EN_LONG, cm.AIDE_EN_LONG))):
                b = QPushButton(nom)
                b.setCheckable(True)
                b.setToolTip(aide)
                b.setChecked(self._speciale == sorte)
                b.clicked.connect(lambda _coche=False, s=sorte: self._choisir_speciale(s))
                self._groupe_coupes.addButton(b, len(self._segments) + 1 + k)
                self._ligne_coupes.addWidget(b)
        for b in self._groupe_coupes.buttons():     # la place du gras est prise d'avance : aucun bouton ne bouge ensuite
            police = QFont(b.font())
            police.setBold(True)
            b.setFont(police)
            b.setFixedWidth(b.sizeHint().width())
        for champ in (self._direction, self._longueur):
            champ.setVisible(self._libre and bool(self._segments) and not self._speciale)
        self._regler_la_glissiere()

    def _graisser_la_coupe(self) -> None:
        """Le bouton de la coupe affichée est en gras, comme le verdict donné : enfoncé, il se distinguait mal."""
        for b in self._groupe_coupes.buttons():
            police = QFont(b.font())
            police.setBold(b.isChecked())
            b.setFont(police)

    def _coupe_au_clavier(self, i: int) -> None:
        if self._segments and i < len(self._segments):
            self._choisir_coupe(i)

    def _choisir_coupe(self, i: int) -> None:
        """``i`` : une des coupes proposées ; −1 : la coupe libre, qui part de la coupe affichée."""
        if i < 0 and not self._libre:
            # La coupe glissée le long d'un tracé compte aussi ; empilées ou en long, il n'y a pas un trait à reprendre.
            (x0, y0), (x1, y1) = (self._trait_montre if len(self._trait_montre) == 2 and not self._speciale
                                  else self._segments[self._i_coupe])
            for champ, valeur in ((self._direction, round(math.degrees(math.atan2(x1 - x0, y1 - y0))) % 180),
                                  (self._longueur, round(math.hypot(x1 - x0, y1 - y0)))):
                champ.blockSignals(True)
                champ.setValue(int(valeur))
                champ.blockSignals(False)
        self._libre = i < 0
        self._speciale = ""
        self._message = None
        if i >= 0:
            self._i_coupe = i
            if not self._lineaire:
                self._i_compacte = i
            self._position = None                   # une des coupes proposées : la glissière s'y range
        bouton = self._groupe_coupes.button(len(self._segments) if i < 0 else i)
        if bouton is not None:                      # appelé sans clic (touche, script) : le bouton suit
            bouton.setChecked(True)
        for champ in (self._direction, self._longueur):
            champ.setVisible(self._libre)
        self._regler_la_glissiere()
        self._tracer()

    def _part_du_trace(self) -> Optional[float]:
        """La part du tracé (0 à 1) où passe la coupe en travers montrée ; ``None`` hors d'un tracé."""
        if not (self._lineaire and self._axe is not None and self._segments):
            return None
        if self._position is not None:
            return self._position
        return cm.POSITIONS_RAPIDES[self._i_coupe] if len(self._segments) == 3 and self._i_coupe < 3 else 0.5

    def _regler_la_glissiere(self) -> None:
        """La glissière et sa lecture suivent la coupe montrée ; cachées hors d'un tracé, pour les coupes
        empilées et le profil en long (qui prennent tout le tracé)."""
        self._graisser_la_coupe()
        part = self._part_du_trace()
        visible = part is not None and not self._speciale
        for element in (self._titre_glissiere, self._glissiere, self._ou):
            element.setVisible(visible)
        if part is None:
            return
        longueur = cm.longueur_du_trace(self._axe)
        self._glissiere.blockSignals(True)
        self._glissiere.setValue(int(round(part * 1000)))
        self._glissiere.blockSignals(False)
        # Une coupe en travers est tenue à un mètre des bouts ; le centre d'une coupe libre va jusqu'au bout.
        self._ou.setText(f"à {_nombre(part * longueur if self._libre else cm.distance_en_travers(part, longueur), 0)} m")
        for element in (self._titre_glissiere, self._glissiere, self._ou):
            element.setToolTip(f"{cm.AIDE_GLISSIERE} Le tracé fait {_nombre(longueur, 0)} m.")

    def _position_changee(self, valeur: int) -> None:
        """La glissière a bougé : la coupe en travers se déplace le long du tracé."""
        if self._part_du_trace() is None:
            return
        self._position = valeur / 1000.0
        self._speciale, self._message = "", None
        if self._libre:                             # coupe libre : son centre glisse le long du tracé, elle reste libre
            self._regler_la_glissiere()
            self._tracer()
            return
        rapide = next((k for k, r in enumerate(cm.POSITIONS_RAPIDES) if abs(self._position - r) < 5e-4), None)
        if rapide is not None and len(self._segments) == 3:    # pile sur une position rapide : son bouton se coche
            self._i_coupe, self._position = rapide, None
        self._groupe_coupes.setExclusive(False)
        for k, bouton in enumerate(self._groupe_coupes.buttons()):
            bouton.setChecked(rapide is not None and self._groupe_coupes.id(bouton) == rapide)
        self._groupe_coupes.setExclusive(True)
        self._regler_la_glissiere()
        self._tracer()

    def _choisir_speciale(self, sorte: str) -> None:
        """« empilees » : toutes les coupes en travers du tracé, superposées ; « long » : le profil le long de l'axe."""
        if not (self._lineaire and self._axe is not None and self._segments):
            return
        self._speciale, self._message = sorte, None
        bouton = self._groupe_coupes.button(len(self._segments) + (1 if sorte == "empilees" else 2))
        if bouton is not None:
            bouton.setChecked(True)
        for champ in (self._direction, self._longueur):
            champ.setVisible(False)
        self._regler_la_glissiere()
        self._tracer()

    def _segment(self):
        """Le trait de coupe affiché : une des coupes proposées, la coupe en travers posée par la glissière,
        ou la coupe libre."""
        if not self._libre:
            if self._position is not None and self._lineaire and self._axe is not None:
                glissee = cm.coupe_en_travers(self._geometrie, self._axe, self._position, self._mnt.resolution,
                                              (self._mnt.origine_x, self._mnt.origine_y))
                if glissee is not None:
                    return cm.orienter(glissee, self._axe)
            return self._segments[self._i_coupe]
        part = self._part_du_trace()
        centre = cm.point_du_trace(self._axe, part) if part is not None else None   # un tracé : là où est la glissière
        if centre is None:
            c = self._geometrie.centroid
            if not self._geometrie.contains(c):
                c = self._geometrie.representative_point()
            centre = (c.x, c.y)
        return cm.orienter(cp.coupe_libre(centre, self._direction.value(), self._longueur.value(), self._mnt.resolution,
                                          (self._mnt.origine_x, self._mnt.origine_y)), self._axe)

    def _points_de_l_axe(self) -> list:
        lignes = rd._lignes(self._axe) if self._axe is not None else []
        return [(float(x), float(y)) for x, y in max(lignes, key=lambda li: li.length).coords] if lignes else []

    def _coupe_courante(self):
        """``(profil, points du trait, nom de la coupe)`` de ce qui est à montrer ; ``None`` s'il n'y a rien."""
        mnt, densite = self._mnt, self._densite
        if mnt is None:
            return None
        if self._mode == "trait":
            points = self._trait_terrain
            if len(points) < 2:
                return None
            profil = (cm.profil_en_bande(mnt, (points[0], points[1]), None, self._bande_m, densite)
                      if len(points) == 2 and self._bande_m
                      else cm.profil_le_long(mnt, points, None, densite, nommer_les_sommets=True))
            # Pas d'emprise sur un trait tracé : la pente retirée est celle de tout le trait, sauf si
            # l'utilisateur a donné les pieds de la structure (``_avec_les_pieds`` : une vraie ligne de sol).
            return cm.avec_pente_d_ensemble(profil), points, "Trait"
        if self._geometrie is None or not self._segments:
            return None
        if self._speciale == "empilees":
            profil = cm.coupes_empilees(mnt, self._geometrie, self._axe)
            if profil is not None:
                return profil, self._points_de_l_axe(), cm.NOM_EMPILEES
            self._speciale = ""
            self._message = ("alerte", "Tracé trop court pour empiler ses coupes : il en faut trois, une tous les 5 m.")
            self._poser_boutons_de_coupe(self._lineaire)
        if self._speciale == "long":
            points = self._points_de_l_axe()
            if len(points) >= 2:
                return cm.profil_le_long(mnt, points, None, None), points, cm.NOM_EN_LONG
            self._speciale = ""
            self._poser_boutons_de_coupe(self._lineaire)
        segment = self._segment()
        profil = (cm.profil_en_bande(mnt, segment, self._geometrie, self._bande_m, densite) if self._bande_m
                  else cp.profil(mnt, segment, self._geometrie, densite))
        if self._libre:
            nom = "Libre"
        elif self._position is not None and self._lineaire:
            nom = cm.nom_en_travers(self._position, cm.longueur_du_trace(self._axe))
        else:
            nom = cp.nom_de_coupe(self._i_coupe, len(self._segments), self._lineaire)
        return profil, [segment[0], segment[1]], nom

    def _alerte_sans_sol(self) -> str:
        """« Pas de ligne de sol » : d'abord le remède (la ligne d'état s'élide par la fin), puis ce qui est retiré
        à la place."""
        fin = " En attendant, sa pente d'ensemble est retirée." if self._dessin.pente_retiree() else ""
        if self._libre and not self._speciale and self._geometrie is not None:
            c = self._geometrie.centroid if self._geometrie.contains(self._geometrie.centroid) else self._geometrie.representative_point()
            besoin = cp.longueur_libre_minimale(self._geometrie, (c.x, c.y), self._direction.value())
            if self._longueur.value() < besoin:
                return f"Coupe trop courte pour une ligne de sol : allongez-la à {besoin} m." + fin
        return ("Pas de ligne de sol : trop peu de terrain mesuré de part et d'autre de "
                + ("la détection." if self._mode == "detections" else "l'objet.") + fin.replace("En attendant, sa", "Sa"))

    def _reglages_sans_effet(self, droit: bool, image) -> list:
        """Ce que l'utilisateur a demandé et que cette coupe ne montre pas : un réglage coché n'est jamais muet
        (audit du 2026-12-23)."""
        carte = self._action_image.isChecked()
        if not droit:
            muets = [nom for nom, actif in ((f"la bande de {self._bande_m} m", self._bande_m), ("la carte", carte),
                                            ("le nuage", self._nuage_ici and cp.classes_du_nuage(self._nuage.currentData()))) if actif]
            return [f"Montré sur une coupe droite seulement : {', '.join(muets)}."] if muets else []
        return ["Carte sous la coupe : aucune image affichée sur la carte de QGIS."] if carte and image is None else []

    def _tracer(self) -> None:
        self._mesure_guidee = False                 # une coupe (re)dessinée : la mesure en attente est abandonnée
        self._dessin.demander("")
        montre = self._trait is not None if self._mode == "trait" else self._couche_vivante() and self._fid is not None
        if not montre:                              # rien d'affiché : le réglage vaut pour les coupes comparées
            self._poser_la_comparaison()
            return
        try:
            courante = self._coupe_courante()
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Coupe non calculée ({e})")
            courante = None
        if courante is None:                        # rien de ce qui était montré ne reste : ce serait une autre coupe
            self._dessin.dire("La coupe n'a pas pu être calculée.")
            self._sans_mesure()
            self._montrer_trait(None)
            self._poser_la_comparaison()
            return
        profil, trait, coupe = courante
        self._trait_montre = list(trait)
        self._dessin.resolution = self._mnt.resolution
        profil = self._avec_les_pieds(profil)
        droit = len(trait) == 2 and not self._speciale       # un seul tronçon : nuage, densité et carte s'y alignent
        segment = (trait[0], trait[1]) if droit else None
        classes = cp.classes_du_nuage(self._nuage.currentData()) if self._nuage_ici and droit else ()
        points = self._points_du_nuage(self._dossier, segment, classes) if classes else []
        image = self._image_sous(segment) if droit and self._action_image.isChecked() else None
        couleur = _couleur_de(self._couche) if self._mode != "trait" else QColor("#b05a00")
        self._dessin.mot_emprise = {"detections": "détection", "trait": "structure"}.get(self._mode, "objet")
        sans_bande = cp.DENSITE_ABSENTE if (self._densite is None and self._dossier is not None and droit) else ""
        self._dessin.montrer(profil, couleur, points, sans_bande, image=image)
        objet = cs.NOM_TRAIT if self._mode == "trait" else self._couche.name()
        self._dessin.designation = "" if self._mode == "trait" else self._designer(self._couche, self._fid)
        self._dessin.decrire(objet, self._fid, coupe,
                             cp.entete_d_export(" · ".join(m for m in (objet, self._titre.texte()) if m) if self._mode == "trait"
                                                else cp.titre(self._dessin.designation, self._attributs, sol_d_abord=True),
                                                coupe, profil.orientation), self._dossier)
        # Coupes empilées : chaque coupe en travers, pas l'axe ; coupe en bande : la largeur moyennée, autour du trait.
        self._montrer_trait(trait, peigne=profil.traits, largeur=self._bande_m if profil.enveloppe is not None else 0)
        self._suivre_la_coupe_en_main(profil)
        self._suivre_dans_la_comparaison()
        self._poser_la_comparaison()
        self._direction.setToolTip(f"{AIDE_DIRECTION} Ici : {profil.orientation}." if profil.orientation else AIDE_DIRECTION)
        self._tracer_3d()
        # La ligne d'état : les alertes de cet objet, puis ses faits. Le mode d'emploi (« tirets : ligne de
        # sol ») est dans le dessin et dans son infobulle.
        alertes, faits, aide = [], [], []
        self._couche_cachee = self._est_cachee()
        if self._couche_cachee:
            alertes.append("Couche décochée dans l'arbre : ses contours ne sont pas sur la carte.")
        objet = "ce trait" if self._mode == "trait" else "cet objet"
        if self._terrain_impose is not None and self._mode != "detections" and self._terrain is not None \
                and self._terrain.cle != self._terrain_impose:
            choisi = next((t.libelle for t in self._terrains() if t.cle == self._terrain_impose), "")
            alertes.append(f"Le terrain choisi (« {choisi} ») ne couvre pas {objet} : la coupe lit « {self._terrain.libelle} ».")
        if self._terrain_partiel:
            alertes.append(cs.TERRAIN_PARTIEL.format(objet))
        if self._mode == "detections" and cp.sol_en_partie_interpole(self._attributs):
            alertes.append("Relief en partie interpolé : le sol n'a été touché que sur une part de la détection.")
        if profil.partie_sans_donnee and not (self._terrain_partiel and self._mode == "trait"):     # un trait : déjà dit
            alertes.append(cp.PARTIE_SANS_DONNEE)
        if self._plusieurs and self._mode != "trait":
            alertes.append(cp.VIDE_PLUSIEURS)
        if profil.sol is None and any(profil.dedans):
            alertes.append(self._alerte_sans_sol())
        elif profil.sol_d_ensemble:
            aide.append(cm.AIDE_PENTE_D_ENSEMBLE)
        elif profil.sol is not None and not profil.en_ecarts:
            aide.append(cp.AIDE_PENTE_RETIREE if self._dessin.pente_retiree() else cp.AIDE_ALTITUDES)
        if profil.empilees:
            faits.append(cm.constance(profil))
            aide.append(cm.AIDE_EMPILEES)
        resume = cp.resume_densite(profil)
        if resume:
            faits.append(resume[:1].upper() + resume[1:])
        if points:
            faits.append(f"{len(points)} points du nuage à moins de {_nombre(self._tolerance, 1).replace(',0', '')} m du trait")
            vegetation = cm.hauteur_de_vegetation(profil, points, cp.CLASSES_NUAGE[0][2])
            if vegetation is not None:
                faits.append(f"végétation jusqu'à {_nombre(vegetation, 0 if vegetation >= 10 else 1)} m au-dessus du sol")
        alertes.extend(self._reglages_sans_effet(droit, image))
        if profil.densite:
            aide.append(cp.AIDE_BANDE)
        if profil.enveloppe is not None:
            aide.append(cm.AIDE_BANDE)
        self._alertes, self._faits = alertes, faits
        self._composer_etat()
        aide.append(cp.AIDE_MARQUES)
        aide.append(cp.AIDE_EXPORT)
        self._dessin.setToolTip("\n".join(aide))
        self._regler_la_pente()
        self._mesurer_la_coupe()

    # -- nuage de points
    def _points_du_nuage(self, dossier, segment, classes) -> list:
        """Les points du nuage à moins d'un mètre du trait, pour chaque classe demandée : ``(distance depuis A,
        altitude, couleur)``. Le nuage est ouvert hors du projet (jamais dans l'arbre des couches) et gardé
        pour la coupe suivante ; le résultat aussi, tant que le trait ne change pas."""
        (x0, y0), (x1, y1) = segment
        dalles = cp.dalles_du_trait(dossier, *segment) if dossier is not None else []
        if not dalles:
            return []
        cle = (str(dossier), segment, tuple(c[0] for c in classes), self._tolerance)
        if cle in self._points_gardes:
            return self._points_gardes[cle]
        from qgis.core import QgsLineString, QgsPoint, QgsPointCloudLayer, QgsProfileGenerationContext, QgsProfileRequest

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        points: list = []
        try:
            nuages = []
            for dalle in dalles:
                nuage = self._nuages.get(str(dalle))
                if nuage is None:
                    nuage = QgsPointCloudLayer(str(dalle), "nuage", "copc")
                    if not nuage.isValid():
                        continue
                    self._nuages[str(dalle)] = nuage
                nuages.append(nuage)
            longueur = math.hypot(x1 - x0, y1 - y0) or 1.0
            ux, uy = (x1 - x0) / longueur, (y1 - y0) / longueur
            for (code, _nom, couleur), nuage in itertools.product(reversed(classes), nuages):   # le sol en dernier : par-dessus
                nuage.setSubsetString(f"Classification = {code}")
                demande = QgsProfileRequest(QgsLineString([QgsPoint(x0, y0), QgsPoint(x1, y1)]))
                demande.setCrs(nuage.crs())
                demande.setTolerance(self._tolerance)
                generateur = nuage.createProfileGenerator(demande)
                # Sans précision demandée, QGIS lit un nuage d'autant plus éclairci que la bande est large : 275 points
                # sur 4 056 à 5 m du trait (compte exact par PDAL, 2026-12-23).
                finesse = QgsProfileGenerationContext()
                finesse.setMapUnitsPerDistancePixel(FINESSE_NUAGE_M)     # la seule valeur que lit un nuage
                if generateur is None or not generateur.generateProfile(finesse):
                    continue
                points.extend(((pt.x() - x0) * ux + (pt.y() - y0) * uy, pt.z(), couleur)
                              for pt in generateur.takeResults().sampledPoints())
            if len(self._points_gardes) >= 3 * cmp_.MAX_COUPES:    # les plus anciens s'en vont : la glissière en lit beaucoup
                self._points_gardes.pop(next(iter(self._points_gardes)))
            self._points_gardes[cle] = points
            return points
        except Exception as e:  # noqa: BLE001 — la coupe reste, sans les points
            logger.warning(f"Points du nuage non lus ({e})")
            return points
        finally:
            QApplication.restoreOverrideCursor()

    def _regler_le_nuage(self) -> None:
        """La liste « Nuage » agit dès qu'une des coupes dessinées a des points : la coupe affichée sans dalle la
        grisait, et effaçait ceux des coupes comparées."""
        self._nuage.setEnabled(self._nuage_ici or any(c.visible and self._a_des_points(c) for c in self._comparees))

    def _a_des_points(self, c) -> bool:
        if c.dossier is None or len(c.points) != 2 or c.profil.en_ecarts:
            return False
        cle = str(c.dossier), *(int(v // 1000) for point in c.points for v in point)
        if cle not in self._dalles_vues:
            self._dalles_vues[cle] = bool(cp.dalles_du_trait(c.dossier, *c.points))
        return self._dalles_vues[cle]

    def _etat_du_nuage(self) -> Tuple[bool, str]:
        if self._dossier is None or (self._geometrie is None and not self._trait_terrain):
            return False, "" if self._mnt is None else cp.NUAGE_ABSENT
        if self._geometrie is not None:
            c = self._geometrie.representative_point()
            bouts = (c.x, c.y), (c.x, c.y)
        else:
            bouts = self._trait_terrain[0], self._trait_terrain[-1]
        if cp.dalles_du_trait(self._dossier, *bouts):
            return True, ("Montre sur la coupe les points du nuage LiDAR proches du trait (distance réglable dans "
                          "« Affichage ») : ceux classés « sol », ou toutes les classes (végétation basse, moyenne, "
                          "haute, non classé)")
        return False, cp.NUAGE_ABSENT

    # -- gestes
    def _activer_gestes(self) -> None:
        couche = self._couche if self._couche_vivante() and self._mode != "trait" else None
        detections = self._mode == "detections"
        for element in self._bloc_verdict:          # le verdict ne se donne qu'aux détections d'un traitement
            element.setVisible(detections)
        self._dessin.trait_a_supprimer = self._mode == "trait" and self._trait is not None
        self._bouton_supprimer.setEnabled(self._dessin.trait_a_supprimer)
        suivant = "la détection {}e" if detections else "l'objet {}"
        self._precedente.setToolTip(f"Revient à {suivant.format('précédent')} de la couche (touche Maj+Espace, ou Maj+Entrée)")
        self._suivante.setToolTip(f"Sélectionne {suivant.format('suivant')} de la couche et cadre la carte dessus "
                                  "(touche Espace ; Entrée, aussi depuis la carte)")
        self._longueur.setToolTip(f"Longueur de la coupe libre, centrée sur {self._mot_objet()}")
        a_un_champ = detections and couche is not None and couche.fields().indexFromName("validation") >= 0
        valeur = str(self._attributs.get("validation") or "")
        for verdict, b in self._verdicts.items():
            donne = self._fid is not None and valeur == verdict
            b.setEnabled(a_un_champ and self._fid is not None)
            b.setChecked(donne)
            b.setText(("✓ " if donne else "") + self._libelles[verdict])   # la coche et la graisse, pas une couleur
            police = QFont(b.font())
            police.setBold(donne)
            b.setFont(police)
        self._poser_les_complements(couche if detections else None, a_un_champ and self._fid is not None, valeur)
        self._rang.setText(self._texte_du_rang())
        parcourable = couche is not None and couche.id() not in self._trop_grande
        self._precedente.setEnabled(parcourable)
        self._suivante.setEnabled(parcourable)
        self._bouton_parcours.setEnabled(detections and couche is not None)
        self._nuage_ici, infobulle = self._etat_du_nuage()
        self._nuage.setToolTip(infobulle)
        self._regler_le_nuage()
        # Ce qui ne peut rien faire est grisé : les cases et les mesures sans coupe, la vue 3D sans rien à montrer.
        coupe_montree = (self._geometrie is not None and bool(self._segments)) or bool(self._trait_terrain)
        self._regler_la_pente()
        self._trait_case.setEnabled(coupe_montree)
        self._bouton_mesurer.setEnabled(coupe_montree or bool(self._comparees))    # sans coupe affichée, elle vaut pour le tableau
        refus = self._refus_3d()
        self._bouton_3d.setEnabled(refus is None)
        self._bouton_3d.setToolTip(refus or self._infobulle_3d)

    def _mot_objet(self) -> str:
        return "la détection" if self._mode == "detections" else "l'objet"

    def _poser_les_complements(self, couche, actif: bool, verdict: str) -> None:
        """Raison, nature et note de la détection montrée. Autre détection : la note en cours d'écriture part
        d'abord vers la sienne (Entrée dans la case fait déjà passer à la suivante)."""
        cle = (couche.id(), self._fid) if couche is not None and self._fid is not None else None
        if cle != self._note_cle:
            ancienne = self._note_cle
            self._note_cle = cle                    # avant d'écrire : une écriture peut rappeler cette méthode
            self._ecrire_la_note(ancienne)
            self._note_ecrite = cp.note_propre(self._attributs.get(cp.CHAMP_NOTE))
            self._note.setText(self._note_ecrite or "")
        self._note.setEnabled(actif)
        self._raison.setEnabled(actif)
        raison = self._attributs.get(cp.CHAMP_RAISON) if verdict == "non" else None
        self._raison.setCurrentIndex(max(0, self._raison.findData(str(raison)) if raison else 0))
        corrigeable = actif and couche.fields().indexFromName(cp.CHAMP_NATURE) >= 0
        self._nature.setEnabled(corrigeable)
        actuelle = self._attributs.get(cp.CHAMP_NATURE) if corrigeable else None
        self._nature.blockSignals(True)
        self._nature.clear()
        self._nature.addItem(cp.SANS_NATURE, None)
        for nature in cp.natures_proposees(self._natures_de(couche) if corrigeable else [], [], actuelle):
            self._nature.addItem(nature, nature)
        self._nature.setCurrentIndex(max(0, self._nature.findData(str(actuelle)) if actuelle else 0))
        self._nature.blockSignals(False)

    def _natures_de(self, couche) -> list:
        """Les natures proposées pour ``couche`` : la liste de choix de son formulaire, sinon les classes
        présentes dans les couches de détections du projet. Lu une fois par couche."""
        cle = couche.id()
        if cle not in self._natures:
            liste, vues = [], []
            try:
                liste = cp.classes_de_la_liste(couche.editorWidgetSetup(couche.fields().indexFromName(cp.CHAMP_NATURE)).config())
                if not liste:
                    for c in couches_de_detections(self._projet):
                        i = c.fields().indexFromName("model_pred")
                        vues.extend(str(v) for v in (c.uniqueValues(i) if i >= 0 else ()) if v is not None)
            except Exception:  # noqa: BLE001 — une liste vide : la nature reste saisissable au formulaire
                pass
            self._natures[cle] = cp.natures_proposees(liste, vues)
        return self._natures[cle]

    def _texte_du_rang(self) -> str:
        if self._mode == "trait" or not self._couche_vivante():
            return ""
        fids = self._fids_de(self._couche)
        if self._couche.id() in self._trop_grande:
            return "couche trop grande pour le parcours"
        mot, e = ("détection", "e") if self._mode == "detections" else ("objet", "")
        if not fids:
            return f"aucun{e} {mot} affiché{e}" + ("" if self._lot == "toutes" else " dans ce lot")
        donnes = self._verdicts_donnes.get(self._couche.id())
        reste = "" if donnes is None else f" · {len(donnes.intersection(fids))} avec verdict"
        if self._fid in fids:
            return f"{fids.index(self._fid) + 1} sur {len(fids)} affiché{e}{'s' if len(fids) > 1 else ''}{reste}"
        return f"{len(fids)} {mot}{'s' if len(fids) > 1 else ''} affiché{e}{'s' if len(fids) > 1 else ''}{reste}"

    @staticmethod
    def _a_un_verdict(valeur) -> bool:
        return valeur is not None and str(valeur) not in ("", "NULL")

    def _valeur_changee(self, cle: str, fid: int, idx: int, valeur) -> None:
        """Un attribut a changé (verdict du panneau, du formulaire, de la table, annulation) : le compte suit, et
        les boutons si c'est celui de la détection montrée."""
        couche = self._projet.mapLayer(cle)
        if couche is not None and couche is self._couche and fid == self._fid:
            self._minuteur_relecture.start()
        donnes = self._verdicts_donnes.get(cle)
        if couche is None or donnes is None or idx != couche.fields().indexFromName("validation"):
            return
        (donnes.add if self._a_un_verdict(valeur) else donnes.discard)(fid)
        if couche is self._couche:
            self._rang.setText(self._texte_du_rang())

    def _relire_les_attributs(self) -> None:
        """Le verdict, la raison, la nature et la note de la détection montrée, tels qu'ils sont dans la couche."""
        if self._mode == "trait" or self._fid is None or not self._couche_vivante():
            return
        entite, champs = self._couche.getFeature(self._fid), self._couche.fields()
        if not entite.isValid():
            return
        for nom in ("validation", cp.CHAMP_RAISON, cp.CHAMP_NATURE, cp.CHAMP_NOTE):
            i = champs.indexFromName(nom)
            if i >= 0:
                self._attributs[nom] = entite[i] if self._a_un_verdict(entite[i]) else None
            else:
                self._attributs.pop(nom, None)      # colonne créée puis annulée
        self._entite = entite
        note = cp.note_propre(self._attributs.get(cp.CHAMP_NOTE))
        if note != self._note_ecrite and cp.note_propre(self._note.text()) == self._note_ecrite:     # pas en cours d'écriture
            self._note_ecrite = note
            self._note.setText(note or "")
        self._activer_gestes()

    def _objets_changes(self, cle: str, fid: int) -> None:
        """Un objet ajouté, supprimé ou redessiné : la liste à parcourir est relue, et la coupe si c'est le sien."""
        self._fids_visibles.pop(cle, None)
        if self._couche_vivante() and self._couche.id() == cle and self._mode != "trait":
            self._a_redessiner = self._a_redessiner or fid == self._fid
            try:
                self._minuteur_contour.start()
            except RuntimeError:                    # panneau détruit (extension rechargée), couche encore là
                pass

    def _relire_les_objets(self) -> None:
        redessiner, self._a_redessiner = self._a_redessiner, False
        if not self.isVisible():                    # au retour, ``afficher`` relit tout
            return
        if redessiner:
            self._actualiser()
        else:
            self._dire_le_rang()

    def _legende_changee(self) -> None:
        """Un niveau coché ou décoché, un style changé : la liste à parcourir est relue, et le compteur suit."""
        self._fids_visibles.clear()
        try:
            self._minuteur_rang.start()             # une fois pour toutes les cases d'un même geste
        except RuntimeError:                        # panneau détruit (extension rechargée), couche encore là
            pass

    def _dire_le_rang(self) -> None:
        if self.isVisible():
            self._rang.setText(self._texte_du_rang())

    @staticmethod
    def _cadre_dans(couche, cadre):
        """L'emprise de la carte dans le système de la couche ; ``None`` si elle ne s'y ramène pas."""
        if cadre is None:
            return None
        from qgis.core import QgsCoordinateTransform, QgsProject

        emprise, crs = cadre
        try:
            if crs.isValid() and couche.crs().isValid() and crs != couche.crs():
                emprise = QgsCoordinateTransform(crs, couche.crs(), QgsProject.instance()).transformBoundingBox(emprise)
        except Exception:  # noqa: BLE001 — emprise hors du domaine de la couche
            return None
        return emprise

    def _fiches_de(self, couche, cadre=None) -> tuple:
        """``(fiches, objets avec verdict)`` des objets que la légende affiche ; ``cadre`` : l'emprise de la carte
        où chercher ceux qui y sont visibles."""
        from qgis.core import QgsExpressionContext, QgsExpressionContextUtils, QgsRenderContext

        contexte = QgsRenderContext()
        contexte.setExpressionContext(QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(couche)))
        rendu = couche.renderer().clone()
        champs = couche.fields()
        idx = champs.indexFromName("validation")
        rangs = {nom: champs.indexFromName(nom) for nom in ("fiabilite", "confidence", "relief_m", "forme", cp.CHAMP_NOTE, "aussi_vu_comme",
                                                       "contexte_moderne", "contexte_info")}
        cadre = self._cadre_dans(couche, cadre)

        def lu(f, nom, nombre: bool = False):
            v = f[rangs[nom]] if rangs[nom] >= 0 else None
            if v is None or str(v) in ("", "NULL"):
                return None if nombre else ""
            try:
                return float(v) if nombre else str(v)
            except (TypeError, ValueError):
                return None if nombre else ""

        fiches, donnes = [], set()
        try:
            rendu.startRender(contexte, champs)
            for f in couche.getFeatures():
                contexte.expressionContext().setFeature(f)
                if rendu.willRenderFeature(f, contexte):
                    centre = f.geometry().centroid().asPoint() if f.hasGeometry() else None
                    fiches.append(cm.Fiche(f.id(), centre.x() if centre else 0.0, centre.y() if centre else 0.0,
                                           lu(f, "fiabilite"), lu(f, "confidence", True), lu(f, "relief_m", True),
                                           str(f[idx]) if idx >= 0 and self._a_un_verdict(f[idx]) else "", lu(f, "forme"),
                                           note=lu(f, cp.CHAMP_NOTE), aussi=lu(f, "aussi_vu_comme"),
                                           contexte=lu(f, "contexte_moderne") or lu(f, "contexte_info"),
                                           sur_la_carte=cadre is not None and f.hasGeometry() and cadre.intersects(f.geometry().boundingBox())))
                if idx >= 0 and self._a_un_verdict(f[idx]):
                    donnes.add(f.id())
            rendu.stopRender(contexte)
        except Exception:  # noqa: BLE001 — repli : toutes, dans l'ordre de la couche
            fiches = [cm.Fiche(f.id()) for f in couche.getFeatures()]
        return fiches, donnes

    def _fids_de(self, couche) -> list:
        """Les objets que la légende affiche (niveaux cochés), dans l'ordre et le lot choisis dans « Parcours » :
        on parcourt ce qu'on voit. Gardé en mémoire jusqu'au prochain changement de style de la couche. Une
        couche de l'utilisateur de plus de :data:`PARCOURS_MAX` objets ne se parcourt pas."""
        cle = couche.id()
        if cle not in self._fids_visibles:
            detections = est_couche_de_detections(couche)
            if not detections and couche.featureCount() > PARCOURS_MAX:
                self._trop_grande.add(cle)
                self._fids_visibles[cle] = []
                return []
            fiches, donnes = self._fiches_de(couche, self._cadre_du_lot if self._lot == "visibles" else None)
            self._fids_visibles[cle] = cm.parcours(fiches, self._ordre if detections else "couche",
                                                   self._lot if detections else "toutes")
            if couche.fields().indexFromName("validation") >= 0:    # « 12 avec verdict » : compté ici, tenu à jour ensuite
                self._verdicts_donnes[cle] = donnes
            if cle not in self._couches_suivies:
                self._couches_suivies.add(cle)
                for signal, geste in ((couche.rendererChanged, self._legende_changee),
                                      (couche.styleChanged, self._legende_changee),     # une case de la légende n'émet que celui-ci
                                      (couche.attributeValueChanged,
                                       lambda fid, i, valeur, cle=cle: self._valeur_changee(cle, fid, i, valeur)),
                                      (couche.geometryChanged, lambda fid, _g, cle=cle: self._objets_changes(cle, fid)),
                                      (couche.featureDeleted, lambda fid, cle=cle: self._objets_changes(cle, fid)),
                                      (couche.featureAdded, lambda fid, cle=cle: self._objets_changes(cle, fid))):
                    signal.connect(geste)
                    self._ecoutes.append((signal, geste))       # la couche survit au panneau : « debrancher » les rend
        return self._fids_visibles[cle]

    def _aller(self, sens: int) -> None:
        if self._mode == "trait" or not self._couche_vivante():
            return
        couche = self._couche
        self._minuteur_suite.stop()                 # « Précédente » aussitôt après un verdict : on y reste
        self._message = None                        # un nouveau geste : le message du précédent s'en va
        fids = self._fids_de(couche)
        if not fids:
            self._dire("alerte", cp.VIDE_RIEN_D_AFFICHE if self._lot == "toutes" or self._mode != "detections"
                       else "Aucune détection affichée dans ce lot : cochez d'autres niveaux dans la légende, ou changez de lot dans « Parcours ».")
            if self._lot != "toutes" and self._mode == "detections" and not self._dessin.a_une_coupe():
                self._dessin.dire(cm.lot_vide(self._lot), proposer_la_premiere=True)      # le lot vient d'une autre couche
            return
        idx = couche.fields().indexFromName("validation") if self._mode == "detections" else -1
        courant = self._fid
        # Un lot fait d'un verdict ne saute que ce qui en a changé depuis, case « Passer… » cochée ou non.
        a_revoir = cm.VERDICT_DU_LOT.get(self._lot) if idx >= 0 else None
        passer = self._passer.isChecked() and idx >= 0 and self._lot != "note"      # une note accompagne souvent un verdict
        for _tour in range(len(fids) + 1):          # au bout de la couche, on reprend au début (ou à la fin)
            courant = cp.suivante(fids, courant, sens, boucle=True)
            if _tour == len(fids):                  # un tour complet : toutes ont déjà un verdict
                self._dire("info", f"Plus de « {a_revoir} » à relire dans cette couche." if a_revoir
                           else "Plus de détection à valider dans cette couche.")
                return
            if not (a_revoir or passer):
                break
            from qgis.core import QgsFeatureRequest

            f = next(couche.getFeatures(QgsFeatureRequest(courant)), None)
            v = f[idx] if f is not None else None
            if (str(v) == a_revoir if a_revoir else not self._a_un_verdict(v)):
                break
        seule = courant == self._fid and (len(fids) > 1 or a_revoir)      # le tour complet ramène à celle déjà montrée
        self._montrer_l_objet(couche, courant)
        if seule:
            self._dire("info", f"C'est le seul « {a_revoir} » qui reste à relire." if a_revoir else cp.SEULE_SANS_VERDICT)

    def _montrer_la_premiere(self) -> None:
        """« Montrer la première coupe » : la première à valider, comme « Suivante » ; toutes validées, la première
        du parcours ; couche trop grande pour le parcours, son premier objet ; lot vide, retour à toutes les
        détections. Jamais un clic sans effet."""
        if self._mode == "detections" and self._lot != "toutes" and self._couche_vivante() and not self._fids_de(self._couche):
            self._revenir_a_toutes()                # montre déjà sa première détection
        self._aller(1)
        if self._fid is not None or self._mode == "trait" or not self._couche_vivante():
            return
        fids = self._fids_de(self._couche)
        if not fids and self._couche.id() in self._trop_grande:
            from qgis.core import QgsFeatureRequest

            fids = [f.id() for f in self._couche.getFeatures(QgsFeatureRequest().setLimit(1))]
        if fids:
            self._message = None
            self._montrer_l_objet(self._couche, fids[0])

    def _montrer_l_objet(self, couche, courant: int) -> None:
        """Sélectionne l'objet, cadre la carte sur lui et montre sa coupe."""
        couche.selectByIds([courant])
        if self._canevas is not None:
            self._cadrer(couche, courant)
        if self._fid != courant:                    # sans carte, ou couche décochée dans l'arbre : la carte ne signale rien
            self._actualiser()
        if self.isVisible():                        # le panneau prend la main : Espace enchaîne
            self._suivante.setFocus()

    def _touche_sur_la_carte(self, evenement) -> None:
        """Une touche tapée sur la carte, panneau ouvert : O, P, N donnent le verdict, Entrée passe à la
        suivante, Maj+Entrée à la précédente. Espace reste à QGIS (déplacement de la carte)."""
        try:
            if not self.isVisible() or evenement.modifiers() & _MODIFICATEURS_EXCLUS:
                return
            touche = int(evenement.key())
            if touche in _TOUCHES_VERDICT:
                self._donner_verdict(_TOUCHES_VERDICT[touche], bascule=False)
            elif touche in _TOUCHES_RAISON:
                self._donner_raison(_TOUCHES_RAISON[touche])
            elif touche in _TOUCHES_ENTREE and hasattr(self._outil, "bandeau"):
                self._fin_du_choix()
            elif touche in _TOUCHES_ENTREE:
                self._aller(-1 if evenement.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1)
        except Exception as e:  # noqa: BLE001 — une touche ne doit jamais faire tomber la carte
            logger.warning(f"Coupe : touche de la carte ignorée ({e})")

    def _cadrer(self, couche, fid: int) -> None:
        """Cadre la carte sur l'objet montré : son emprise au centre, quatre fois sa taille dans chaque
        dimension (120 m au moins). L'emprise est d'abord ramenée dans le système de la carte : calculé dans
        celui d'une couche en degrés, le minimum valait 120 degrés (:func:`coupe_mesures.cadre`)."""
        from qgis.core import QgsCoordinateTransform, QgsFeatureRequest, QgsGeometry, QgsProject, QgsRectangle

        f = next(couche.getFeatures(QgsFeatureRequest(fid)), None)
        if f is None or f.geometry() is None:
            return
        cible = self._canevas.mapSettings().destinationCrs()
        geometrie = QgsGeometry(f.geometry())
        try:
            if cible.isValid() and couche.crs().isValid() and cible != couche.crs():
                geometrie.transform(QgsCoordinateTransform(couche.crs(), cible, QgsProject.instance()))
        except Exception:  # noqa: BLE001 — conversion impossible : la carte reste où elle est
            return
        boite = geometrie.boundingBox()
        x0, y0, x1, y1 = cm.cadre((boite.xMinimum(), boite.yMinimum(), boite.xMaximum(), boite.yMaximum()),
                                  en_degres=cible.isValid() and cible.isGeographic())
        self._canevas.setExtent(QgsRectangle(x0, y0, x1, y1))
        self._canevas.refresh()

    def _effacer_verdict(self) -> None:
        """Touche Suppr : le verdict de la détection montrée est effacé, s'il y en a un."""
        actuel = str(self._attributs.get("validation") or "")
        if actuel:
            self._donner_verdict(actuel)

    def _donner_raison(self, raison) -> None:
        """La raison d'un « non » (liste ou touche) : donne aussi le verdict « non », d'un seul geste, et
        enchaîne si c'est demandé. « Facultatif » rechoisi dans la liste : la raison s'efface, le verdict reste."""
        couche = self._couche if self._couche_vivante() else None
        if couche is None or self._fid is None or couche.fields().indexFromName("validation") < 0:
            return
        if raison is None:
            if self._attributs.get(cp.CHAMP_RAISON):
                self._ecrire_champ(cp.CHAMP_RAISON, None)
            self._activer_gestes()
            self._suivante.setFocus()
            return
        self._donner_verdict("non", bascule=False, enchainer=False)
        if str(self._attributs.get("validation") or "") != "non":      # le verdict n'a pas pu s'écrire
            return
        ok = self._ecrire_champ(cp.CHAMP_RAISON, raison)
        self._activer_gestes()
        self._suivante.setFocus()
        if ok and self._enchainer.isChecked():
            self._enchainer_bientot()

    def _enchainer_bientot(self) -> None:
        self._a_quitter = (self._couche.id(), self._fid)
        self._minuteur_suite.start()

    def _enchainer_maintenant(self) -> None:
        """La suivante, si l'on est toujours sur la détection jugée : choisie entre-temps sur la carte, une autre reste."""
        if self._couche_vivante() and self._mode != "trait" and (self._couche.id(), self._fid) == self._a_quitter:
            self._aller(1)

    def _donner_nature(self, nature) -> None:
        """« Autre nature » : écrit ``corr_pred``, le champ de correction du formulaire (jamais créé ici)."""
        if self._couche_vivante() and self._fid is not None:
            self._ecrire_champ(cp.CHAMP_NATURE, nature)
            self._activer_gestes()
            self._suivante.setFocus()

    def _ecrire_la_note(self, cle=None) -> None:
        """Écrit la note si elle a changé — pour la détection ``cle`` quand on vient d'en changer."""
        courante = cle is None
        cle = self._note_cle if courante else cle
        couche = self._projet.mapLayer(cle[0]) if cle is not None else None
        if couche is None:
            return
        texte = cp.note_propre(self._note.text())
        if texte == self._note_ecrite:
            return
        if self._ecrire_champ(cp.CHAMP_NOTE, texte, couche, cle[1]) and courante:
            self._note_ecrite = texte
            self._note.setText(texte or "")

    def _ecrire_champ(self, nom: str, valeur, couche=None, fid=None) -> bool:
        """Écrit un complément du verdict, comme le verdict : aussitôt hors session d'édition, avec les
        modifications en attente sinon. La colonne absente est créée à la première valeur à écrire. Jamais
        dans une couche de l'utilisateur : le panneau n'y écrit rien, il mesure."""
        couche = self._couche if couche is None else couche
        if couche is None or not est_couche_de_detections(couche):
            return False
        fid = self._fid if fid is None else fid
        idx = couche.fields().indexFromName(nom)
        if idx < 0:
            if valeur is None:
                return True                         # rien à effacer : rien à créer
            if not self._ajouter_champ(couche, nom):
                self._dire("erreur", f"Le champ « {nom} » n'a pas pu être ajouté à la couche (fichier en lecture seule ?).")
                return False
            idx = couche.fields().indexFromName(nom)
        deja = couche.isEditable()
        if not deja and not couche.startEditing():
            self._dire("erreur", "Cette couche n'est pas modifiable (fichier en lecture seule ou ouvert ailleurs).")
            return False
        ok = couche.changeAttributeValue(fid, idx, valeur)
        if not deja:
            ok = couche.commitChanges() and ok
            if not ok:
                couche.rollBack()
        if not ok:
            self._dire("erreur", f"« {nom} » n'a pas pu être enregistré : " + "; ".join(couche.commitErrors()[:1]))
        elif couche is self._couche and fid == self._fid:
            self._attributs[nom] = valeur
        return ok

    @staticmethod
    def _ajouter_champ(couche, nom: str) -> bool:
        """Ajoute une colonne de texte à la couche (GeoPackage) ; rend ``False`` si elle n'y est pas ensuite."""
        from qgis.core import QgsField

        try:
            try:                                    # QGIS 3.38 et suivants, QGIS 4
                from qgis.PyQt.QtCore import QMetaType

                champ = QgsField(nom, QMetaType.Type.QString)
            except (TypeError, AttributeError, ImportError):    # QGIS 3.34
                from qgis.PyQt.QtCore import QVariant

                champ = QgsField(nom, QVariant.Type.String)
            if couche.isEditable():
                couche.addAttribute(champ)
            else:
                couche.dataProvider().addAttributes([champ])
            couche.updateFields()
            idx = couche.fields().indexFromName(nom)
            if idx >= 0 and nom in cp.ALIAS_CHAMPS:
                couche.setFieldAlias(idx, cp.ALIAS_CHAMPS[nom])
            return idx >= 0
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Coupe : champ « {nom} » non ajouté ({e})")
            return False

    def _donner_verdict(self, verdict: str, bascule: bool = True, enchainer: bool = True) -> None:
        """Écrit le verdict dans le champ ``validation`` (le même que le formulaire) ; un second clic sur le
        verdict déjà donné l'efface (``bascule``), une touche jamais. Hors session d'édition, la modification est enregistrée aussitôt ; dans
        une session ouverte par l'utilisateur, elle rejoint ses modifications en attente."""
        couche = self._couche if self._couche_vivante() else None
        if couche is None or self._fid is None or self._mode != "detections":   # une touche devant une couche de l'utilisateur
            return
        idx = couche.fields().indexFromName("validation")
        if idx < 0:
            return
        self._minuteur_suite.stop()                 # un verdict effacé dans l'attente : on reste sur la détection
        actuel = str(self._attributs.get("validation") or "")
        if actuel == verdict and not bascule:
            self._activer_gestes()                  # le bouton reste coché, rien n'est réécrit
            return
        valeur = None if actuel == verdict else verdict
        self._message = None
        deja = couche.isEditable()
        if not deja and not couche.startEditing():
            self._dire("erreur", "Cette couche n'est pas modifiable (fichier en lecture seule ou ouvert ailleurs).")
            self._activer_gestes()
            return
        ok = couche.changeAttributeValue(self._fid, idx, valeur)
        if not deja:
            ok = couche.commitChanges() and ok
            if not ok:
                couche.rollBack()
        if not ok:
            self._dire("erreur", "Le verdict n'a pas pu être enregistré : " + "; ".join(couche.commitErrors()[:1]))
        else:
            self._attributs["validation"] = valeur
            self._composer_etat()                   # le message d'un geste précédent s'efface
            if valeur != "non" and self._attributs.get(cp.CHAMP_RAISON):
                self._ecrire_champ(cp.CHAMP_RAISON, None)      # la raison ne vaut que pour un « non »
        self._activer_gestes()
        if ok and enchainer and valeur is not None and self._enchainer.isChecked():      # jamais après un effacement ni un échec
            self._enchainer_bientot()

    # -- sur la carte : le trait de coupe et le point survolé
    # -- tracer un trait de coupe sur la carte
    def _prendre_l_outil(self) -> None:
        if self._canevas is None:
            return
        from .map_tools.tracer_tool import INVITE, TracerMapTool

        self._lacher_l_outil()
        self._outil_precedent = self._canevas.mapTool()
        self._outil = TracerMapTool(self._canevas)
        self._outil.fini.connect(self._outil_fini)
        self._outil.abandonne.connect(self._lacher_l_outil)
        self._canevas.setMapTool(self._outil)
        self._canevas.setFocus()
        self._dire("info", INVITE)

    def _lacher_l_outil(self) -> None:
        """Rend à la carte l'outil qu'elle avait avant le tracé."""
        if self._outil is None:
            return
        outil, precedent = self._outil, self._outil_precedent
        self._outil = self._outil_precedent = None
        try:
            outil.effacer()
            if self._canevas is not None and self._canevas.mapTool() is outil:
                if precedent is not None:
                    self._canevas.setMapTool(precedent)
                else:
                    self._canevas.unsetMapTool(outil)
        except RuntimeError:                        # carte ou outil détruits côté C++
            pass

    def _outil_fini(self, points) -> None:
        crs_carte = self._canevas.mapSettings().destinationCrs()
        self._lacher_l_outil()
        self._message = None
        self.montrer_trait([(q.x(), q.y()) for q in points], crs_carte)

    def montrer_trait(self, points, crs) -> None:
        """Montre la coupe du trait ``points`` (deux points au moins), donné dans le système ``crs``."""
        self._trait = (list(points), crs)
        self._traits_traces += 1
        self._no_trait = self._traits_traces
        self._pieds = {k: v for k, v in self._pieds.items() if k[0] != "trait"}      # un autre trait : rien de donné
        self._mode, self._message = "trait", None      # la ligne d'état parlait des marques du précédent
        self._lister_couches()
        self._actualiser()

    def supprimer_le_trait(self) -> None:
        """Oublie le trait tracé, ses pieds et ses marques. Le panneau reste sur « Trait tracé sur la carte », vide,
        prêt pour un autre trait : il ne passe pas à une détection (retour de l'utilisateur, 2026-12-23)."""
        self._trait = None
        self._pieds = {k: v for k, v in self._pieds.items() if k[0] != "trait"}
        self._mode, self._message = "trait", None      # la ligne d'état parlait de ses marques
        self._lister_couches()
        self._actualiser()
        self._tracer_3d()

    # -- mesurer
    def _cle_de_la_coupe(self) -> tuple:
        objet = ("trait",) if self._mode == "trait" else ("objet", self._couche.id(), self._fid)
        return (*objet, tuple((round(x, 2), round(y, 2)) for x, y in self._trait_montre))

    def _avec_les_pieds(self, profil):
        """La coupe, mesurée entre les pieds que l'utilisateur a donnés s'il l'a fait (sinon : le contour)."""
        self._emprise_du_contour = self._dessin.contour = profil.emprise()
        pieds = self._pieds.get(self._cle_de_la_coupe())
        return cr.avec_pieds(profil, *pieds, self._mnt.resolution) if pieds is not None and not profil.en_ecarts else profil

    def _origine(self) -> str:
        """D'où viennent les mesures de la coupe montrée : deux mesures prises autrement ne se comparent pas."""
        if self._emprise_du_contour is None:
            return cr.AUX_LIMITES
        profil = self._dessin.profil()
        tirees = profil is not None and profil.emprise() != self._emprise_du_contour
        return cr.AUX_PIEDS if tirees else cr.AU_CONTOUR

    def _volume_de_la_coupe(self, profil) -> tuple:
        """``(volume, raison de son absence)``. Pieds déplacés : le contour est mis à leur mesure."""
        if self._mode == "trait":
            return None, cr.VOLUME_D_UN_TRAIT
        if self._lineaire:
            return None, cr.VOLUME_D_UN_LINEAIRE
        pieds, contour = profil.emprise(), self._emprise_du_contour
        if self._volume is None or pieds is None or contour is None or pieds == contour or len(self._trait_montre) != 2:
            return self._volume, cr.VOLUME_ABSENT
        return cm.volume(self._mnt, cr.contour_ajuste(self._geometrie, tuple(self._trait_montre), contour, pieds)), cr.VOLUME_ABSENT

    def _sans_mesure(self) -> None:
        """Pas de coupe : ni mesures dans le bandeau, ni pieds à rendre au contour."""
        self._bandeau.dire(cmp_.VOIR_LE_TABLEAU if self._comparees else "")
        self._action_contour.setEnabled(False)
        self._montrer_la_cote()

    def _mesurer_la_coupe(self) -> None:
        """Le bandeau et le trait de la mesure demandée, d'après la coupe dessinée (pied en cours de geste compris)."""
        profil = self._dessin.profil()
        self._cocher_la_mesure()
        self._montrer_la_cote()
        self._action_contour.setText(cr.REVENIR_AU_CONTOUR if self._emprise_du_contour is not None else cm.OUBLIER_LA_STRUCTURE)
        self._action_contour.setEnabled(profil is not None and not profil.en_ecarts and self._cle_de_la_coupe() in self._pieds)
        self._suivre_le_tableau()                   # la mesure demandée a pu changer
        self._composer_etat()                       # côte à côte, elle ne se dessine pas
        if profil is None or not profil.mesure:
            self._bandeau.dire(cmp_.VOIR_LE_TABLEAU if self._comparees else "")
            return
        if profil.emprise() is None:
            self._dessin.montrer_le_releve(None)
            self._bandeau.dire(cr.SANS_PIEDS)
            return
        releves = self._releves(profil)
        droit = self._mode != "trait" and not self._speciale
        contraires = droit and cr.signes_contraires(self._attributs.get("relief_m"), profil)
        self._bandeau.poser(releves, self._origine(), cr.SIGNES_CONTRAIRES if contraires else "")
        self._dessin.montrer_le_releve(next((r for r in releves if r.cle == self._mesure), None))

    def _releves(self, profil) -> list:
        """Les trois mesures du bandeau et celle demandée, pour la coupe ``profil``."""
        volume, sans = self._volume_de_la_coupe(profil) if self._mesure == "vol" else (None, "")
        return [cr.relever(c, profil, self._mnt.resolution, volume, sans) for c in cr.du_bandeau(self._mesure)]

    def _demander(self, cle: str) -> None:
        """Une mesure de « Mesurer ▾ » : écrite dans le bandeau et dessinée ; choisie à nouveau, elle s'en va (en
        attente de ses pieds aussi).
        Sans contour (trait tracé, coupe en long), le dessin demande d'abord les deux pieds de la structure
        (retour de l'utilisateur, 2026-12-23 : « ça n'a rien fait »)."""
        profil = self._dessin.profil()
        sans_pieds = profil is not None and profil.mesure and profil.emprise() is None
        if sans_pieds and self._mesure_guidee and cle == self._mesure:      # elle attendait ses pieds : on y renonce
            self._mesure_guidee, sans_pieds = False, False
            self._dessin.demander("")
        self._mesure = "" if cle == self._mesure and not sans_pieds else cle
        self._cocher_la_mesure()
        if profil is None:                          # pas de coupe affichée : la mesure de toutes se lit au tableau
            if self._comparees and self._mesure and (self._tableau is None or not self._tableau.isVisible()):
                self._montrer_le_tableau()
            self._suivre_le_tableau()
            return
        if sans_pieds and self._dessin._en_grille():        # les deux pieds se cliquent sur la coupe, absente de cette vue
            self._vue_de_la_comparaison("superposees")
        if not sans_pieds:
            self._mesurer_la_coupe()
            return
        marques = self._dessin.marques()
        if len(marques) >= 2:                       # ses deux marques extrêmes disent déjà où est la structure
            self._poser_les_limites(profil.distances[min(marques)], profil.distances[max(marques)])
        else:
            self._mesure_guidee = True
            self._cocher_la_mesure()
            self._suivre_la_mesure()

    def _cocher_la_mesure(self) -> None:
        """La coche de « Mesurer ▾ » : la mesure dessinée, ou celle qui attend ses pieds. Un trait sans limites n'en
        montre aucune, même si celle demandée ailleurs est gardée pour le retour à un objet."""
        profil = self._dessin.profil()
        la = self._mesure_guidee or profil is None or profil.emprise() is not None
        for c, action in self._actions_mesures.items():
            action.setChecked(la and c == self._mesure)

    def _suivre_la_mesure(self) -> None:
        """Une mesure sans limites : le dessin demande un pied, puis l'autre, puis mesure."""
        if not self._mesure_guidee:
            return
        profil, marques = self._dessin.profil(), self._dessin.marques()
        if len(marques) >= 2:
            self._poser_les_limites(profil.distances[min(marques)], profil.distances[max(marques)])
        else:
            self._dessin.demander(cm.MESURER_L_AUTRE_PIED if marques else cm.MESURER_UN_PIED)

    def _poser_les_limites(self, de: float, a: float) -> None:
        """La structure va de ``de`` à ``a``, et les mesures suivent. Rien de mesurable : le dessin dit pourquoi,
        et on recommence."""
        cle = self._cle_de_la_coupe()
        self._pieds[cle] = (de, a)
        self._dessin._poser_les_marques([], dire=False)     # elles ont servi : les poignées prennent leur place
        self._message = None                        # la ligne d'état parlait d'elles, ou des limites qui manquaient
        self._tracer()
        profil = self._dessin.profil()
        if profil is not None and profil.sol is not None and cm.mesures_auto(profil) is not None:
            return
        raison = cm.MESURER_TROP_PRES_DU_BOUT if profil is None or profil.sol is None else cm.MESURER_SANS_RELIEF
        self._pieds.pop(cle, None)
        self._tracer()
        self._mesure_guidee = True
        self._cocher_la_mesure()
        self._dessin.demander(raison)

    def _pieds_poses(self, de: float, a: float) -> None:
        """Un pied vient d'être lâché : gardé pour cette coupe ; la coupe comparée correspondante suit."""
        if (de, a) == self._emprise_du_contour:
            self._pieds.pop(self._cle_de_la_coupe(), None)
        else:
            self._pieds[self._cle_de_la_coupe()] = (de, a)
        self._tracer()

    def _revenir_au_contour(self) -> None:
        if self._dessin.profil() is None:
            return
        self._pieds.pop(self._cle_de_la_coupe(), None)
        if self._emprise_du_contour is None:        # trait tracé : sans limites, la mesure demandée s'en va aussi
            self._mesure = ""
        self._tracer()

    def _suivre_dans_la_comparaison(self) -> None:
        """La coupe montrée est aussi comparée : la comparaison prend ses pieds, d'où qu'ils viennent (tirés, donnés
        pour une mesure, rendus au contour) — le tableau et les fichiers gardaient sinon les anciens."""
        style = self._comparee_affichee()
        for c in self._comparees:
            if c.style == style:
                c.reprendre(self._coupe_montree())

    def _montrer_le_terrain_voisin(self) -> None:
        """La même mesure sur les emplacements vides d'à côté : la structure sort-elle du lot ?"""
        from qgis.core import QgsCoordinateTransform, QgsFeatureRequest, QgsRectangle

        from .dialogs.terrain_voisin import TerrainVoisin

        if self._mode == "trait" or self._lineaire or self._geometrie is None or self._mnt is None:
            self._dire("alerte", "Le terrain voisin se compare pour une structure compacte : une détection ou un objet, pas un trait ni un tracé long.")
            return
        x0, y0, x1, y1 = self._geometrie.bounds
        tour = 2.5 * math.hypot(x1 - x0, y1 - y0) + 2 * rd.marge_compacte(self._mnt.resolution)
        rect = QgsRectangle(x0 - tour, y0 - tour, x1 + tour, y1 + tour)
        autres = []
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            for couche in {c.id(): c for c in (self._couche, *couches_de_detections(self._projet))}.values():
                vers = QgsCoordinateTransform(self._crs, couche.crs(), self._projet)
                for f in couche.getFeatures(QgsFeatureRequest().setFilterRect(vers.transformBoundingBox(rect))):
                    if f.hasGeometry() and (couche.id() != self._couche.id() or f.id() != self._fid):
                        autres.append(self._dans_le_terrain(f.geometry(), couche.crs()))
            voisinage = cr.terrain_voisin(self._mnt, self._geometrie, autres)
        except Exception as e:  # noqa: BLE001 — un voisin illisible ne ferme pas le panneau
            logger.warning(f"Terrain voisin non mesuré ({e})")
            self._dire("erreur", "Le terrain voisin n'a pas pu être mesuré.")
            return
        finally:
            QApplication.restoreOverrideCursor()
        self._fermer_le_voisinage()
        bornes = [g.bounds for g in (self._geometrie, *(p.contour for p in voisinage.places))]
        cx, cy = (min(b[0] for b in bornes) + max(b[2] for b in bornes)) / 2, (min(b[1] for b in bornes) + max(b[3] for b in bornes)) / 2
        demi = 0.54 * max(max(b[2] for b in bornes) - min(b[0] for b in bornes), max(b[3] for b in bornes) - min(b[1] for b in bornes))
        cadre = (cx - demi, cy - demi, cx + demi, cy + demi)
        try:
            image = self._rendre(self._couches_de_la_carte(), QgsRectangle(*cadre), 600, 600)[0]
        except Exception as e:  # noqa: BLE001 — le plan se lit aussi sans la carte
            logger.warning(f"Terrain voisin : carte non rendue ({e})")
            image = None
        self._voisin = TerrainVoisin(self._designer(self._couche, self._fid), voisinage, self._geometrie, cadre, image, self)
        self._voisin.finished.connect(self._effacer_les_voisins)
        self._montrer_les_voisins(voisinage.places)
        self._voisin.show()

    def _fermer_le_voisinage(self) -> None:
        """La fenêtre et ses contours sur la carte ne survivent ni à une autre comparaison, ni au panneau."""
        voisin, self._voisin = self._voisin, None
        try:
            if voisin is not None:
                voisin.close()
                voisin.deleteLater()
        except RuntimeError:                        # déjà détruite avec le panneau
            pass
        self._effacer_les_voisins()

    def _montrer_les_voisins(self, places) -> None:
        """Les emplacements comparés, sur la carte, numérotés comme dans la fenêtre."""
        if self._canevas is None:
            return
        from qgis.core import QgsGeometry, QgsPointXY, QgsWkbTypes
        from qgis.gui import QgsRubberBand

        from .dialogs.terrain_voisin import anneaux
        from .map_tools.lettre_item import LettreDeBout

        for place in places:
            couleur = QColor(120, 120, 120) if place.raison else QColor(20, 20, 20)
            contour = QgsGeometry.fromMultiPolygonXY([[[self._vers_carte(x, y) for x, y in a]] for a in anneaux(place.contour)])
            for teinte, largeur in ((QColor(255, 255, 255, 200), 4), (couleur, 2)):
                bande = QgsRubberBand(self._canevas, QgsWkbTypes.GeometryType.PolygonGeometry)
                vide = QColor(teinte)
                vide.setAlpha(0)
                bande.setFillColor(vide)
                bande.setStrokeColor(teinte)
                bande.setWidth(largeur)
                bande.setLineStyle(Qt.PenStyle.DotLine if place.raison else Qt.PenStyle.SolidLine)
                bande.setToGeometry(contour, None)
                self._voisins_sur_la_carte.append(bande)
            numero = LettreDeBout(self._canevas, str(place.numero))
            numero.couleur, numero.ecart = couleur, 0
            centre = place.contour.centroid
            numero.placer(QgsPointXY(self._vers_carte(centre.x, centre.y)), None)
            self._voisins_sur_la_carte.append(numero)

    def _effacer_les_voisins(self, _resultat=None) -> None:
        elements, self._voisins_sur_la_carte = self._voisins_sur_la_carte, []
        for element in elements:
            try:
                self._canevas.scene().removeItem(element)
            except RuntimeError:                    # carte ou élément détruits côté C++
                pass

    # -- garder une coupe
    def _garder_la_coupe(self) -> None:
        """Écrit le trait de la coupe montrée, ses marques et ses mesures dans la couche « Coupes gardées »."""
        from datetime import date

        from qgis.core import QgsGeometry, QgsPointXY

        profil = self._dessin.profil()
        if profil is None or len(self._trait_montre) < 2 or self._crs is None:
            self._dire("alerte", "Aucune coupe à garder.")
            return
        cible = ce.couche_des_mesures(self._projet, self._dossier, self._crs)
        if cible is None:
            self._dire("erreur", "La couche des coupes gardées n'a pas pu être créée.")
            return
        marques = self._dessin.marques()
        mesures = cr.toutes(profil, self._mnt.resolution, self._volume_de_la_coupe(profil)[0])
        finis = [z for z in profil.altitudes if z == z]
        objet = cs.NOM_TRAIT if self._mode == "trait" else self._designer(self._couche, self._fid)
        valeurs = {"objet": objet, "coupe": self._dessin._export[2], "longueur_m": round(profil.longueur, 1),
                   "denivele_m": round(finis[-1] - finis[0], 2) if finis and not profil.en_ecarts else None,
                   "mesures": f"{mesures} · {self._origine()}" if mesures else "",
                   "marques": cp.texte_des_marques(profil, marques) if marques else "",
                   "note": "", "date": date.today().isoformat()}
        trait = QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in self._trait_montre])
        if ce.ajouter(cible, trait, valeurs) is None:
            self._dire("erreur", "La coupe n'a pas pu être écrite dans la couche des coupes gardées.")
            return
        ou = "du traitement" if self._dossier is not None else "temporaire du projet : enregistrez-la pour la garder"
        self._dire("info", f"Coupe gardée dans la couche « {cs.NOM_COUCHE_MESURES} » ({ou}).")

    # -- comparer
    def _comparer(self, fantome) -> None:
        self._dessin.comparer(fantome)
        self._action_profil_type.setChecked(fantome is not None)

    def _profil_type_choisi(self, oui: bool) -> None:
        if oui:
            self._montrer_le_profil_type()
        else:
            self._comparer(None)
        self._action_profil_type.setChecked(self._dessin.comparaison() is not None)      # refusé : la case le dit

    @staticmethod
    def _nom_de_l_objet(couche, fid) -> str:
        """Le nom d'un objet d'une couche de l'utilisateur : le nom d'affichage de QGIS (demande de l'utilisateur,
        2026-12-23). Vide pour une détection, qui n'a qu'un numéro."""
        if est_couche_de_detections(couche):
            return ""
        from qgis.core import QgsExpression, QgsExpressionContext, QgsExpressionContextUtils

        entite = couche.getFeature(fid)
        contexte = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(couche))
        contexte.setFeature(entite)
        return cs.nom_d_objet(QgsExpression(couche.displayExpression()).evaluate(contexte), fid)

    def _designer(self, couche, fid) -> str:
        """« Tumulus n° 12 », « Sites connus n° 1 (grand tertre) »."""
        nom = self._nom_de_l_objet(couche, fid)
        return f"{couche.name()} n° {fid}" + (f" ({nom})" if nom else "")

    def _titrer(self, texte: str) -> None:
        """La barre de titre : l'objet dont on voit la coupe, à la couleur de sa couche, et ses mesures."""
        objet = "" if self._mode == "trait" or self._fid is None or not self._couche_vivante() else self._designer(self._couche, self._fid)
        self._titre.set_texte("" if texte == objet else texte)      # sans mesure, le nom ne s'écrit pas deux fois
        if self._mode == "trait":
            self.barre_titre.montrer(f"Trait {self._no_trait}" if texte else "", self.palette().color(QPalette.ColorRole.Text))
        elif self._fid is None or not self._couche_vivante():
            self.barre_titre.montrer("", None)
        else:
            self.barre_titre.montrer(f"{self._couche.name()} n° {self._fid}", _couleur_de(self._couche))

    def _ouvrir_l_aide(self) -> None:
        from .dialogs.aide_dialog import ouvrir_aide

        ouvrir_aide(Path(__file__).resolve().parents[2] / "aide", parent=self.window(), cle="coupe")

    def _nom_de_la_coupe(self) -> str:
        """Le nom d'une coupe comparée : « Tumulus n° 12 · Grand axe », « Trait 2 »."""
        coupe = self._dessin._export[2]
        if self._libre and not self._speciale:      # deux coupes libres d'un même objet se distinguent par leur angle
            coupe += f" {self._direction.value()}°"
        nom = f"Trait {self._no_trait}" if self._mode == "trait" else f"{self._designer(self._couche, self._fid)} · {coupe}"
        profil = self._dessin.profil()
        return nom + (f" · bande de {self._bande_m} m" if profil is not None and profil.enveloppe is not None else "")

    def _comparee_affichee(self) -> Optional[int]:
        """Le style de la coupe affichée si elle est dans la comparaison ; ``None`` sinon."""
        if not self._comparees or not self._dessin.a_une_coupe() or (self._mode != "trait" and not self._couche_vivante()):
            return None
        cle = self._identite()
        return next((c.style for c in self._comparees if c.visible and c.cle() == cle), None)

    def _identite(self) -> tuple:
        """Ce qui fait qu'une coupe est la même : l'objet (jamais son nom : une couche se renomme), la sorte de
        coupe, le trait au décimètre, le terrain lu."""
        profil = self._dessin.profil()
        objet = ("trait", self._no_trait) if self._mode == "trait" else (self._couche.id(), self._fid)
        bande = self._bande_m if profil is not None and profil.enveloppe is not None else 0
        return objet, self._dessin._export[2], bande, cmp_.cle("", self._trait_montre)[1], self._terrain.cle if self._terrain is not None else ""

    def _reglage_montre(self) -> cmp_.Reglage:
        """Les réglages du panneau qui donnent la coupe affichée."""
        trait = self._mode == "trait"
        return cmp_.Reglage(self._i_coupe, self._libre, self._speciale, self._position, self._direction.value(), self._longueur.value(),
                            self._bande_m, self._terrain_impose, self._rayon, self._largeur,
                            self._trait if trait else None, self._no_trait if trait else 0)

    def _coupe_montree(self) -> cmp_.Coupe:
        """La coupe affichée, telle que la comparaison la garde."""
        profil = self._dessin.profil()
        return cmp_.Coupe(self._nom_de_la_coupe(), profil, list(self._trait_montre), self._crs, dossier=self._dossier,
                          objet=None if self._mode == "trait" else (self._couche.id(), self._fid),
                          volume=self._volume_de_la_coupe(profil)[0], origine=self._origine() if profil.emprise() else "",
                          resolution=self._mnt.resolution, reglage=self._reglage_montre(), identite=self._identite())

    def _suivre_la_coupe_en_main(self, profil) -> None:
        """Pendant un choix sur la carte, la coupe qu'on vient de prendre suit les réglages du panneau : un autre
        axe, « Libre », un angle (retour de l'utilisateur, 2026-12-23 : la coupe habituelle restait à côté). Le
        choix terminé, régler la coupe affichée ne change plus la comparaison : on y ajoute, par « + Comparer »."""
        if not hasattr(self._outil, "bandeau") or self._mode == "trait":
            self._en_main = None
            return
        affichee = self._comparee_affichee()
        if affichee is not None:                    # elle y est telle quelle ; ou une autre du même objet : on n'en fait pas deux
            self._en_main = affichee
            return
        coupe = next((c for c in self._comparees if c.style == self._en_main), None)
        if coupe is None or coupe.objet != (self._couche.id(), self._fid) or not profil.mesure or len(self._trait_montre) < 2:
            self._en_main = None                    # un autre objet se montre
            return
        coupe.reprendre(self._coupe_montree())
        self._outil.dire(cmp_.compte(len(self._comparees)), cmp_.reglee(coupe.numero, coupe.nom) + cmp_.CONSIGNE)

    def _ajouter_a_la_comparaison(self) -> None:
        profil = self._dessin.profil()
        if profil is None or not profil.mesure or len(self._trait_montre) < 2:
            self._dire("alerte", cmp_.RIEN_A_AJOUTER)
            return
        nouvelle = self._coupe_montree()
        connue = next((c for c in self._comparees if c.cle() == nouvelle.cle()), None)
        if connue is not None:
            connue.visible = True                   # masquée, elle ne suivait plus : ses pieds ont pu changer
            connue.reprendre(nouvelle)
            self._dire("info", cmp_.deja(connue.numero))
            self._poser_la_comparaison()
            return
        style = cmp_.style_libre(self._comparees)
        if style is None:
            self._dire("alerte", cmp_.PLEINE)
            return
        nouvelle.style = style
        self._comparees = sorted([*self._comparees, nouvelle], key=lambda c: c.style)
        self._dire("info", f"Coupe {nouvelle.numero} ajoutée. Montrez-en une autre et ajoutez-la, ou choisissez des objets sur la carte (flèche du bouton)."
                   if len(self._comparees) == 1 else f"Coupe {nouvelle.numero} ajoutée à la comparaison.")
        if profil.sol_d_ensemble:
            self._dire("alerte", f"Coupe {nouvelle.numero} ajoutée." + cmp_.PENTE_D_ENSEMBLE)
        self._tracer()                              # la comparaison, et la ligne d'état (coupes sans nuage)

    def _ajouter_les_coupes(self, rangs) -> int:
        """Ajoute les coupes proposées de rang ``rangs`` de l'objet affiché ; rend le nombre de coupes entrées."""
        avant = len(self._comparees)
        for rang in list(rangs):
            if rang < len(self._segments):
                self._en_main = None                # une coupe de plus, pas la précédente changée
                self._choisir_coupe(rang)
                self._ajouter_a_la_comparaison()
        if not self._segments:
            self._dire("alerte", cmp_.RIEN_A_AJOUTER)
        return len(self._comparees) - avant

    def _ajouter_tout_l_objet(self) -> None:
        """« Ajouter toutes les coupes de l'objet affiché » : la ligne d'état dit combien sont entrées."""
        avant, n = {c.style for c in self._comparees}, len(self._segments)
        self._ajouter_les_coupes(range(n))
        entrees = [c for c in self._comparees if c.style not in avant]
        pleine = cmp_.style_libre(self._comparees) is None
        self._dire("alerte" if pleine and len(entrees) < n else "info",
                   cmp_.PLEINE if pleine and not entrees else
                   cmp_.bilan_des_coupes([self._sans_l_objet(c.nom) for c in entrees], n if pleine else len(entrees), self._designer(self._couche, self._fid))
                   if entrees or not pleine and n else cmp_.RIEN_A_AJOUTER)

    def _sans_l_objet(self, nom: str) -> str:
        return nom.removeprefix(self._designer(self._couche, self._fid) + " · ")

    def _ajouter_un_objet(self, couche, fid: int) -> int:
        """Montre un objet et ajoute ses coupes, selon le choix du menu ; rend le nombre de coupes entrées."""
        self.montrer_entite(couche, fid)
        return self._ajouter_les_coupes(cmp_.rangs_pris(self._prise, len(self._segments), self._lineaire))

    def _compter_la_selection(self) -> None:
        n = self._couche.selectedFeatureCount() if self._mode != "trait" and self._couche_vivante() else 0
        self._action_selection.setText(f"Ajouter les {n} objets sélectionnés" if n > 1 else "Ajouter les objets sélectionnés (sélectionnez-en plusieurs)")
        self._action_selection.setEnabled(n > 1)
        self._action_cet_objet.setEnabled(bool(self._segments))
        self._action_cet_objet.setToolTip("" if self._segments else "Un trait tracé n'a qu'une coupe : « + Comparer » l'ajoute" if self._mode == "trait"
                                          else "Montrez d'abord un objet")

    def _ajouter_la_selection(self) -> None:
        couche = self._couche
        ids = sorted(couche.selectedFeatureIds())
        entres, pleine = 0, False
        for fid in ids:
            pleine = cmp_.style_libre(self._comparees) is None
            if pleine:
                break
            entres += self._ajouter_un_objet(couche, fid) > 0
        pleine = pleine or self._message is not None and self._message[1] == cmp_.PLEINE      # la dernière coupe du dernier objet
        self._dire("info" if entres == len(ids) and not pleine else "alerte", cmp_.bilan_de_la_selection(entres, len(ids), pleine))

    def _choisir_sur_la_carte(self) -> None:
        """Chaque clic sur la carte ajoute une coupe d'un objet, ou la retire si elle est déjà comparée. La coupe
        affichée est la première : elle disparaissait au premier clic, remplacée par l'objet cliqué."""
        if self._canevas is None:
            return
        from .map_tools.objet_tool import ChoisirObjetsMapTool

        self._lacher_l_outil()
        if not self._comparees and self._dessin.a_une_coupe():
            self._ajouter_a_la_comparaison()
        self._outil_precedent = self._canevas.mapTool()
        self._outil = outil = ChoisirObjetsMapTool(
            self._canevas, lambda: couches_de_detections(self._projet) + couches_de_l_utilisateur(self._projet), self._proposition)
        outil.choisi.connect(self._objet_choisi)
        outil.abandonne.connect(self._fin_du_choix)
        outil.quitte.connect(lambda: self._outil_quitte(outil))
        self._canevas.setMapTool(outil)
        self._canevas.setFocus()
        self._bande_comparaison.bouton_carte.setChecked(True)
        self._en_main = self._comparee_affichee()
        self._dire("info", cmp_.CONSIGNE)
        outil.dire(cmp_.compte(len(self._comparees)), cmp_.CONSIGNE)

    def _outil_quitte(self, outil) -> None:
        """L'outil a rendu la carte : par « Terminer », ou parce qu'un autre outil de QGIS a été pris."""
        try:
            if self._outil is outil:                # un autre outil de QGIS : la consigne n'a plus cours
                self._outil = self._outil_precedent = None
                self._dire("info", "")
            self._bande_comparaison.bouton_carte.setChecked(False)
        except RuntimeError:                        # panneau détruit
            pass

    def _fin_du_choix(self) -> None:
        self._lacher_l_outil()
        self._dire("info", f"{len(self._comparees)} coupe{'s' if len(self._comparees) > 1 else ''} dans la comparaison.")

    def _coupes_d_un_objet(self, couche, entite) -> tuple:
        """``(segments, système, linéaire)`` des coupes proposées d'un objet, sans le montrer ; sans terrain, aucune."""
        detections = est_couche_de_detections(couche)
        terrain = (self._terrain_du_dossier(cp.dossier_du_traitement(couche.source())) if detections
                   else self._trouver_terrain(entite.geometry().boundingBox(), couche.crs())[0])
        mnt = self._ouvrir(terrain)[0] if terrain is not None else None
        if mnt is None:
            return [], None, False
        from qgis.core import QgsCoordinateReferenceSystem

        crs = couche.crs() if detections else QgsCoordinateReferenceSystem(terrain.crs)
        geometrie, axe, lineaire = self._forme(couche, self._dans_le_terrain(entite.geometry(), couche.crs(), crs))
        return ([], None, False) if geometrie is None else (self._segments_de(geometrie, axe, mnt), crs, lineaire)

    def _proposition(self, couche, entite) -> cmp_.Proposition:
        """Ce que l'objet survolé peut apporter à la comparaison, et ce qu'elle a déjà de lui."""
        cle = couche.id(), entite.id()
        if cle not in self._coupes_survolees:       # un objet reste longtemps sous le curseur
            try:
                self._coupes_survolees[cle] = (*self._coupes_d_un_objet(couche, entite), self._designer(couche, entite.id()))
            except Exception as e:  # noqa: BLE001 — géométrie dégénérée, hors projection : pas de coupe, et c'est dit
                logger.warning(f"Coupes d'un objet survolé non calculées ({e})")
                self._coupes_survolees[cle] = [], None, False, self._designer(couche, entite.id())
        segments, crs, lineaire, nom = self._coupes_survolees[cle]

        def sur_la_carte(points, systeme) -> tuple:
            return tuple((q.x(), q.y()) for q in (self._point_de_carte(x, y, systeme) for x, y in points))

        prises = {cmp_.cle("", c.points)[1]: c for c in self._comparees if c.objet == cle}
        coupes = []
        for i, segment in enumerate(segments):
            prise = prises.pop(cmp_.cle("", segment)[1], None)
            coupes.append(cmp_.CoupeProposee(i, cp.nom_de_coupe(i, len(segments), lineaire), sur_la_carte(segment, crs), prise.style if prise else None))
        for c in prises.values():                   # une coupe libre, ou glissée le long du tracé
            coupes.append(cmp_.CoupeProposee(None, c.nom.removeprefix(nom + " · "), sur_la_carte(c.points, c.crs), c.style))
        habituelles = () if lineaire and self._prise != "toutes" else tuple(cmp_.rangs_pris(self._prise, len(segments), lineaire))
        return cmp_.Proposition(nom, tuple(coupes), habituelles, cmp_.style_libre(self._comparees) is None)

    def _objet_choisi(self, couche, fid, visee) -> None:
        """Un clic sur la carte : ``visee`` dit les coupes à prendre ou à retirer. L'issue s'écrit aussi sur la carte."""
        niveau, texte = "alerte", cmp_.AUCUN_OBJET
        if couche is not None and visee.refus:
            texte = f"{self._designer(couche, fid)} : {visee.refus[0].lower()}{visee.refus[1:]}."
        elif couche is not None:
            nom, noms = self._designer(couche, fid), " et ".join(c.nom for c in visee.coupes)
            if visee.retire:
                self._retirer_des_comparees({c.style for c in visee.coupes})
                niveau, texte = "info", f"Retiré : {noms} de {nom}."
            else:
                self.montrer_entite(couche, fid)
                avant = {c.style for c in self._comparees}
                if self._ajouter_les_coupes([c.rang for c in visee.coupes]):
                    entrees = [self._sans_l_objet(c.nom) for c in self._comparees if c.style not in avant]
                    niveau, texte = "info", (cmp_.reglee(self._en_main + 1, self._nom_de_la_coupe()).strip()
                                             if len(visee.coupes) == 1 and self._en_main is not None else cmp_.bilan_des_coupes(entrees, len(visee.coupes), nom))
                else:
                    texte = f"{nom} n'a pas pu être ajouté : aucune coupe calculée."
        self._dire(niveau, texte)
        if self._outil is not None:
            self._outil.dire(cmp_.compte(len(self._comparees)), texte + " " + cmp_.CONSIGNE if niveau == "info" else texte)

    def _montrer_une_comparee(self) -> None:
        """La coupe affichée vient d'être retirée ou masquée : sa courbe restait dessinée, en noir (signalé par
        l'utilisateur, 2026-12-23). La dernière coupe visible prend sa place, telle qu'elle a été ajoutée ; si aucune
        ne peut plus se montrer (objets partis), le dessin les garde sans coupe affichée ; s'il ne reste rien, la
        comparaison est finie et la coupe affichée ne change pas."""
        visibles = [c for c in self._comparees if c.visible]
        if visibles and all(self._remontrer(c) for c in reversed(visibles)):
            self._vider("")
            self._dire("alerte", cmp_.VOIR_LE_TABLEAU)

    def _remontrer(self, c) -> str:
        """Remet le panneau comme il était quand la coupe comparée ``c`` a été ajoutée : son objet ou son trait, sa
        sorte (libre, glissée, empilées, en long), sa bande, son terrain, ses pieds. Rend « », ou pourquoi elle ne se
        retrouve pas ; rien ne change si son objet n'existe plus."""
        from qgis.core import QgsFeatureRequest

        r, couche = c.reglage, None
        if c.objet is not None:
            couche = self._projet.mapLayer(c.objet[0])
            if couche is None or next(couche.getFeatures(QgsFeatureRequest(c.objet[1])), None) is None:
                return cmp_.OBJET_PARTI
        self._en_main = None                        # une autre coupe se montre : celle qu'on réglait garde ses réglages
        self._bande_m, self._terrain_impose, self._rayon, self._largeur = r.bande, r.terrain, r.rayon, r.largeur
        for actions, valeur in ((self._actions_bande, r.bande), (self._actions_rayon, int(r.rayon)), (self._actions_largeur, int(r.largeur))):
            for a in actions:
                a.setChecked(a.data() == valeur)
        if couche is None:
            self._trait, self._no_trait, self._mode = r.trait, r.no_trait, "trait"
            self._message = None
            if c.profil.emprise() is not None:
                self._pieds["trait", tuple((round(x, 2), round(y, 2)) for x, y in c.points)] = c.profil.emprise()
            self._lister_couches()
            self._actualiser()
        else:
            self._objet_montre = None               # relu en entier : son terrain, son disque ont pu changer
            self.montrer_entite(couche, c.objet[1])
            self._reprendre_la_vue((r.rang, r.libre, r.speciale, r.position, r.direction, r.longueur, []))
        return "" if self._comparee_affichee() == c.style else cmp_.OBJET_CHANGE

    def _basculer_une_comparee(self, style: int) -> None:
        montree = self._comparee_affichee() == style
        for c in self._comparees:
            if c.style == style:
                c.visible = not c.visible
        self._dire("info", "" if any(c.visible for c in self._comparees) else cmp_.TOUTES_MASQUEES)
        self._poser_la_comparaison()
        if montree:
            self._montrer_une_comparee()

    def _retirer_une_comparee(self, style: int) -> None:
        self._retirer_des_comparees({style})

    def _retirer_des_comparees(self, styles) -> None:
        montree = self._comparee_affichee() in styles
        self._comparees = [c for c in self._comparees if c.style not in styles]
        self._dire("info", "")                      # le message parlait d'une coupe qui n'y est peut-être plus
        self._poser_la_comparaison()
        if montree:
            self._montrer_une_comparee()

    def _vider_la_comparaison(self) -> None:
        self._comparees, self._cale_choisie, self._vue_comparee = [], None, "superposees"
        self._dire("info", "")
        self._poser_la_comparaison()

    def _cale_de_la_comparaison(self, cale: str) -> None:
        self._cale_choisie = cale
        self._poser_la_comparaison()

    def _vue_de_la_comparaison(self, vue: str) -> None:
        self._vue_comparee = vue
        self._poser_la_comparaison()

    def _cale(self) -> str:
        """L'alignement en cours : celui choisi, sinon la structure si toutes les coupes en ont une."""
        if self._cale_choisie is not None:
            return self._cale_choisie
        profils = [c.profil for c in self._comparees if c.visible]
        if self._vue_comparee == "superposees" and self._dessin.a_une_coupe():
            profils.append(self._dessin.profil())
        return cmp_.cale_par_defaut(profils)

    def _poser_la_comparaison(self) -> None:
        """La comparaison telle qu'elle est maintenant : le dessin, la barre, les exports et la carte."""
        try:
            self._regler_le_nuage()
            self._lire_les_nuages_compares()
            courante, cale = self._comparee_affichee(), self._cale()
            self._dessin.comparer_a(self._comparees, courante, cale, self._vue_comparee)
            self._regler_la_pente()
            self._bandeau.designer(None if not self._comparees else ("·", "") if courante is None
                                   else (str(courante + 1), cmp_.COULEURS[courante]))
            if not self._dessin.a_une_coupe():
                self._bandeau.dire(cmp_.VOIR_LE_TABLEAU if self._comparees else "")
            self._action_toutes.setEnabled(bool(self._comparees))
            self._planches_possibles()
            self._suivre_le_tableau()
            # La barre est refaite au retour à la boucle d'événements : le geste vient souvent d'une de ses puces.
            QTimer.singleShot(0, lambda: self._montrer_la_bande(courante, cale))
            if hasattr(self._outil, "bandeau"):     # en plein choix sur la carte : son compte suit, d'où que vienne le geste
                self._outil.dire(cmp_.compte(len(self._comparees)))
            for action in self._exports_comparaison:
                action.setEnabled(any(c.visible for c in self._comparees))
            self._bouton_mesurer.setEnabled(bool(self._comparees) or self._dessin.a_une_coupe())
            self._composer_etat()                   # ce que cette vue ne montre pas
        except RuntimeError:                        # panneau détruit (déchargement de l'extension)
            return
        self._montrer_les_comparees(courante)

    def _lire_les_nuages_compares(self) -> None:
        """Le nuage de chaque coupe comparée visible, aux classes et à la distance choisies pour la coupe montrée.
        Un trait brisé ou des coupes empilées n'en ont pas, comme quand on les montre seuls."""
        classes = cp.classes_du_nuage(self._nuage.currentData()) if self._nuage.isEnabled() else ()
        for c in self._comparees:
            droit = len(c.points) == 2 and not c.profil.en_ecarts
            c.nuage = ([(d, z) for d, z, _couleur in self._points_du_nuage(c.dossier, (c.points[0], c.points[1]), classes)]
                       if classes and droit and c.visible else [])

    def _montrer_la_bande(self, courante, cale: str) -> None:
        try:
            self._bande_comparaison.montrer(self._comparees, courante, cale, self._vue_comparee)
        except RuntimeError:                        # panneau détruit entre-temps
            pass

    def _effacer_les_comparees(self) -> None:
        if self._canevas is not None:
            for _coupe, *elements in self._sur_la_carte:
                for element in elements:
                    try:
                        self._canevas.scene().removeItem(element)
                    except RuntimeError:            # carte ou élément détruits côté C++
                        pass
        self._sur_la_carte = []

    def _point_de_carte(self, x: float, y: float, crs):
        """Un point du système ``crs`` d'une coupe comparée, dans celui de la carte."""
        from qgis.core import QgsCoordinateTransform, QgsPointXY

        point, cible = QgsPointXY(x, y), self._canevas.mapSettings().destinationCrs()
        if crs is not None and crs.isValid() and cible.isValid() and crs != cible:
            point = QgsCoordinateTransform(crs, cible, self._projet).transform(point)
        return point

    def _montrer_les_comparees(self, courante) -> None:
        """Sur la carte : le trait de chaque coupe comparée visible, dans son style, et son numéro au bout A."""
        self._effacer_les_comparees()
        if self._canevas is None or not self._trait_case.isChecked() or not self.isVisible():
            return
        from qgis.core import QgsGeometry, QgsWkbTypes
        from qgis.gui import QgsRubberBand, QgsVertexMarker

        from .map_tools.lettre_item import ECART, LettreDeBout

        for c in self._comparees:
            if not c.visible:
                continue
            try:
                points = [self._point_de_carte(x, y, c.crs) for x, y in c.points]
            except Exception as e:  # noqa: BLE001 — hors du domaine de la projection : la courbe reste
                logger.warning(f"Coupe comparée non dessinée sur la carte ({e})")
                continue
            lisere, bande = (QgsRubberBand(self._canevas, QgsWkbTypes.GeometryType.LineGeometry) for _ in range(2))
            teinte = QColor(c.couleur)
            _crayonner(lisere, bande, teinte)
            for element in (lisere, bande):
                element.setToGeometry(QgsGeometry.fromPolylineXY(points), None)
            numero = LettreDeBout(self._canevas, str(c.numero))
            numero.couleur = teinte
            numero.ecart = ECART * 5 // 2 if c.style == courante else ECART      # au-delà du « A » de la coupe affichée
            numero.placer(points[0], points[1])
            marqueur = QgsVertexMarker(self._canevas)
            marqueur.setIconType(QgsVertexMarker.IconType.ICON_CIRCLE)
            marqueur.setColor(teinte)
            marqueur.setFillColor(QColor(255, 255, 255))
            marqueur.setIconSize(9)
            marqueur.setPenWidth(2)
            marqueur.hide()
            self._sur_la_carte.append((c, lisere, bande, numero, marqueur))

    def _montrer_le_tableau(self) -> None:
        """Une seule fenêtre (signalé par l'utilisateur, 2026-12-23 : chaque clic en ouvrait une autre) : déjà
        ouverte, elle revient devant."""
        from .dialogs.tableau_coupes import TableauCoupes

        if not self._comparees:
            return
        if self._tableau is None:
            self._tableau = TableauCoupes(self)
            self._tableau.montree.connect(self._montrer_la_comparee)
        self._tableau.montrer(self._comparees, self._mesure, self._comparee_affichee())
        self._tableau.setWindowState(self._tableau.windowState() & ~Qt.WindowState.WindowMinimized)
        self._tableau.show()
        self._tableau.raise_()
        self._tableau.activateWindow()

    def _suivre_le_tableau(self) -> None:
        """Le tableau ouvert suit la comparaison, les pieds déplacés et la mesure demandée ; vidée, il se ferme."""
        if self._tableau is None or not self._tableau.isVisible():
            return
        if self._comparees:
            self._tableau.montrer(self._comparees, self._mesure, self._comparee_affichee())
        else:
            self._tableau.close()

    def _montrer_la_comparee(self, style: int) -> None:
        """Affiche une coupe comparée, pour la mesurer ou tirer ses pieds : c'est la coupe affichée qui se règle."""
        c = next((k for k in self._comparees if k.style == style), None)
        if c is None or self._comparee_affichee() == style:
            return
        c.visible = True
        trait, no = self._trait, self._no_trait
        raison = self._remontrer(c)
        if raison:
            self._poser_la_comparaison()            # elle est au moins remontrée parmi les courbes
            self._dire("alerte", cmp_.ne_se_montre_plus(c.numero, raison))
        elif c.objet is None and trait is not None and no != self._no_trait and not any(k.reglage.no_trait == no for k in self._comparees):
            self._dire("info", f"Le trait {no} n'était pas dans la comparaison : il a quitté la carte.")
        self._amener_la_carte(c)

    def _amener_la_carte(self, c) -> None:
        """La carte va au trait de la coupe ``c`` s'il n'y est pas en entier, comme « Suivante » ; sinon elle ne bouge pas."""
        if self._canevas is None:
            return
        try:
            points = [self._point_de_carte(x, y, c.crs) for x, y in c.points]
        except Exception:  # noqa: BLE001 — hors du domaine de la projection : la carte reste où elle est
            return
        if all(self._canevas.extent().contains(q) for q in points):
            return
        from qgis.core import QgsRectangle

        xs, ys, cible = [q.x() for q in points], [q.y() for q in points], self._canevas.mapSettings().destinationCrs()
        self._canevas.setExtent(QgsRectangle(*cm.cadre((min(xs), min(ys), max(xs), max(ys)), en_degres=cible.isValid() and cible.isGeographic())))
        self._canevas.refresh()

    def ecrire_la_comparaison(self, chemin: str, extension: str) -> bool:
        """Écrit les coupes comparées visibles : classeur, tableau CSV, ou traits en GeoPackage."""
        coupes = [c for c in self._comparees if c.visible]
        if not coupes:
            return False
        if extension == "xlsx":
            return cmp_.ecrire_classeur(chemin, coupes, self._cale(), self._mesure)
        if extension == "csv":
            Path(chemin).write_text(cmp_.csv(coupes, self._cale()), encoding="utf-8-sig")
            return True
        return ce.ecrire_les_traits(self._projet, chemin, coupes, self._mesure)

    def _exporter_la_comparaison(self, extension: str) -> None:
        from qgis.core import QgsSettings

        filtre = next(f for e, _l, f in cmp_.FORMATS if e == extension)
        depart = QgsSettings().value(cp.CLE_DOSSIER_EXPORT, "", type=str) or (str(self._dossier) if self._dossier else str(Path.home()))
        chemin, _f = QFileDialog.getSaveFileName(self, "Exporter la comparaison", str(Path(depart) / f"{cmp_.NOM_DE_FICHIER}.{extension}"), filtre)
        if not chemin:
            return
        chemin = cp.avec_extension(chemin, extension)
        try:
            ok = self.ecrire_la_comparaison(chemin, extension)
        except Exception as e:  # noqa: BLE001 — un export raté ne doit pas fermer le panneau
            logger.warning(f"Comparaison non exportée ({e})")
            ok = False
        if ok:
            QgsSettings().setValue(cp.CLE_DOSSIER_EXPORT, str(Path(chemin).parent))
            self._dire("info", f"Comparaison exportée : {Path(chemin).name}" + cmp_.sans_les_masquees(self._comparees))
        else:
            self._dire("erreur", f"La comparaison n'a pas pu être écrite dans {chemin} (fichier ouvert ailleurs ?).")

    def _montrer_le_profil_type(self) -> None:
        """La médiane des coupes des détections validées « oui » de la couche, en comparaison."""
        if self._mode != "detections" or not self._couche_vivante():
            self._dire("alerte", "Le profil type se calcule sur les détections validées « oui » d'une couche de détections.")
            return
        if self._mnt is None:
            self._dire("alerte", "Pour le profil type, montrez d'abord une détection de la couche (« Suivante »).")
            return
        idx = self._couche.fields().indexFromName("validation")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        profils = []
        try:
            for entite in self._couche.getFeatures():
                if idx < 0 or str(entite[idx]) != "oui" or not entite.hasGeometry():
                    continue
                try:
                    emprise = self._dans_le_terrain(entite.geometry(), self._couche.crs())
                    axe = None
                    if self._lineaire:
                        from ..pipeline.cv.formes import axe as _axe

                        axe = _axe(emprise)
                    coupes = rd.coupes_d_une_emprise(emprise, self._mnt.resolution, (self._mnt.origine_x, self._mnt.origine_y), axe=axe)
                    if coupes:
                        profils.append(cp.profil(self._mnt, cp.de_gauche_a_droite(coupes[min(1, len(coupes) - 1) if self._lineaire else 0]), emprise))
                except Exception:  # noqa: BLE001 — une détection illisible ne prive pas des autres
                    continue
                if len(profils) >= cm.PROFIL_TYPE_MAX:
                    break
        finally:
            QApplication.restoreOverrideCursor()
        fantome = cm.profil_type(profils, nom=self._couche.name())
        if fantome is None:
            self._dire("alerte", f"Il faut au moins {cm.PROFIL_TYPE_MIN} détections validées « oui » dans cette couche "
                                 f"pour un profil type ({len(profils)} pour l'instant).")
            return
        self._comparer(fantome)
        self._dire("info", f"Profil type : médiane des coupes de {len(profils)} détections validées « oui ».")

    # -- la carte : sous la coupe, et dans une planche
    def _couches_de_la_carte(self, images_seules: bool = False) -> list:
        from qgis.core import QgsRasterLayer

        if self._canevas is not None:
            couches = list(self._canevas.layers())
        else:
            couches = [n.layer() for n in self._projet.layerTreeRoot().findLayers() if n.isVisible() and n.layer() is not None]
        return [c for c in couches if not images_seules or isinstance(c, QgsRasterLayer)]

    def _rendre(self, couches, rect, largeur: int, hauteur: int, rotation: float = 0.0, crs=None):
        """Une image de la carte (``couches``, dans le système du terrain) et les réglages qui l'ont produite."""
        from qgis.core import Qgis, QgsMapRendererCustomPainterJob, QgsMapSettings

        reglages = QgsMapSettings()
        reglages.setLayers(couches)
        reglages.setDestinationCrs(self._crs if crs is None else crs)
        reglages.setOutputSize(QSize(largeur, hauteur))
        reglages.setBackgroundColor(QColor(255, 255, 255))
        reglages.setFlag(Qgis.MapSettingsFlag.DrawSelection, False)     # chaque objet dans son style, montré compris
        reglages.setExtent(rect)
        reglages.setRotation(rotation)
        image = QImage(QSize(largeur, hauteur), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(QColor(255, 255, 255))
        peintre = QPainter(image)
        travail = QgsMapRendererCustomPainterJob(reglages, peintre)
        travail.start()
        travail.waitForFinished()
        peintre.end()
        return image, reglages

    def _image_sous(self, segment) -> Optional[QImage]:
        """La carte le long du trait, à l'horizontale, A à gauche : exactement la coupe en bande, ou
        :data:`coupe_mesures.CARTE_SANS_BANDE_M` mètres sans bande. Rendue sans déformation, puis ramenée à la
        hauteur fixe :data:`HAUTEUR_IMAGE` (compromis de l'utilisateur, 2026-12-23). Les images affichées seulement (indices, orthophoto), sans les contours."""
        from qgis.core import QgsRectangle

        couches = self._couches_de_la_carte(images_seules=True)
        largeur = self._dessin.largeur_du_trace()
        if not couches or self._crs is None or largeur < 20:
            return None
        (x0, y0), (x1, y1) = segment
        longueur = math.hypot(x1 - x0, y1 - y0)
        if longueur <= 0:
            return None
        terrain = cm.largeur_de_la_carte(self._bande_m)
        px_long, px_haut = cm.taille_de_rendu(longueur, terrain, largeur, HAUTEUR_IMAGE)
        demi_l, demi_h = longueur / 2, terrain / 2
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        try:
            azimut = math.degrees(math.atan2(x1 - x0, y1 - y0))            # depuis le nord, dans le sens horaire
            image, _reglages = self._rendre(couches, QgsRectangle(cx - demi_l, cy - demi_h, cx + demi_l, cy + demi_h),
                                            px_long, px_haut, rotation=90.0 - azimut)
            self._dessin.largeur_de_la_carte = terrain
            return image.scaled(QSize(largeur, HAUTEUR_IMAGE), Qt.AspectRatioMode.IgnoreAspectRatio,
                                Qt.TransformationMode.SmoothTransformation)
        except Exception as e:  # noqa: BLE001 — la coupe reste, sans la carte
            logger.warning(f"Coupe : carte sous le trait non rendue ({e})")
            return None

    def _est_cachee(self) -> bool:
        """La couche de l'objet montré n'est pas affichée sur la carte."""
        return (self._canevas is not None and self._mode != "trait" and self._couche_vivante()
                and self._couche.id() not in {c.id() for c in self._canevas.layers()})

    def _rafraichir_la_carte_sous_la_coupe(self) -> None:
        """Les couches affichées ont changé : la bande de carte sous la coupe est refaite (retour de
        l'utilisateur, 2026-12-19 : « ça ne s'actualise pas si je change de fond »)."""
        if self.isVisible() and self._dessin.a_une_coupe() and self._couche_cachee != self._est_cachee():
            self._tracer()                          # couche cochée ou décochée entre-temps : l'alerte suit, et la bande avec
            return
        if not (self.isVisible() and self._action_image.isChecked() and self._dessin.a_une_coupe()):
            return
        if len(self._trait_montre) == 2 and not self._speciale:
            self._dessin.poser_l_image(self._image_sous((self._trait_montre[0], self._trait_montre[1])))

    def _cadre_de_planche(self, traits=()):
        """Ce que montre l'extrait de carte d'une planche : l'objet, les traits de ses coupes et un peu de ce qui
        les entoure (120 m au moins). Un tracé long n'y est plus noyé dans quatre fois sa taille."""
        from qgis.core import QgsRectangle

        points = [q for trait in traits for q in trait]
        if self._geometrie is not None:
            x0, y0, x1, y1 = self._geometrie.bounds
            points += [(x0, y0), (x1, y1)]
        points = points or list(self._trait_terrain)
        x0, x1 = min(q[0] for q in points), max(q[0] for q in points)
        y0, y1 = min(q[1] for q in points), max(q[1] for q in points)
        demi = max(max(x1 - x0, y1 - y0) * 1.5, 120.0) / 2
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        return QgsRectangle(cx - demi, cy - demi, cx + demi, cy + demi)

    def _image_de_carte(self, traits, cote: int = 640) -> Optional[QImage]:
        """L'extrait de carte d'une planche : l'objet au centre, son contour et les ``traits`` de ses coupes par-dessus."""
        if self._crs is None or (self._geometrie is None and not self._trait_terrain):
            return None
        try:
            image, reglages = self._rendre(self._couches_de_la_carte(), self._cadre_de_planche(traits), cote, cote)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Coupe : extrait de carte non rendu ({e})")
            return None
        vers = reglages.mapToPixel()

        def ecran(x: float, y: float) -> QPointF:
            q = vers.transform(x, y)
            return QPointF(q.x(), q.y())

        p = QPainter(image)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for stylo in (QPen(QColor(255, 255, 255, 220), 4), QPen(QColor(20, 20, 20), 1.6, Qt.PenStyle.DashLine)):
            p.setPen(stylo)
            for trait in traits:
                p.drawPolyline(QPolygonF([ecran(x, y) for x, y in trait]))
        if self._geometrie is not None:
            p.setPen(QPen(_couleur_de(self._couche), 2.4))
            for partie in (self._geometrie.geoms if self._geometrie.geom_type.startswith("Multi") else [self._geometrie]):
                if hasattr(partie, "exterior"):
                    p.drawPolyline(QPolygonF([ecran(x, y) for x, y in partie.exterior.coords]))
        p.end()
        return image

    def _vue_montree(self) -> tuple:
        """Ce que l'utilisateur regarde, à lui rendre après des planches (qui font défiler les coupes)."""
        return (self._i_coupe, self._libre, self._speciale, self._position, self._direction.value(), self._longueur.value(),
                self._dessin.marques())

    def _reprendre_la_vue(self, vue: tuple) -> None:
        if not self._segments:
            return
        i, self._libre, speciale, position, direction, longueur, marques = vue
        for champ, valeur in ((self._direction, direction), (self._longueur, longueur)):
            champ.blockSignals(True)
            champ.setValue(valeur)
            champ.blockSignals(False)
        self._i_coupe, self._position = min(i, len(self._segments) - 1), None
        if not self._lineaire:
            self._i_compacte = self._i_coupe
        if speciale:
            self._position = position
            self._choisir_speciale(speciale)
        else:
            self._choisir_coupe(-1 if self._libre else self._i_coupe)
            if position is not None:
                self._position_changee(round(position * 1000))
        self._dessin._poser_les_marques(marques, dire=False)

    def _carte_de_la_comparaison(self, coupes, cote: int = 640) -> Optional[QImage]:
        """L'extrait de carte qui tient toutes les ``coupes`` comparées, chacune à sa couleur et son numéro au bout A."""
        from qgis.core import QgsCoordinateTransform, QgsPointXY, QgsRectangle

        crs = next((c.crs for c in coupes if c.crs is not None), None)
        if crs is None:
            return None
        try:
            traits = []
            for c in coupes:
                vers_crs = QgsCoordinateTransform(c.crs or crs, crs, self._projet)
                traits.append([vers_crs.transform(QgsPointXY(x, y)) for x, y in c.points])
            xs, ys = [q.x() for t in traits for q in t], [q.y() for t in traits for q in t]
            demi = max(1.3 * max(max(xs) - min(xs), max(ys) - min(ys)), 120.0) / 2
            cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
            image, reglages = self._rendre(self._couches_de_la_carte(), QgsRectangle(cx - demi, cy - demi, cx + demi, cy + demi),
                                           cote, cote, crs=crs)
        except Exception as e:  # noqa: BLE001 — la planche se lit aussi sans la carte
            logger.warning(f"Comparaison : extrait de carte non rendu ({e})")
            return None
        vers, p = reglages.mapToPixel(), QPainter(image)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        lignes = [[QPointF(vers.transform(q).x(), vers.transform(q).y()) for q in t] for t in traits]
        for c, ligne in zip(coupes, lignes):
            for stylo in (QPen(QColor(255, 255, 255, 220), 5), QPen(QColor(c.couleur), 2.6, Qt.PenStyle.DashLine)):
                p.setPen(stylo)
                p.drawPolyline(QPolygonF(ligne))
        police = QFont(self.font())
        police.setBold(True)
        police.setPixelSize(18)
        p.setFont(police)
        poses: list = []
        for c, ligne in zip(coupes, lignes):
            (a, b), rayon = (ligne[0], ligne[1]), 13
            norme = math.hypot(a.x() - b.x(), a.y() - b.y()) or 1.0
            x, y = a.x() + (a.x() - b.x()) / norme * (rayon + 3), a.y() + (a.y() - b.y()) / norme * (rayon + 3)
            while any(math.hypot(x - u, y - v) < 2 * rayon for u, v in poses):      # structures serrées à cette échelle
                x += 2 * rayon
            poses.append((x, y))
            p.setPen(QPen(QColor(c.couleur), 2))
            p.setBrush(QColor(255, 255, 255))
            p.drawEllipse(QPointF(x, y), rayon, rayon)
            p.drawText(QRectF(x - rayon, y - rayon, 2 * rayon, 2 * rayon), int(Qt.AlignmentFlag.AlignCenter), str(c.numero))
        metres, noir, y = cm.barre(2 * demi), QColor(20, 20, 20), cote - 16       # un plan sans échelle ne se cite pas
        long, mot = metres / (2 * demi) * cote, cm.libelle_barre(metres)
        fm = QFontMetrics(police)
        p.fillRect(QRectF(8, y - fm.height() - 6, max(long, fm.horizontalAdvance(mot)) + 16, fm.height() + 16), QColor(255, 255, 255, 215))
        p.setPen(QPen(noir, 3))
        p.drawLine(QPointF(16, y), QPointF(16 + long, y))
        p.drawText(QPointF(16, y - 7), mot)
        p.end()
        return image

    def _page_de_la_comparaison(self):
        """La planche des coupes comparées visibles : la carte, la légende, les mesures, les courbes superposées
        puis côte à côte. Ce qui est affiché dans le panneau n'y change rien."""
        from .planche_coupe import Page

        coupes = [c for c in self._comparees if c.visible]
        t = cmp_.tableau(coupes, self._mesure)
        gardees = [j for j, e in enumerate(t.entetes) if j == 0 or e in cmp_.COLONNES_DE_LA_PLANCHE or j in t.fortes]
        haute = t.entetes.index(cmp_.COLONNES_MESURES[4])
        images = [("La coupe" if len(coupes) < 2 else f"Superposées, a{dict(cmp_.CALES)[self._cale()][1:]}", self._dessin.image_de_la_comparaison("superposees"))]
        if len(coupes) > 1:
            images.append(("Côte à côte", self._dessin.image_de_la_comparaison("cote")))
        absentes = "" if self._pente.isChecked() else cmp_.sans_altitude(coupes).partition(" « Retirer")[0]
        return Page(titre=f"Comparaison de {len(coupes)} coupes" if len(coupes) > 1 else coupes[0].nom, lignes=["", *filter(None, [absentes])],
                    carte=self._carte_de_la_comparaison(coupes), coupes=images,
                    legende=[(c.couleur, str(c.numero), c.nom + (f" ({c.profil.orientation})" if c.profil.orientation else "")) for c in coupes],
                    tableau=([t.entetes[j] for j in gardees], [[ligne[j].replace("-", "−") if j else ligne[j] for j in gardees] for ligne in t.lignes]),
                    grisees=[(i, gardees.index(haute)) for i in t.bruit],
                    note="En gris : une hauteur qui ne sort pas de l'irrégularité du terrain." if t.bruit else "")

    def _page_de_planche(self):
        """La planche de ce qui est montré : son titre, ses lignes, l'extrait de carte et chaque coupe proposée."""
        from .planche_coupe import Page

        objet = cs.NOM_TRAIT if self._mode == "trait" else self._couche.name()
        dessin, coupes, traits, deplaces = self._dessin, [], [], False
        reglee = self._mode != "trait" and bool(self._libre or self._speciale or (self._lineaire and self._position is not None))
        montree, marques = self._i_coupe, dessin.marques()
        combien = 1 if self._mode == "trait" else len(self._segments) + int(reglee)
        hauteur = {1: 380, 2: 320, 3: 215}.get(combien, 160) + (40 if combien > 2 and self._action_image.isChecked() else 0)

        def prendre() -> None:
            nonlocal deplaces
            profil = dessin.profil()
            if profil is None:
                return
            deplaces = deplaces or self._cle_de_la_coupe() in self._pieds
            nom = " · ".join(m for m in (dessin._export[2], profil.orientation) if m)
            coupes.append((" : ".join(m for m in (nom, self._mesures_de_planche(profil)) if m), dessin.image_de_planche(820, hauteur)))
            traits.append(list(self._trait_montre))

        if self._mode == "trait" or reglee:         # celle que l'utilisateur a réglée, telle qu'il la voit
            prendre()
        for i in range(len(self._segments)) if self._mode != "trait" else ():
            self._choisir_coupe(i)
            if i == montree and not reglee:         # et ses marques, si c'est une des coupes proposées
                dessin._poser_les_marques(marques, dire=False)
            prendre()
        centre = None
        if self._geometrie is not None:
            c = self._geometrie.representative_point()
            centre = (c.x, c.y)
        volume = self._volume.texte() if self._volume is not None else ""
        if volume and deplaces:                     # les coupes, elles, sont mesurées aux pieds donnés
            volume += ", pris au contour"
        crs = self._crs.authid() if self._crs is not None else ""
        lignes = cm.lignes_de_planche(objet, self._fid, self._attributs, "", volume, centre, crs)
        if self._mode == "trait":
            lignes += [self._titre.texte(), cm.bouts_du_trait(self._trait_terrain, crs)]
        return Page(titre=lignes[0], lignes=lignes, carte=self._image_de_carte(traits), coupes=coupes)

    def _mesures_de_planche(self, profil) -> str:
        """Ce que le bandeau dirait de cette coupe, et d'où viennent ses pieds."""
        if profil.empilees:
            return cm.constance(profil)
        if profil.en_ecarts:
            return ""
        if profil.emprise() is None:                # un trait sans pieds, un profil en long : ce qui se lit d'un bout à l'autre
            finis = [z for z in profil.altitudes if z == z]
            return f"dénivelé de A à {cm.lettre(len(profil.sommets) - 1) if profil.sommets else 'B'} {_ecart(finis[-1] - finis[0])} m" if finis else ""
        return " · ".join(f"{n} {v or f'— ({raison})'}" for n, v, raison in cr.regrouper(self._releves(profil))) + f" ({self._origine()})"

    def ecrire_des_planches(self, chemin: str, quoi: str = "une") -> int:
        """Écrit dans ``chemin`` la planche de l'objet montré (« une »), celles de toutes les détections validées
        (« oui »), ou celle des coupes comparées (« comparaison ») ; rend le nombre de planches écrites."""
        from .planche_coupe import ecrire

        if quoi == "comparaison":
            try:
                return int(any(c.visible for c in self._comparees) and ecrire(chemin, [self._page_de_la_comparaison()], self.font(), "Archéolog'IA"))
            except Exception as e:  # noqa: BLE001 — une planche ratée ne ferme pas le panneau
                logger.warning(f"Comparaison : planche non écrite ({e})")
                return 0
        toutes_les_oui, pages = quoi == "oui", []
        vue = self._vue_montree()
        choisis = self._couche.selectedFeatureIds() if self._mode == "detections" and self._couche_vivante() else None
        comparees, self._comparees = self._comparees, []        # une planche montre sa structure, sans la comparaison
        self._poser_la_comparaison()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            if not toutes_les_oui:
                if self._dessin.a_une_coupe():
                    pages.append(self._page_de_planche())
            elif self._mode == "detections" and self._couche_vivante():
                idx = self._couche.fields().indexFromName("validation")
                oui = [f.id() for f in self._couche.getFeatures() if idx >= 0 and str(f[idx]) == "oui"]
                self._oui_en_tout = len(oui)
                for fid in oui[:cm.PLANCHES_MAX]:
                    self._couche.selectByIds([fid])
                    self._actualiser()
                    if self._dessin.a_une_coupe():
                        pages.append(self._page_de_planche())
            return len(pages) if pages and ecrire(chemin, pages, self.font(), "Archéolog'IA") else 0
        except Exception as e:  # noqa: BLE001 — une planche ratée ne ferme pas le panneau
            logger.warning(f"Coupe : planche non écrite ({e})")
            return 0
        finally:
            if toutes_les_oui and choisis is not None:
                self._couche.selectByIds(choisis)
                self._actualiser()
            if self._mode != "trait":
                self._reprendre_la_vue(vue)
            self._comparees = comparees
            self._poser_la_comparaison()
            QApplication.restoreOverrideCursor()

    def _exporter_des_planches(self, quoi: str) -> None:
        from qgis.core import QgsSettings

        toutes_les_oui, comparaison = quoi == "oui", quoi == "comparaison"
        if toutes_les_oui and (self._mode != "detections" or not self._couche_vivante()):
            self._dire("alerte", "Les planches en lot portent sur les détections validées « oui » d'une couche de détections.")
            return
        if quoi == "une" and not self._dessin.a_une_coupe():
            self._dire("alerte", "Aucune coupe à mettre en planche.")
            return
        if comparaison:                             # elle se fait aussi sans objet affiché ni couche
            nom = "planche_comparaison.pdf"
        else:
            objet = cs.NOM_TRAIT if self._mode == "trait" else self._couche.name()
            nom = cp.nom_d_export(objet, None if toutes_les_oui else self._fid, "valides_oui" if toutes_les_oui else "", "pdf")
            nom = nom.replace("coupe_", "planche_" if not toutes_les_oui else "planches_", 1)
        depart = QgsSettings().value(cp.CLE_DOSSIER_EXPORT, "", type=str) or (str(self._dossier) if self._dossier else str(Path.home()))
        chemin, _f = QFileDialog.getSaveFileName(self, "Écrire les planches" if toutes_les_oui else "Écrire la planche",
                                                 str(Path(depart) / nom), "Planche PDF (*.pdf)")
        if not chemin:
            return
        chemin = cp.avec_extension(chemin, "pdf")
        ecrites = self.ecrire_des_planches(chemin, quoi)
        if ecrites:
            QgsSettings().setValue(cp.CLE_DOSSIER_EXPORT, str(Path(chemin).parent))
            manquent = self._oui_en_tout - ecrites if toutes_les_oui else 0
            seule = quoi == "une" and any(c.visible for c in self._comparees)
            self._dire("info", f"{ecrites} planche{'s' if ecrites > 1 else ''} écrite{'s' if ecrites > 1 else ''} : {Path(chemin).name}"
                       + (f" (sur {self._oui_en_tout} « oui » : {cm.PLANCHES_MAX} planches au plus par fichier)" if manquent and ecrites == cm.PLANCHES_MAX
                          else f" (sur {self._oui_en_tout} « oui » : pas de coupe possible pour les autres)" if manquent else "")
                       + (" (la structure affichée seule ; les coupes comparées ont leur planche)" if seule else ""))
        else:
            self._dire("erreur", "Aucune planche écrite : pas de détection validée « oui », ou fichier refusé."
                       if toutes_les_oui else f"La planche n'a pas pu être écrite dans {chemin}.")

    def _vers_carte(self, x: float, y: float):
        """Un point du système du terrain, dans celui de la carte."""
        from qgis.core import QgsCoordinateTransform, QgsPointXY, QgsProject

        point = QgsPointXY(x, y)
        try:
            cible = self._canevas.mapSettings().destinationCrs()
            if cible.isValid() and self._crs is not None and self._crs.isValid() and cible != self._crs:
                point = QgsCoordinateTransform(self._crs, cible, QgsProject.instance()).transform(point)
        except Exception:  # noqa: BLE001
            pass
        return point

    def _montrer_trait(self, segment, peigne=None, largeur: float = 0) -> None:
        """Le trait de la coupe montrée, sur la carte. ``peigne`` : les traits des coupes empilées, dessinés à la
        place de ``segment`` ; ``largeur`` : celle d'une coupe en bande, dessinée autour du trait — la carte
        montre ce qui est réellement coupé."""
        if self._canevas is None:
            return
        from qgis.core import QgsGeometry, QgsWkbTypes
        from qgis.gui import QgsRubberBand

        if self._bande is None:
            # Sous le trait : la bande que moyenne une coupe en bande, en voile clair cerné d'un trait fin.
            self._emprise_bande = QgsRubberBand(self._canevas, QgsWkbTypes.GeometryType.PolygonGeometry)
            self._emprise_bande.setFillColor(QColor(255, 255, 255, 70))
            self._emprise_bande.setStrokeColor(QColor(20, 20, 20, 200))
            self._emprise_bande.setWidth(1)
            # « A » et « B » aux bouts du trait : la carte dit quel bout est à gauche de la coupe.
            from .map_tools.lettre_item import LettreDeBout

            self._lettres = [LettreDeBout(self._canevas, "A"), LettreDeBout(self._canevas, "B")]
            # Noir sur liseré blanc, comme sur le relief de la vue 3D : le trait reste lisible sur un indice sombre.
            self._lisere = QgsRubberBand(self._canevas, QgsWkbTypes.GeometryType.LineGeometry)
            self._bande = QgsRubberBand(self._canevas, QgsWkbTypes.GeometryType.LineGeometry)
            _crayonner(self._lisere, self._bande, QColor(20, 20, 20, 220))
        self._emprise_bande.reset(QgsWkbTypes.GeometryType.PolygonGeometry)
        for lettre in self._lettres:
            lettre.placer(None, None)
        if segment is None:
            for bande in (self._lisere, self._bande):
                bande.reset(QgsWkbTypes.GeometryType.LineGeometry)
            self._survol(-1.0)
            return
        coins = cm.contour_de_la_bande((segment[0], segment[1]), largeur) if largeur and len(segment) == 2 and not peigne else []
        if coins:
            self._emprise_bande.setToGeometry(QgsGeometry.fromPolygonXY([[self._vers_carte(x, y) for x, y in coins]]), None)
            self._emprise_bande.setVisible(self._trait_case.isChecked())
        if peigne:
            trait = QgsGeometry.fromMultiPolylineXY([[self._vers_carte(x, y) for x, y in coupe] for coupe in peigne])
        else:
            trait = QgsGeometry.fromPolylineXY([self._vers_carte(x, y) for x, y in segment])
        for bande in (self._lisere, self._bande):
            bande.setVisible(self._trait_case.isChecked())
            bande.setToGeometry(trait, None)
        # A au premier point du trait, B au dernier — pour des coupes empilées, sur la première du peigne (A est
        # alors la gauche du tracé). Les lettres suivent l'entrée « Trait de coupe sur la carte ».
        # Un trait tracé en plusieurs clics nomme chacun de ses points (A, B, C…) ; l'axe d'un profil en long,
        # fait de dizaines de points, seulement ses deux bouts.
        bouts = list(peigne[0]) if peigne else list(segment)
        if len(bouts) > 2 and self._mode != "trait":
            bouts = [bouts[0], bouts[-1]]
        if len(bouts) >= 2 and self._trait_case.isChecked():
            from .map_tools.lettre_item import LettreDeBout

            while len(self._lettres) < len(bouts):
                self._lettres.append(LettreDeBout(self._canevas, ""))
            carte = [self._vers_carte(x, y) for x, y in bouts]
            for rang, point in enumerate(carte):
                # Aux deux bouts : dans le prolongement du trait ; à un point intermédiaire : juste au-dessus.
                autre = carte[1] if rang == 0 else carte[-2] if rang == len(carte) - 1 else None
                self._lettres[rang].placer(point, autre, cm.lettre(rang))

    def _survol(self, distance: float) -> None:
        """Le point survolé sur la coupe se montre sur la carte, et sur le relief de la vue 3D."""
        profil = self._dessin.profil_de_repere()        # sans coupe affichée : celui d'une coupe comparée
        point = None
        if distance >= 0 and self._dessin.profil() is not None and profil.longueur:
            point = profil.point(distance)          # ``None`` pour des coupes empilées : pas un seul point de la carte
        if self._vue3d is not None and point != self._repere_3d:
            self._repere_3d = point
            self._reporter_en_3d()
        if self._canevas is None:
            return
        cale = self._dessin._cale
        for c, *_traits, marqueur in self._sur_la_carte:        # le même endroit, sur chaque coupe comparée
            la = None
            if distance >= 0 and profil is not None:
                la = c.profil.point(distance - cmp_.calage(profil, cale) + cmp_.calage(c.profil, cale)) \
                    if cmp_.valeur_a(c.profil, distance - cmp_.calage(profil, cale) + cmp_.calage(c.profil, cale), True) is not None else None
            if la is None:
                marqueur.hide()
            else:
                marqueur.setCenter(self._point_de_carte(*la, c.crs))
                marqueur.show()
        from qgis.gui import QgsVertexMarker

        if self._marqueur is None:
            self._marqueur = QgsVertexMarker(self._canevas)
            self._marqueur.setIconType(QgsVertexMarker.IconType.ICON_CIRCLE)
            self._marqueur.setColor(QColor(20, 20, 20))
            self._marqueur.setFillColor(QColor(255, 255, 255))
            self._marqueur.setIconSize(11)
            self._marqueur.setPenWidth(2)
        if point is None:
            self._marqueur.hide()
            return
        self._marqueur.setCenter(self._vers_carte(*point))
        self._marqueur.show()

    def afficher(self) -> None:
        """Le panneau redevient visible : il reprend la sélection en cours."""
        self._alleger_la_selection()
        self._ecouter_la_carte(True)
        if self._vue3d is not None:
            self._veille_3d.start()
            self._suivre_la_vue()
        self._lister_couches()
        if self._couche_vivante() or self._mode == "trait":     # un trait se montre aussi sans aucune couche de vecteurs
            self._actualiser()
        self._poser_la_comparaison()
        if self._tableau_range and self._comparees:
            self._tableau.show()
        self._tableau_range = False

    def _ecouter_la_carte(self, oui: bool) -> None:
        """Les touches tapées sur la carte ne sont lues que tant que le panneau est visible."""
        if self._canevas is None or oui == self._ecoute:
            return
        try:
            if oui:
                self._canevas.keyPressed.connect(self._touche_sur_la_carte)
            else:
                self._canevas.keyPressed.disconnect(self._touche_sur_la_carte)
        except (RuntimeError, TypeError):          # carte détruite, ou signal déjà débranché
            pass
        self._ecoute = oui

    def _dessiner_la_selection(self, oui: bool) -> None:
        """QGIS redessine un objet sélectionné d'un trait fin et plein : le pointillé d'un « douteux » disparaissait
        sur la détection même qu'on juge (retour de l'utilisateur, 2026-12-23). Panneau ouvert, l'objet montré
        garde donc son style ; plusieurs objets sélectionnés à la main gardent, eux, de quoi se distinguer."""
        if self._canevas is None or oui == self._selection_dessinee:
            return
        from qgis.core import Qgis, QgsMapSettings

        try:
            reglages = QgsMapSettings(self._canevas.mapSettings())
            reglages.setFlag(Qgis.MapSettingsFlag.DrawSelection, oui)
            self._canevas.setMapSettingsFlags(reglages.flags())
        except RuntimeError:                        # carte détruite côté C++ (fermeture de QGIS)
            return
        self._selection_dessinee = oui

    def _alleger_la_selection(self) -> None:
        """Panneau ouvert, la sélection se dessine en contour seul sur la carte : le jaune plein de QGIS
        cacherait la détection qu'on valide. La couleur de sélection du projet n'est pas touchée."""
        if self._canevas is None:
            return
        actuelle = self._canevas.selectionColor()
        if actuelle.alpha() == 0:
            return
        self._couleur_selection = QColor(actuelle)
        transparente = QColor(actuelle)             # même teinte : un noir transparent égalerait le fond des symboles
        transparente.setAlpha(0)                    # en contour seul, et QGIS effacerait alors aussi le contour
        self._canevas.setSelectionColor(transparente)
        self._canevas.redrawAllLayers()   # jamais refreshAllLayers : il recharge les données et vide la sélection

    def _rendre_la_selection(self) -> None:
        self._dessiner_la_selection(True)
        if self._canevas is None or self._couleur_selection is None:
            return
        try:
            self._canevas.setSelectionColor(self._couleur_selection)
            self._canevas.redrawAllLayers()   # jamais refreshAllLayers : il recharge les données et vide la sélection
        except RuntimeError:                        # carte détruite côté C++ (fermeture de QGIS)
            pass
        self._couleur_selection = None

    def ranger(self) -> None:
        """Le panneau est masqué ou fermé : plus rien sur la carte, nuages et rasters libérés."""
        self._fermer_le_voisinage()
        if self._tableau is not None and self._tableau.isVisible():     # il parle du panneau : il revient avec lui
            self._tableau_range = True
            self._tableau.hide()
        self._rendre_la_selection()
        self._ecouter_la_carte(False)
        if self._outil is not None:
            self._message = None                    # la consigne du geste en cours
        self._lacher_l_outil()
        if self._vue3d is not None:
            self._veille_3d.stop()
        if self._canevas is not None:
            try:
                scene = self._canevas.scene()
                for element in (self._bande, self._lisere, self._emprise_bande, self._marqueur, self._lisere_des_pieds,
                                self._bande_des_pieds, *self._lettres, *self._marques_carte):
                    if element is not None:
                        scene.removeItem(element)
            except Exception:  # noqa: BLE001
                pass
        self._bande = self._lisere = self._emprise_bande = self._marqueur = None
        self._lisere_des_pieds = self._bande_des_pieds = None
        self._lettres, self._marques_carte = [], []
        self._effacer_les_comparees()
        self._nuages.clear()
        self._points_gardes.clear()
        self._dalles_vues.clear()
        self._rasters.clear()
        self._fids_visibles.clear()
        self._verdicts_donnes.clear()


class CoupeDock(QDockWidget):
    """Le panneau ancré dans la fenêtre de QGIS."""

    def __init__(self, iface, parent=None):
        super().__init__(TITRE, parent or iface.mainWindow())
        from qgis.core import QgsProject

        self.setObjectName(NOM_OBJET)
        self.panneau = CoupePanel(QgsProject.instance(), iface.mapCanvas(), self)
        self.setWidget(self.panneau)
        barre = self.panneau.barre_titre
        barre.ancrable(True)
        self.setTitleBarWidget(barre)
        barre.fermer.connect(self.close)
        barre.detacher.connect(lambda: self.setFloating(not self.isFloating()))
        from . import vue_3d

        if vue_3d.disponible():
            self.panneau.brancher_3d(vue_3d.Vue3D(iface))
        self._action = iface.mainWindow().findChild(QAction, NOM_ACTION)
        self.visibilityChanged.connect(self._visibilite)

    def _visibilite(self, visible: bool) -> None:
        if visible:
            self.panneau.afficher()
        else:
            self.panneau.ranger()
        try:
            if self._action is not None:            # la case de la barre d'outils suit le panneau (fermé par sa croix)
                self._action.setChecked(not self.isHidden())
        except RuntimeError:                        # action détruite (déchargement de l'extension)
            self._action = None


_dock: Optional[CoupeDock] = None


def ouvrir(iface) -> CoupeDock:
    """Montre le panneau (créé au premier appel, ancré en bas de la fenêtre de QGIS)."""
    global _dock
    if _dock is None:
        _dock = CoupeDock(iface)
        iface.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, _dock)
    _dock.show()
    _dock.raise_()
    _dock.panneau.commencer()                       # une détection montrée et la carte cadrée, dès le clic
    _dock.panneau._suivante.setFocus()              # Espace, O, P, N marchent dès l'ouverture
    return _dock


def liberer_les_fichiers() -> None:
    """Un traitement va réécrire son dossier de sortie : le panneau et sa vue 3D lâchent les fichiers qu'ils
    tiennent ouverts hors du projet (rasters lus pour la coupe, copies des détections, relief ombré). Ils les
    rouvrent d'eux-mêmes à la prochaine détection montrée."""
    if _dock is None:
        return
    try:
        _dock.panneau._rasters.clear()
        if _dock.panneau._vue3d is not None:
            _dock.panneau._vue3d.liberer()
    except Exception as e:  # noqa: BLE001 — jamais d'erreur au lancement d'un traitement
        logger.warning(f"Coupe : fichiers non libérés avant le traitement ({e})")


def masquer() -> None:
    """La case de la barre d'outils est décochée : le panneau se cache, sans être détruit."""
    if _dock is not None:
        _dock.hide()


def fermer(iface) -> None:
    """Déchargement de l'extension : le panneau quitte la fenêtre de QGIS."""
    global _dock
    if _dock is not None:
        _dock.panneau.ranger()
        _dock.panneau.debrancher()
        if _dock.panneau._vue3d is not None:
            _dock.panneau._vue3d.oublier()
        iface.removeDockWidget(_dock)
        _dock.deleteLater()
        _dock = None
