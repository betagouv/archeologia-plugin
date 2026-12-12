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

from qgis.PyQt.QtCore import QPointF, QRectF, Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor, QFont, QFontMetrics, QKeySequence, QPainter, QPalette, QPen, QPolygonF
from qgis.PyQt.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QShortcut,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..app.services import coupe as cp
from ..app.services import relief_detections as rd

logger = logging.getLogger("archeologia_pipeline")

TITRE = "Coupe des détections"
NOM_OBJET = "ArcheologiaCoupeDock"
#: Sol absent → rouge ; puis du plus clair (peu de points) au plus foncé.
COULEURS_DENSITE = ("#c62828", "#cfe3f3", "#9cc5e6", "#5f9fd3", "#2f78b7", "#124f86")
COULEUR_POINTS_SOL = "#2e7d32"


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

    def __init__(self, parent=None):
        super().__init__(parent)
        self._profil: Optional[cp.Profil] = None
        self._points: List[Tuple[float, float]] = []
        self._couleur = QColor("#b05a00")
        self._message = cp.VIDE_SELECTION
        self._bande_absente = ""
        self._i_survol: Optional[int] = None
        self._redresse = False
        self.setMouseTracking(True)
        self.setMinimumSize(320, 130)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    # -- données
    def montrer(self, profil: cp.Profil, couleur: QColor, points: Optional[list] = None, bande_absente: str = "") -> None:
        self._profil, self._couleur, self._points = profil, QColor(couleur), list(points or [])
        self._bande_absente, self._message, self._i_survol = bande_absente, "", None
        self.update()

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
        return [(d, z - (s0 + (s1 - s0) * d / pr.longueur)) for d, z in self._points]

    def dire(self, message: str) -> None:
        """État vide : un message à la place de la coupe."""
        self._profil, self._points, self._message, self._i_survol = None, [], message, None
        self.update()

    def profil(self) -> Optional[cp.Profil]:
        return self._profil

    # -- géométrie du dessin
    def _zone(self) -> QRectF:
        fm = QFontMetrics(self.font())
        bande = 16 if (self._profil is not None and (self._profil.densite or self._bande_absente)) else 0
        return QRectF(52, 8, max(self.width() - 52 - 14, 10), max(self.height() - 8 - fm.height() - 8 - bande, 10))

    def _echelle(self):
        zone = self._zone()
        bas, haut, exag = cp.exageration(self._affiche(), zone.width(), zone.height())
        points = self._points_affiches()
        if points:                                        # les points sol du nuage restent dans le cadre
            zs = [z for _d, z in points]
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
        discret.setAlpha(120)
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
            p.setPen(self._couleur)
            if X(emprise[1]) - X(emprise[0]) > fm.horizontalAdvance("détection") + 8:
                p.drawText(QRectF(X(emprise[0]), zone.top() + 1, X(emprise[1]) - X(emprise[0]), fm.height()),
                           int(Qt.AlignmentFlag.AlignHCenter), "détection")

        # Graduations des altitudes.
        trait = QColor(texte)
        trait.setAlpha(34)
        for z in cp.graduations(bas, haut, 4):
            if not (bas <= z <= haut):
                continue
            p.setPen(QPen(trait, 1))
            p.drawLine(QPointF(zone.left(), Y(z)), QPointF(zone.right(), Y(z)))
            p.setPen(discret)
            p.drawText(QRectF(0, Y(z) - fm.height() / 2, zone.left() - 6, fm.height()),
                       int(Qt.AlignmentFlag.AlignRight) | int(Qt.AlignmentFlag.AlignVCenter),
                       _ecart(z) if retiree else _nombre(z, 1 if haut - bas >= 2 else 2))
        p.setPen(QPen(discret, 1))
        p.drawLine(zone.bottomLeft(), zone.bottomRight())

        # Ligne de sol : le terrain tel qu'il serait sans la structure.
        if pr.sol is not None:
            p.setPen(QPen(discret, 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(X(pr.distances[0]), Y(pr.sol[0])), QPointF(X(pr.distances[-1]), Y(pr.sol[-1])))

        # Points sol du nuage, sous la courbe.
        points = self._points_affiches()
        if points:
            p.setPen(Qt.PenStyle.NoPen)
            vert = QColor(COULEUR_POINTS_SOL)
            vert.setAlpha(150)
            p.setBrush(vert)
            for d, z in points:
                if 0 <= d <= pr.longueur and bas <= z <= haut:
                    p.drawEllipse(QPointF(X(d), Y(z)), 1.3, 1.3)
            p.setBrush(Qt.BrushStyle.NoBrush)

        # Le terrain : interrompu sur le sans donnée ; dans l'emprise, la couleur de la structure.
        def tracer(stylo: QPen, dans_emprise: bool) -> None:
            p.setPen(stylo)
            ligne = QPolygonF()
            for i, (d, z) in enumerate(zip(pr.distances, pr.altitudes)):
                garde = z == z and (not dans_emprise or pr.dedans[i]
                                    or (i > 0 and pr.dedans[i - 1]) or (i + 1 < len(pr.dedans) and pr.dedans[i + 1]))
                if garde:
                    ligne.append(QPointF(X(d), Y(z)))
                elif len(ligne):
                    p.drawPolyline(ligne)
                    ligne = QPolygonF()
            if len(ligne):
                p.drawPolyline(ligne)

        tracer(QPen(texte, 1.4), False)
        tracer(QPen(self._couleur, 2.4), True)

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
            p.setPen(discret)
            p.drawText(QRectF(0, y_bande - 2, zone.left() - 6, 14),
                       int(Qt.AlignmentFlag.AlignRight) | int(Qt.AlignmentFlag.AlignVCenter), "sol")
        elif self._bande_absente:
            p.setPen(discret)
            p.drawText(QRectF(zone.left(), y_bande - 3, zone.width(), 16), int(Qt.AlignmentFlag.AlignLeft), self._bande_absente)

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

    # -- survol
    def mouseMoveEvent(self, event):  # noqa: N802 — Qt
        if self._profil is None or not self._profil.mesure:
            return
        zone = self._zone()
        x = event.pos().x()
        if not (zone.left() <= x <= zone.right()):
            self._quitter()
            return
        d = (x - zone.left()) / zone.width() * self._profil.longueur
        i = min(range(len(self._profil.distances)), key=lambda k: abs(self._profil.distances[k] - d))
        if i != self._i_survol:
            self._i_survol = i
            self.update()
            self.survol.emit(self._profil.distances[i])

    def leaveEvent(self, _event):  # noqa: N802 — Qt
        self._quitter()

    def _quitter(self) -> None:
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

    voir_en_3d = pyqtSignal(object, object, bool)  # (couche, entité, draper la qualité du sol) — branché par le dock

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
        self._bande = None
        self._marqueur = None
        self._attributs: dict = {}
        self._plusieurs = False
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
        haut.addWidget(self._combo)
        self._titre = QLabel("")
        police = QFont(self.font())
        police.setBold(True)
        self._titre.setFont(police)
        self._titre.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._titre.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        haut.addWidget(self._titre, 1)
        # Les coupes proposées, à droite du titre : deux pour une structure compacte, trois pour un linéaire.
        self._ligne_coupes = QHBoxLayout()
        self._ligne_coupes.setSpacing(2)
        self._groupe_coupes = QButtonGroup(self)
        self._groupe_coupes.setExclusive(True)
        haut.addLayout(self._ligne_coupes)
        racine.addLayout(haut)

        corps = QHBoxLayout()
        corps.setSpacing(10)
        self._dessin = ProfilWidget()
        self._dessin.survol.connect(self._survol)
        corps.addWidget(self._dessin, 1)

        gestes = QVBoxLayout()
        gestes.setContentsMargins(0, 0, 0, 0)
        gestes.setSpacing(4)
        gestes.addWidget(QLabel("Votre verdict : est-ce un vrai objet ?"))
        ligne = QHBoxLayout()
        ligne.setSpacing(2)
        self._verdicts = {}
        for verdict, libelle, touche in zip(cp.VERDICTS, ("Oui", "Peut-être", "Non"), ("O", "P", "N")):
            b = QPushButton(libelle)
            b.setCheckable(True)
            b.setToolTip(f"Écrit « {verdict} » dans le champ « validation » de la détection (touche {touche}) ; "
                         "un second clic l'efface")
            b.clicked.connect(lambda _coche=False, v=verdict: self._donner_verdict(v))
            self._raccourci(touche, b.click)
            ligne.addWidget(b)
            self._verdicts[verdict] = b
        gestes.addLayout(ligne)

        ligne = QHBoxLayout()
        ligne.setSpacing(2)
        self._precedente = QPushButton("◀ Précédente")
        self._precedente.clicked.connect(lambda: self._aller(-1))
        self._suivante = QPushButton("Suivante ▶")
        self._suivante.setToolTip("Sélectionne la détection suivante de la couche et cadre la carte sur elle (touche Espace)")
        self._suivante.clicked.connect(lambda: self._aller(1))
        self._raccourci("Space", self._suivante.click)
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
        gestes.addStretch(1)
        conteneur = QWidget()
        conteneur.setLayout(gestes)
        conteneur.setFixedWidth(250)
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
        self._nuage = QCheckBox("Points sol du nuage")
        self._nuage.toggled.connect(lambda _c: self._tracer())
        bas.addWidget(self._nuage)
        self._bouton_3d = QPushButton("Voir le relief en 3D")
        self._bouton_3d.setVisible(False)           # montré par l'extension quand la vue 3D est disponible
        menu = QMenu(self._bouton_3d)
        menu.addAction("Avec les couches affichées", lambda: self._demander_3d(False))
        menu.addAction("Avec la qualité du sol (densité de points)", lambda: self._demander_3d(True))
        self._bouton_3d.setMenu(menu)
        bas.addWidget(self._bouton_3d)
        self._etat = QLabel("")
        self._etat.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        couleur = self.palette().color(QPalette.ColorRole.Text)
        self._etat.setStyleSheet(f"color: rgba({couleur.red()}, {couleur.green()}, {couleur.blue()}, 170);")
        bas.addWidget(self._etat, 1)
        racine.addLayout(bas)

    def _pente_changee(self, oui: bool) -> None:
        self._dessin.retirer_la_pente(oui)
        self._tracer()

    def _raccourci(self, touche: str, action) -> None:
        raccourci = QShortcut(QKeySequence(touche), self)
        raccourci.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        raccourci.activated.connect(action)

    def montrer_bouton_3d(self, visible: bool, infobulle: str = "") -> None:
        self._bouton_3d.setVisible(visible)
        self._bouton_3d.setToolTip(infobulle)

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
        self._fid, self._geometrie, self._segments, self._attributs = None, None, [], {}
        self._titre.setText("")
        self._etat.setText("")
        self._dessin.dire(message)
        self._poser_boutons_de_coupe(False)
        self._activer_gestes()
        self._montrer_trait(None)

    def _actualiser(self) -> None:
        """Lit la sélection de la couche courante et montre la coupe de sa première détection."""
        if not self._couche_vivante():
            self._vider(cp.VIDE_AUCUNE_COUCHE)
            return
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
            self._fid = ids[0]
            self._attributs = self._attributs_de(entite, False, None)
            self._activer_gestes()
            return
        from shapely import wkb

        self._fid = ids[0]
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
        self._poser_boutons_de_coupe(lineaire)
        self._titre.setText(cp.titre(self._couche.name(), self._attributs))
        self._titre.setToolTip(self._titre.text())
        self._activer_gestes()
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
        for nom in ("fiabilite", "validation", *rd.CHAMPS):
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
            b.setCheckable(True)
            b.setChecked(i == self._i_coupe)
            b.clicked.connect(lambda _coche=False, k=i: self._choisir_coupe(k))
            self._groupe_coupes.addButton(b, i)
            self._ligne_coupes.addWidget(b)

    def _choisir_coupe(self, i: int) -> None:
        self._i_coupe = i
        self._tracer()

    def _tracer(self) -> None:
        if self._geometrie is None or not self._segments or not self._couche_vivante():
            return
        dossier = cp.dossier_du_traitement(self._couche.source())
        mnt, densite = self._rasters_de(dossier)
        segment = self._segments[self._i_coupe]
        try:
            profil = cp.profil(mnt, segment, self._geometrie, densite)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Coupe non calculée ({e})")
            self._dessin.dire("La coupe n'a pas pu être calculée.")
            return
        points = self._points_sol(dossier, segment) if self._nuage.isChecked() and self._nuage.isEnabled() else []
        self._dessin.montrer(profil, _couleur_de(self._couche), points, "" if densite is not None else cp.DENSITE_ABSENTE)
        self._montrer_trait(segment)
        etat = []
        if self._plusieurs:
            etat.append(cp.VIDE_PLUSIEURS)
        if profil.partie_sans_donnee:
            etat.append(cp.PARTIE_SANS_DONNEE)
        if cp.sol_en_partie_interpole(self._attributs):
            etat.append("Relief en partie interpolé : le sol n'a été touché que sur une part de la détection.")
        if profil.sol is None:
            etat.append("Pas de ligne de sol : trop peu de terrain mesuré de part et d'autre de la détection.")
        elif self._dessin.pente_retiree():
            etat.append("Hauteurs par rapport à la ligne de sol (tirets).")
        else:
            etat.append("Tirets : la ligne de sol, le terrain tel qu'il serait sans la structure.")
        resume = cp.resume_densite(profil)
        if resume:
            etat.append(f"Bande « sol » : {resume}" + (" (en rouge)." if "sans point sol" in resume else "."))
        if points:
            etat.append(f"{len(points)} points sol du nuage à moins d'un mètre du trait.")
        self._etat.setText("  ·  ".join(etat))
        self._etat.setToolTip("\n".join(etat))

    # -- nuage de points
    def _points_sol(self, dossier, segment) -> list:
        """Les points « sol » du nuage à moins d'un mètre du trait : ``(distance depuis A, altitude)``. Le
        nuage est ouvert hors du projet (jamais dans l'arbre des couches) et gardé pour la coupe suivante."""
        (x0, y0), (x1, y1) = segment
        dalle = cp.dalle_du_nuage(dossier, (x0 + x1) / 2, (y0 + y1) / 2)
        if dalle is None:
            return []
        from qgis.core import QgsLineString, QgsPoint, QgsPointCloudLayer, QgsProfileRequest

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            nuage = self._nuages.get(str(dalle))
            if nuage is None:
                nuage = QgsPointCloudLayer(str(dalle), "nuage", "copc")
                if not nuage.isValid():
                    return []
                nuage.setSubsetString("Classification = 2")
                self._nuages[str(dalle)] = nuage
            demande = QgsProfileRequest(QgsLineString([QgsPoint(x0, y0), QgsPoint(x1, y1)]))
            demande.setCrs(nuage.crs())
            demande.setTolerance(1.0)
            generateur = nuage.createProfileGenerator(demande)
            if generateur is None or not generateur.generateProfile():
                return []
            longueur = math.hypot(x1 - x0, y1 - y0) or 1.0
            ux, uy = (x1 - x0) / longueur, (y1 - y0) / longueur
            return [((pt.x() - x0) * ux + (pt.y() - y0) * uy, pt.z()) for pt in generateur.takeResults().sampledPoints()]
        except Exception as e:  # noqa: BLE001 — la coupe reste, sans les points
            logger.warning(f"Points sol du nuage non lus ({e})")
            return []
        finally:
            QApplication.restoreOverrideCursor()

    def _etat_du_nuage(self) -> Tuple[bool, str]:
        if self._geometrie is None or not self._couche_vivante():
            return False, ""
        dossier = cp.dossier_du_traitement(self._couche.source())
        c = self._geometrie.representative_point()
        if cp.dalle_du_nuage(dossier, c.x, c.y) is not None:
            return True, "Montre sur la coupe les points classés « sol » du nuage LiDAR, à moins d'un mètre du trait"
        return False, cp.NUAGE_ABSENT

    # -- gestes
    def _activer_gestes(self) -> None:
        couche = self._couche if self._couche_vivante() else None
        a_un_champ = couche is not None and couche.fields().indexFromName("validation") >= 0
        valeur = str(self._attributs.get("validation") or "")
        for verdict, b in self._verdicts.items():
            b.setEnabled(a_un_champ and self._fid is not None)
            b.setChecked(self._fid is not None and valeur == verdict)
        self._precedente.setEnabled(couche is not None)
        self._suivante.setEnabled(couche is not None)
        possible, infobulle = self._etat_du_nuage()
        self._nuage.setEnabled(possible)
        self._nuage.setToolTip(infobulle)
        self._bouton_3d.setEnabled(couche is not None)
        self._rang.setText(self._texte_du_rang())

    def _texte_du_rang(self) -> str:
        if not self._couche_vivante():
            return ""
        fids = self._fids_de(self._couche)
        if not fids:
            return "aucune détection affichée"
        if self._fid in fids:
            return f"{fids.index(self._fid) + 1} sur {len(fids)} affichées"
        return f"{len(fids)} détection{'s' if len(fids) > 1 else ''} affichée{'s' if len(fids) > 1 else ''}"

    def _fids_de(self, couche) -> list:
        """Les détections que la légende affiche (niveaux cochés), dans l'ordre de leur identifiant : on
        parcourt ce qu'on voit. Gardé en mémoire jusqu'au prochain changement de style de la couche."""
        cle = couche.id()
        if cle not in self._fids_visibles:
            from qgis.core import QgsExpressionContext, QgsExpressionContextUtils, QgsRenderContext

            contexte = QgsRenderContext()
            contexte.setExpressionContext(QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(couche)))
            rendu = couche.renderer().clone()
            fids = []
            try:
                rendu.startRender(contexte, couche.fields())
                for f in couche.getFeatures():
                    contexte.expressionContext().setFeature(f)
                    if rendu.willRenderFeature(f, contexte):
                        fids.append(f.id())
                rendu.stopRender(contexte)
            except Exception:  # noqa: BLE001 — repli : toutes
                fids = [f.id() for f in couche.getFeatures()]
            self._fids_visibles[cle] = sorted(fids)
            try:
                couche.rendererChanged.connect(lambda cle=cle: self._fids_visibles.pop(cle, None))
            except Exception:  # noqa: BLE001
                pass
        return self._fids_visibles[cle]

    def _aller(self, sens: int) -> None:
        if not self._couche_vivante():
            return
        couche = self._couche
        fids = self._fids_de(couche)
        if not fids:
            self._etat.setText(cp.VIDE_RIEN_D_AFFICHE)
            return
        idx = couche.fields().indexFromName("validation")
        courant = self._fid
        while True:
            courant = cp.suivante(fids, courant, sens)
            if courant is None:
                self._etat.setText("Fin de la couche : plus de détection " + ("à valider " if self._passer.isChecked() else "")
                                   + ("après" if sens > 0 else "avant") + " celle-ci.")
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

    def _donner_verdict(self, verdict: str) -> None:
        """Écrit le verdict dans le champ ``validation`` (le même que le formulaire) ; un second clic sur le
        verdict déjà donné l'efface. Hors session d'édition, la modification est enregistrée aussitôt ; dans
        une session ouverte par l'utilisateur, elle rejoint ses modifications en attente."""
        couche = self._couche if self._couche_vivante() else None
        if couche is None or self._fid is None:
            return
        idx = couche.fields().indexFromName("validation")
        if idx < 0:
            return
        actuel = str(self._attributs.get("validation") or "")
        valeur = None if actuel == verdict else verdict
        deja = couche.isEditable()
        if not deja and not couche.startEditing():
            self._etat.setText("Cette couche n'est pas modifiable (fichier en lecture seule ou ouvert ailleurs).")
            self._activer_gestes()
            return
        ok = couche.changeAttributeValue(self._fid, idx, valeur)
        if not deja:
            ok = couche.commitChanges() and ok
            if not ok:
                couche.rollBack()
        if not ok:
            self._etat.setText("Le verdict n'a pas pu être enregistré : " + "; ".join(couche.commitErrors()[:1]))
        else:
            self._attributs["validation"] = valeur
        self._activer_gestes()

    def _demander_3d(self, qualite: bool) -> None:
        if not self._couche_vivante():
            return
        from qgis.core import QgsFeatureRequest

        entite = next(self._couche.getFeatures(QgsFeatureRequest(self._fid)), None) if self._fid is not None else None
        self.voir_en_3d.emit(self._couche, entite, qualite)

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
            self._bande = QgsRubberBand(self._canevas, QgsWkbTypes.GeometryType.LineGeometry)
            self._bande.setColor(QColor(20, 20, 20, 220))
            self._bande.setWidth(2)
            self._bande.setLineStyle(Qt.PenStyle.DashLine)
        if segment is None:
            self._bande.reset(QgsWkbTypes.GeometryType.LineGeometry)
            self._survol(-1.0)
            return
        (x0, y0), (x1, y1) = segment
        self._bande.setToGeometry(QgsGeometry.fromPolylineXY([self._vers_carte(x0, y0), self._vers_carte(x1, y1)]), None)

    def _survol(self, distance: float) -> None:
        """Le point survolé sur la coupe se montre sur la carte."""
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
        profil = self._dessin.profil()
        if distance < 0 or profil is None or not self._segments or not profil.longueur:
            self._marqueur.hide()
            return
        (x0, y0), (x1, y1) = self._segments[self._i_coupe]
        t = distance / profil.longueur
        self._marqueur.setCenter(self._vers_carte(x0 + t * (x1 - x0), y0 + t * (y1 - y0)))
        self._marqueur.show()

    def afficher(self) -> None:
        """Le panneau redevient visible : il reprend la sélection en cours."""
        self._lister_couches()
        if self._couche_vivante():
            self._actualiser()

    def ranger(self) -> None:
        """Le panneau est masqué ou fermé : plus rien sur la carte, nuages et rasters libérés."""
        if self._canevas is not None:
            try:
                scene = self._canevas.scene()
                for element in (self._bande, self._marqueur):
                    if element is not None:
                        scene.removeItem(element)
            except Exception:  # noqa: BLE001
                pass
        self._bande = self._marqueur = None
        self._nuages.clear()
        self._rasters.clear()
        self._fids_visibles.clear()


class CoupeDock(QDockWidget):
    """Le panneau ancré dans la fenêtre de QGIS."""

    def __init__(self, iface, parent=None):
        super().__init__(TITRE, parent or iface.mainWindow())
        from qgis.core import QgsProject

        self.setObjectName(NOM_OBJET)
        self.panneau = CoupePanel(QgsProject.instance(), iface.mapCanvas(), self)
        self.setWidget(self.panneau)
        self._iface = iface
        from . import vue_3d

        if vue_3d.disponible():
            self.panneau.montrer_bouton_3d(True, "Ouvre une vue 3D de QGIS autour de la détection sélectionnée, sur le "
                                                 "modèle de terrain du traitement, hauteurs doublées. Le terrain de "
                                                 "votre projet n'est pas modifié.")
            self.panneau.voir_en_3d.connect(self._voir_en_3d)
        self.visibilityChanged.connect(self._visibilite)

    def _voir_en_3d(self, couche, entite, qualite: bool) -> None:
        from . import vue_3d

        message = vue_3d.ouvrir(self._iface, couche, entite, qualite)
        if message:
            self._iface.messageBar().pushWarning(TITRE, message)

    def _visibilite(self, visible: bool) -> None:
        if visible:
            self.panneau.afficher()
        else:
            self.panneau.ranger()


_dock: Optional[CoupeDock] = None


def ouvrir(iface) -> CoupeDock:
    """Montre le panneau (créé au premier appel, ancré en bas de la fenêtre de QGIS)."""
    global _dock
    if _dock is None:
        _dock = CoupeDock(iface)
        iface.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, _dock)
    _dock.show()
    _dock.raise_()
    return _dock


def fermer(iface) -> None:
    """Déchargement de l'extension : le panneau quitte la fenêtre de QGIS."""
    global _dock
    if _dock is not None:
        _dock.panneau.ranger()
        iface.removeDockWidget(_dock)
        _dock.deleteLater()
        _dock = None
