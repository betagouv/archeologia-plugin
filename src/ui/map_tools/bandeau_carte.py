"""Ce que dit la carte pendant qu'on y choisit des objets (2026-12-23) : un bandeau en haut, une étiquette au curseur.

La consigne n'était que dans la ligne d'état du panneau « Coupe », alors que l'utilisateur regarde la carte. Les
deux suivent la palette de QGIS. Module importé au runtime seulement (jamais hors QGIS).
"""
from __future__ import annotations

from qgis.PyQt.QtCore import QPoint, Qt, pyqtSignal
from qgis.PyQt.QtGui import QPalette
from qgis.PyQt.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

LARGEUR = 760


class BandeauDeCarte(QFrame):
    """En haut de la carte : où l'on en est, le geste attendu, et le bouton qui termine."""
    termine = pyqtSignal()

    def __init__(self, canevas):
        super().__init__(canevas)
        self._canevas = canevas
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setAutoFillBackground(True)
        self.setBackgroundRole(QPalette.ColorRole.Base)
        ligne = QHBoxLayout(self)
        ligne.setContentsMargins(10, 6, 6, 6)
        ligne.setSpacing(12)
        self._compte, self._consigne, self._bouton = QLabel(), QLabel(), QPushButton("Terminer")
        police = self._compte.font()
        police.setBold(True)
        self._compte.setFont(police)
        self._consigne.setWordWrap(True)
        self._bouton.setToolTip("Rend à la carte son outil ; la comparaison reste (clic droit, Entrée ou Échap)")
        self._bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._bouton.clicked.connect(lambda _c=False: self.termine.emit())
        ligne.addWidget(self._compte)
        ligne.addWidget(self._consigne, 1)
        ligne.addWidget(self._bouton)

    def dire(self, compte: str, consigne: str) -> None:
        self._compte.setText(compte)
        if consigne:
            self._consigne.setText(consigne)
        self.placer()

    def texte(self) -> str:
        return " | ".join((self._compte.text(), self._consigne.text(), self._bouton.text()))

    def placer(self) -> None:
        """Au milieu du haut de la carte, jamais plus large qu'elle."""
        large = max(min(LARGEUR, self._canevas.width() - 16), 200)
        self.setFixedWidth(large)
        self.setFixedHeight(max(self.layout().heightForWidth(large), self.layout().minimumSize().height()))
        self.move((self._canevas.width() - large) // 2, 8)
        self.show()
        self.raise_()


class EtiquetteDeCurseur(QLabel):
    """Près du curseur : ce que fera le clic."""

    def __init__(self, canevas):
        super().__init__(canevas)
        self._canevas = canevas
        self.setFrameShape(QFrame.Shape.Box)
        self.setMargin(4)
        self.setAutoFillBackground(True)
        self.setBackgroundRole(QPalette.ColorRole.ToolTipBase)
        self.setForegroundRole(QPalette.ColorRole.ToolTipText)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def dire(self, texte: str, position: QPoint) -> None:
        """Vide : rien à cet endroit. Toujours à côté du curseur, et dans la carte."""
        self.setText(texte)
        if not texte:
            self.hide()
            return
        self.adjustSize()
        x, y = position.x() + 18, position.y() + 20
        if x + self.width() > self._canevas.width():
            x = position.x() - 12 - self.width()
        if y + self.height() > self._canevas.height():
            y = position.y() - 12 - self.height()
        self.move(max(x, 0), max(y, 0))
        self.show()
        self.raise_()
