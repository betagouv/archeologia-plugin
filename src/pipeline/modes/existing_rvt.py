from __future__ import annotations

import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..geo_utils import extract_tif_transform_data
from ..coords import extract_xy_from_filename, get_raster_bounds, infer_xy_from_file
from ..constants import IGN_TILE_SIZE_M
from ..cv.external_runner import ImageProgressFn, TileProgressFn
from ..ign.products.results import needs_refresh, retirer_publication_remplacee
from ..ign.products.rvt_naming import est_lambert93
from ..output_paths import indice_base_dir, indice_tif_dir, indice_jpg_dir, intermediaires_dir
from ..tilespec import TileSpec, assign_crs_if_missing, is_degenerate_tile
from .neighbor_halo import DEFAULT_HALO_MARGIN_M, NeighborHalo, _gdal_extract, _is_fresh, fenetre_vide

try:  # fallback standalone (tests : src/ sur le path)
    from ...app.services import decoupe
except ImportError:  # pragma: no cover
    from app.services import decoupe
from ..types import LogFn, CancelCheckFn


# Tolérance d'alignement sur la grille IGN 1 km (mètres). Même sémantique
# que dans existing_mnt.py.
_ALIGN_TOLERANCE_M = 50


def _png_size(path):
    try:
        from PIL import Image
        with Image.open(str(path)) as im:
            return im.size  # (largeur, hauteur)
    except Exception:
        return None


def _tif_size(path):
    try:
        import rasterio
        with rasterio.open(str(path)) as ds:
            return (ds.width, ds.height)
    except Exception:
        pass
    # rasterio n'est pas garanti dans le Python de QGIS : sans ce repli GDAL,
    # la garde GEO-03 devenait silencieusement inopérante (PNG jamais comparé).
    try:
        from osgeo import gdal
        ds = gdal.Open(str(path))
        if ds is None:
            return None
        size = (ds.RasterXSize, ds.RasterYSize)
        ds = None
        return size
    except Exception:
        return None


def _png_consistent_with_tif(png_path, tif_path, *, png_size_fn=None, tif_size_fn=None) -> bool:
    """Vrai si le PNG a les mêmes dimensions que le TIF (même raster source).

    Garde-fou GEO-03 : si un PNG préexiste mais ne correspond pas au TIF dont on
    prend le géotransform (ex. export d'indices non rogné, 2200 px, vs TIF rogné
    2000 px), il faut le régénérer — sinon les détections sont décalées de la
    marge de dalle. Conservateur : en cas d'incertitude (lecture impossible),
    renvoie True (on ne régénère pas).
    """
    try:
        ps = (png_size_fn or _png_size)(png_path)
        ts = (tif_size_fn or _tif_size)(tif_path)
        if ps is None or ts is None:
            return True
        return tuple(ps) == tuple(ts)
    except Exception:
        return True


def _png_stale(png_path, tif_path) -> bool:
    """Vrai si la source d'inférence est plus récente que le PNG → régénérer.

    Complément mtime de la garde GEO-03 (qui ne compare que les dimensions) :
    une source RECALCULÉE aux mêmes dimensions (cache invalidé par cache_guard,
    MNT remplacé) doit régénérer le PNG — sinon ``purge_stale_cached_detections``
    garde le cache d'inférence et les détections périmées sont re-publiées.
    """
    return needs_refresh(Path(tif_path), Path(png_path))


@dataclass(frozen=True)
class ExistingRvtResult:
    total_images: int
    # total_detections du résumé du runner externe ; None si inconnu
    # (CV désactivée, fallback in-process, annulation avant le résumé).
    total_detections: Optional[int] = None
    # Mesure du run CV (2026-09-21) : {"images_inferees", "secondes"} déposée par
    # le runner externe ; None si CV désactivée, repli in-process ou annulation.
    cv_stats: Optional[Dict[str, Any]] = None


def _classify_rvt_layout(
    bounds: Tuple[float, float, float, float],
    *,
    tile_size_m: int = IGN_TILE_SIZE_M,
    tol_m: float = _ALIGN_TOLERANCE_M,
) -> str:
    """Classifie l'emprise d'un raster RVT pour choisir le flux de traitement.

    Même découpage que :func:`_classify_mnt_layout` (``existing_mnt.py``) SAUF le « standard » : ici la tolérance
    de 50 m demeure (un RVT n'est jamais rogné, « standard » ne change que le nommage), alors que le mode MNT
    exige depuis le 2026-11-02 la cellule km à ½ pixel près (son rognage perdait du terrain) :

    - ``"large"``  : largeur ou hauteur > 1 km + tolérance → on applique SAHI
      directement sur le raster complet (slicing 640 × 640 en mémoire à
      l'inférence). La limite PIL ``MAX_IMAGE_PIXELS`` est désactivée
      globalement pour permettre la conversion TIF → PNG d'une grande image
      (voir ``convert_tif_to_png.py`` et ``computer_vision_onnx.py``).
    - ``"standard"`` : ≈ 1 km aligné sur la grille IGN → comportement d'origine.
    - ``"small"``  : < 1 km ou non aligné → conservé tel quel (nom d'origine
      préservé par ``_normalized_rvt_name``).
    """
    xmin, ymin, xmax, ymax = bounds
    width = xmax - xmin
    height = ymax - ymin

    if width > tile_size_m + tol_m or height > tile_size_m + tol_m:
        return "large"

    dim_ok = abs(width - tile_size_m) <= tol_m and abs(height - tile_size_m) <= tol_m
    align_ok = (
        abs(xmin - round(xmin / tile_size_m) * tile_size_m) <= tol_m
        and abs(ymax - round(ymax / tile_size_m) * tile_size_m) <= tol_m
    )
    if dim_ok and align_ok:
        return "standard"

    return "small"


def _convert_tif_to_png_with_world(input_tif: Path, output_png: Path) -> None:
    from ..ign.products.convert_tif_to_png import convert_tif_to_png

    output_png.parent.mkdir(parents=True, exist_ok=True)
    ok = bool(convert_tif_to_png(str(input_tif), str(output_png), create_world_file=True, reference_tif_path=str(input_tif)))
    if not ok or not output_png.exists():
        raise RuntimeError(f"Échec conversion TIF->PNG: {input_tif}")


def _normalized_rvt_name(*, tif_path: Path, target_rvt: str, crs: Optional[str] = None) -> str:
    # Vérifier l'emprise réelle de la tuile pour éviter les collisions
    # de noms quand les tuiles font moins de ~1 km (ex: 350x350 à 0.5 m/px = 175 m)
    bounds = get_raster_bounds(tif_path)
    if bounds is not None:
        xmin, ymin, xmax, ymax = bounds
        width_m = xmax - xmin
        height_m = ymax - ymin
        if width_m < 900 or height_m < 900 or width_m > 1100 or height_m > 1100:
            # Pas une dalle ~1 km standard → conserver le nom d'origine
            # pour éviter que plusieurs tuiles soient renommées identiquement
            return tif_path.name

    xy = infer_xy_from_file(tif_path)
    if xy is None:
        xy = extract_xy_from_filename(tif_path.name)
    if xy is None:
        return tif_path.name
    from ..ign.products.rvt_naming import jeton_crs, prefixe_dalle  # différé : évite QGIS au top-level

    pre = prefixe_dalle(f"{int(xy.x_km):04d}", f"{int(xy.y_km):04d}", crs)
    return f"{pre}_{target_rvt}_A{jeton_crs(crs)}{tif_path.suffix}"


def _materialiser_vrt(vrt: Path, dest: Path) -> None:
    """Écrit en GeoTIFF la mosaïque virtuelle fournie (publication dans ``livrable/``) ; rien ne reste d'une
    écriture interrompue. Le fichier reçoit la date du ``.vrt`` : la fraîcheur se juge comme pour une copie."""
    from osgeo import gdal  # type: ignore

    partiel = dest.with_name(dest.name + ".partiel")
    try:
        ds = gdal.Translate(str(partiel), str(vrt), format="GTiff",
                            creationOptions=["COMPRESS=DEFLATE", "TILED=YES", "BIGTIFF=IF_SAFER"])
        if ds is None:
            raise RuntimeError(f"Lecture impossible de la mosaïque virtuelle {vrt.name}")
        ds = None
        os.replace(str(partiel), str(dest))
        shutil.copystat(str(vrt), str(dest))
    finally:
        partiel.unlink(missing_ok=True)


def _cleanup_orphans(directory: Path | None, glob_pattern: str, kept_names: set[str]) -> None:
    """Supprime les fichiers orphelins (vides ou à nom numérique) non produits par cette exécution."""
    if directory is None or not directory.exists():
        return
    try:
        for p in directory.glob(glob_pattern):
            if p.name in kept_names:
                continue
            is_empty = p.stat().st_size == 0
            if is_empty or p.stem.isdigit():
                try:
                    p.unlink()
                except Exception:
                    pass
    except Exception:
        pass


def _filtrer_aires_par_entite(output_dir: Path, run: Dict[str, Any], log) -> None:
    """Aire minimale propre à chaque entité du run (après le filtre commun, à la plus petite des aires)."""
    from ..output_paths import aires_par_entite
    a_filtrer = [(gp, aire, ex) for gp, aire, ex in aires_par_entite(output_dir, run) if gp.exists()]
    if not a_filtrer:
        return
    from ..cv.conversion_shp import _filter_gpkg_by_min_area
    for gp, aire, exemptes in a_filtrer:
        try:
            # crs du run (cv_config["crs"]) : le GeoPackage réécrit garde son étiquette.
            _filter_gpkg_by_min_area(gpkg_paths=[str(gp)], min_area_m2=aire, exempt_layers=exemptes,
                                     crs=run.get("crs") or "EPSG:2154")
            log(f"Computer Vision: aire minimale de l'entité {gp.stem} : {aire:g} m²")
        except Exception as e:  # noqa: BLE001 — même tolérance que le filtre du run (runner_shapefiles)
            log(f"Computer Vision: filtrage par aire de {gp.stem} ignoré (erreur): {e}")


def _recompter_effectifs(output_dir: Path, run: Dict[str, Any]) -> None:
    """Effectifs du bilan (``fiabilite.json``) recomptés sur les GeoPackages des entités du run, après les
    filtres d'aire ; le sidecar d'un GeoPackage vidé puis supprimé est retiré."""
    try:  # fallback standalone (tests : src/ sur le path)
        from ...app.services.fiabilite import recompter_effectifs
    except ImportError:  # pragma: no cover
        from app.services.fiabilite import recompter_effectifs
    from ..output_paths import build_entity_class_targets
    gpkgs = {gp for ent in (run or {}).get("entities") or []
             for lst in build_entity_class_targets(output_dir, [ent]).values() for gp, _ in lst}
    for gp in sorted(gpkgs):
        recompter_effectifs(gp)


def run_existing_rvt(
    *,
    existing_rvt_dir: Path,
    output_dir: Path,
    cv_config: Dict[str, Any],
    output_structure: Dict[str, Any],
    log: LogFn = lambda _: None,
    cancel_check: CancelCheckFn | None = None,
    rvt_params: Dict[str, Any] | None = None,
    global_color_map: Dict[str, Any] | None = None,
    indices_folder_name: str | None = None,
    image_progress: Optional[ImageProgressFn] = None,
    tile_progress: Optional[TileProgressFn] = None,
    on_busy: Optional[Callable[[bool], None]] = None,
    inference_tif_resolver: Optional[Callable[[Path], Optional[Path]]] = None,
    halo_margin_m: float = DEFAULT_HALO_MARGIN_M,
    prep_progress: Optional[Callable[[int, int, str], None]] = None,
    max_workers: int = 1,
    on_appareil: Optional[Callable[[Dict[str, Any]], None]] = None,
    crs: Optional[str] = None,
) -> ExistingRvtResult:
    """``crs`` : CRS du run (``ingest_plan.crs_des_entrees``), posé par les modes à rasters
    fournis : étiqueté sur les TIF publiés qui n'en portent pas et transmis aux détections
    (``cv_config["crs"]``). ``None`` (modes LiDAR) = EPSG:2154, comportement historique."""
    if not existing_rvt_dir.exists() or not existing_rvt_dir.is_dir():
        raise FileNotFoundError(f"Dossier RVT inexistant ou invalide: {existing_rvt_dir}")

    from ..ingest_plan import EXTENSIONS_INDICES, fichiers_raster

    tif_files = fichiers_raster(existing_rvt_dir, EXTENSIONS_INDICES)
    if not tif_files:
        raise FileNotFoundError(f"Aucun fichier TIF/TIFF trouvé dans {existing_rvt_dir} pour le mode existing_rvt")

    cv_enabled = bool((cv_config or {}).get("enabled", False))
    target_rvt = str((cv_config or {}).get("target_rvt", "LD"))
    # indices_folder_name permet de forcer le nom du dossier indices/<X>/
    # (ex: "RVT" en mode existing_rvt UI où les paramètres RVT sont inconnus).
    # Sinon (flux CV-post sur RVT généré par le pipeline) : on dérive le MÊME
    # dossier suffixé que resolve_rvt_tif_dir / la création, faute de quoi
    # existing_rvt_dir (suffixé) et tif_out_dir (code brut) divergeraient et les
    # TIF seraient recopiés dans un 2e dossier non suffixé.
    if indices_folder_name is not None:
        folder_name = indices_folder_name
    else:
        from ..ign.products.rvt_naming import get_rvt_folder_name  # différé : évite QGIS au top-level
        folder_name = get_rvt_folder_name(target_rvt, rvt_params or {})

    rvt_output_dir: Path | None = None
    try:
        rvt_output_dir = indice_base_dir(output_dir, folder_name)
        rvt_output_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        rvt_output_dir = None

    # png/ ne sert qu'à l'inférence CV : sans CV, ni dossier ni conversion —
    # un run existing_rvt sans détection ne doit produire aucun PNG.
    jpg_output_dir = indice_jpg_dir(output_dir, folder_name) if rvt_output_dir is not None else existing_rvt_dir
    if cv_enabled:
        jpg_output_dir.mkdir(parents=True, exist_ok=True)

    tif_out_dir = indice_tif_dir(output_dir, folder_name) if rvt_output_dir is not None else None
    if tif_out_dir is not None:
        tif_out_dir.mkdir(parents=True, exist_ok=True)

    jpg_files: List[Path] = []
    tif_transform_data: Dict[str, Any] = {}
    kept_tif_names: set[str] = set()
    kept_jpg_names: set[str] = set()

    # ── Inspection des rasters RVT (pas de pré-découpage pour les grands) ──
    # Les rasters RVT larges (> 1 km) sont traités tels quels : on laisse
    # SAHI faire son slicing 640×640 à l'inférence. Cela évite les sous-dalles
    # NoData en bord de couverture et préserve la continuité des indices.
    # La limite PIL ``MAX_IMAGE_PIXELS`` est désactivée dans
    # ``convert_tif_to_png.py`` et ``computer_vision_onnx.py`` pour autoriser
    # les grandes emprises.
    has_large = False
    tile_bounds: Dict[Path, Tuple[float, float, float, float]] = {}
    # Découpage (2026-12-17, app.services.decoupe) : un grand indice, ou des fichiers jointifs qui ne sont pas des
    # dalles de 1 km de la grille, ne donnent plus UNE image de détection par fichier (image entière en mémoire,
    # objets coupés aux joints) mais une image par dalle de 1 km, prise dans la mosaïque des fichiers avec le halo.
    # La publication des TIF reste par fichier. La détection reste au kilomètre quelle que soit la résolution :
    # les fenêtres d'analyse des modèles vont jusqu'à plusieurs centaines de mètres.
    toutes_emprises: Dict[Path, Tuple[float, float, float, float]] = {}
    plan = decoupe.Plan((), (), ())
    decoupes: set = set()
    if cv_enabled:  # information d'inférence : sans CV, ni utile ni loggée
        sources_plan = []
        for tif_path in tif_files:
            spec = TileSpec.from_raster(tif_path)
            if spec is None or is_degenerate_tile(spec):
                continue
            toutes_emprises[tif_path] = tuple(spec.bounds)
            sources_plan.append(decoupe.Source(
                tif_path, tuple(spec.bounds), max(abs(float(spec.pixel_size_x)), abs(float(spec.pixel_size_y))),
                int(spec.width_px), int(spec.height_px)))
        plan = decoupe.plan(sources_plan, cote=decoupe.KM)
        decoupes = set(plan.decoupes)
        if plan.decoupe:
            phrase = decoupe.phrase_decoupe(plan, sources_plan)
            log("Détection : " + phrase.replace("traité en", "analysé en").replace("traités comme un seul relief",
                                                                                 "analysés comme une seule image"))
        for tif_path in tif_files:
            if tif_path in decoupes:
                continue
            bounds = get_raster_bounds(tif_path)
            if bounds is not None:
                tile_bounds[tif_path] = bounds
            layout = _classify_rvt_layout(bounds) if bounds is not None else "standard"
            if layout == "large" and bounds is not None:
                has_large = True
                width = bounds[2] - bounds[0]
                height = bounds[3] - bounds[1]
                log(
                    f"RVT {tif_path.name}: emprise ≈ {width:.0f} x {height:.0f} m → "
                    f"SAHI assure le slicing à l'inférence (pas de pré-découpage)"
                )

    # Halo inter-dalles fabriqué depuis les voisins (modes sans intermediaires/,
    # ou dalle sans correspondance non rognée) : repli après le résolveur
    # explicite. Un raster large n'a pas de voisin ; une dalle seule non plus.
    neighbor_halo: Optional[NeighborHalo] = None
    if cv_enabled and halo_margin_m > 0 and not has_large and len(tile_bounds) >= 2:
        neighbor_halo = NeighborHalo(
            tile_bounds, intermediaires_dir(output_dir) / "halo" / folder_name,
            halo_margin_m, log=log,
        )

    # Option B : en mode halo, le clip aval a besoin du périmètre réellement
    # commandé = union des emprises des TIF ROGNÉS (les détections du halo
    # extérieur — donnée fabriquée — sont supprimées). Région incomplète
    # (une emprise illisible) → None : clipper partiellement couperait des
    # détections légitimes, on préfère ne pas clipper du tout.
    valid_region_bounds: Optional[List[Tuple[float, float, float, float]]] = (
        [] if (inference_tif_resolver is not None or neighbor_halo is not None or plan.decoupe) else None
    )
    # Règle du centroïde (conversion_shp / postprocessing.owned_by_cell) :
    # cellule rognée de chaque image à halo, indexée par le stem du PNG.
    cell_bounds_by_stem: Dict[str, Tuple[float, float, float, float]] = {}

    total_tif = len(tif_files)
    log(f"Traitement de {total_tif} fichiers TIF…")

    # ``valid_region_bounds`` peut passer à None en cours de fusion (dalle
    # sans emprise lisible) : les workers lisent ce drapeau figé, la décision
    # reste au thread de fusion.
    needs_bounds = valid_region_bounds is not None

    def _prepare_one(tif_path: Path) -> Optional[Dict[str, Any]]:
        """Copie + halo + PNG d'UNE dalle, sans toucher à l'état partagé.

        Le résultat est fusionné par l'appelant dans l'ordre des dalles : la
        fonction tourne donc telle quelle dans un pool de threads sans changer
        la sortie d'un run séquentiel. ``None`` = annulation demandée.
        """
        if cancel_check is not None and cancel_check():
            return None

        res: Dict[str, Any] = {}
        effective_tif_path = tif_path
        # Couplage copie→PNG : si la copie dest a été rafraîchie (source
        # remplacée, mtime de DONNÉES), le PNG doit suivre même quand son
        # mtime de GÉNÉRATION (horloge du run précédent) est plus récent que
        # la nouvelle source — sinon TIF publié neuf + détections anciennes.
        dest_refreshed = False
        if tif_out_dir is not None and tif_out_dir.resolve() != existing_rvt_dir.resolve():
            try:
                normalized_name = _normalized_rvt_name(tif_path=tif_path, target_rvt=target_rvt, crs=crs)
                est_vrt = tif_path.suffix.lower() == ".vrt"
                if est_vrt:      # une mosaïque virtuelle ne se copie pas (ses chemins casseraient) : écrite en TIF
                    normalized_name = str(Path(normalized_name).with_suffix(".tif"))
                if crs and not est_lambert93(crs):   # nom Lambert-93 d'un run d'avant la correction (2026-10-31)
                    ancien = _normalized_rvt_name(tif_path=tif_path, target_rvt=target_rvt)
                    if ancien != normalized_name:
                        retirer_publication_remplacee(
                            Path(ancien).stem, tif_dir=tif_out_dir, png_dir=jpg_output_dir, output_dir=output_dir,
                            crs=crs, sources=(existing_rvt_dir,), log=log)
                dest = tif_out_dir / normalized_name
                dest_refreshed = needs_refresh(tif_path, dest)
                if dest_refreshed:
                    if dest.name != tif_path.name:
                        log(f"RVT: renommage (coords) {tif_path.name} -> {dest.name}")
                    if est_vrt:
                        _materialiser_vrt(tif_path, dest)
                    else:
                        shutil.copy2(str(tif_path), str(dest))
                    if crs:
                        assign_crs_if_missing(dest, crs)
                effective_tif_path = dest
                res["kept_tif"] = dest.name
            except Exception:
                effective_tif_path = tif_path
        elif tif_out_dir is not None:
            # existing_rvt_dir == tif_out_dir : les TIFs sont déjà au bon endroit
            res["kept_tif"] = tif_path.name

        if not cv_enabled:
            return res
        if tif_path in decoupes:
            # Analysé par dalle (voir _image_de_cellule) : l'image entière d'un lancement précédent et ses
            # détections en cache ne doivent pas être relues (le binaire lit tout le dossier des images).
            _retirer_image_entiere(effective_tif_path.stem)
            return res

        # Option B (halo inter-dalles) : l'appelant peut résoudre une source
        # d'inférence alternative — le TIF non rogné d'intermediaires/, dont
        # la marge est de la vraie donnée voisine. Les objets à cheval sur
        # une frontière de dalle sont alors vus en entier ; les doublons de
        # la zone de recouvrement sont fusionnés en aval (espace géo).
        inference_src = effective_tif_path
        resolved = None
        if inference_tif_resolver is not None:
            try:
                resolved = inference_tif_resolver(effective_tif_path)
            except Exception:
                resolved = None
        if resolved is None and neighbor_halo is not None:
            resolved = neighbor_halo.resolve(tif_path)
        if resolved is not None and Path(resolved).exists():
            inference_src = Path(resolved)

        res["stem"] = effective_tif_path.stem
        if needs_bounds:
            res["cell_bounds"] = get_raster_bounds(effective_tif_path)

        # Le NOM du PNG reste celui du TIF rogné (stems stables : cache,
        # couches, images annotées) — seul le CONTENU vient de la source.
        jpg_path = jpg_output_dir / (effective_tif_path.stem + ".png")
        # GEO-03 : le PNG d'inférence DOIT venir du même raster que le
        # transform (inference_src). Un PNG préexistant aux mauvaises
        # dimensions (ex. PNG rogné d'un run antérieur vs source à marge)
        # est régénéré, sinon décalage de la marge.
        if jpg_path.exists() and not _png_consistent_with_tif(jpg_path, inference_src):
            log(f"PNG incohérent avec le TIF (dimensions ≠), régénération: {jpg_path.name}")
            try:
                jpg_path.unlink()
            except OSError:
                pass
        elif jpg_path.exists() and (dest_refreshed or _png_stale(jpg_path, inference_src)):
            # Source recalculée (mtime plus récent) : régénérer le PNG
            # ré-arme purge_stale_cached_detections puis la ré-inférence.
            log(f"PNG plus ancien que sa source, régénération: {jpg_path.name}")
            try:
                jpg_path.unlink()
            except OSError:
                pass
        if not jpg_path.exists():
            log(f"Conversion TIF->PNG : {inference_src.name} -> {jpg_path.name}")
            _convert_tif_to_png_with_world(inference_src, jpg_path)
        res["jpg"] = jpg_path

        pixel_width, pixel_height, x_origin, y_origin = extract_tif_transform_data(inference_src)
        if all(v is not None for v in (pixel_width, pixel_height, x_origin, y_origin)):
            res["transform"] = (float(pixel_width), float(pixel_height), float(x_origin), float(y_origin))
        return res

    def _retirer_image_entiere(stem: str) -> None:
        from ..ign.products.results import _ANNEXES_ANNOTEES, _ANNEXES_CACHE, _ANNEXES_PNG, _supprimer
        from ..output_paths import DIR_DETECTION, technique_dir

        detection = technique_dir(output_dir) / DIR_DETECTION
        _supprimer([jpg_output_dir / f"{stem}{e}" for e in _ANNEXES_PNG]
                   + [d / f"{stem}{e}" for d in sorted(detection.glob("*/raw_detections")) for e in _ANNEXES_CACHE]
                   + [d / f"{stem}{e}" for d in sorted(detection.glob("*/annotated_images"))
                      for e in _ANNEXES_ANNOTEES], (existing_rvt_dir,), log)

    dossier_cellules = intermediaires_dir(output_dir) / "halo" / folder_name

    def _image_de_cellule(cellule: "decoupe.Cellule") -> Optional[Dict[str, Any]]:
        """Image de détection d'UNE dalle découpée : « dalle + halo » pris dans la mosaïque des fichiers fournis
        (vraie donnée voisine, jamais au-delà de ce qu'ils couvrent). ``{}`` = dalle sans donnée, sautée."""
        import json

        from ..ign.products.rvt_naming import prefixe_dalle

        if cancel_check is not None and cancel_check():
            return None
        if fenetre_vide(cellule.emprise, cellule.sources):
            return {"vide": True}
        stem = (f"{prefixe_dalle(f'{cellule.nom_xy[0]:04d}', f'{cellule.nom_xy[1]:04d}', crs or 'EPSG:2154')}"
                f"_{target_rvt}{decoupe.suffixe_de_nom(cellule)}_dalle")
        # La même fenêtre que pour une dalle de 1 km fournie avec ses voisines (``NeighborHalo`` : dalle + marge
        # des quatre côtés, le hors-donnée laissé sans donnée puis écarté par ``valid_region_bounds``) : les
        # fenêtres d'analyse tombent aux mêmes endroits, donc les mêmes objets que si les dalles avaient été
        # fournies (banc du 2026-12-17 : une marge prise du seul côté couvert décalait la grille des fenêtres).
        from .neighbor_halo import halo_window
        fenetre = halo_window(cellule.emprise, float(halo_margin_m or 0.0))
        fx0, fy0, fx1, fy1 = fenetre
        entrees = sorted(p for p, b in toutes_emprises.items()
                         if b[0] < fx1 and b[2] > fx0 and b[1] < fy1 and b[3] > fy0)
        src = dossier_cellules / f"{stem}.tif"
        sidecar = src.with_suffix(".inputs.json")
        attendu = {"decoupe": decoupe.DECOUPE, "marge_m": float(halo_margin_m or 0.0),
                   "fenetre": [float(v) for v in fenetre], "voisins": sorted(p.name for p in entrees)}
        if not (src.exists() and _is_fresh(src, sidecar, attendu, entrees)):
            dossier_cellules.mkdir(parents=True, exist_ok=True)
            src.unlink(missing_ok=True)
            sidecar.unlink(missing_ok=True)
            _gdal_extract(entrees, fenetre, src)
            if crs:
                assign_crs_if_missing(src, crs)
            sidecar.write_text(json.dumps(attendu), encoding="utf-8")
        res: Dict[str, Any] = {"stem": stem, "cell_bounds": cellule.emprise}
        jpg_path = jpg_output_dir / f"{stem}.png"
        if jpg_path.exists() and (not _png_consistent_with_tif(jpg_path, src) or _png_stale(jpg_path, src)):
            jpg_path.unlink(missing_ok=True)
        if not jpg_path.exists():
            log(f"Conversion TIF->PNG : {src.name} -> {jpg_path.name}")
            _convert_tif_to_png_with_world(src, jpg_path)
        res["jpg"] = jpg_path
        pixel_width, pixel_height, x_origin, y_origin = extract_tif_transform_data(src)
        if all(v is not None for v in (pixel_width, pixel_height, x_origin, y_origin)):
            res["transform"] = (float(pixel_width), float(pixel_height), float(x_origin), float(y_origin))
        return res

    def _preparer(unite) -> Optional[Dict[str, Any]]:
        return _image_de_cellule(unite) if isinstance(unite, decoupe.Cellule) else _prepare_one(unite)

    # Parallélisation : copie (shutil), halo (GDAL) et encodage PNG (PIL) sont
    # trois appels C qui relâchent le GIL — mesuré ×2,6 à 3 workers et ×4 à 6
    # sur 12 cœurs. Les dalles sont indépendantes ; ``map`` rend les résultats
    # dans l'ordre de soumission, donc la fusion est identique au séquentiel.
    unites: list = list(tif_files) + list(plan.cellules)
    total_tif = len(unites)
    dalles_vides = 0
    workers = max(1, int(max_workers or 1)) if total_tif > 1 else 1
    pool = ThreadPoolExecutor(max_workers=workers) if workers > 1 else None
    try:
        prepared = pool.map(_preparer, unites) if pool is not None else map(_preparer, unites)
        for idx, (tif_path, res) in enumerate(zip(unites, prepared)):
            if res is None:
                # Annulation : les tâches encore en file sortent immédiatement
                # sur le même test, la main est rendue en une dalle.
                log("Annulation demandée, arrêt du traitement RVT.")
                break

            if res.get("vide"):
                dalles_vides += 1
                continue
            kept_tif = res.get("kept_tif")
            if kept_tif is not None:
                kept_tif_names.add(kept_tif)
            if "cell_bounds" in res:
                cell_bounds = res["cell_bounds"]
                if cell_bounds is None:
                    valid_region_bounds = None
                elif valid_region_bounds is not None:
                    valid_region_bounds.append(cell_bounds)
                    cell_bounds_by_stem[res["stem"]] = cell_bounds
            jpg_path = res.get("jpg")
            if jpg_path is not None:
                jpg_files.append(jpg_path)
                kept_jpg_names.add(jpg_path.name)
                if "transform" in res:
                    tif_transform_data[jpg_path.stem] = res["transform"]

            # Sous-progression UI : copie + halo + conversion PNG coûtent ~1,5 s
            # par dalle ; sur un lot de plusieurs centaines cette boucle est la
            # plus longue phase du mode, et elle n'émettait que du log technique.
            if prep_progress is not None:
                try:
                    prep_progress(idx + 1, total_tif, decoupe.nom_de_travail(tif_path)
                                  if isinstance(tif_path, decoupe.Cellule) else tif_path.name)
                except Exception:
                    pass

            if total_tif > 100 and (idx + 1) % 500 == 0:
                log(f"  … {idx + 1}/{total_tif} TIF traités")
    finally:
        if pool is not None:
            pool.shutdown(wait=True, cancel_futures=True)

    if neighbor_halo is not None and (neighbor_halo.built or neighbor_halo.reused):
        log(
            f"Halo inter-dalles depuis les voisins (marge {neighbor_halo.margin_m:g} m) : "
            f"{neighbor_halo.built} fabriqué(s), {neighbor_halo.reused} réutilisé(s), "
            f"{neighbor_halo.skipped} dalle(s) sans voisin"
        )

    if plan.decoupe:
        log(f"Détection par dalle : {len(plan.cellules) - dalles_vides} image(s) de dalle préparée(s)"
            + (f", {dalles_vides} dalle(s) sans donnée sautée(s)" if dalles_vides else ""))
        # Une image de dalle qui n'est plus au plan (fichiers retirés, zone réduite) ne doit pas être relue.
        from ..ign.products.results import _supprimer
        _supprimer([p for p in jpg_output_dir.glob("*_dalle.png") if p.name not in kept_jpg_names]
                   + [p.with_suffix(".pgw") for p in jpg_output_dir.glob("*_dalle.png")
                      if p.name not in kept_jpg_names], (existing_rvt_dir,), log)

    # Nettoyage des fichiers orphelins (vides ou numériques) non produits par cette exécution
    _cleanup_orphans(tif_out_dir, "*.tif", kept_tif_names)
    if cv_enabled:
        _cleanup_orphans(jpg_output_dir, "*.png", kept_jpg_names)

    # Computer Vision (uniquement si activée)
    # La déduplication shapefile est gérée par run_cv_on_folder (run_shapefile_dedup=True).
    # La création des VRT est déléguée à finalize_pipeline() pour éviter le double travail.
    total_detections: Optional[int] = None
    cv_stats: Dict[str, Any] = {}
    if cv_enabled and not (cancel_check is not None and cancel_check()):
        from ..cv.runner import run_cv_on_folder

        # cv_config est déjà un run_cfg unique (le caller boucle sur les runs)
        cv_config["scan_all"] = True
        if crs:
            cv_config["crs"] = crs   # étiquette des GeoPackages de détections

        # Régime large-raster : SAHI découpe une seule image géante en interne
        # → image_progress vaut 1/1, aucun signal fin. On bascule la barre en
        # indéterminé (busy) pour ne pas figer un faux pourcentage pendant
        # cette phase potentiellement longue.
        busy_large = bool(has_large and on_busy is not None)
        if busy_large:
            on_busy(True)
        try:
            total_detections = run_cv_on_folder(
                jpg_dir=jpg_output_dir,
                cv_config=cv_config,
                target_rvt=target_rvt,
                rvt_base_dir=rvt_output_dir,
                output_dir=output_dir,
                tif_transform_data=tif_transform_data,
                valid_region_bounds=valid_region_bounds or None,
                cell_bounds_by_stem=cell_bounds_by_stem or None,
                run_shapefile_dedup=True,
                global_color_map=global_color_map,
                log=log,
                cancel_check=cancel_check,
                image_progress=image_progress,
                tile_progress=tile_progress,
                stats=cv_stats,
                on_appareil=on_appareil,
            )
        finally:
            if busy_large:
                on_busy(False)
        if plan.decoupe and isinstance(cv_stats.get("remplissage"), dict):
            cv_stats["remplissage"]["en_dalles"] = True     # le conseil « fournir de plus grands rasters » tombe
        _filtrer_aires_par_entite(output_dir, cv_config, log)
        _recompter_effectifs(output_dir, cv_config)

    return ExistingRvtResult(
        total_images=len(jpg_files),
        total_detections=total_detections,
        cv_stats=cv_stats or None,
    )
