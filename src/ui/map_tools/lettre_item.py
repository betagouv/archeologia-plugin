"""Une lettre posée sur la carte, au bout du trait de coupe : « A » et « B » (2026-12-22).

La coupe se lit de A, à gauche, vers B ; rien sur la carte ne disait quel bout du trait est A, et pour un trait
presque nord-sud le côté gauche change d'un coup (direction 0° : A au nord ; 5° : A au sud). Module importé au
runtime seulement (jamais hors QGIS).
"""
from __future__ import annotations

import math

from qgis.gui import QgsMapCanvasItem
from qgis.PyQt.QtCore import QPointF, QRectF, Qt
from qgis.PyQt.QtGui import QColor, QFont, QPainter, QPen

RAYON = 9               # du disque blanc qui porte la lettre, en pixels
ECART = 14              # du centre du disque au bout du trait, dans son prolongement


class LettreDeBout(QgsMapCanvasItem):
    """Un disque blanc cerné de noir portant une lettre, juste au-delà d'un bout du trait."""

    def __init__(self, canevas, lettre: str):
        super().__init__(canevas)
        self._lettre = lettre
        self._bout = None           # le bout du trait qu'elle nomme (``QgsPointXY``, système de la carte)
        self._autre = None          # l'autre bout : la lettre se pose dans le prolongement du trait
        self.couleur = QColor(20, 20, 20)       # du cercle et de la lettre : celle de la coupe, pour une coupe comparée
        self.ecart = ECART
        self.setZValue(60)
        self.hide()

    def placer(self, bout, autre, lettre=None) -> None:
        """Pose la lettre au point ``bout`` du trait : dans le prolongement du trait qui vient de ``autre``, ou
        juste au-dessus du point quand ``autre`` est ``None`` (point intermédiaire). ``bout`` à ``None`` la retire."""
        self._bout, self._autre = bout, autre
        if lettre is not None:
            self._lettre = lettre
        if bout is None:
            self.hide()
            return
        self.updatePosition()
        self.show()
        self.update()

    def updatePosition(self):  # noqa: N802 — Qt ; rappelé par la carte à chaque déplacement ou zoom
        if self._bout is None:
            return
        ici = self.toCanvasCoordinates(self._bout)
        dx, dy = 0.0, -float(self.ecart)                 # point intermédiaire : juste au-dessus
        if self._autre is not None:
            dx = dy = 0.0
            la = self.toCanvasCoordinates(self._autre)
            norme = math.hypot(ici.x() - la.x(), ici.y() - la.y())
            if norme > 0:
                dx, dy = (ici.x() - la.x()) / norme * self.ecart, (ici.y() - la.y()) / norme * self.ecart
        self.setPos(QPointF(ici.x() + dx, ici.y() + dy))

    def boundingRect(self):  # noqa: N802 — Qt
        return QRectF(-RAYON - 2, -RAYON - 2, 2 * RAYON + 4, 2 * RAYON + 4)

    def paint(self, peintre, _option=None, _widget=None):
        peintre.setRenderHint(QPainter.RenderHint.Antialiasing)
        peintre.setPen(QPen(self.couleur, 1.4))
        peintre.setBrush(QColor(255, 255, 255, 235))
        peintre.drawEllipse(QPointF(0, 0), RAYON, RAYON)
        police = QFont(peintre.font())
        police.setBold(True)
        police.setPixelSize(12)
        peintre.setFont(police)
        peintre.drawText(QRectF(-RAYON, -RAYON, 2 * RAYON, 2 * RAYON), int(Qt.AlignmentFlag.AlignCenter), self._lettre)
