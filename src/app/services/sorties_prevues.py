"""« Ce qui sera produit » (étape 4) : les chemins du livrable que le traitement écrira.

Pur : lu dans la configuration, rendu en chemins **relatifs** au dossier de sortie
(arborescence v3, ``livrable/``). Le nom d'un dossier d'image dépend de ses réglages
(``rvt_naming.get_rvt_folder_name``, sous ``pipeline.ign.products`` dont l'import tire
QGIS) : il est importé dans la fonction, ou injecté par ``nom_dossier_indice`` pour les
tests.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from .indices_metres import RESOLUTION_REFERENCE_M, en_px
from .indices_model import all_products
from .rapport_run import NOM_RAPPORT

DIR_LIVRABLE = "livrable"
NOM_PROJET = "projet.qgs"
NOM_TRAITEMENT = "traitement.json"


#: Windows refuse un chemin de 260 caractères ou plus (zéro final compris) à un programme qui n'a pas déclaré
#: les chemins longs — le Python de QGIS ne le fait pas (constat 2026-12-02 : 259 écrit, 265 refusé, alors que
#: ``LongPathsEnabled`` valait 1 sur le poste).
LIMITE_CHEMIN_WINDOWS = 259
_DALLE = "LHD_FXX_0000_0000_"   # nom de dalle du plugin (rvt_naming.prefixe_dalle)


def _nom_dossier_indice(key: str, rvt_params: Dict[str, Any]) -> str:
    try:
        from ...pipeline.ign.products.rvt_naming import get_rvt_folder_name  # différé : QGIS
    except ImportError:   # tests : ``app`` est une racine, pas ``src.app``
        from pipeline.ign.products.rvt_naming import get_rvt_folder_name

    return get_rvt_folder_name(key, rvt_params)


def plus_long_chemin(
    dossiers_indices: Iterable[str],
    modeles: Iterable[Tuple[str, str]],
    *,
    images_annotees: bool,
    nuages: bool,
) -> int:
    """Longueur du plus long chemin que le traitement écrira **sous** le dossier de sortie, séparateur de tête
    compris. ``modeles`` : couples (dossier du modèle, dossier de l'indice qu'il lit) ; ``nuages`` : le
    traitement part de nuages de points (fichiers ``_merged_`` de ``technique/intermediaires``)."""
    # ponytail: noms de dalle du plugin seulement ; des MNT fournis sous un nom plus long ne sont pas vus
    # ici, write_world_file et le journal les rattrapent. Lire les noms du dossier source si le cas se présente.
    chemins = ["/livrable/rapport_vignette.png"]
    for d in dossiers_indices:
        chemins.append(f"/livrable/indices/{d}/tif/{_DALLE}{d}_A_LAMB93.tif")
        if nuages:
            chemins.append(f"/technique/intermediaires/{_DALLE}PTS_LAMB93_IGN69_merged_{d}.tif.calcul")
    for modele, d in modeles:
        image = f"{_DALLE}{d}_A_LAMB93"
        fin = f"annotated_images/{image}_detections.pgw" if images_annotees else f"raw_detections/{image}.json"
        chemins.append(f"/technique/detection/{modele}/{fin}")
    return max(len(c) for c in chemins)


def erreur_chemin_trop_long(output_dir: Any, longueur_relative: int) -> Optional[str]:
    """Message bloquant si ``output_dir`` + le plus long chemin prévu dépasse la limite de Windows."""
    total = len(str(output_dir)) + longueur_relative
    if total <= LIMITE_CHEMIN_WINDOWS:
        return None
    return (
        f"Le dossier de sortie est trop profond pour Windows : le traitement y écrirait des chemins de {total} "
        f"caractères, pour {LIMITE_CHEMIN_WINDOWS} au plus. Choisissez un dossier de sortie dont le chemin est "
        f"plus court d'au moins {total - LIMITE_CHEMIN_WINDOWS} caractères, par exemple près de la racine d'un disque"
    )


def resolution_prevue(config: dict) -> Optional[float]:
    """Résolution (m/px) des données du traitement configuré : réglée (modes LiDAR), ou lue sur le premier raster
    fourni (MNT ou indices existants). ``None`` tant que le dossier n'est pas choisi."""
    files = (config.get("app") or {}).get("files") or {}
    mode = str(files.get("data_mode") or "ign_laz")
    if mode in ("ign_laz", "local_laz"):
        try:
            return float((config.get("processing") or {}).get("mnt_resolution") or RESOLUTION_REFERENCE_M)
        except (TypeError, ValueError):
            return RESOLUTION_REFERENCE_M
    cle = "existing_rvt_dir" if mode == "existing_rvt" else "existing_mnt_dir"
    dossier = str(files.get(cle) or "").strip()
    if not dossier:
        return None
    from ...pipeline.ingest_plan import resolution_des_entrees   # différé : rasterio
    return resolution_des_entrees(dossier, ("tif", "tiff", "asc", "vrt"), defaut=0.0) or None


def sorties_prevues(
    config: dict,
    *,
    nom_dossier_indice: Optional[Callable[[str, Dict[str, Any]], str]] = None,
) -> List[str]:
    """Chemins relatifs du livrable, dans l'ordre où on les cherche : le projet QGIS,
    le rapport, la trace, puis un dossier par image cochée et un par structure.
    Depuis des indices de visualisation existants, aucun produit n'est calculé."""
    files = (config.get("app") or {}).get("files") or {}
    mode = str(files.get("data_mode") or "ign_laz")
    proc = config.get("processing") or {}
    cv = config.get("computer_vision") or {}
    nommer = nom_dossier_indice or _nom_dossier_indice
    out = [
        f"{DIR_LIVRABLE}/{NOM_PROJET}",
        f"{DIR_LIVRABLE}/{NOM_RAPPORT}",
        f"{DIR_LIVRABLE}/{NOM_TRAITEMENT}",
    ]
    if mode != "existing_rvt":
        produits = proc.get("products") or {}
        # Rayons réglés en mètres : le nom du dossier porte les pixels reçus à la résolution du MNT.
        params = en_px(config.get("rvt_params") or {}, resolution_prevue(config) or RESOLUTION_REFERENCE_M)
        for p in all_products():
            if produits.get(p.key):
                out.append(f"{DIR_LIVRABLE}/indices/{nommer(p.key, params)}/tif/")
    if cv.get("enabled"):
        for run in cv.get("runs") or []:
            for e in run.get("entities") or []:
                slug = str(e.get("slug") or e.get("id") or "").strip()
                if slug:
                    out.append(f"{DIR_LIVRABLE}/detections/{slug}/")
    return out
