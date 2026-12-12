"""Ouvre la vue 3D de QGIS autour d'une détection, sur le modèle de terrain de son traitement (2026-12-12).

Trois règles : la vue est créée par QGIS (``iface.createNewMapCanvas3D``), jamais par l'extension — en
détruire une depuis Python fait tomber QGIS 4 ; le terrain est celui **de la vue**, le terrain du projet de
l'utilisateur n'est pas touché ; rien n'est ajouté au projet. Qt5/Qt6 : énumérés scopés.
"""
from __future__ import annotations

import logging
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


def ouvrir(iface, couche, entite=None, qualite: bool = False) -> Optional[str]:
    """Ouvre la vue ; rend ``None``, ou la phrase qui dit pourquoi elle ne s'est pas ouverte. ``qualite`` :
    draper la Densité (sinon la Couverture) du traitement plutôt que les couches affichées."""
    from qgis._3d import QgsDemTerrainSettings
    from qgis.core import QgsProject, QgsRectangle, QgsVector3D

    projet = QgsProject.instance()
    dossier = cp.dossier_du_traitement(couche.source())
    rasters = _rasters_du_traitement(projet, dossier) if dossier is not None else {}
    mnt = rasters.get("MNT")
    if mnt is None:
        return v3.SANS_MNT
    drape = next((rasters[p] for p in v3.PRODUITS_QUALITE if p in rasters), None)
    if qualite and drape is None:
        return v3.SANS_QUALITE

    geometrie = entite.geometry() if entite is not None and entite.hasGeometry() else None
    boite = geometrie.boundingBox() if geometrie is not None else iface.mapCanvas().extent()
    centre = boite.center()
    cote = v3.cote_de_scene(boite.width(), boite.height()) if geometrie is not None else max(boite.width(), boite.height())
    nom = v3.nom_de_vue(couche.name(), entite.id() if entite is not None else None)
    vue = None
    for essai in range(1, 6):                       # QGIS veut des noms uniques : un nom déjà pris rend ``None``
        vue = iface.createNewMapCanvas3D(nom if essai == 1 else f"{nom} ({essai})")
        if vue is not None:
            break
    if vue is None:
        return v3.ECHEC
    try:
        reglages = vue.mapSettings()
        if not reglages.crs().isValid():           # projet sans système de coordonnées : la scène resterait blanche
            reglages.setCrs(mnt.crs())
        terrain = QgsDemTerrainSettings()
        terrain.setLayer(mnt)
        terrain.setVerticalScale(v3.EXAGERATION)
        reglages.setTerrainSettings(terrain)
        reglages.setExtent(QgsRectangle(centre.x() - cote / 2, centre.y() - cote / 2,
                                        centre.x() + cote / 2, centre.y() + cote / 2))
        if qualite:
            reglages.setLayers([couche, drape])
        camera = vue.cameraController()
        if hasattr(camera, "setLookingAtMapPoint"):
            z, ok = mnt.dataProvider().sample(centre, 1)
            camera.setLookingAtMapPoint(QgsVector3D(centre.x(), centre.y(), (z if ok else 0.0) * v3.EXAGERATION),
                                        cote * 0.6, 40.0, 0.0)
    except Exception as e:  # noqa: BLE001 — la vue reste ouverte, réglable à la main
        logger.warning(f"Vue 3D ouverte sans ses réglages ({e})")
        return v3.ECHEC
    return None
