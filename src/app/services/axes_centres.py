"""Axes des linéaires et centres des ponctuelles, en plus des polygones (demande du 2026-12-01).

Certains utilisateurs veulent une ligne simple qui passe par le centre des linéaires (talus, parcellaire…)
et un point au centre des détections ponctuelles (charbonnières, fours, enclos…). Écrits à la finalisation,
après le lissage, le croisement avec le contexte moderne et le marquage des doublons : ils reprennent tous
les attributs de leur polygone (fiabilité, contexte, validation), donc la même légende.

Rangés à part, dans ``detections/<structure>/_axes_centres/<structure>.gpkg`` : les lecteurs qui COMPTENT
les détections (bilan, croisement, verdicts de validation, compte des couches) ne les voient pas — un
dossier commençant par « _ » est écarté par ``contexte_gpkg.couches_de_detections`` et hors du motif
``detections/*/*.gpkg`` ; seule la collecte des couches à charger (``finalize_service._collect_shapefiles``)
les prend, et le chargement les ouvre décochées.
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Callable, Tuple

DOSSIER = "_axes_centres"
SORTE_AXES = "axes"
SORTE_CENTRES = "centres"
SEP = " · "


def nom_derive(couche: str, sorte: str) -> str:
    """« Parcellaire · axes », « Charbonnières · centres »."""
    return f"{couche}{SEP}{sorte}"


def source_du_derive(gpkg, couche: str) -> Tuple[Path, str, bool]:
    """``(GeoPackage source, couche source, dérivée ?)`` : la couleur, l'entité et la légende de fiabilité
    d'une couche dérivée sont celles de son polygone."""
    p = Path(gpkg)
    if p.parent.name != DOSSIER:
        return p, couche, False
    base = couche
    for sorte in (SORTE_AXES, SORTE_CENTRES):
        if couche.endswith(SEP + sorte):
            base = couche[: -len(SEP + sorte)]
    return p.parent.parent / p.name, base, True


def ecrire(det_dir, annule: Callable[[], bool] = lambda: False) -> int:
    """Écrit les axes (structures linéaires) et les centres (les autres) de chaque couche de détections de
    ``det_dir`` ; remplace ceux d'un traitement précédent. Rend le nombre de couches écrites."""
    import geopandas as gpd

    try:  # paquet du plugin dans QGIS ; src/ sur le path en standalone
        from ...pipeline.cv.formes import axe, centre
    except ImportError:  # pragma: no cover
        from pipeline.cv.formes import axe, centre
    from .contexte_gpkg import couches_de_detections
    from .contexte_moderne import est_lineaire

    det_dir = Path(det_dir)
    for ancien in det_dir.glob(f"*/{DOSSIER}"):
        shutil.rmtree(ancien, ignore_errors=True)
    n = 0
    for gpkg, couche in couches_de_detections(det_dir):
        if annule():
            break
        gdf = gpd.read_file(gpkg, layer=couche)
        gdf = gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty]
        if gdf.empty:
            continue
        lineaire = est_lineaire(couche)
        derive = gdf.copy()
        derive["geometry"] = gdf.geometry.apply(axe if lineaire else centre)
        derive = gpd.GeoDataFrame(derive, geometry="geometry", crs=gdf.crs)
        cible = gpkg.parent / DOSSIER / gpkg.name
        cible.parent.mkdir(parents=True, exist_ok=True)
        derive.to_file(cible, layer=nom_derive(couche, SORTE_AXES if lineaire else SORTE_CENTRES), driver="GPKG")
        n += 1
    return n
