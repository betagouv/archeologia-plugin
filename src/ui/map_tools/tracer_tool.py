"""Outil-carte du panneau « Coupe » : tracer un trait de coupe ou le contour d'une structure (2026-12-19).

Clic gauche : un point ; clic droit, double-clic ou Entrée : terminer ; Retour arrière : retirer le dernier
point ; Échap : abandonner. Module importé au runtime seulement (jamais hors QGIS).
"""
from __future__ import annotations

from qgis.core import QgsGeometry, QgsPointXY, QgsWkbTypes
from qgis.gui import QgsMapTool, QgsRubberBand
from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor, QCursor

LIGNE, POLYGONE = "ligne", "polygone"


def _code(touche) -> int:
    return int(getattr(touche, "value", touche))


INVITES = {
    LIGNE: "Coupe : cliquez les points du trait sur la carte, puis clic droit (ou Entrée) pour terminer. Échap abandonne.",
    POLYGONE: "Structure : cliquez son contour sur la carte, puis clic droit (ou Entrée) pour terminer. Échap abandonne.",
}


class TracerMapTool(QgsMapTool):
    """Trace une ligne brisée ou un polygone, dans le système de coordonnées de la carte."""

    fini = pyqtSignal(list)         # les points (``QgsPointXY``), deux au moins pour une ligne, trois pour un polygone
    abandonne = pyqtSignal()

    def __init__(self, canevas, sorte: str = LIGNE):
        super().__init__(canevas)
        self._canevas, self._sorte = canevas, sorte
        self._points: list = []
        self._bande = None

    def activate(self):  # noqa: N802 — Qt
        super().activate()
        self.setCursor(QCursor(Qt.CursorShape.CrossCursor))

    def deactivate(self):  # noqa: N802 — Qt
        self.effacer()
        super().deactivate()

    def effacer(self) -> None:
        self._points = []
        if self._bande is not None:
            try:
                self._canevas.scene().removeItem(self._bande)
            except Exception:  # noqa: BLE001 — carte déjà détruite
                pass
            self._bande = None

    def _minimum(self) -> int:
        return 3 if self._sorte == POLYGONE else 2

    def _sorte_geo(self):
        return (QgsWkbTypes.GeometryType.PolygonGeometry if self._sorte == POLYGONE
                else QgsWkbTypes.GeometryType.LineGeometry)

    def _dessiner(self, curseur=None) -> None:
        if self._bande is None:
            self._bande = QgsRubberBand(self._canevas, self._sorte_geo())
            self._bande.setColor(QColor(20, 20, 20, 220))
            self._bande.setFillColor(QColor(255, 255, 255, 60))
            self._bande.setWidth(2)
            self._bande.setLineStyle(Qt.PenStyle.DashLine)
        points = list(self._points) + ([curseur] if curseur is not None else [])
        if len(points) < 2:
            self._bande.reset(self._sorte_geo())
        elif self._sorte == POLYGONE and len(points) >= 3:
            self._bande.setToGeometry(QgsGeometry.fromPolygonXY([points]), None)
        else:
            self._bande.setToGeometry(QgsGeometry.fromPolylineXY(points), None)

    def canvasMoveEvent(self, event):  # noqa: N802 — Qt
        if self._points:
            self._dessiner(QgsPointXY(self.toMapCoordinates(event.pos())))

    def canvasReleaseEvent(self, event):  # noqa: N802 — Qt
        if event.button() == Qt.MouseButton.RightButton:
            self._terminer()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        point = QgsPointXY(self.toMapCoordinates(event.pos()))
        if self._points and point == self._points[-1]:       # second clic d'un double-clic
            return
        self._points.append(point)
        self._dessiner()

    def canvasDoubleClickEvent(self, _event):  # noqa: N802 — Qt
        self._terminer()

    def keyPressEvent(self, event):  # noqa: N802 — Qt
        touche = int(event.key())                   # ``Qt.Key`` : un entier sous Qt5, un énuméré sous Qt6
        if touche == _code(Qt.Key.Key_Escape):
            self.effacer()
            self.abandonne.emit()
        elif touche in (_code(Qt.Key.Key_Return), _code(Qt.Key.Key_Enter)):
            self._terminer()
        elif touche in (_code(Qt.Key.Key_Backspace), _code(Qt.Key.Key_Delete)) and self._points:
            self._points.pop()
            self._dessiner()
        else:
            return
        event.accept()

    def _terminer(self) -> None:
        if len(self._points) < self._minimum():
            return
        points = list(self._points)
        self.effacer()
        self.fini.emit(points)
