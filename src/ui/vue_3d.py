"""La vue 3D de QGIS pilotée depuis le panneau « Coupe » (2026-12-12).

Une seule vue, créée par QGIS (``iface.createNewMapCanvas3D``) : elle suit la détection montrée par le
panneau, sur le modèle de terrain de son traitement. Le panneau en règle l'exagération des hauteurs,
l'habillage (couches affichées, relief ombré, qualité du sol), l'azimut du soleil du relief ombré, la
présence des détections, et y reporte le trait de coupe.

Règles : la vue n'est jamais créée ni détruite par l'extension (en détruire une depuis Python fait tomber
QGIS 4) ; le terrain est celui **de la vue**, celui du projet n'est pas touché ; rien n'est ajouté au projet
— le relief ombré et le trait de coupe sont des couches gardées ici, hors de l'arbre. Qt5/Qt6 : énumérés scopés.
"""
from __future__ import annotations

import logging
import math
from typing import Optional

from ..app.services import coupe as cp
from ..app.services import vue_3d as v3

logger = logging.getLogger("archeologia_pipeline")


def disponible() -> bool:
    from qgis.core import Qgis

    return v3.disponible(Qgis.versionInt())


def _rasters_du_traitement(projet, dossier) -> dict:
    """Produit → couche raster du traitement présente dans le projet (les courbes de niveau exclues)."""
    from qgis.core import QgsRasterLayer

    trouves: dict = {}
    for couche in projet.mapLayers().values():
        if not isinstance(couche, QgsRasterLayer) or not couche.isValid():
            continue
        produit = v3.produit_de(couche.source(), dossier)
        if produit and couche.renderer() is not None and couche.renderer().type() != "contour":
            trouves.setdefault(produit, couche)
    return trouves


def _images_du_traitement(projet, dossier) -> list:
    """Les images calculées du traitement présentes dans le projet (courbes de niveau exclues), dans
    l'ordre de l'arbre des couches."""
    from qgis.core import QgsRasterLayer

    return [c for c in projet.layerTreeRoot().layerOrder()
            if isinstance(c, QgsRasterLayer) and c.isValid() and v3.produit_de(c.source(), dossier)
            and c.renderer() is not None and c.renderer().type() != "contour"]


def _est_detection(couche) -> bool:
    return cp.dossier_du_traitement(couche.source()) is not None


class Vue3D:
    """Le lien entre le panneau et la vue 3D. Les réglages (``exageration``, ``habillage``, ``azimut``,
    ``detections``) se gardent d'une détection à l'autre."""

    def __init__(self, iface):
        self._iface = iface
        self._vue = None
        self._mnt = None
        self._rasters: dict = {}
        self._centre = None
        self._ombre = None            # relief ombré du MNT, hors projet
        self._trait = None            # trait de coupe et repère, hors projet
        self._zones = None            # « Zones mal couvertes » du traitement, si elle est dans le projet
        self._copies: dict = {}       # détections sans sélection, hors projet (id de la couche → copie)
        self._segment = None
        self._repere = None
        self.exageration = v3.EXAGERATION
        self.habillage = "couches"
        self.azimut = v3.AZIMUT
        self.detections = True
        self.trait = True             # le trait de coupe reporté sur le relief

    # -- état
    def ouverte(self) -> bool:
        if self._vue is None:
            return False
        import qgis._3d  # noqa: F401 — avant de recevoir une vue 3D : sans lui, sip fait tomber QGIS 3.44
        try:
            if any(v is self._vue for v in self._iface.mapCanvases3D()):
                return True
        except Exception:  # noqa: BLE001 — vue détruite côté C++
            pass
        self._vue = None
        return False

    def produits(self) -> set:
        return set(self._rasters)

    def habillages(self, couche) -> list:
        """Ce que le panneau propose pour le traitement de ``couche`` : (clé, libellé)."""
        from qgis.core import QgsProject

        dossier = cp.dossier_du_traitement(couche.source()) if couche is not None else None
        images = _images_du_traitement(QgsProject.instance(), dossier) if dossier is not None else []
        return v3.habillages([(c.id(), c.name()) for c in images])

    def possible(self, couche) -> Optional[str]:
        """``None`` si la vue peut s'ouvrir sur le traitement de ``couche`` ; sinon la phrase qui dit pourquoi
        (son modèle de terrain n'est pas dans le projet)."""
        from qgis.core import QgsProject

        dossier = cp.dossier_du_traitement(couche.source()) if couche is not None else None
        rasters = _rasters_du_traitement(QgsProject.instance(), dossier) if dossier is not None else {}
        return None if "MNT" in rasters else v3.SANS_MNT

    # -- ouvrir, suivre
    def montrer(self, couche, entite=None, recadrer: bool = False) -> Optional[str]:
        """Ouvre la vue, ou la déplace si elle l'est déjà, sur ``entite`` (sans elle : sur l'étendue de la
        carte). ``recadrer`` : vue ouverte, revenir au point de vue de départ (trois quarts, nord en haut)
        au lieu de garder celui de l'utilisateur. Rend ``None``, ou la phrase qui dit pourquoi rien ne
        s'est ouvert."""
        import qgis._3d  # noqa: F401 — avant createNewMapCanvas3D : sans lui, sip fait tomber QGIS 3.44 (2026-12-12)
        from qgis.core import QgsProject, QgsRectangle

        dossier = cp.dossier_du_traitement(couche.source())
        rasters = _rasters_du_traitement(QgsProject.instance(), dossier) if dossier is not None else {}
        if "MNT" not in rasters:
            return v3.SANS_MNT
        nouvelle = not self.ouverte()
        if nouvelle:
            for essai in range(1, 6):               # QGIS veut des noms uniques : un nom déjà pris rend ``None``
                self._vue = self._iface.createNewMapCanvas3D(v3.NOM_DE_VUE if essai == 1 else f"{v3.NOM_DE_VUE} ({essai})")
                if self._vue is not None:
                    break
            if self._vue is None:
                return v3.ECHEC
        if rasters["MNT"] is not self._mnt:
            self._ombre = None                      # autre traitement : autre relief ombré
        self._mnt, self._rasters = rasters["MNT"], rasters
        self._copies = {}                       # autre détection : style, filtre et verdicts relus
        self._zones = next((c for c in QgsProject.instance().mapLayers().values()
                            if c.isValid() and v3.est_zones_mal_couvertes(c.source(), dossier)), None)
        if not v3.habillage_possible(self.habillage, rasters,
                                     [c.id() for c in _images_du_traitement(QgsProject.instance(), dossier)]):
            self.habillage = "couches"
        geometrie = entite.geometry() if entite is not None and entite.hasGeometry() else None
        boite = geometrie.boundingBox() if geometrie is not None else self._iface.mapCanvas().extent()
        self._centre = boite.center()
        cote = v3.cote_de_scene(boite.width(), boite.height()) if geometrie is not None else max(boite.width(), boite.height())
        try:
            reglages = self._vue.mapSettings()
            if not reglages.crs().isValid():       # projet sans système de coordonnées : la scène resterait blanche
                reglages.setCrs(self._mnt.crs())
            reglages.setExtent(QgsRectangle(self._centre.x() - cote / 2, self._centre.y() - cote / 2,
                                            self._centre.x() + cote / 2, self._centre.y() + cote / 2))
            self._terrain()
            self._couches()
            camera = self._vue.cameraController()
            # Vue déjà ouverte : on garde le point de vue choisi par l'utilisateur, recentré sur la détection.
            depart = nouvelle or recadrer
            self._viser(cote * 0.6 if depart else camera.distance(), v3.INCLINAISON if depart else camera.pitch(),
                        v3.CAP if depart else camera.yaw())
        except Exception as e:  # noqa: BLE001 — la vue reste ouverte, réglable à la main
            logger.warning(f"Vue 3D ouverte sans ses réglages ({e})")
            return v3.ECHEC
        return None

    def _viser(self, distance: float, inclinaison: float, cap: float) -> None:
        from qgis.core import QgsVector3D

        camera = self._vue.cameraController()
        if self._centre is None or not hasattr(camera, "setLookingAtMapPoint"):
            return
        z, ok = self._mnt.dataProvider().sample(self._centre, 1)
        z = z if ok and z == z else 0.0
        camera.setLookingAtMapPoint(QgsVector3D(self._centre.x(), self._centre.y(), z * self.exageration),
                                    distance, inclinaison, cap)

    def bouger(self, geste: str) -> None:
        """Un geste de caméra du panneau (``v3.pose``) : la vue tourne, s'incline ou s'approche, en visant
        toujours la détection. Rien n'est intercepté : la souris de QGIS garde ses commandes."""
        if not self.ouverte():
            return
        try:
            camera = self._vue.cameraController()
            self._viser(*v3.pose(camera.distance(), camera.pitch(), camera.yaw(), geste))
        except Exception as e:  # noqa: BLE001 — la vue reste réglable à la souris
            logger.warning(f"Vue 3D : geste « {geste} » ignoré ({e})")

    # -- réglages
    def _terrain(self) -> None:
        from qgis._3d import QgsDemTerrainSettings

        terrain = QgsDemTerrainSettings()
        terrain.setLayer(self._mnt)
        terrain.setVerticalScale(self.exageration)
        terrain.setResolution(v3.MAILLAGE_TERRAIN)   # sans lui le relief fin tombe entre les mailles
        terrain.setSkirtHeight(v3.JUPE_M)
        self._vue.mapSettings().setTerrainSettings(terrain)

    def regler_exageration(self, valeur: float) -> None:
        self.exageration = v3.borne(valeur)
        if self.ouverte():
            camera = self._vue.cameraController()
            self._terrain()
            self._viser(camera.distance(), camera.pitch(), camera.yaw())

    def regler_habillage(self, cle: str) -> None:
        self.habillage = cle
        if self.ouverte():
            self._couches()

    def regler_azimut(self, degres: float) -> None:
        self.azimut = float(degres) % 360
        if self._ombre is not None:
            self._ombre.renderer().setAzimuth(self.azimut)
            self._ombre.triggerRepaint()
        if self.ouverte() and self.habillage == "ombre":
            self._couches()

    def montrer_detections(self, oui: bool) -> None:
        self.detections = bool(oui)
        if self.ouverte():
            self._couches()

    def montrer_trait(self, oui: bool) -> None:
        self.trait = bool(oui)
        if self.ouverte():
            self._couches()

    def _relief_ombre(self):
        """Le MNT du traitement rendu en relief ombré, soleil à ``azimut`` : une couche hors du projet."""
        from qgis.core import QgsHillshadeRenderer, QgsRasterLayer

        if self._ombre is None:
            self._ombre = QgsRasterLayer(self._mnt.source(), "Relief ombré", "gdal")
            rendu = QgsHillshadeRenderer(self._ombre.dataProvider(), 1, self.azimut, v3.HAUTEUR_SOLEIL)
            rendu.setZFactor(2.0)                   # un micro-relief de quelques décimètres doit accrocher la lumière
            self._ombre.setRenderer(rendu)
        return self._ombre

    def _sans_selection(self, couche):
        """Une copie de la couche de détections, sans sélection, gardée hors du projet : drapée, la sélection
        de QGIS remplirait la détection montrée d'un jaune plein, par-dessus le relief qu'on veut voir."""
        copie = self._copies.get(couche.id())
        if copie is None:
            copie = couche.clone()
            copie.removeSelection()                 # ``clone`` reprend la sélection
            self._copies[couche.id()] = copie
        return copie

    def _couches(self) -> None:
        """Ce qui est posé sur le relief, du dessus au dessous : trait de coupe, détections, habillage."""
        from qgis.core import QgsProject

        affichees = list(self._iface.mapCanvas().layers())
        image = QgsProject.instance().mapLayer(v3.couche_de(self.habillage) or "")
        if v3.couche_de(self.habillage) is not None and image is None:
            self.habillage = "couches"              # image retirée du projet entre-temps
        if self.habillage == "couches":
            couches = [self._sans_selection(c) if _est_detection(c) else c
                       for c in affichees if self.detections or not _est_detection(c)]
        else:
            fond = (image if image is not None else self._relief_ombre() if self.habillage == "ombre"
                    else next(self._rasters[p] for p in v3.PRODUITS_QUALITE if p in self._rasters))
            couches = [self._sans_selection(c) for c in affichees if _est_detection(c)] if self.detections else []
            if self.habillage == "qualite" and self._zones is not None:
                couches.append(self._zones)        # les zones mal couvertes, par-dessus la densité
            couches.append(fond)
        if self._trait is not None and self.trait:
            couches.insert(0, self._trait)
        self._vue.mapSettings().setLayers(couches)

    # -- trait de coupe et repère sur le relief
    def tracer(self, segment, repere=None) -> None:
        """Reporte sur le relief le trait de coupe (``None`` l'efface) et le point survolé sur la coupe."""
        if (segment, repere) == (self._segment, self._repere):
            return
        self._segment, self._repere = segment, repere
        if not self.ouverte():
            return
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer

        nouveau = self._trait is None
        if nouveau:
            self._trait = QgsVectorLayer(f"LineString?crs={self._mnt.crs().authid()}", "Trait de coupe", "memory")
            self._styler_le_trait()
        fournisseur = self._trait.dataProvider()
        fournisseur.truncate()
        entites = []
        if segment is not None:
            (x0, y0), (x1, y1) = segment
            trait = QgsFeature()
            trait.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(x0, y0), QgsPointXY(x1, y1)]))
            entites.append(trait)
            if repere is not None:                  # un tiret en travers du trait : le point survolé
                x, y = repere
                n = math.hypot(x1 - x0, y1 - y0) or 1.0
                r = max(n / 14, 1.5)
                ux, uy = (x1 - x0) / n, (y1 - y0) / n
                croix = QgsFeature()
                croix.setGeometry(QgsGeometry.fromPolylineXY(
                    [QgsPointXY(x + uy * r, y - ux * r), QgsPointXY(x - uy * r, y + ux * r)]))
                entites.append(croix)
        fournisseur.addFeatures(entites)
        self._trait.updateExtents()
        if nouveau:
            self._couches()
        else:
            self._trait.triggerRepaint()

    def _styler_le_trait(self) -> None:
        from qgis.core import QgsSimpleLineSymbolLayer, QgsSingleSymbolRenderer, QgsSymbol, QgsWkbTypes
        from qgis.PyQt.QtGui import QColor

        symbole = QgsSymbol.defaultSymbol(QgsWkbTypes.GeometryType.LineGeometry)
        symbole.deleteSymbolLayer(0)
        for couleur, largeur in ((QColor(255, 255, 255), 1.4), (QColor(20, 20, 20), 0.6)):   # noir sur liseré blanc
            symbole.appendSymbolLayer(QgsSimpleLineSymbolLayer(couleur, largeur))
        self._trait.setRenderer(QgsSingleSymbolRenderer(symbole))

    def oublier(self) -> None:
        """Déchargement de l'extension : la vue reste à QGIS, les couches gardées ici sont lâchées."""
        self._vue = self._mnt = self._ombre = self._trait = self._zones = None
        self._rasters, self._copies = {}, {}
