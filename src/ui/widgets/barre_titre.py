"""La barre de titre du panneau « Coupe » (2026-12-23 ; retour de l'utilisateur : « trop simple »).

Celle de QGIS ne disait que « Coupe », et ce que la coupe montre était coupé à l'étroit entre la liste et les
boutons. Ici : l'icône du panneau, l'objet montré dans la couleur de sa couche, ses mesures sur toute la largeur,
puis l'aide, détacher et fermer. Elle se tire et se double-clique comme celle de QGIS : aucun de ses textes ne
retient la souris.
"""
from __future__ import annotations

from pathlib import Path

from qgis.PyQt.QtCore import QRectF, QSize, Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor, QFont, QPainter, QPalette, QPixmap
from qgis.PyQt.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QStyle, QToolButton, QWidget

from .etiquette_elidee import EtiquetteElidee
from .vignette import pixmap_ajuste

ICONE = Path(__file__).resolve().parents[3] / "data" / "icon_coupe.png"
LARGEUR_OBJET = 300


class _Icone(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(28, 28)
        self._image, self._icone = QPixmap(str(ICONE)), None

    def paintEvent(self, _evenement):  # noqa: N802 — Qt
        dpr = self.devicePixelRatioF()              # à la densité de l'écran, sinon le logo est flou
        if self._icone is None or self._icone.devicePixelRatio() != dpr:
            self._icone = pixmap_ajuste(self._image, self.width(), dpr=dpr)
        p = QPainter(self)
        p.drawPixmap(0, 0, self._icone)
        p.end()


class _Pastille(QWidget):
    """La couleur de la couche, comme dans sa légende."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(12, 12)
        self.couleur = None

    def paintEvent(self, _evenement):  # noqa: N802 — Qt
        if self.couleur is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.couleur))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 3, 3)
        p.end()


class BarreDeTitre(QWidget):
    aide = pyqtSignal()
    detacher = pyqtSignal()
    fermer = pyqtSignal()

    def __init__(self, nom: str, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        ligne = QHBoxLayout(self)
        ligne.setContentsMargins(8, 2, 4, 2)
        ligne.setSpacing(6)
        ligne.addWidget(_Icone())
        gras = QFont(self.font())
        gras.setBold(True)
        self.nom = QLabel(nom)
        self.nom.setFont(gras)
        ligne.addWidget(self.nom)
        self._pastille = _Pastille()
        ligne.addSpacing(6)
        ligne.addWidget(self._pastille)
        self.objet = QLabel()
        self.objet.setFont(gras)
        ligne.addWidget(self.objet)
        self.mesures = EtiquetteElidee("")
        self.mesures.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)     # prend le reste, ne serre rien
        ligne.addWidget(self.mesures, 1)
        self._boutons = {}
        style = self.style()
        for cle, icone, aide, signal in (
                ("aide", None, "Ouvre le manuel à « Valider avec la coupe »", self.aide),
                ("detacher", QStyle.StandardPixmap.SP_TitleBarNormalButton, "Détacher le panneau dans sa propre fenêtre, ou le rattacher à QGIS", self.detacher),
                ("fermer", QStyle.StandardPixmap.SP_TitleBarCloseButton, "Fermer le panneau : rien n'est perdu, il se rouvre par son icône", self.fermer)):
            bouton = QToolButton()
            bouton.setAutoRaise(True)
            bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            bouton.setToolTip(aide)
            if icone is None:
                bouton.setText("Aide")
            else:
                bouton.setIcon(style.standardIcon(icone))
                bouton.setIconSize(QSize(14, 14))
            bouton.clicked.connect(lambda _c=False, s=signal: s.emit())
            ligne.addWidget(bouton)
            self._boutons[cle] = bouton

    def ancrable(self, oui: bool) -> None:
        """Hors d'un panneau de QGIS (rendu hors écran), il n'y a rien à détacher ni à fermer."""
        for cle in ("detacher", "fermer"):
            self._boutons[cle].setVisible(oui)

    def montrer(self, objet: str, couleur) -> None:
        """L'objet dont on voit la coupe ; vide : rien n'est montré, la barre ne garde que son nom."""
        self._pastille.couleur = couleur if objet else None
        self._pastille.update()
        self.objet.setText(self.objet.fontMetrics().elidedText(objet, Qt.TextElideMode.ElideMiddle, LARGEUR_OBJET))
        self.objet.setToolTip(objet)

    def paintEvent(self, _evenement):  # noqa: N802 — Qt
        """Un fond à peine teinté et un filet : le haut du panneau se distingue de sa barre d'outils."""
        p = QPainter(self)
        teinte = QColor(self.palette().color(QPalette.ColorRole.Text))
        teinte.setAlpha(14)
        p.fillRect(self.rect(), teinte)
        teinte.setAlpha(50)
        p.fillRect(QRectF(0, self.height() - 1, self.width(), 1), teinte)
        p.end()
