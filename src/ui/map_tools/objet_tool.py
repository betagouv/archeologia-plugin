"""Outil-carte du panneau « Coupe » : cliquer les objets à comparer, et la coupe voulue de chacun (2026-12-22).

Survolé, un objet montre ses coupes proposées ; un clic dans l'objet prend la coupe habituelle, un clic sur un autre
trait prend celui-là, un clic sur une coupe déjà prise la retire (retours de l'utilisateur, 2026-12-23). Glisser
déplace la carte. L'outil reste actif d'un clic à l'autre ; clic droit, Échap ou « Terminer » le rend. Module
importé au runtime seulement (jamais hors QGIS).
"""
from __future__ import annotations

from qgis.core import QgsCoordinateTransform, QgsFeatureRequest, QgsGeometry, QgsPointXY, QgsProject, QgsRectangle, QgsWkbTypes
from qgis.gui import QgsMapTool, QgsRubberBand
from qgis.PyQt.QtCore import Qt, QTimer, pyqtSignal
from qgis.PyQt.QtGui import QColor, QCursor

from ...app.services import comparaison as cmp_
from .bandeau_carte import BandeauDeCarte, EtiquetteDeCurseur

TOLERANCE_PX = 6
GLISSE_PX = 6                   # au-delà, bouton enfoncé, c'est la carte qu'on déplace
JAUNE, ROUGE, GRIS = QColor(255, 210, 0), QColor(215, 30, 30), QColor(150, 150, 150)


class ChoisirObjetsMapTool(QgsMapTool):
    choisi = pyqtSignal(object, object, object)     # (couche, identifiant, ``comparaison.Visee``) ; ``None`` partout : rien là
    abandonne = pyqtSignal()
    quitte = pyqtSignal()                           # l'outil n'est plus celui de la carte, quelle qu'en soit la cause

    def __init__(self, canevas, couches, proposer):
        """``couches()`` rend les couches que le panneau sait couper ; seules celles affichées répondent.
        ``proposer(couche, objet)`` rend la :class:`comparaison.Proposition` de l'objet."""
        super().__init__(canevas)
        self._canevas, self._couches, self._proposer = canevas, couches, proposer
        self._position = self._appui = None
        self._glisse = self._double = False
        self._vise = None                           # (couche, objet, géométrie dans le système de la carte)
        self._dessins: list = []
        self.bandeau = BandeauDeCarte(canevas)
        self.bandeau.termine.connect(self.abandonne)
        self.etiquette = EtiquetteDeCurseur(canevas)
        canevas.extentsChanged.connect(self._carte_changee)
        self._minuteur = QTimer(self)       # le surlignage suit le curseur sans interroger les couches à chaque pixel
        self._minuteur.setSingleShot(True)
        self._minuteur.setInterval(40)
        self._minuteur.timeout.connect(self.surligner)

    def activate(self):  # noqa: N802 — Qt
        super().activate()
        self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))

    def deactivate(self):  # noqa: N802 — Qt
        self.effacer()
        super().deactivate()
        self.quitte.emit()

    def effacer(self) -> None:
        """Plus rien de l'outil sur la carte."""
        self._minuteur.stop()
        self._oublier_les_dessins()
        for nom in ("bandeau", "etiquette"):
            element = getattr(self, nom)
            setattr(self, nom, None)
            if element is not None:
                try:
                    element.hide()
                    element.deleteLater()
                except RuntimeError:                # carte déjà détruite, et eux avec
                    pass

    def _oublier_les_dessins(self) -> None:
        dessins, self._dessins = self._dessins, []
        for element in dessins:
            try:
                self._canevas.scene().removeItem(element)
            except Exception:  # noqa: BLE001 — carte déjà détruite
                pass

    def _carte_changee(self) -> None:
        if self.bandeau is not None:
            self.bandeau.placer()

    def dire(self, compte: str, consigne: str = "") -> None:
        """Le compte des coupes, et la consigne ; sans consigne, celle d'avant reste."""
        if self.bandeau is not None:
            self.bandeau.dire(compte, consigne)

    # -- ce qu'il y a sous le curseur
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

    def _distances(self, proposition, position) -> list:
        """La distance, en pixels, du curseur à chaque coupe proposée."""
        ici = QgsGeometry.fromPointXY(self.toMapCoordinates(position))
        pixel = self._canevas.mapUnitsPerPixel() or 1.0
        return [QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in c.points]).distance(ici) / pixel for c in proposition.coupes]

    def viser(self, position):
        """``(objet, proposition, visée)`` à ``position``. Les traits dépassent l'objet : hors de tout objet, ceux
        de l'objet qu'on vient de survoler répondent encore."""
        trouve = self.objet_a(position)
        if trouve is None and self._vise is not None:
            proposition = self._proposer(self._vise[0], self._vise[1])
            distances = self._distances(proposition, position)
            if distances and min(distances) <= cmp_.TOLERANCE_TRAIT_PX:
                return self._vise, proposition, proposition.viser(distances)
        self._vise = trouve
        if trouve is None:
            return None, None, None
        proposition = self._proposer(trouve[0], trouve[1])
        return trouve, proposition, proposition.viser(self._distances(proposition, position))

    # -- dessin
    def _trait(self, points, couleur: QColor, largeur: int, motif) -> None:
        for teinte, large, style in ((QColor(255, 255, 255, 200), largeur + 2, Qt.PenStyle.SolidLine), (couleur, largeur, motif)):
            bande = QgsRubberBand(self._canevas, QgsWkbTypes.GeometryType.LineGeometry)
            bande.setColor(teinte)
            bande.setWidth(large)
            bande.setLineStyle(style)
            bande.setToGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in points]), None)
            self._dessins.append(bande)

    def surligner(self) -> None:
        """L'objet sous le curseur, ses coupes, celle que prendrait le clic, et ce qu'il ferait."""
        self._oublier_les_dessins()
        if self.etiquette is None:
            return
        objet, proposition, visee = self.viser(self._position) if self._position is not None else (None, None, None)
        if objet is None:
            self.etiquette.dire("", self._position)
            self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))
            return
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        geometrie = objet[2]
        if geometrie.type() == QgsWkbTypes.GeometryType.PointGeometry:
            geometrie = geometrie.buffer(TOLERANCE_PX * self._canevas.mapUnitsPerPixel(), 12)
        teinte = QColor(ROUGE if visee.retire else GRIS if visee.refus else JAUNE)
        surligne = QgsRubberBand(self._canevas, geometrie.type())
        surligne.setStrokeColor(teinte)
        voile = QColor(teinte)
        voile.setAlpha(35)
        surligne.setFillColor(voile)
        surligne.setWidth(2)
        surligne.setToGeometry(geometrie, None)
        self._dessins.append(surligne)
        visees = [c for i, c in enumerate(proposition.coupes) if i in visee.rangs]
        for coupe in proposition.coupes:
            if coupe not in visees and coupe.style is None:
                self._trait(coupe.points, QColor(20, 20, 20, 190), 1, Qt.PenStyle.DashLine)
        for coupe in visees:
            self._trait(coupe.points, teinte, 4, Qt.PenStyle.DashLine)
        self.etiquette.dire(visee.texte, self._position)

    # -- gestes
    def canvasPressEvent(self, event):  # noqa: N802 — Qt
        if event.button() == Qt.MouseButton.LeftButton:
            self._appui, self._glisse = event.pos(), False

    def canvasMoveEvent(self, event):  # noqa: N802 — Qt
        self._position = event.pos()
        if self._appui is not None and event.buttons() & Qt.MouseButton.LeftButton:
            if self._glisse or (event.pos() - self._appui).manhattanLength() > GLISSE_PX:
                self._glisse = True
                self._canevas.panAction(event)
            return
        self._minuteur.start()

    def canvasDoubleClickEvent(self, _event):  # noqa: N802 — Qt
        """Le second clic d'un double-clic : le premier a déjà pris l'objet, celui-ci le retirerait."""
        self._double = True

    def canvasReleaseEvent(self, event):  # noqa: N802 — Qt
        if event.button() == Qt.MouseButton.RightButton:
            self.abandonne.emit()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        glisse, double, self._glisse, self._double, self._appui = self._glisse, self._double, False, False, None
        if glisse:
            self._canevas.panActionEnd(event.pos())
            return
        if double:
            return
        self._position = event.pos()
        objet, _proposition, visee = self.viser(event.pos())
        self.choisi.emit(*((objet[0], objet[1].id(), visee) if objet is not None else (None, None, None)))
        self.surligner()                            # le même objet, dans son nouvel état

    def keyPressEvent(self, event):  # noqa: N802 — Qt
        if int(event.key()) == int(getattr(Qt.Key.Key_Escape, "value", Qt.Key.Key_Escape)):
            event.accept()
            self.abandonne.emit()
