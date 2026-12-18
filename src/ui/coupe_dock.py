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

import logging
import math
from pathlib import Path
from typing import List, Optional, Tuple

from qgis.PyQt.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, QSizeF, Qt, QTimer, pyqtSignal
from qgis.PyQt.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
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

from ..app.services import coupe as cp
from ..app.services import relief_detections as rd
from ..app.services import vue_3d as v3
from .theme import eclaircir
from .widgets.etiquette_elidee import EtiquetteElidee

logger = logging.getLogger("archeologia_pipeline")

TITRE = "Coupe des détections"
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
    """Dessine un :class:`coupe.Profil` : courbe du terrain, emprise de la détection, ligne de sol, points
    sol du nuage, bande « points sol par m² ». Le survol émet la distance le long du trait (−1 en sortant)."""

    survol = pyqtSignal(float)
    dit = pyqtSignal(str, str)                      # (niveau, texte) pour la ligne d'état : export, marques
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
        self._marques: List[int] = []               # échantillons marqués d'un clic, de A à B
        self.setMouseTracking(True)
        self.setMinimumSize(320, 130)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    # -- données
    def montrer(self, profil: cp.Profil, couleur: QColor, points: Optional[list] = None, bande_absente: str = "") -> None:
        marques = cp.marques_gardees(self._marques, self._profil, profil)   # même coupe redessinée : elles restent
        self._profil, self._couleur, self._points = profil, QColor(couleur), list(points or [])
        self._poser_les_marques(marques, dire=marques != self._marques)
        self._bande_absente, self._message, self._i_survol = bande_absente, "", None
        self.update()
        self.exportable.emit(self.a_une_coupe())

    def retirer_la_pente(self, oui: bool) -> None:
        self._redresse = bool(oui)
        self.update()

    def pente_retiree(self) -> bool:
        return self._redresse and self._profil is not None and self._profil.sol is not None

    def _affiche(self) -> cp.Profil:
        """Ce qui est dessiné : le profil, ou ses écarts à la ligne de sol quand la pente est retirée."""
        return cp.redresse(self._profil) if self._redresse else self._profil

    def _points_affiches(self) -> list:
        pr = self._profil
        if not self.pente_retiree() or not pr.longueur:
            return self._points
        s0, s1 = pr.sol[0], pr.sol[-1]
        return [(d, z - (s0 + (s1 - s0) * d / pr.longueur), c) for d, z, c in self._points]

    def dire(self, message: str) -> None:
        """État vide : un message à la place de la coupe."""
        self._profil, self._points, self._message, self._i_survol = None, [], message, None
        self._marques = []
        self.update()
        self.exportable.emit(False)

    def profil(self) -> Optional[cp.Profil]:
        return self._profil

    def decrire(self, structure: str, fid, coupe: str, entete: str, dossier=None) -> None:
        """Ce qu'un export dira de la coupe : le nom de fichier proposé et la ligne écrite au-dessus."""
        self._export = (structure, fid, coupe, entete, dossier)

    # -- exporter (clic droit)
    def a_une_coupe(self) -> bool:
        return self._profil is not None and self._profil.mesure

    def menu_export(self) -> QMenu:
        """Le menu d'export, le même au clic droit et sous le bouton « Exporter » du panneau."""
        if getattr(self, "_menu_export", None) is None:
            menu = QMenu(self)
            eclaircir(menu)
            for ext, libelle, _filtre in cp.FORMATS_EXPORT:
                menu.addAction(libelle).triggered.connect(lambda _c=False, e=ext: self.exporter(e))
            menu.addSeparator()
            menu.addAction(cp.COPIER_IMAGE).triggered.connect(lambda _c=False: QApplication.clipboard().setPixmap(self.image()))
            self._menu_export = menu
        return self._menu_export

    def contextMenuEvent(self, event):  # noqa: N802 — Qt
        if not self.a_une_coupe():
            return
        menu = QMenu(self)
        eclaircir(menu)
        menu.addActions(self.menu_export().actions())
        if self._marques:
            menu.addSeparator()
            menu.addAction(f"{cp.EFFACER_MARQUES} ({len(self._marques)})").triggered.connect(
                lambda _c=False: self._poser_les_marques([]))
        menu.exec(event.globalPos())

    # -- marques
    def marques(self) -> List[int]:
        return list(self._marques)

    def _poser_les_marques(self, marques: List[int], dire: bool = True) -> None:
        self._marques = list(marques)
        self.update()
        if dire:
            self.dit.emit("info", cp.texte_des_marques(self._profil, self._marques) if self._profil is not None else "")

    def _indice_a(self, x: float) -> Optional[int]:
        """L'échantillon le plus proche de l'abscisse ``x`` du dessin ; ``None`` hors du tracé."""
        zone = self._zone()
        if self._profil is None or not self._profil.mesure or not (zone.left() <= x <= zone.right()):
            return None
        d = (x - zone.left()) / zone.width() * self._profil.longueur
        return min(range(len(self._profil.distances)), key=lambda k: abs(self._profil.distances[k] - d))

    def mousePressEvent(self, event):  # noqa: N802 — Qt
        """Clic gauche : une marque sur l'échantillon visé ; sur une marque (à 6 px près), la retire."""
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)
        x = event.pos().x()
        i = self._indice_a(x)
        if i is None:
            return
        zone, longueur = self._zone(), self._profil.longueur or 1.0
        proche = min(self._marques, key=lambda m: abs(zone.left() + self._profil.distances[m] / longueur * zone.width() - x),
                     default=None)
        if proche is not None and abs(zone.left() + self._profil.distances[proche] / longueur * zone.width() - x) <= 6:
            i = proche
        marques, refus = cp.basculer_marque(self._marques, i)
        if refus:
            self.dit.emit("alerte", refus)
            return
        self._poser_les_marques(marques)

    def _hauteur_entete(self) -> int:
        return QFontMetrics(self.font()).height() + 12 if self._export[3] else 0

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
            p.drawText(QRectF(10, 4, self.width() - 20, haut - 4),
                       int(Qt.AlignmentFlag.AlignLeft) | int(Qt.AlignmentFlag.AlignVCenter), self._export[3])
        survol, self._i_survol = self._i_survol, None
        try:
            self.render(p, QPoint(0, haut), QRegion(), QWidget.RenderFlag.DrawChildren)
        finally:
            self._i_survol = survol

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
            appareil.setTitle(self._export[3] or "Coupe")
        else:
            from qgis.PyQt.QtCore import QMarginsF
            from qgis.PyQt.QtGui import QPageLayout, QPageSize, QPdfWriter

            appareil = QPdfWriter(chemin)
            appareil.setResolution(dpi)
            appareil.setTitle(self._export[3] or "Coupe")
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

        structure, fid, coupe, _entete, dossier = self._export
        filtre = next(f for e, _l, f in cp.FORMATS_EXPORT if e == extension)
        depart = QgsSettings().value(cp.CLE_DOSSIER_EXPORT, "", type=str) or (str(dossier) if dossier else str(Path.home()))
        chemin, _f = QFileDialog.getSaveFileName(self, "Exporter la coupe",
                                                 str(Path(depart) / cp.nom_d_export(structure, fid, coupe, extension)), filtre)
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
            self.dit.emit("info", f"Coupe exportée : {Path(chemin).name}")
        else:
            self.dit.emit("erreur", f"La coupe n'a pas pu être écrite dans {chemin}.")

    # -- géométrie du dessin
    def _zone(self) -> QRectF:
        fm = QFontMetrics(self.font())
        bande = 16 if (self._profil is not None and (self._profil.densite or self._bande_absente)) else 0
        rangee = fm.height() + 6 if self._marques else 0     # la rangée des marques, au-dessus du tracé
        return QRectF(MARGE_AXE, 8 + rangee, max(self.width() - MARGE_AXE - 14, 10),
                      max(self.height() - 8 - rangee - fm.height() - 8 - bande, 10))

    def _echelle(self):
        zone = self._zone()
        bas, haut, exag = cp.exageration(self._affiche(), zone.width(), zone.height())
        points = self._points_affiches()
        if points:                                        # les points du nuage restent dans le cadre
            zs = [z for _d, z, _c in points]
            bas, haut = min(bas, min(zs) - 0.05), max(haut, max(zs) + 0.05)
            exag = (zone.height() / (haut - bas)) / (zone.width() / self._profil.longueur)
        longueur = self._profil.longueur or 1.0
        return (zone, bas, haut, exag,
                lambda d: zone.left() + d / longueur * zone.width(),
                lambda z: zone.bottom() - (z - bas) / (haut - bas) * zone.height())

    # -- dessin
    def paintEvent(self, _event):  # noqa: N802 — Qt
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = self.palette()
        texte, fond = pal.color(QPalette.ColorRole.Text), pal.color(QPalette.ColorRole.Base)
        discret = QColor(texte)
        discret.setAlpha(OPACITE_DISCRET)
        p.fillRect(self.rect(), fond)
        if self._profil is None or not self._profil.mesure:
            p.setPen(discret)
            message = self._message or cp.VIDE_SANS_MNT if self._profil is None else "Le trait de coupe est entièrement sans donnée."
            p.drawText(QRectF(self.rect()).adjusted(16, 8, -16, -8),
                       int(Qt.AlignmentFlag.AlignCenter) | int(Qt.TextFlag.TextWordWrap), message)
            p.end()
            return
        pr = self._affiche()                             # ce qui est dessiné : altitudes, ou écarts au sol
        retiree = self.pente_retiree()
        zone, bas, haut, exag, X, Y = self._echelle()
        fm = QFontMetrics(self.font())

        # Emprise de la détection : une bande dans sa couleur, sur toute la hauteur.
        emprise = pr.emprise()
        if emprise is not None:
            voile = QColor(self._couleur)
            voile.setAlpha(38)
            p.fillRect(QRectF(X(emprise[0]), zone.top(), max(X(emprise[1]) - X(emprise[0]), 1.0), zone.height()), voile)
            p.setPen(texte)                          # dans la couleur du texte : celle de la couche, sur son voile, se lit mal
            if X(emprise[1]) - X(emprise[0]) > fm.horizontalAdvance("détection") + 8:
                p.drawText(QRectF(X(emprise[0]), zone.top() + 1, X(emprise[1]) - X(emprise[0]), fm.height()),
                           int(Qt.AlignmentFlag.AlignHCenter), "détection")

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

        # Le terrain : interrompu sur le sans donnée ; dans l'emprise, la couleur de la structure.
        def tracer(stylo: QPen, dans_emprise: bool) -> None:
            p.setPen(stylo)
            ligne = QPolygonF()
            for i, (d, z) in enumerate(zip(pr.distances, pr.altitudes)):
                garde = z == z and (not dans_emprise or pr.dedans[i])
                if garde:
                    ligne.append(QPointF(X(d), Y(z)))
                elif len(ligne):
                    p.drawPolyline(ligne)
                    ligne = QPolygonF()
            if len(ligne):
                p.drawPolyline(ligne)

        tracer(QPen(texte, 1.4), False)
        if cp.contraste(self._couleur.getRgb(), fond.getRgb()) < cp.CONTRASTE_MINIMAL:
            tracer(QPen(fond, 6.4), True)           # couleur de couche trop proche du fond : un liseré dessous
        tracer(QPen(self._couleur, 2.4), True)

        # « tirets : ligne de sol » : le mode d'emploi est dans le dessin, plus dans la ligne d'état. Au bout
        # droit de la ligne, sur un fond : la courbe passe souvent là.
        largeur = fm.horizontalAdvance(cp.LEGENDE_SOL)
        if pr.sol is not None and zone.width() > 3 * largeur:
            y = Y(pr.sol[-1]) - fm.height() - 3
            if y < zone.top() + fm.height() + 6:    # sous la ligne, plutôt que dans la légende du haut
                y = Y(pr.sol[-1]) + 3
            cadre_sol = QRectF(zone.right() - largeur - 8, y, largeur + 6, fm.height())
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
            voile_fond = QColor(fond)
            voile_fond.setAlpha(204)
            p.fillRect(cadre, voile_fond)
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
        gauche, droite = f"A · {depuis}" if depuis else "A", f"{vers} · B" if vers else "B"
        p.drawText(QRectF(zone.left(), y_axe, zone.width() / 2, fm.height()), int(Qt.AlignmentFlag.AlignLeft), gauche)
        p.drawText(QRectF(zone.center().x(), y_axe, zone.width() / 2, fm.height()), int(Qt.AlignmentFlag.AlignRight), droite)
        milieu = f"{_nombre(pr.longueur, 0)} m · hauteurs × {_nombre(exag, 0) if exag >= 2 else _nombre(exag, 1)}"
        if retiree:
            milieu += " · pente retirée"
        if len({c for _d, _z, c in points}) > 1:    # toutes les classes : la canopée fixe l'échelle, le terrain s'écrase
            milieu += " · échelle du nuage"
        if self._i_survol is not None:
            milieu = self._lecture(self._i_survol)
            p.setPen(texte)
        p.drawText(QRectF(zone.left(), y_axe, zone.width(), fm.height()), int(Qt.AlignmentFlag.AlignHCenter), milieu)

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

        # Marques : un fil, un point sur la courbe, son numéro et sa valeur ; entre deux voisines, la cote.
        if self._marques:
            self._dessiner_les_marques(p, pr, zone, X, Y, fm, texte, fond, retiree)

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
        p.end()

    def _dessiner_les_marques(self, p, pr, zone, X, Y, fm, texte, fond, retiree) -> None:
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
            p.drawLine(QPointF(x, bas_rangee), QPointF(x, zone.bottom()))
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
            etiquette(QRectF(gauche, haut, largeur, fm.height()), valeur)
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
        lecture += f" · altitude {_nombre(z, 2)} m"
        ecart = vrai.ecart_au_sol(i)
        if ecart is not None:
            lecture += f" · {_ecart(ecart)} m par rapport au sol"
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
        if not (zone.left() <= x <= zone.right()):
            self._quitter()
            return
        self.setCursor(Qt.CursorShape.CrossCursor)      # un clic pose une marque
        i = self._indice_a(x)
        if i != self._i_survol:
            self._i_survol = i
            self.update()
            self.survol.emit(self._profil.distances[i])

    def leaveEvent(self, _event):  # noqa: N802 — Qt
        self._quitter()

    def _quitter(self) -> None:
        self.unsetCursor()
        if self._i_survol is not None:
            self._i_survol = None
            self.update()
            self.survol.emit(-1.0)


# ── Le panneau ───────────────────────────────────────────────────────────────────────────────────────


def couches_de_detections(projet) -> list:
    """Les couches de contours de détections d'un traitement du plugin, dans l'ordre de l'arbre : polygones
    sous ``livrable/detections`` — ni axes, ni centres, ni zones de regroupement."""
    from qgis.core import QgsVectorLayer, QgsWkbTypes

    couches = []
    for noeud in projet.layerTreeRoot().findLayers():
        couche = noeud.layer()
        if (isinstance(couche, QgsVectorLayer) and couche.isValid()
                and couche.geometryType() == QgsWkbTypes.GeometryType.PolygonGeometry
                and cp.dossier_du_traitement(couche.source()) is not None and not cp.est_derivee(couche.source())
                and couche.fields().indexFromName("nb_detect") < 0):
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
        self._geometrie = None
        self._rasters: dict = {}                    # dossier du traitement → (MNT, Densité)
        self._nuages: dict = {}                     # dalle → QgsPointCloudLayer (jamais dans le projet)
        self._fids_visibles: dict = {}              # id de couche → identifiants affichés par la légende
        self._verdicts_donnes: dict = {}            # id de couche → identifiants qui ont un verdict
        self._couches_suivies: set = set()          # couches dont le style et les verdicts sont écoutés
        self._bande = None
        self._lisere = None                         # liseré blanc sous le trait de coupe de la carte
        self._marqueur = None
        self._attributs: dict = {}
        self._points_gardes: tuple = (None, [])
        self._plusieurs = False
        self._entite = None
        self._libre = False                         # coupe libre : direction et longueur choisies
        self._vue3d = None                          # ``vue_3d.Vue3D``, branchée par le dock
        self._couleur_selection = None              # couleur de sélection de la carte, rendue quand le panneau se range
        self._repere_3d = None
        self._ecoute = False                        # les touches de la carte sont-elles branchées ?
        self._vue_ouverte = False                   # la rangée de réglages 3D est-elle montrée ?
        self._message = None                        # (niveau, texte) du dernier geste : erreur, alerte ou info
        self._alertes: list = []                    # propres à la détection montrée
        self._faits: list = []
        self._construire()
        if canevas is not None:
            canevas.selectionChanged.connect(self._selection_changee)
        projet.layersAdded.connect(lambda _c: self._lister_couches())
        projet.layersRemoved.connect(lambda _c: self._lister_couches())
        self._lister_couches()

    # -- construction
    def _construire(self) -> None:
        racine = QVBoxLayout(self)
        racine.setContentsMargins(8, 6, 8, 6)
        racine.setSpacing(4)

        haut = QHBoxLayout()
        self._combo = QComboBox()
        self._combo.setToolTip("La couche de détections parcourue par « Précédente » et « Suivante »")
        self._combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self._combo.currentIndexChanged.connect(self._couche_choisie)
        self._combo.activated.connect(self._structure_choisie)
        haut.addWidget(self._combo)
        self._titre = EtiquetteElidee("")           # points de suspension, texte entier en infobulle
        police = QFont(self.font())
        police.setBold(True)
        self._titre.setFont(police)
        self._titre.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        haut.addWidget(self._titre, 1)
        # Les coupes proposées, à droite du titre : deux pour une structure compacte, trois pour un linéaire.
        self._ligne_coupes = QHBoxLayout()
        self._ligne_coupes.setSpacing(2)
        self._groupe_coupes = QButtonGroup(self)
        self._groupe_coupes.setExclusive(True)
        haut.addLayout(self._ligne_coupes)
        self._direction = QSpinBox()
        self._direction.setRange(0, 175)
        self._direction.setSingleStep(5)
        self._direction.setWrapping(True)
        self._direction.setPrefix("direction ")     # les champs de la coupe libre se nomment eux-mêmes
        self._direction.setSuffix(" °")
        self._direction.setValue(90)
        self._direction.setToolTip("Direction de la coupe libre, en degrés depuis le nord : 0 = du nord au sud, 90 = d'ouest en est")
        self._longueur = QSpinBox()
        self._longueur.setRange(*cp.LONGUEURS_LIBRES)
        self._longueur.setSingleStep(10)
        self._longueur.setPrefix("longueur ")
        self._longueur.setSuffix(" m")
        self._longueur.setValue(80)
        self._longueur.setToolTip("Longueur de la coupe libre, centrée sur la détection")
        self._sens_libre = QLabel("")                # « nord → sud » : la direction choisie, en clair
        self._sens_libre.setEnabled(False)
        for champ in (self._direction, self._longueur):
            champ.valueChanged.connect(lambda _v: self._tracer())
        for champ in (self._direction, self._sens_libre, self._longueur):
            champ.setVisible(False)
            haut.addWidget(champ)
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
        haut.addWidget(self._bouton_export)
        racine.addLayout(haut)

        corps = QHBoxLayout()
        corps.setSpacing(10)
        self._dessin = ProfilWidget()
        self._dessin.survol.connect(self._survol)
        self._dessin.dit.connect(self._dire)
        self._bouton_export.setMenu(self._dessin.menu_export())
        self._dessin.exportable.connect(self._bouton_export.setEnabled)
        corps.addWidget(self._dessin, 1)

        gestes = QVBoxLayout()
        gestes.setContentsMargins(0, 0, 0, 0)
        gestes.setSpacing(4)
        entete = QHBoxLayout()
        entete.addWidget(QLabel("Votre verdict : est-ce un vrai objet ?"), 1)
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
        self._verdicts, self._libelles = {}, {}
        for verdict, libelle, touche in zip(cp.VERDICTS, ("Oui", "Peut-être", "Non"), ("O", "P", "N")):
            b = QPushButton(libelle)
            b.setCheckable(True)
            b.setToolTip(f"Écrit « {verdict} » dans le champ « validation » de la détection (touche {touche}) ; "
                         "un second clic, ou la touche Suppr, l'efface")
            b.clicked.connect(lambda _coche=False, v=verdict: self._donner_verdict(v))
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
        self._natures: dict = {}                    # ce que « Autre nature » propose, par couche

        ligne = QHBoxLayout()
        ligne.setSpacing(2)
        self._precedente = QPushButton("◀ Précédente")
        self._precedente.setToolTip("Revient à la détection précédente de la couche (touche Maj+Espace, ou Maj+Entrée)")
        self._precedente.clicked.connect(lambda: self._aller(-1))
        self._raccourci("Shift+Space", self._precedente.click)
        self._suivante = QPushButton("Suivante ▶")
        self._suivante.setToolTip("Sélectionne la détection suivante de la couche et cadre la carte sur elle "
                                  "(touche Espace ; Entrée, aussi depuis la carte)")
        self._suivante.clicked.connect(lambda: self._aller(1))
        self._raccourci("Space", self._suivante.click)
        for touche in ("Return", "Enter"):          # les mêmes touches que depuis la carte
            self._raccourci(touche, self._suivante.click)
            self._raccourci(f"Shift+{touche}", self._precedente.click)
        ligne.addWidget(self._precedente)
        ligne.addWidget(self._suivante)
        gestes.addLayout(ligne)
        self._rang = QLabel("")
        self._rang.setAlignment(Qt.AlignmentFlag.AlignCenter)
        gestes.addWidget(self._rang)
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
        conteneur = QWidget()
        conteneur.setLayout(gestes)
        conteneur.setFixedWidth(LARGEUR_GESTES)
        corps.addWidget(conteneur)
        racine.addLayout(corps, 1)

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
        self._trait_case = QCheckBox("Trait de coupe")
        self._trait_case.setChecked(True)
        self._trait_case.setToolTip("Montre le trait de coupe sur la carte et sur le relief de la vue 3D ; "
                                    "à décocher s'il gêne la lecture de la détection")
        self._trait_case.toggled.connect(self._trait_change)
        bas.addWidget(self._trait_case)
        self._nuage = QComboBox()
        for cle, libelle in cp.NUAGES:
            self._nuage.addItem(libelle, cle)
        self._nuage.currentIndexChanged.connect(lambda _i: self._tracer())
        bas.addWidget(self._nuage)
        self._etat = EtiquetteElidee("")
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
        proposes = self._vue3d.habillages(self._couche if self._couche_vivante() else None)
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

    def _refus_3d(self) -> Optional[str]:
        """Pourquoi « Voir le relief en 3D » ne peut rien faire ; ``None`` s'il le peut."""
        if not self._couche_vivante() or self._fid is None or self._entite is None:
            return v3.SANS_DETECTION
        return self._vue3d.possible(self._couche) if self._vue3d is not None else None

    def _voir_3d(self) -> None:
        if self._vue3d is None or self._refus_3d() is not None:
            return
        self._message = None
        self._remplir_habillages()
        # Vue déjà ouverte : le même bouton recadre (détection au centre, trois quarts, nord en haut).
        message = self._vue3d.montrer(self._couche, self._entite, recadrer=self._vue3d.ouverte())
        if message:
            self._dire("erreur" if message == v3.ECHEC else "alerte", message)
            return
        self._suivre_la_vue()
        self._regler_3d()
        self._tracer_3d()

    def _tracer_3d(self, repere=None) -> None:
        """Le trait de coupe (et le point survolé) reporté sur le relief de la vue 3D, si elle est ouverte."""
        if self._vue3d is not None and self._vue3d.ouverte():
            self._vue3d.tracer(self._segment() if self._geometrie is not None else None, repere)

    def _trait_change(self, _oui: bool) -> None:
        """La case « Trait de coupe » : le trait quitte ou retrouve la carte et la vue 3D ; la coupe reste."""
        if self._bande is not None:
            self._bande.setVisible(self._trait_case.isChecked())
            self._lisere.setVisible(self._trait_case.isChecked())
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
        niveau, texte = cp.ligne_d_etat(self._message, self._alertes, self._faits)
        couleur = self.palette().color(QPalette.ColorRole.Text)
        self._etat.setStyleSheet(
            f"color: rgba({couleur.red()}, {couleur.green()}, {couleur.blue()}, {170 if niveau == 'info' else 255});"
            + (" font-weight: bold;" if niveau == "erreur" else ""))
        self._etat.set_texte(texte)

    def _pente_changee(self, oui: bool) -> None:
        self._dessin.retirer_la_pente(oui)
        self._tracer()

    @staticmethod
    def _reglage(cle: str, defaut: bool) -> bool:
        """Un choix du panneau gardé d'une session de QGIS à l'autre."""
        from qgis.core import QgsSettings

        return bool(QgsSettings().value(cle, defaut, type=bool))

    @staticmethod
    def _garder(cle: str, valeur: bool) -> None:
        from qgis.core import QgsSettings

        QgsSettings().setValue(cle, bool(valeur))

    def _raccourci(self, touche: str, action, repete: bool = False):
        raccourci = QShortcut(QKeySequence(touche), self)
        raccourci.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        raccourci.setAutoRepeat(repete)             # une touche maintenue n'écrit pas en boucle
        raccourci.activated.connect(action)
        return raccourci

    # -- couches
    def _lister_couches(self) -> None:
        couches = couches_de_detections(self._projet)
        courante = self._couche.id() if self._couche_vivante() else None
        self._combo.blockSignals(True)
        self._combo.clear()
        for c in couches:
            self._combo.addItem(c.name(), c.id())
        if courante is not None and self._combo.findData(courante) >= 0:
            self._combo.setCurrentIndex(self._combo.findData(courante))
        self._combo.blockSignals(False)
        self._combo.setVisible(bool(couches))
        if not couches:
            self._couche, self._fid = None, None
            self._vider(cp.VIDE_AUCUNE_COUCHE)
        elif courante is None or self._combo.findData(courante) < 0:
            self._couche_choisie(self._combo.currentIndex())

    def _couche_vivante(self) -> bool:
        try:
            return self._couche is not None and self._couche.isValid()
        except RuntimeError:                        # couche détruite côté C++
            self._couche = None
            return False

    def _couche_choisie(self, i: int) -> None:
        couche = self._projet.mapLayer(self._combo.itemData(i)) if i >= 0 else None
        if couche is None:
            return
        self._couche = couche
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
        et la carte s'y cadre de la même façon."""
        if not self._couche_vivante():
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
        """La sélection a changé sur la carte : la coupe la suit (une couche de détections seulement)."""
        if not self.isVisible():
            return
        i = self._combo.findData(couche.id()) if couche is not None else -1
        if i < 0:
            if couche is not None and cp.est_derivee(couche.source()) and couche.selectedFeatureCount():
                self._vider(cp.VIDE_DERIVEE)
            return
        if couche.selectedFeatureCount() == 0 and couche is not self._couche:
            return
        self._couche = couche
        self._combo.blockSignals(True)
        self._combo.setCurrentIndex(i)
        self._combo.blockSignals(False)
        self._actualiser()

    # -- la détection montrée
    def montrer_entite(self, couche, fid: int) -> None:
        """Sélectionne ``fid`` dans ``couche`` et montre sa coupe (appel direct, sans canevas)."""
        self._couche = couche
        i = self._combo.findData(couche.id())
        if i >= 0:
            self._combo.blockSignals(True)
            self._combo.setCurrentIndex(i)
            self._combo.blockSignals(False)
        couche.selectByIds([fid])
        if self._canevas is None:
            self._actualiser()

    def _vider(self, message: str) -> None:
        self._fid, self._geometrie, self._segments, self._attributs, self._entite = None, None, [], {}, None
        self._titre.set_texte("")
        self._alertes, self._faits = [], []
        self._composer_etat()
        self._dessin.setToolTip("")
        self._dessin.dire(message)
        self._poser_boutons_de_coupe(False)
        self._activer_gestes()
        self._montrer_trait(None)

    def _actualiser(self) -> None:
        """Lit la sélection de la couche courante et montre la coupe de sa première détection."""
        if not self._couche_vivante():
            self._vider(cp.VIDE_AUCUNE_COUCHE)
            return
        self._remplir_habillages()
        ids = sorted(self._couche.selectedFeatureIds())
        if not ids:
            self._vider(cp.VIDE_SELECTION)
            return
        from qgis.core import QgsFeatureRequest

        entite = next(self._couche.getFeatures(QgsFeatureRequest(ids[0])), None)
        if entite is None or entite.geometry() is None or entite.geometry().isEmpty():
            self._vider(cp.VIDE_SELECTION)
            return
        dossier = cp.dossier_du_traitement(self._couche.source())
        mnt, _densite = self._rasters_de(dossier)
        if mnt is None:
            self._vider(cp.VIDE_SANS_MNT)                # pas de coupe, mais le verdict et la navigation restent
            self._fid, self._entite = ids[0], entite
            self._attributs = self._attributs_de(entite, False, None)
            self._activer_gestes()
            return
        from shapely import wkb

        self._fid = ids[0]
        self._entite = entite
        self._plusieurs = len(ids) > 1
        self._geometrie = wkb.loads(bytes(entite.geometry().asWkb()))
        lineaire = self._est_lineaire()
        axe = None
        if lineaire:
            try:
                from ..pipeline.cv.formes import axe as _axe

                axe = _axe(self._geometrie)
            except Exception:  # noqa: BLE001 — géométrie dégénérée : coupes d'une structure compacte
                axe, lineaire = None, False
        self._segments = [cp.de_gauche_a_droite(s) for s in rd.coupes_d_une_emprise(
            self._geometrie, mnt.resolution, (mnt.origine_x, mnt.origine_y), axe=axe)]
        self._i_coupe = min(self._i_coupe, max(len(self._segments) - 1, 0)) if not lineaire else min(1, len(self._segments) - 1)
        self._attributs = self._attributs_de(entite, lineaire, axe)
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
        self._titre.set_texte(cp.titre("", self._attributs, sol_d_abord=True))
        self._activer_gestes()
        if self._vue3d is not None and self._vue3d.ouverte():      # la vue 3D suit la détection
            self._vue3d.montrer(self._couche, entite)
        self._tracer()

    def _est_lineaire(self) -> bool:
        from ..app.services import contexte_gpkg
        from ..app.services.contexte_moderne import est_lineaire

        source = self._couche.source()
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
        """Les attributs de la détection ; pour un traitement antérieur à la mesure du relief, ses champs sont
        calculés à la volée par la même fonction (jamais écrits ici)."""
        champs = self._couche.fields()
        attributs = {}
        for nom in ("fiabilite", "validation", cp.CHAMP_RAISON, cp.CHAMP_NATURE, cp.CHAMP_NOTE, *rd.CHAMPS):
            if champs.indexFromName(nom) >= 0:
                v = entite[nom]
                attributs[nom] = None if v is None or str(v) == "NULL" else v
        if champs.indexFromName("relief_m") < 0:
            mnt, densite = self._rasters_de(cp.dossier_du_traitement(self._couche.source()))
            try:
                m = rd.mesurer(self._geometrie, lineaire, mnt, densite, (lambda _g: axe) if axe is not None else None)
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
            b.setChecked(i == self._i_coupe)
            b.clicked.connect(lambda _coche=False, k=i: self._choisir_coupe(k))
            self._groupe_coupes.addButton(b, i)
            self._ligne_coupes.addWidget(b)
        if self._segments:
            b = QPushButton("Libre")
            b.setCheckable(True)
            b.setToolTip("Une coupe centrée sur la détection, dans la direction et de la longueur de votre choix (touche L)")
            b.clicked.connect(lambda _coche=False: self._choisir_coupe(-1))
            self._groupe_coupes.addButton(b, len(self._segments))
            self._ligne_coupes.addWidget(b)
            if self._libre:
                b.setChecked(True)
        for champ in (self._direction, self._sens_libre, self._longueur):
            champ.setVisible(self._libre and bool(self._segments))

    def _coupe_au_clavier(self, i: int) -> None:
        if self._segments and i < len(self._segments):
            self._choisir_coupe(i)

    def _choisir_coupe(self, i: int) -> None:
        """``i`` : une des coupes proposées ; −1 : la coupe libre, qui part de la coupe affichée."""
        if i < 0 and not self._libre:
            (x0, y0), (x1, y1) = self._segments[self._i_coupe]
            for champ, valeur in ((self._direction, round(math.degrees(math.atan2(x1 - x0, y1 - y0)) % 180 / 5) * 5 % 180),
                                  (self._longueur, round(math.hypot(x1 - x0, y1 - y0) / 10) * 10)):
                champ.blockSignals(True)
                champ.setValue(int(valeur))
                champ.blockSignals(False)
        self._libre = i < 0
        self._message = None
        if i >= 0:
            self._i_coupe = i
        bouton = self._groupe_coupes.button(len(self._segments) if i < 0 else i)
        if bouton is not None:                      # appelé sans clic (touche, script) : le bouton suit
            bouton.setChecked(True)
        for champ in (self._direction, self._sens_libre, self._longueur):
            champ.setVisible(self._libre)
        self._tracer()

    def _segment(self):
        """Le trait de coupe affiché : une des coupes proposées, ou la coupe libre."""
        if not self._libre:
            return self._segments[self._i_coupe]
        mnt, _d = self._rasters_de(cp.dossier_du_traitement(self._couche.source()))
        c = self._geometrie.centroid
        if not self._geometrie.contains(c):
            c = self._geometrie.representative_point()
        return cp.coupe_libre((c.x, c.y), self._direction.value(), self._longueur.value(), mnt.resolution,
                              (mnt.origine_x, mnt.origine_y))

    def _tracer(self) -> None:
        if self._geometrie is None or not self._segments or not self._couche_vivante():
            return
        dossier = cp.dossier_du_traitement(self._couche.source())
        mnt, densite = self._rasters_de(dossier)
        segment = self._segment()
        try:
            profil = cp.profil(mnt, segment, self._geometrie, densite)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Coupe non calculée ({e})")
            self._dessin.dire("La coupe n'a pas pu être calculée.")
            return
        classes = cp.classes_du_nuage(self._nuage.currentData()) if self._nuage.isEnabled() else ()
        points = self._points_du_nuage(dossier, segment, classes) if classes else []
        self._dessin.montrer(profil, _couleur_de(self._couche), points, "" if densite is not None else cp.DENSITE_ABSENTE)
        coupe = "Libre" if self._libre else cp.nom_de_coupe(self._i_coupe, len(self._segments), self._est_lineaire())
        self._dessin.decrire(self._couche.name(), self._fid, coupe,
                             cp.entete_d_export(" · ".join(m for m in (self._couche.name(), self._titre.texte()) if m),
                                                coupe, profil.orientation), dossier)
        self._montrer_trait(segment)
        self._sens_libre.setText(profil.orientation)
        self._tracer_3d()
        # La ligne d'état : les alertes de cette détection, puis ses faits. Le mode d'emploi (« tirets : ligne
        # de sol ») est dans le dessin et dans son infobulle.
        alertes, faits, aide = [], [], []
        if cp.sol_en_partie_interpole(self._attributs):
            alertes.append("Relief en partie interpolé : le sol n'a été touché que sur une part de la détection.")
        if profil.partie_sans_donnee:
            alertes.append(cp.PARTIE_SANS_DONNEE)
        if self._plusieurs:
            alertes.append(cp.VIDE_PLUSIEURS)
        if profil.sol is None:
            alertes.append("Pas de ligne de sol : trop peu de terrain mesuré de part et d'autre de la détection.")
        else:
            aide.append(cp.AIDE_PENTE_RETIREE if self._dessin.pente_retiree() else cp.AIDE_ALTITUDES)
        resume = cp.resume_densite(profil)
        if resume:
            faits.append(resume[:1].upper() + resume[1:])
        if points:
            faits.append(f"{len(points)} points du nuage à moins d'un mètre du trait")   # légende : dans le dessin
        if profil.densite:
            aide.append(cp.AIDE_BANDE)
        self._alertes, self._faits = alertes, faits
        self._composer_etat()
        aide.append(cp.AIDE_MARQUES)
        aide.append(cp.AIDE_EXPORT)
        self._dessin.setToolTip("\n".join(aide))

    # -- nuage de points
    def _points_du_nuage(self, dossier, segment, classes) -> list:
        """Les points du nuage à moins d'un mètre du trait, pour chaque classe demandée : ``(distance depuis A,
        altitude, couleur)``. Le nuage est ouvert hors du projet (jamais dans l'arbre des couches) et gardé
        pour la coupe suivante ; le résultat aussi, tant que le trait ne change pas."""
        (x0, y0), (x1, y1) = segment
        dalle = cp.dalle_du_nuage(dossier, (x0 + x1) / 2, (y0 + y1) / 2)
        if dalle is None:
            return []
        cle = (str(dalle), segment, tuple(c[0] for c in classes))
        if self._points_gardes[0] == cle:
            return self._points_gardes[1]
        from qgis.core import QgsLineString, QgsPoint, QgsPointCloudLayer, QgsProfileRequest

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        points: list = []
        try:
            nuage = self._nuages.get(str(dalle))
            if nuage is None:
                nuage = QgsPointCloudLayer(str(dalle), "nuage", "copc")
                if not nuage.isValid():
                    return []
                self._nuages[str(dalle)] = nuage
            longueur = math.hypot(x1 - x0, y1 - y0) or 1.0
            ux, uy = (x1 - x0) / longueur, (y1 - y0) / longueur
            for code, _nom, couleur in reversed(classes):          # le sol en dernier : dessiné par-dessus
                nuage.setSubsetString(f"Classification = {code}")
                demande = QgsProfileRequest(QgsLineString([QgsPoint(x0, y0), QgsPoint(x1, y1)]))
                demande.setCrs(nuage.crs())
                demande.setTolerance(1.0)
                generateur = nuage.createProfileGenerator(demande)
                if generateur is None or not generateur.generateProfile():
                    continue
                points.extend(((pt.x() - x0) * ux + (pt.y() - y0) * uy, pt.z(), couleur)
                              for pt in generateur.takeResults().sampledPoints())
            self._points_gardes = (cle, points)
            return points
        except Exception as e:  # noqa: BLE001 — la coupe reste, sans les points
            logger.warning(f"Points du nuage non lus ({e})")
            return points
        finally:
            QApplication.restoreOverrideCursor()

    def _etat_du_nuage(self) -> Tuple[bool, str]:
        if self._geometrie is None or not self._couche_vivante():
            return False, ""
        dossier = cp.dossier_du_traitement(self._couche.source())
        c = self._geometrie.representative_point()
        if cp.dalle_du_nuage(dossier, c.x, c.y) is not None:
            return True, ("Montre sur la coupe les points du nuage LiDAR à moins d'un mètre du trait : ceux classés "
                          "« sol », ou toutes les classes (végétation basse, moyenne, haute, non classé)")
        return False, cp.NUAGE_ABSENT

    # -- gestes
    def _activer_gestes(self) -> None:
        couche = self._couche if self._couche_vivante() else None
        a_un_champ = couche is not None and couche.fields().indexFromName("validation") >= 0
        valeur = str(self._attributs.get("validation") or "")
        for verdict, b in self._verdicts.items():
            donne = self._fid is not None and valeur == verdict
            b.setEnabled(a_un_champ and self._fid is not None)
            b.setChecked(donne)
            b.setText(("✓ " if donne else "") + self._libelles[verdict])   # la coche et la graisse, pas une couleur
            police = QFont(b.font())
            police.setBold(donne)
            b.setFont(police)
        self._poser_les_complements(couche, a_un_champ and self._fid is not None, valeur)
        self._precedente.setEnabled(couche is not None)
        self._suivante.setEnabled(couche is not None)
        possible, infobulle = self._etat_du_nuage()
        self._nuage.setEnabled(possible)
        self._nuage.setToolTip(infobulle)
        # Ce qui ne peut rien faire est grisé : les deux cases sans coupe, la vue 3D sans détection ou sans MNT.
        coupe_montree = self._geometrie is not None and bool(self._segments)
        self._pente.setEnabled(coupe_montree)
        self._trait_case.setEnabled(coupe_montree)
        refus = self._refus_3d()
        self._bouton_3d.setEnabled(refus is None)
        self._bouton_3d.setToolTip(refus or self._infobulle_3d)
        self._rang.setText(self._texte_du_rang())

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
        if not self._couche_vivante():
            return ""
        fids = self._fids_de(self._couche)
        if not fids:
            return "aucune détection affichée"
        donnes = self._verdicts_donnes.get(self._couche.id())
        reste = "" if donnes is None else f" · {len(donnes.intersection(fids))} avec verdict"
        if self._fid in fids:
            return f"{fids.index(self._fid) + 1} sur {len(fids)} affichées{reste}"
        return f"{len(fids)} détection{'s' if len(fids) > 1 else ''} affichée{'s' if len(fids) > 1 else ''}{reste}"

    @staticmethod
    def _a_un_verdict(valeur) -> bool:
        return valeur is not None and str(valeur) not in ("", "NULL")

    def _valeur_changee(self, cle: str, fid: int, idx: int, valeur) -> None:
        """Un attribut a changé (verdict du panneau, du formulaire, de la table) : le compte suit."""
        couche = self._projet.mapLayer(cle)
        donnes = self._verdicts_donnes.get(cle)
        if couche is None or donnes is None or idx != couche.fields().indexFromName("validation"):
            return
        (donnes.add if self._a_un_verdict(valeur) else donnes.discard)(fid)
        if couche is self._couche:
            self._rang.setText(self._texte_du_rang())

    def _fids_de(self, couche) -> list:
        """Les détections que la légende affiche (niveaux cochés), dans l'ordre de leur identifiant : on
        parcourt ce qu'on voit. Gardé en mémoire jusqu'au prochain changement de style de la couche."""
        cle = couche.id()
        if cle not in self._fids_visibles:
            from qgis.core import QgsExpressionContext, QgsExpressionContextUtils, QgsRenderContext

            contexte = QgsRenderContext()
            contexte.setExpressionContext(QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(couche)))
            rendu = couche.renderer().clone()
            idx = couche.fields().indexFromName("validation")
            fids, donnes = [], set()
            try:
                rendu.startRender(contexte, couche.fields())
                for f in couche.getFeatures():
                    contexte.expressionContext().setFeature(f)
                    if rendu.willRenderFeature(f, contexte):
                        fids.append(f.id())
                    if idx >= 0 and self._a_un_verdict(f[idx]):
                        donnes.add(f.id())
                rendu.stopRender(contexte)
            except Exception:  # noqa: BLE001 — repli : toutes
                fids = [f.id() for f in couche.getFeatures()]
            self._fids_visibles[cle] = sorted(fids)
            if idx >= 0:                            # « 12 avec verdict » : compté ici, tenu à jour ensuite
                self._verdicts_donnes[cle] = donnes
            if cle not in self._couches_suivies:
                self._couches_suivies.add(cle)
                try:
                    couche.rendererChanged.connect(lambda cle=cle: self._fids_visibles.pop(cle, None))
                    couche.attributeValueChanged.connect(
                        lambda fid, i, valeur, cle=cle: self._valeur_changee(cle, fid, i, valeur))
                except Exception:  # noqa: BLE001
                    pass
        return self._fids_visibles[cle]

    def _aller(self, sens: int) -> None:
        if not self._couche_vivante():
            return
        couche = self._couche
        self._message = None                        # un nouveau geste : le message du précédent s'en va
        fids = self._fids_de(couche)
        if not fids:
            self._dire("alerte", cp.VIDE_RIEN_D_AFFICHE)
            return
        idx = couche.fields().indexFromName("validation")
        courant = self._fid
        for _tour in range(len(fids) + 1):          # au bout de la couche, on reprend au début (ou à la fin)
            courant = cp.suivante(fids, courant, sens, boucle=True)
            if _tour == len(fids):                  # un tour complet : toutes ont déjà un verdict
                self._dire("info", "Plus de détection à valider dans cette couche.")
                return
            if not (self._passer.isChecked() and idx >= 0):
                break
            from qgis.core import QgsFeatureRequest

            f = next(couche.getFeatures(QgsFeatureRequest(courant)), None)
            v = f[idx] if f is not None else None
            if v is None or str(v) in ("", "NULL"):
                break
        couche.selectByIds([courant])
        if self._canevas is not None:
            self._cadrer(couche, courant)
        else:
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
            elif touche in _TOUCHES_ENTREE:
                self._aller(-1 if evenement.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1)
        except Exception as e:  # noqa: BLE001 — une touche ne doit jamais faire tomber la carte
            logger.warning(f"Coupe : touche de la carte ignorée ({e})")

    def _cadrer(self, couche, fid: int) -> None:
        """Cadre la carte sur la détection : son emprise au centre, quatre fois sa taille (120 m au moins)."""
        from qgis.core import QgsCoordinateTransform, QgsFeatureRequest, QgsProject, QgsRectangle

        f = next(couche.getFeatures(QgsFeatureRequest(fid)), None)
        if f is None or f.geometry() is None:
            return
        boite = f.geometry().boundingBox()
        cote = max(boite.width(), boite.height()) * 4
        cote = max(cote, 120.0)
        c = boite.center()
        rect = QgsRectangle(c.x() - cote / 2, c.y() - cote / 2, c.x() + cote / 2, c.y() + cote / 2)
        try:
            cible = self._canevas.mapSettings().destinationCrs()
            if cible.isValid() and cible != couche.crs():
                rect = QgsCoordinateTransform(couche.crs(), cible, QgsProject.instance()).transformBoundingBox(rect)
        except Exception:  # noqa: BLE001
            pass
        self._canevas.setExtent(rect)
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
            QTimer.singleShot(DELAI_ENCHAINER_MS, lambda: self._aller(1))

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
        modifications en attente sinon. La colonne absente est créée à la première valeur à écrire."""
        couche = self._couche if couche is None else couche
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
        if couche is None or self._fid is None:
            return
        idx = couche.fields().indexFromName("validation")
        if idx < 0:
            return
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
            QTimer.singleShot(DELAI_ENCHAINER_MS, lambda: self._aller(1))

    # -- sur la carte : le trait de coupe et le point survolé
    def _vers_carte(self, x: float, y: float):
        from qgis.core import QgsCoordinateTransform, QgsPointXY, QgsProject

        point = QgsPointXY(x, y)
        try:
            cible = self._canevas.mapSettings().destinationCrs()
            if cible.isValid() and self._couche_vivante() and cible != self._couche.crs():
                point = QgsCoordinateTransform(self._couche.crs(), cible, QgsProject.instance()).transform(point)
        except Exception:  # noqa: BLE001
            pass
        return point

    def _montrer_trait(self, segment) -> None:
        if self._canevas is None:
            return
        from qgis.core import QgsGeometry, QgsWkbTypes
        from qgis.gui import QgsRubberBand

        if self._bande is None:
            # Noir sur liseré blanc, comme sur le relief de la vue 3D : le trait reste lisible sur un indice sombre.
            self._lisere = QgsRubberBand(self._canevas, QgsWkbTypes.GeometryType.LineGeometry)
            self._lisere.setColor(QColor(255, 255, 255, 200))
            self._lisere.setWidth(4)
            self._bande = QgsRubberBand(self._canevas, QgsWkbTypes.GeometryType.LineGeometry)
            self._bande.setColor(QColor(20, 20, 20, 220))
            self._bande.setWidth(2)
            self._bande.setLineStyle(Qt.PenStyle.DashLine)
        if segment is None:
            for bande in (self._lisere, self._bande):
                bande.reset(QgsWkbTypes.GeometryType.LineGeometry)
            self._survol(-1.0)
            return
        (x0, y0), (x1, y1) = segment
        trait = QgsGeometry.fromPolylineXY([self._vers_carte(x0, y0), self._vers_carte(x1, y1)])
        for bande in (self._lisere, self._bande):
            bande.setVisible(self._trait_case.isChecked())
            bande.setToGeometry(trait, None)

    def _survol(self, distance: float) -> None:
        """Le point survolé sur la coupe se montre sur la carte, et sur le relief de la vue 3D."""
        profil = self._dessin.profil()
        point = None
        if distance >= 0 and profil is not None and self._geometrie is not None and profil.longueur:
            (x0, y0), (x1, y1) = self._segment()
            t = distance / profil.longueur
            point = (x0 + t * (x1 - x0), y0 + t * (y1 - y0))
        if self._vue3d is not None and point != self._repere_3d:
            self._repere_3d = point
            self._minuteur_3d.start()
        if self._canevas is None:
            return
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
        if self._couche_vivante():
            self._actualiser()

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
        self._canevas.refreshAllLayers()

    def _rendre_la_selection(self) -> None:
        if self._canevas is None or self._couleur_selection is None:
            return
        try:
            self._canevas.setSelectionColor(self._couleur_selection)
            self._canevas.refreshAllLayers()
        except RuntimeError:                        # carte détruite côté C++ (fermeture de QGIS)
            pass
        self._couleur_selection = None

    def ranger(self) -> None:
        """Le panneau est masqué ou fermé : plus rien sur la carte, nuages et rasters libérés."""
        self._rendre_la_selection()
        self._ecouter_la_carte(False)
        if self._vue3d is not None:
            self._veille_3d.stop()
        if self._canevas is not None:
            try:
                scene = self._canevas.scene()
                for element in (self._bande, self._lisere, self._marqueur):
                    if element is not None:
                        scene.removeItem(element)
            except Exception:  # noqa: BLE001
                pass
        self._bande = self._lisere = self._marqueur = None
        self._nuages.clear()
        self._points_gardes = (None, [])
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
        if _dock.panneau._vue3d is not None:
            _dock.panneau._vue3d.oublier()
        iface.removeDockWidget(_dock)
        _dock.deleteLater()
        _dock = None
