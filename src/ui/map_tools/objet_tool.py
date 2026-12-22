"""Outil-carte du panneau « Coupe » : cliquer les objets à comparer (2026-12-22).

L'objet sous le curseur se surligne ; un clic le choisit, un clic droit ou Échap termine. L'outil reste actif
d'un clic à l'autre. Module importé au runtime seulement (jamais hors QGIS).
"""
from __future__ import annotations

from qgis.core import QgsCoordinateTransform, QgsFeatureRequest, QgsGeometry, QgsProject, QgsRectangle, QgsWkbTypes
from qgis.gui import QgsMapTool, QgsRubberBand
from qgis.PyQt.QtCore import Qt, QTimer, pyqtSignal
from qgis.PyQt.QtGui import QColor, QCursor

INVITE = "Cliquez sur la carte les objets à comparer ; un second clic retire un objet. Clic droit ou Échap pour finir."
TOLERANCE_PX = 6


class ChoisirObjetsMapTool(QgsMapTool):
    choisi = pyqtSignal(object, object)     # (couche, identifiant de l'objet)
    abandonne = pyqtSignal()

    def __init__(self, canevas, couches):
        """``couches()`` rend les couches que le panneau sait couper ; seules celles affichées répondent."""
        super().__init__(canevas)
        self._canevas, self._couches, self._position = canevas, couches, None
        self._surligne = None
        self._minuteur = QTimer(self)       # le surlignage suit le curseur sans interroger les couches à chaque pixel
        self._minuteur.setSingleShot(True)
        self._minuteur.setInterval(40)
        self._minuteur.timeout.connect(self._surligner)

    def activate(self):  # noqa: N802 — Qt
        super().activate()
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

    def deactivate(self):  # noqa: N802 — Qt
        self.effacer()
        super().deactivate()

    def effacer(self) -> None:
        self._minuteur.stop()
        if self._surligne is not None:
            try:
                self._canevas.scene().removeItem(self._surligne)
            except Exception:  # noqa: BLE001 — carte déjà détruite
                pass
            self._surligne = None

    def objet_a(self, position):
        """``(couche, objet, géométrie dans le système de la carte)`` sous ``position`` (pixels) : le plus petit
        de ceux qui s'y trouvent ; ``None`` s'il n'y en a pas."""
        point = self.toMapCoordinates(position)
        marge = TOLERANCE_PX * self._canevas.mapUnitsPerPixel()
        rect = QgsRectangle(point.x() - marge, point.y() - marge, point.x() + marge, point.y() + marge)
        cible, affichees = self._canevas.mapSettings().destinationCrs(), {c.id() for c in self._canevas.layers()}
        zone, meilleur = QgsGeometry.fromRect(rect), None
        for couche in self._couches():
            if couche.id() not in affichees:
                continue
            try:
                vers = QgsCoordinateTransform(couche.crs(), cible, QgsProject.instance())
                filtre = vers.transformBoundingBox(rect, QgsCoordinateTransform.TransformDirection.ReverseTransform)
                for f in couche.getFeatures(QgsFeatureRequest().setFilterRect(filtre)):
                    g = QgsGeometry(f.geometry())
                    g.transform(vers)
                    if g.intersects(zone) and (meilleur is None or g.area() < meilleur[2].area()):
                        meilleur = couche, f, g
            except Exception:  # noqa: BLE001 — une couche illisible ne prive pas des autres
                continue
        return meilleur

    def _surligner(self) -> None:
        trouve = self.objet_a(self._position) if self._position is not None else None
        if self._surligne is not None:
            self._canevas.scene().removeItem(self._surligne)
            self._surligne = None
        if trouve is None:
            return
        geometrie = trouve[2]
        if geometrie.type() == QgsWkbTypes.GeometryType.PointGeometry:
            geometrie = geometrie.buffer(TOLERANCE_PX * self._canevas.mapUnitsPerPixel(), 12)
        self._surligne = QgsRubberBand(self._canevas, geometrie.type())
        self._surligne.setColor(QColor(255, 210, 0, 230))
        self._surligne.setFillColor(QColor(255, 210, 0, 60))
        self._surligne.setWidth(3)
        self._surligne.setToGeometry(geometrie, None)

    def canvasMoveEvent(self, event):  # noqa: N802 — Qt
        self._position = event.pos()
        self._minuteur.start()

    def canvasReleaseEvent(self, event):  # noqa: N802 — Qt
        if event.button() == Qt.MouseButton.RightButton:
            self.abandonne.emit()
        elif event.button() == Qt.MouseButton.LeftButton:
            trouve = self.objet_a(event.pos())
            self.choisi.emit(*((trouve[0], trouve[1].id()) if trouve is not None else (None, None)))

    def keyPressEvent(self, event):  # noqa: N802 — Qt
        if int(event.key()) == int(getattr(Qt.Key.Key_Escape, "value", Qt.Key.Key_Escape)):
            event.accept()
            self.abandonne.emit()
