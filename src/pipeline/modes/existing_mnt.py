from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

from ..coords import extract_xy_from_filename, get_raster_bounds, infer_xy_from_file
from ..executables import trouver_executable

try:  # fallback standalone (tests : src/ sur le path)
    from ...app.services import decoupe
    from ...app.services.rvt_kernel_context import marge_requise_m, raster_context_warnings, tiled_context_warnings
except ImportError:  # pragma: no cover
    from app.services import decoupe
    from app.services.rvt_kernel_context import marge_requise_m, raster_context_warnings, tiled_context_warnings
from ..subprocess_utils import run_subprocess_cancellable
from ..ign.products.crop import copy_products_without_crop, crop_final_products
from ..ign.products.indices import create_visualization_products
from ..ign.products.results import copy_final_products_to_results
from ..constants import IGN_TILE_SIZE_M
from ..tilespec import TileSpec, assign_crs_if_missing, disambiguate, is_degenerate_tile, make_uid
from ..types import CancelCheckFn, LogFn
from .neighbor_halo import DEFAULT_HALO_MARGIN_M, _gdal_extract, _is_fresh, fenetre_dans_enveloppe, halo_inputs


# Marge (mètres) au-delà de 1 km d'emprise qui fait passer un MNT en "large", et qui fait dire
# « d'environ 1 km » au motif d'une petite emprise. Elle ne décide PLUS du "standard" (2026-11-02) :
# une dalle n'est standard que si son rognage à la cellule km ne perd ni n'ajoute aucun pixel.
_ALIGN_TOLERANCE_M = 50


@dataclass(frozen=True)
class ExistingMntResult:
    total: int          # dalles ayant produit une sortie (« processed »)
    candidates: int = 0  # dalles candidates entrées dans la boucle — permet au
    #                     runner de passer un tiles_total honnête (0/N → ❌) ; les dalles sans donnée d'un
    #                     grand raster découpé n'en sont pas
    vides: int = 0       # dalles d'un grand raster découpé sautées faute de donnée
    decoupes: int = 0    # fichiers traités en dalles (0 : aucun découpage)
    dalles: int = 0      # dalles découpées dans ces fichiers, vides comprises


def _infer_tile_coords_from_mnt(mnt_path: Path, log: LogFn) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    inferred = infer_xy_from_file(mnt_path)
    if inferred is not None:
        x_str = f"{int(inferred.x_km):04d}"
        y_str = f"{int(inferred.y_km):04d}"
        tile_name = f"MNT_EXT_{x_str}_{y_str}"
        log(f"Coordonnées MNT déduites via metadata: x={x_str}, y={y_str} (tile={tile_name})")
        return x_str, y_str, tile_name

    xy = extract_xy_from_filename(mnt_path.name)
    if xy is not None:
        x_str = f"{int(xy.x_km):04d}"
        y_str = f"{int(xy.y_km):04d}"
        tile_name = mnt_path.stem
        log(f"Coordonnées MNT déduites du nom de fichier (fallback): x={x_str}, y={y_str}")
        return x_str, y_str, tile_name

    log(f"Impossible de déduire les coordonnées via metadata et nom: {mnt_path.stem}")
    return None, None, None


def _large_tile_name_for(
    mnt_path: Path,
    bounds: Tuple[float, float, float, float],
    crs: str = "EPSG:2154",
) -> str:
    """Produit un ``current_tile_name`` pour un MNT traité d'un seul bloc.

    Le pipeline interne RVT attend un nom de la forme
    ``LHD_FXX_{x}_{y}_MNT.tif`` : plusieurs étages en aval
    (``copy_products_without_crop``, ``copy_final_products_to_results``,
    conversion shapefile) appellent :func:`extract_xy_from_tile_name` qui
    prend ``parts[2]`` / ``parts[3]``. Pour un MNT de grande emprise qui
    n'est pas une dalle IGN 1 km, on dérive donc x/y depuis le coin
    nord-ouest des bornes (dans le CRS du MNT, pareil que pour les tuiles IGN
    classiques), et on préserve le stem d'origine après coup pour
    garantir l'unicité du nom quand deux MNT différents partagent le même
    coin NW au kilomètre près.

    - Format final : ``LHD_FXX_{xxxx}_{yyyy}_EXT_{safe_stem}`` en EPSG:2154,
      ``EPSG_<code>_{xxxx}_{yyyy}_EXT_{safe_stem}`` dans un autre CRS (``rvt_naming.prefixe_dalle``).
    - Les caractères non alphanumériques du stem sont remplacés par ``_``
      pour rester compatible avec GDAL / QGIS et éviter les collisions
      entre tokens.
    - Un éventuel suffixe ``_MNT`` final du stem est retiré pour ne pas
      produire ``*_MNT_MNT.tif``.
    """
    import re

    from ..coords import _infer_xy_from_bounds  # type: ignore[attr-defined]

    xmin, _ymin, _xmax, ymax = bounds
    xy = _infer_xy_from_bounds(xmin, ymax)
    if xy is None:
        # Fallback robuste : arrondi vers le bas au km
        x_km = int(xmin // 1000)
        y_km = int(ymax // 1000)
    else:
        x_km = xy.x_km
        y_km = xy.y_km

    stem = mnt_path.stem
    if stem.lower().endswith("_mnt"):
        stem = stem[:-4]
    safe_stem = re.sub(r"[^0-9A-Za-z]+", "_", stem).strip("_")
    safe_stem = safe_stem or "EXT"

    from ..ign.products.rvt_naming import prefixe_dalle

    return f"{prefixe_dalle(f'{x_km:04d}', f'{y_km:04d}', crs)}_EXT_{safe_stem}"


def _classify_mnt_layout(
    bounds: Tuple[float, float, float, float],
    *,
    pixel_m: Optional[float] = None,
    tile_size_m: int = IGN_TILE_SIZE_M,
    tol_m: float = _ALIGN_TOLERANCE_M,
) -> str:
    """Classifie l'emprise d'un MNT pour choisir le flux de traitement adapté.

    - ``"large"``  : largeur ou hauteur > 1 km + tolérance → on traite le
      raster d'un seul bloc (RVT calculés sur l'emprise complète, CV délégué
      à SAHI qui fera son propre slicing 640 × 640 à l'inférence). Pas de
      pré-découpage en sous-dalles 1 km : évite les bordures NoData inutiles
      et garantit la cohérence des indices RVT au travers de la scène.
    - ``"standard"`` : la cellule km elle-même, chaque bord à ½ pixel (``pixel_m``) au plus de la
      grille (dalle LiDAR HD IGN : coins à 0,25 m pour des pixels de 0,5 m) → nommage IGN, marge
      inter-dalles et rognage à la cellule, qui ne perd ni n'ajoute alors aucun pixel. Décision du
      2026-11-02 (point 32) : la tolérance de 50 m rangeait ici une fenêtre de 1 010 m décalée de
      18-26 m (gb_sct), que le rognage amputait de 6 % avec des bandes NoData. ``pixel_m`` inconnu :
      bords exacts exigés.
    - ``"small"``  : tout le reste sous la limite du « large » → pas de crop, on conserve l'emprise
      native pour ne pas introduire de NoData autour.
    """
    xmin, ymin, xmax, ymax = bounds
    width = xmax - xmin
    height = ymax - ymin

    if width > tile_size_m + tol_m or height > tile_size_m + tol_m:
        return "large"

    if decoupe.est_standard(bounds, pixel_m, float(tile_size_m)):
        return "standard"

    return "small"


def _motif_petite_emprise(
    bounds: Tuple[float, float, float, float], *, tile_size_m: int = IGN_TILE_SIZE_M, tol_m: float = _ALIGN_TOLERANCE_M,
) -> str:
    """Pourquoi un MNT est classé « small » (:func:`_classify_mnt_layout`), en mots : trop petit, ou d'environ
    1 km mais non aligné (un 1 011 m était annoncé « < 1 km », de_sh 2026-11-01)."""
    w, h = bounds[2] - bounds[0], bounds[3] - bounds[1]
    taille = f"emprise {round(w):,} × {round(h):,} m".replace(",", " ")
    if round(w) == round(h) == tile_size_m:   # cellule à l'arrondi près, mais un bord à plus d'½ pixel
        return f"{taille} : pas exactement la cellule du km (un bord à plus d'un demi-pixel)"
    if abs(w - tile_size_m) <= tol_m and abs(h - tile_size_m) <= tol_m:
        return f"{taille} non alignée sur la grille de 1 km"
    return f"{taille}, plus petite qu'une dalle de 1 km"

def _bilan_marge(etendues: int, sans_voisine: int, seuls: int, marge_m: float = DEFAULT_HALO_MARGIN_M,
                 decoupees: int = 0, fichiers: int = 0, vides: int = 0) -> str:
    """Ligne de bilan de la marge inter-dalles, sur TOUT le lot (point 33, 2026-11-02 : « 0 dalle(s) étendue(s)
    …, 1 sans voisin » taisait les 33 fenêtres hors grille). Vide si aucun MNT n'a été traité. ``marge_m`` : la
    marge de calcul des indices (2026-11-18)."""
    def n(k: int, un: str, plusieurs: str) -> str:
        return f"{k} {un if k == 1 else plusieurs}"

    parts = []
    if etendues:
        m = f"de {marge_m:g} m depuis"
        parts.append(n(etendues, f"dalle étendue {m} ses voisines", f"dalles étendues {m} leurs voisines"))
    if sans_voisine:
        parts.append(n(sans_voisine, "dalle de 1 km sans voisine", "dalles de 1 km sans voisine"))
    if seuls:
        if not (etendues or sans_voisine):
            parts.append("aucune dalle de 1 km sur la grille")
        parts.append(n(seuls, "MNT traité seul (isolé, hors grille du km)",
                       "MNT traités seuls (isolés, hors grille du km)"))
    if decoupees or vides:
        parts.append(n(decoupees, "dalle découpée", "dalles découpées") + " dans "
                     + n(fichiers, "fichier", "fichiers")
                     + (f", {n(vides, 'sans donnée sautée', 'sans donnée sautées')}" if vides else ""))
    return "Marge inter-dalles : " + " ; ".join(parts) if parts else ""


def _copy_source_mnt_to_temp(
    *,
    source_path: Path,
    temp_mnt_path: Path,
    gdal_translate: Optional[str],
    log: LogFn = lambda _: None,
    cancel_check: CancelCheckFn | None = None,
) -> None:
    """Matérialise le MNT source dans temp_dir sous le nom attendu par RVT.

    Lève :class:`PipelineCancelled` si l'annulation est demandée pendant la
    conversion .asc (le process est tué et le TIF partiel supprimé).
    """
    if temp_mnt_path.exists():
        # Fraîcheur, pas simple existence : copy2 préserve le mtime du MNT
        # source — un fichier source REMPLACÉ (plus récent) est re-matérialisé.
        from ..ign.products.results import needs_refresh

        if temp_mnt_path.stat().st_size > 0 and not needs_refresh(source_path, temp_mnt_path):
            return
        # Résidu 0 octet d'un crash antérieur (AUDIT v2 ROB-16) ou copie
        # périmée : on rematérialise.
        temp_mnt_path.unlink(missing_ok=True)
    suffix = source_path.suffix.lower()
    if suffix in (".tif", ".tiff"):
        shutil.copy2(str(source_path), str(temp_mnt_path))
    elif suffix == ".asc":
        if not gdal_translate:
            raise FileNotFoundError("gdal_translate introuvable (PATH et dossiers de QGIS)")
        log(
            f"Conversion ASC→TIF : {source_path.name} "
            f"(peut être long sur une grande emprise)…"
        )
        cmd = [gdal_translate, str(source_path), str(temp_mnt_path)]
        r = run_subprocess_cancellable(cmd, cancel=cancel_check, output_path=temp_mnt_path)
        if r.returncode != 0:
            # Ne JAMAIS laisser la sortie partielle : au re-run dans le même
            # dossier, l'early-return ci-dessus la réutiliserait et les
            # indices RVT seraient calculés sur des données tronquées
            # (AUDIT v2 ROB-16 ; run_subprocess_cancellable ne supprime la
            # sortie que sur ANNULATION, pas sur échec).
            try:
                temp_mnt_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise RuntimeError(r.stderr or r.stdout)
        log(f"Conversion ASC→TIF terminée : {temp_mnt_path.name}")
    else:
        raise ValueError(f"Format MNT non supporté: {source_path.suffix}")


def _marge_au_pixel(spec: Optional[TileSpec], margin_m: float) -> float:
    """Marge arrondie au pixel de la dalle (la grille du MNT étendu reste celle de la dalle)."""
    pas = abs(float(spec.pixel_size_x)) if spec is not None and spec.pixel_size_x else 0.0
    return round(margin_m / pas) * pas if pas else margin_m


def _voisines_utiles(
    mnt_path: Path, tiles: Dict[Path, Tuple[float, float, float, float]], marge_m: float,
) -> Tuple[list, Optional[Tuple[float, float, float, float]]]:
    """``(sources, fenêtre)`` de la marge inter-dalles d'une dalle, ou ``([], None)`` sans voisine utile. Pur.

    ``halo_inputs`` → :func:`fenetre_dans_enveloppe` → seules les dalles qui INTERSECTENT la fenêtre (aire > 0) :
    une diagonale retenue par ``halo_inputs`` ne fait que toucher une fenêtre étendue d'un seul côté, BuildVRT la
    sautait (lot en L, 2026-11-02). Source unique du « avec voisines » : extraction ET avertissements de noyau."""
    if mnt_path not in tiles:
        return [], None
    inputs = halo_inputs(mnt_path, tiles, marge_m)
    fx0, fy0, fx1, fy1 = fenetre = fenetre_dans_enveloppe(
        tiles[mnt_path], marge_m, [tiles[p] for p in inputs if p != mnt_path])
    inputs = [p for p in inputs if tiles[p][0] < fx1 and tiles[p][2] > fx0 and tiles[p][1] < fy1 and tiles[p][3] > fy0]
    return (inputs, fenetre) if len(inputs) >= 2 else ([], None)


def _materialiser_mnt_avec_marge(
    mnt_path: Path,
    tiles: Dict[Path, Tuple[float, float, float, float]],
    temp_mnt_path: Path,
    margin_m: float,
    log: LogFn,
) -> bool:
    """MNT de travail d'une dalle STANDARD = dalle + ``margin_m`` découpés dans un VRT des MNT FOURNIS (audit
    Fable 2026-11-02, P2) : les indices sont calculés avec la vraie donnée voisine puis rognés à la cellule — plus
    de couture aux joints. Côté sans voisine, pas de marge (:func:`fenetre_dans_enveloppe`) ; la marge est arrondie
    au pixel de la dalle (grille inchangée) ; non-couvert au NoData de la source, -9999 à défaut (jamais 0).

    Fraîcheur par sidecar ``<dalle>_MNT.inputs.json`` (marge + voisines) et mtimes, comme ``NeighborHalo``.
    Renvoie False (et retire un MNT étendu d'un run précédent, que la copie croirait à jour) sans voisine ou
    si l'extraction échoue : l'appelant copie alors la dalle seule, comme avant."""
    import json

    sidecar = temp_mnt_path.with_suffix(".inputs.json")

    def _abandon() -> bool:
        if sidecar.exists():
            temp_mnt_path.unlink(missing_ok=True)
            sidecar.unlink(missing_ok=True)
        return False

    spec = TileSpec.from_raster(mnt_path)
    inputs, fenetre = _voisines_utiles(mnt_path, tiles, _marge_au_pixel(spec, margin_m))
    if not inputs:
        return _abandon()
    attendu = {"marge_m": float(margin_m), "voisins": sorted(p.name for p in inputs)}
    if temp_mnt_path.exists() and _is_fresh(temp_mnt_path, sidecar, attendu, inputs):
        return True
    nodata = spec.nodata if spec is not None and spec.nodata is not None else -9999.0
    try:
        temp_mnt_path.unlink(missing_ok=True)
        _gdal_extract(inputs, fenetre, temp_mnt_path, nodata=nodata)
    except Exception as exc:  # noqa: BLE001 — repli sur la dalle seule, dit au journal
        log(f"Marge inter-dalles impossible pour {mnt_path.name} ({exc}) — indices calculés sur la dalle seule")
        temp_mnt_path.unlink(missing_ok=True)
        sidecar.unlink(missing_ok=True)
        return False
    sidecar.write_text(json.dumps(attendu), encoding="utf-8")
    return True


def _ramener_au_halo(temp_dir: Path, tile: str, products: Dict[str, bool], rvt_params: Dict[str, Any],
                     fenetre: Tuple[float, float, float, float], log: LogFn) -> None:
    """Intermédiaires d'une dalle calculée sur une marge plus large que le halo de la détection (2026-11-18 : la
    marge suit le plus grand rayon des indices) ramenés à « dalle + halo » : la détection lit ces fichiers, ses
    images et son cache restent ceux d'une marge de 50 m. Les valeurs, calculées sur la grande marge, sont justes."""
    import os

    from osgeo import gdal

    from ..ign.products.rvt_naming import get_rvt_temp_filename

    x0, y0, x1, y1 = fenetre
    for produit, voulu in (products or {}).items():
        if not voulu or produit in ("MNT", "DENSITE", "COUVERTURE"):
            continue
        tif = temp_dir / get_rvt_temp_filename(produit, tile, rvt_params)
        b = get_raster_bounds(tif) if tif.is_file() else None
        if b is None or (b[0] >= x0 - 1e-6 and b[1] >= y0 - 1e-6 and b[2] <= x1 + 1e-6 and b[3] <= y1 + 1e-6):
            continue   # absent, ou déjà à la taille du halo (dalle réutilisée)
        tmp = tif.with_name(tif.stem + ".halo.tif")
        try:
            gdal.Translate(str(tmp), str(tif), projWin=[x0, y1, x1, y0])
            os.replace(tmp, tif)
        except Exception as exc:  # noqa: BLE001 — la détection lira alors l'image entière, juste mais plus grande
            tmp.unlink(missing_ok=True)
            log(f"Intermédiaire {tif.name} non ramené au halo de la détection ({exc})")


def _source_de(chemin: Path, spec: TileSpec) -> "decoupe.Source":
    return decoupe.Source(chemin, tuple(spec.bounds), max(abs(float(spec.pixel_size_x)), abs(float(spec.pixel_size_y))),
                          int(spec.width_px), int(spec.height_px))


def _cellule_vide(emprise: Tuple[float, float, float, float], sources: Tuple[Path, ...]) -> bool:
    """Vrai si AUCUN des fichiers de la cellule n'y porte de donnée. « Sans donnée » ne se devine jamais : il faut
    un NoData déclaré ou un masque ; sinon la cellule est calculée (même règle que le contrôle des entrées). Le
    trou d'une mosaïque virtuelle ou d'un GeoTIFF creux se voit sans lecture (``GetDataCoverageStatus``) ; le
    reste se lit, sur la cellule exacte, sans la marge."""
    import numpy as np
    from osgeo import gdal

    x0, y0, x1, y1 = emprise
    for chemin in sources:
        ds = gdal.Open(str(chemin))
        if ds is None:
            return False
        gt = ds.GetGeoTransform()
        if gt[2] or gt[4] or not gt[1] or not gt[5]:
            return False
        c0 = max(0, int(round((x0 - gt[0]) / gt[1])))
        c1 = min(ds.RasterXSize, int(round((x1 - gt[0]) / gt[1])))
        l0 = max(0, int(round((y1 - gt[3]) / gt[5])))
        l1 = min(ds.RasterYSize, int(round((y0 - gt[3]) / gt[5])))
        if c1 <= c0 or l1 <= l0:
            continue
        bande = ds.GetRasterBand(1)
        try:
            etat, _pct = bande.GetDataCoverageStatus(c0, l0, c1 - c0, l1 - l0)
            if etat == gdal.GDAL_DATA_COVERAGE_STATUS_EMPTY:
                continue
        except Exception:  # noqa: BLE001 — pilote sans cette information : on lit
            pass
        nodata = bande.GetNoDataValue()
        masque_propre = bool(bande.GetMaskFlags() & (gdal.GMF_PER_DATASET | gdal.GMF_ALPHA))
        if nodata is None and not masque_propre:
            return False
        for ligne in range(l0, l1, 1024):     # par bandes de lignes : mémoire bornée quelle que soit la cellule
            n = min(1024, l1 - ligne)
            if masque_propre:
                if bande.GetMaskBand().ReadAsArray(c0, ligne, c1 - c0, n).any():
                    return False
                continue
            a = bande.ReadAsArray(c0, ligne, c1 - c0, n)
            valide = np.isfinite(a) if a.dtype.kind == "f" else np.ones(a.shape, dtype=bool)
            if not (nodata != nodata):      # NoData = NaN : déjà écarté par isfinite
                valide &= a != nodata
            if valide.any():
                return False
    return True


def _retirer_traitement_d_un_bloc(
    fichier: Path, emprise: Tuple[float, float, float, float], pas: float, *, temp_dir: Path, output_dir: Path,
    products: Dict[str, bool], rvt_params: Dict[str, Any], crs: str, sources: Tuple[Path, ...], log: LogFn,
) -> int:
    """Un fichier désormais traité en dalles a pu l'être d'un seul tenant par un lancement précédent dans ce
    dossier : ses images d'un bloc resteraient dans les mosaïques et seraient analysées une seconde fois. Elles
    sont retirées (publication, image de détection, détections en cache, intermédiaires), avec les gardes de
    ``retirer_publication_remplacee`` : rien dans un dossier source, rien d'un autre système de coordonnées.
    Renvoie le nombre de publications retirées."""
    from ..coords import extract_xy_from_tile_name
    from ..ign.products.results import _supprimer, retirer_publication_remplacee
    from ..ign.products.rvt_naming import get_rvt_folder_name, get_rvt_source_and_dest_filenames
    from ..output_paths import indice_base_dir, indice_png_dir

    nom_bloc = _large_tile_name_for(fichier, emprise, crs)
    x, y = extract_xy_from_tile_name(nom_bloc)
    suffixe = "_" + make_uid(fichier)
    retires = 0
    for produit, voulu in (products or {}).items():
        if not voulu:
            continue
        try:
            _src, dst = get_rvt_source_and_dest_filenames(produit, nom_bloc, x, y, rvt_params, name_suffix=suffixe,
                                                         mnt_resolution=pas or 0.5, crs=crs)
            dossier = get_rvt_folder_name(produit, rvt_params)
        except Exception:  # noqa: BLE001 — produit sans nom de fichier (rien à retirer)
            continue
        nom = dst[:-4] if dst.lower().endswith(".tif") else dst
        if retirer_publication_remplacee(nom, tif_dir=indice_base_dir(output_dir, dossier) / "tif",
                                         png_dir=indice_png_dir(output_dir, dossier), output_dir=output_dir, crs=crs,
                                         sources=sources, log=log, temp_dir=temp_dir):
            retires += 1
            _supprimer([temp_dir / dst, temp_dir / (dst + ".aux.xml")], sources, log)
    if retires:
        _supprimer(sorted(p for p in temp_dir.glob(f"{nom_bloc}_*") if p.is_file()), sources, log)
    return retires


def _process_single_mnt_tile(
    *,
    current_tile_name: str,
    temp_dir: Path,
    output_dir: Path,
    products: Dict[str, bool],
    output_structure: Dict[str, Any],
    output_formats: Dict[str, Any],
    rvt_params: Dict[str, Any],
    skip_crop: bool,
    log: LogFn,
    cancel_check: CancelCheckFn | None,
    feedback: Optional[Any] = None,
    name_suffix: str = "",
    crs: str = "EPSG:2154",
    sources: Tuple[Path, ...] = (),
    emprise_cellule: Optional[Tuple[float, float, float, float]] = None,
) -> bool:
    """Exécute le flux RVT → crop (ou copie) → copie finale pour une dalle unique.

    Le TIF source doit déjà exister à ``temp_dir / {current_tile_name}_MNT.tif``.
    Retourne False si une annulation a été demandée en cours de route.
    ``feedback`` (QgsProcessingFeedback annulable) rend le calcul RVT QGIS
    interruptible ; les subprocess GDAL le sont via ``cancel_check``.
    ``name_suffix`` (ex. ``"_<uid>"``) garantit l'unicité des produits de sortie
    pour des dalles sub-km partageant la même cellule km (placement par métadonnées,
    nommage par uid) ; ``""`` conserve le nommage IGN standard.
    ``sources`` : dossiers d'entrée de l'utilisateur, où la publication ne retire jamais rien.
    ``crs`` : CRS du run (``ingest_plan.crs_des_entrees``), étiqueté sur le MNT copié
    s'il n'en porte pas (assignation, jamais de reprojection) : indices, mosaïques et
    détections en héritent. Sans effet sur un MNT qui a déjà son CRS.
    """
    assign_crs_if_missing(temp_dir / f"{current_tile_name}_MNT.tif", crs)
    # Résolution réelle du MNT fourni, écrite dans le nom du MNT publié (0M50 jusqu'ici quelle qu'elle soit).
    from ..geo_utils import extract_tif_transform_data
    pas = extract_tif_transform_data(temp_dir / f"{current_tile_name}_MNT.tif")[0]
    mnt_resolution = abs(pas) if pas else 0.5

    create_visualization_products(
        temp_dir=temp_dir,
        current_tile_name=current_tile_name,
        products=products,
        rvt_params=rvt_params,
        log=log,
        feedback=feedback,
    )

    if cancel_check is not None and cancel_check():
        log("Annulation demandée après création des indices RVT.")
        return False

    if skip_crop:
        copy_products_without_crop(
            temp_dir=temp_dir,
            current_tile_name=current_tile_name,
            products=products,
            rvt_params=rvt_params,
            log=log,
            cancel_check=cancel_check,
            name_suffix=name_suffix,
            mnt_resolution=mnt_resolution,
            crs=crs,
        )
    else:
        crop_final_products(
            temp_dir=temp_dir,
            current_tile_name=current_tile_name,
            products=products,
            rvt_params=rvt_params,
            log=log,
            cancel_check=cancel_check,
            name_suffix=name_suffix,
            mnt_resolution=mnt_resolution,
            crs=crs,
            emprise=emprise_cellule,
        )

    if cancel_check is not None and cancel_check():
        log("Annulation demandée après le crop/copie des produits.")
        return False

    copy_final_products_to_results(
        temp_dir=temp_dir,
        output_dir=output_dir,
        current_tile_name=current_tile_name,
        products=products,
        output_structure=output_structure,
        output_formats=output_formats,
        rvt_params=rvt_params,
        log=log,
        cancel_check=cancel_check,
        name_suffix=name_suffix,
        mnt_resolution=mnt_resolution,
        crs=crs,
        sources=sources,
    )
    return True


def run_existing_mnt(
    *,
    existing_mnt_dir: Path,
    output_dir: Path,
    products: Dict[str, bool],
    output_structure: Dict[str, Any],
    output_formats: Dict[str, Any],
    rvt_params: Dict[str, Any],
    log: LogFn = lambda _: None,
    error_log: LogFn | None = None,
    warning_log: LogFn | None = None,
    cancel_check: CancelCheckFn | None = None,
    feedback: Optional[Any] = None,
    mnt_progress: Callable[[int, int, str], None] | None = None,
    crs: str = "EPSG:2154",
    decoupe_log: LogFn | None = None,
) -> ExistingMntResult:
    # Canal d'erreur VISIBLE dans l'UI (reporter.error côté runner) : ``log``
    # émet à INFO=20, filtré par la fenêtre (seuil USER_INFO=25) — un échec
    # routé sur ``log`` n'apparaît que dans le fichier .txt (AUDIT v2 ROB-15).
    err = error_log if error_log is not None else log
    # Canal AVERTISSEMENT (reporter.user_warning, ⚠) : ce qui mérite l'œil de
    # l'utilisateur sans être un échec — le run continue. Sur ``err``, ces
    # messages comptaient comme des ✗ et le bandeau final annonçait « N
    # erreurs » sur un run réussi. Repli sur ``err`` (visible), jamais ``log``.
    warn = warning_log if warning_log is not None else err
    if not existing_mnt_dir.exists() or not existing_mnt_dir.is_dir():
        raise FileNotFoundError(f"Dossier MNT inexistant ou invalide: {existing_mnt_dir}")

    mnt_files = list(existing_mnt_dir.glob("*.tif")) + list(existing_mnt_dir.glob("*.tiff")) + list(existing_mnt_dir.glob("*.asc"))
    if not mnt_files:
        raise FileNotFoundError(f"Aucun fichier MNT (*.tif, *.tiff, *.asc) trouvé dans {existing_mnt_dir}")

    from ..output_paths import intermediaires_dir
    temp_dir = intermediaires_dir(output_dir)
    temp_dir.mkdir(parents=True, exist_ok=True)

    gdal_translate = trouver_executable("gdal_translate")

    processed = 0
    # Filet anti-collision : garantit l'unicité des uid (donc des noms de sortie)
    # pour les dalles sub-km / hors-grille traitées par-dalle.
    seen_uids: set[str] = set()
    # Avertissements « noyau RVT trop large pour ce raster » déjà émis (un lot de
    # rasters de même géométrie produirait sinon la même ligne pour chacun).
    warned_context: set[str] = set()
    # Halo des indices (audit Fable 2026-11-02, P2) : emprises lues une fois ; dalles STANDARD étendues / seules.
    tiles = {p: b for p in mnt_files if (b := get_raster_bounds(p)) is not None}
    marge_dalles = {"etendues": 0, "sans_voisin": 0, "seuls": 0, "decoupees": 0}
    # Marge de CALCUL des indices (2026-11-18, coutures du MSTP en Bretagne) : le plus grand rayon des indices
    # demandés, au moins le halo de la détection. Fixe à 50 m, elle cousait déjà le MSTP par défaut (échelle large
    # 200 m). Les intermédiaires sont ensuite ramenés au halo (_ramener_au_halo) : la détection ne change pas.
    marge_calcul = max(DEFAULT_HALO_MARGIN_M, marge_requise_m(products, rvt_params))
    if marge_calcul > DEFAULT_HALO_MARGIN_M:
        log(f"Marge inter-dalles de {marge_calcul:g} m pour les indices (plus grand rayon demandé), "
            f"{DEFAULT_HALO_MARGIN_M:g} m gardés pour la détection")
    from ..batch import process_items_isolated

    # Découpage (2026-12-17) : un raster au-dessus du seuil, ou des fichiers jointifs qui ne sont pas des dalles de
    # 1 km de la grille, deviennent des dalles extraites de la mosaïque des MNT fournis avec leur marge, puis
    # traitées par le chemin d'une dalle de 1 km (app.services.decoupe). Les autres fichiers ne changent pas.
    specs = {p: s for p in mnt_files if (s := TileSpec.from_raster(p)) is not None}
    plan = decoupe.plan([_source_de(p, s) for p, s in specs.items() if p in tiles and not is_degenerate_tile(s)])
    decoupes = set(plan.decoupes)
    unites: list = [p for p in mnt_files if p not in decoupes] + list(plan.cellules)
    total = len(unites)
    vides = 0
    if plan.decoupe:
        phrase = decoupe.phrase_decoupe(plan, [_source_de(p, specs[p]) for p in plan.decoupes])
        (decoupe_log or log)(phrase[0].upper() + phrase[1:] + ".")
        retirees = 0
        for fichier in plan.decoupes:
            retirees += _retirer_traitement_d_un_bloc(
                fichier, tiles[fichier], _source_de(fichier, specs[fichier]).pas, temp_dir=temp_dir,
                output_dir=output_dir, products=products, rvt_params=rvt_params, crs=crs,
                sources=(existing_mnt_dir,), log=log)
        if retirees:
            (decoupe_log or log)("Les images du traitement précédent de ces fichiers, calculées d'un seul tenant, "
                                 "sont remplacées par les dalles.")
    # Une grille ASCII ne se lit pas par fenêtre : celle qui entre dans un découpage est convertie une fois.
    lisibles: Dict[Path, Path] = {}

    def _lisible(fichier: Path) -> Path:
        if fichier.suffix.lower() != ".asc":
            return fichier
        if fichier not in lisibles:
            cible = temp_dir / "sources" / f"{make_uid(fichier)}.tif"
            cible.parent.mkdir(parents=True, exist_ok=True)
            _copy_source_mnt_to_temp(source_path=fichier, temp_mnt_path=cible, gdal_translate=gdal_translate,
                                     log=log, cancel_check=cancel_check)
            lisibles[fichier] = cible
        return lisibles[fichier]

    def _traiter_cellule(idx: int, cellule: "decoupe.Cellule") -> None:
        nonlocal processed, vides
        import json

        nom = decoupe.nom_de_travail(cellule)
        if mnt_progress is not None:
            try:
                mnt_progress(idx, total, nom)
            except Exception:
                pass
        log(f"── Dalle {idx}/{total} : {nom} (découpée dans {', '.join(p.name for p in cellule.sources)})")
        if _cellule_vide(cellule.emprise, tuple(_lisible(p) for p in cellule.sources)):
            vides += 1
            log(f"Dalle {nom} sans donnée : sautée")
            return
        spec = specs[cellule.sources[0]]
        fournies = list(tiles.values())
        fenetre = decoupe.fenetre_de_cellule(cellule.emprise, _marge_au_pixel(spec, marge_calcul), fournies)
        fx0, fy0, fx1, fy1 = fenetre
        entrees = sorted(p for p, b in tiles.items() if b[0] < fx1 and b[2] > fx0 and b[1] < fy1 and b[3] > fy0)
        temp_mnt_path = temp_dir / f"{nom}_MNT.tif"
        sidecar = temp_mnt_path.with_suffix(".inputs.json")
        attendu = {"decoupe": decoupe.DECOUPE, "marge_m": float(marge_calcul), "fenetre": [float(v) for v in fenetre],
                   "voisins": sorted(p.name for p in entrees)}
        lues = [_lisible(p) for p in entrees]
        if not (temp_mnt_path.exists() and _is_fresh(temp_mnt_path, sidecar, attendu, lues)):
            temp_mnt_path.unlink(missing_ok=True)
            sidecar.unlink(missing_ok=True)
            nodata = spec.nodata if spec.nodata is not None else -9999.0
            _gdal_extract(lues, fenetre, temp_mnt_path, nodata=nodata)
            sidecar.write_text(json.dumps(attendu), encoding="utf-8")
        for msg in tiled_context_warnings(products, rvt_params, tile_overlap_percent=marge_calcul / 10.0,
                                          mnt_resolution=abs(float(spec.pixel_size_x)) or 0.5):
            if msg not in warned_context:
                warned_context.add(msg)
                warn(f"{nom} : {msg}")
        marge_dalles["decoupees"] += 1
        ok = _process_single_mnt_tile(
            current_tile_name=nom, temp_dir=temp_dir, output_dir=output_dir, products=products,
            output_structure=output_structure, output_formats=output_formats, rvt_params=rvt_params,
            skip_crop=False, log=log, cancel_check=cancel_check, feedback=feedback,
            name_suffix=decoupe.suffixe_de_nom(cellule), crs=crs, sources=(existing_mnt_dir,),
            emprise_cellule=cellule.emprise,
        )
        if ok and marge_calcul > DEFAULT_HALO_MARGIN_M:
            _ramener_au_halo(temp_dir, nom, products, rvt_params, decoupe.fenetre_de_cellule(
                cellule.emprise, _marge_au_pixel(spec, DEFAULT_HALO_MARGIN_M), fournies), log)
        if ok:
            processed += 1

    def _process_one_mnt(idx: int, mnt_path) -> None:
        nonlocal processed

        if isinstance(mnt_path, decoupe.Cellule):
            _traiter_cellule(idx, mnt_path)
            return

        if mnt_progress is not None:
            try:
                mnt_progress(idx, total, mnt_path.name)
            except Exception:
                pass

        log(f"── MNT {idx}/{total} : {mnt_path.name}")

        # 0) Écarter les dalles « placeholder » (1×1 px / posées à l'origine du CRS).
        #    Incluses, elles produisent une sortie 1×1 à (0,0) qui, agrégée par
        #    gdalbuildvrt, étire l'emprise de la mosaïque jusqu'à l'origine → couches
        #    QGIS quasi vides, données réelles invisibles. Détection métadonnées-first.
        spec = TileSpec.from_raster(mnt_path)
        if spec is not None and is_degenerate_tile(spec):
            warn(
                f"MNT {mnt_path.name} ignoré : dalle dégénérée "
                "(1×1 px / origine ≈ 0,0), exclue de la mosaïque."
            )
            return

        # 1) Inspecter l'emprise du MNT pour choisir le flux adapté
        bounds = get_raster_bounds(mnt_path)
        if bounds is not None:
            layout = _classify_mnt_layout(
                bounds, pixel_m=max(abs(spec.pixel_size_x), abs(spec.pixel_size_y)) if spec is not None else None)
            width = bounds[2] - bounds[0]
            height = bounds[3] - bounds[1]
            log(
                f"MNT {mnt_path.name}: emprise ≈ {width:.0f} x {height:.0f} m → layout='{layout}'"
            )
        else:
            layout = "standard"
            log(f"MNT {mnt_path.name}: emprise inconnue → layout par défaut 'standard'")

        # 1 bis) Le raster est-il assez large pour les noyaux RVT demandés ?
        #    Une dalle STANDARD avec voisines reçoit la marge de calcul (le plus grand rayon demandé, 2026-11-18) :
        #    seul un noyau au-delà de ce que tiled_context_warnings sait fournir (999 m) coud encore. Sans voisine
        #    (SMALL, LARGE, dalle isolée), au-delà du bord RVT replie l'emprise sur elle-même : sur un petit MNT
        #    face à un grand noyau, le produit est majoritairement fabriqué et AUCUNE couture ne le signale
        #    (échec silencieux, cf. app.services.rvt_kernel_context). Dédoublonné : un lot de rasters de même
        #    taille ne doit pas répéter 100 fois la même ligne.
        avec_voisines = layout == "standard" and bool(
            _voisines_utiles(mnt_path, tiles, _marge_au_pixel(spec, marge_calcul))[0])
        if spec is not None:
            if avec_voisines:
                messages = tiled_context_warnings(products, rvt_params, tile_overlap_percent=marge_calcul / 10.0,
                                                  mnt_resolution=abs(float(spec.pixel_size_x)) or 0.5)
            else:
                messages = raster_context_warnings(
                    products, rvt_params,
                    width_px=spec.width_px, height_px=spec.height_px,
                    in_batch=total > 1,
                )
            for msg in messages:
                if msg not in warned_context:
                    warned_context.add(msg)
                    warn(f"{mnt_path.name} : {msg}")

        # 2) Cas LARGE: PAS de pré-découpage. On calcule les indices RVT sur
        #    le raster complet, puis le CV (SAHI) ira découper à l'inférence
        #    en tuiles 640×640. Cela évite les sous-dalles NoData en bord de
        #    couverture et préserve la cohérence des indices sur toute la scène.
        if layout == "large" and bounds is not None:
            current_tile_name = _large_tile_name_for(mnt_path, bounds, crs)
            # Suffixe d'unicité : le nom de destination RVT est bâti depuis x/y
            # (cosmétiques) seuls ; sans uid, deux grands rasters partageant le
            # même coin NW au km près s'écraseraient.
            name_suffix = "_" + disambiguate(make_uid(mnt_path), seen_uids)
            temp_mnt_path = temp_dir / f"{current_tile_name}_MNT.tif"
            _copy_source_mnt_to_temp(
                source_path=mnt_path,
                temp_mnt_path=temp_mnt_path,
                gdal_translate=gdal_translate,
                log=log,
                cancel_check=cancel_check,
            )
            marge_dalles["seuls"] += 1
            log(
                f"MNT {mnt_path.name}: emprise > 1 km → RVT et CV sur le "
                f"raster complet (pas de pré-découpage, SAHI assure le slicing)"
            )
            ok = _process_single_mnt_tile(
                current_tile_name=current_tile_name,
                temp_dir=temp_dir,
                output_dir=output_dir,
                products=products,
                output_structure=output_structure,
                output_formats=output_formats,
                rvt_params=rvt_params,
                # Pas de crop 1 km sur un raster multi-km : on conserve l'emprise native.
                skip_crop=True,
                log=log,
                cancel_check=cancel_check,
                feedback=feedback,
                name_suffix=name_suffix,
                crs=crs,
                sources=(existing_mnt_dir,),
            )
            if ok:
                processed += 1
            return

        # 3) Cas STANDARD et SMALL: une seule dalle logique
        skip_crop = (layout == "small")
        if skip_crop and bounds is not None:
            # SMALL : nom unique incluant le stem source (comme le cas LARGE). Indispensable
            # car le fichier temp ET les produits de sortie sont dérivés de ce nom ; sans
            # unicité, les sous-dalles d'une même cellule km écraseraient leurs fichiers
            # temp (réutilisation des mauvaises données) et leurs sorties (« trous noirs »).
            current_tile_name = _large_tile_name_for(mnt_path, bounds, crs)
            name_suffix = "_" + disambiguate(make_uid(mnt_path), seen_uids)
            log(
                f"MNT {mnt_path.name}: {_motif_petite_emprise(bounds)} → "
                f"crop sauté, emprise native conservée (uid={name_suffix[1:]})."
            )
        else:
            # STANDARD : vraie dalle IGN 1 km, une par cellule → nommage historique.
            x_str, y_str, tile_name = _infer_tile_coords_from_mnt(mnt_path, log)
            if not x_str or not y_str or not tile_name:
                raise ValueError(f"Impossible de déduire les coordonnées pour le MNT: {mnt_path.name}")
            current_tile_name = tile_name
            name_suffix = ""

        temp_mnt_path = temp_dir / f"{current_tile_name}_MNT.tif"
        # STANDARD : dalle + marge de calcul depuis les MNT voisins (P2) ; sinon (SMALL, dalle isolée, échec)
        # copie seule.
        etendue = (not skip_crop) and _materialiser_mnt_avec_marge(
            mnt_path, tiles, temp_mnt_path, marge_calcul, log)
        marge_dalles["seuls" if skip_crop else "etendues" if etendue else "sans_voisin"] += 1
        if not etendue:
            _copy_source_mnt_to_temp(
                source_path=mnt_path,
                temp_mnt_path=temp_mnt_path,
                gdal_translate=gdal_translate,
                log=log,
                cancel_check=cancel_check,
            )

        ok = _process_single_mnt_tile(
            current_tile_name=current_tile_name,
            temp_dir=temp_dir,
            output_dir=output_dir,
            products=products,
            output_structure=output_structure,
            output_formats=output_formats,
            rvt_params=rvt_params,
            skip_crop=skip_crop,
            log=log,
            cancel_check=cancel_check,
            feedback=feedback,
            name_suffix=name_suffix,
            crs=crs,
            sources=(existing_mnt_dir,),
        )
        if ok and etendue and marge_calcul > DEFAULT_HALO_MARGIN_M:
            halo = _voisines_utiles(mnt_path, tiles, _marge_au_pixel(spec, DEFAULT_HALO_MARGIN_M))[1]
            if halo is not None:
                _ramener_au_halo(temp_dir, current_tile_name, products, rvt_params, halo, log)
        if ok:
            processed += 1

    def _on_mnt_failure(idx: int, mnt_path, exc: Exception) -> None:
        if isinstance(mnt_path, decoupe.Cellule):
            err(f"⚠️ Dalle {decoupe.nom_de_travail(mnt_path)} en échec, ignorée : {exc}")
        else:
            err(f"⚠️ MNT {mnt_path.name} en échec, ignoré : {exc}")

    # Isolation par MNT : un fichier illisible/corrompu (ex. .asc invalide,
    # gdal_translate en échec) n'avorte plus tout le lot — les autres MNT sont
    # traités et la finalisation a lieu (cf. AUDIT ROB-03). PipelineCancelled
    # reste propagée pour une annulation globale propre.
    _ok, failures = process_items_isolated(
        unites,
        _process_one_mnt,
        cancel=cancel_check,
        on_failure=_on_mnt_failure,
    )
    if cancel_check is not None and cancel_check():
        log("Annulation demandée, arrêt du traitement MNT.")
    if bilan := _bilan_marge(marge_dalles["etendues"], marge_dalles["sans_voisin"], marge_dalles["seuls"],
                             marge_calcul, marge_dalles["decoupees"], len(plan.decoupes), vides):
        log(bilan)
    if vides:
        (decoupe_log or log)(f"{vides} dalle{'s' if vides > 1 else ''} sans donnée "
                             f"sautée{'s' if vides > 1 else ''}.")
    total -= vides

    if failures:
        err(
            f"⚠️ {len(failures)} dalle(s) MNT sur {total} en échec "
            f"— voir le journal pour le détail."
        )
    elif processed < total:
        log(
            f"⚠️ {total - processed} dalle(s) MNT sur {total} n'ont pas produit de sortie "
            f"(annulation ou erreur) — vérifiez le journal."
        )

    return ExistingMntResult(total=processed, candidates=total, vides=vides, decoupes=len(plan.decoupes),
                             dalles=len(plan.cellules))
