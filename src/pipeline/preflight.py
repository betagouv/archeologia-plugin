from __future__ import annotations

import importlib
import os
import shutil
import sys
from pathlib import Path
from dataclasses import dataclass
from typing import Dict, List, Optional

from .executables import trouver_executable
from .types import LogFn


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    details: str
    critical: bool


# Produit → algorithme Processing du provider rvt-qgis, pour les produits qui passent encore par Processing
# (moteur_indices.par_le_moteur) ou quand ARCHEO_INDICES_MOTEUR=processing. CVAT et CRIM n'en ont pas.
RVT_ALGO_BY_PRODUCT: Dict[str, str] = {
    "HS": "rvt_hillshade",
    "M_HS": "rvt_multi_hillshade",
    "SVF": "rvt_svf",
    "OPNS": "rvt_opns",
    "SLO": "rvt_slope",
    "LD": "rvt_ld",
    "SLRM": "rvt_slrm",
    "VAT": "rvt_blender",
    "MSTP": "rvt_mstp",
    # PRISM est la combinaison 1 du MÊME algorithme que le VAT. CRIM en
    # revanche n'est pas dans l'enum BLEND_COMBINATION (construit depuis
    # settings/default_blender_combinations.json, qui ne liste que VAT /
    # Prismatic openness / City) : comme CVAT, il est calculé in-process et
    # vérifié séparément.
    "PRISM": "rvt_blender",
}


def _check_exe(name: str) -> Optional[str]:
    return trouver_executable(name)


def _check_input_path(
    files_cfg: Dict,
    key: str,
    label: str,
    *,
    expect_dir: bool = True,
    extensions: Optional[List[str]] = None,
    results: List[CheckResult],
) -> None:
    """Vérifie qu'un chemin d'entrée existe et contient les fichiers attendus."""
    raw = str(files_cfg.get(key, "")).strip()
    if not raw:
        results.append(CheckResult(name=label, ok=False, details="non configuré", critical=True))
        return
    p = Path(raw)
    if expect_dir:
        if not p.exists() or not p.is_dir():
            results.append(CheckResult(name=label, ok=False, details=f"introuvable: {p}", critical=True))
            return
        if extensions:
            found: List[Path] = []
            for ext in extensions:
                found.extend(p.glob(f"*.{ext}"))
            if found:
                results.append(CheckResult(name=label, ok=True, details=f"{p} ({len(found)} fichiers)", critical=True))
            else:
                exts = "/".join(extensions).upper()
                results.append(CheckResult(name=label, ok=False, details=f"{p} (aucun fichier {exts} trouvé)", critical=True))
        else:
            results.append(CheckResult(name=label, ok=True, details=str(p), critical=True))
    else:
        if p.exists() and p.is_file():
            results.append(CheckResult(name=label, ok=True, details=str(p), critical=True))
        else:
            results.append(CheckResult(name=label, ok=False, details=f"introuvable: {p}", critical=True))


def _check_import(module_name: str) -> str:
    mod = importlib.import_module(module_name)
    ver = getattr(mod, "__version__", None)
    mod_file = getattr(mod, "__file__", None)
    parts: List[str] = ["import ok"]
    if ver is not None:
        parts.append(f"version={ver}")
    if mod_file:
        parts.append(f"file={mod_file}")
    return " ".join([parts[0], "(" + ", ".join(parts[1:]) + ")"]) if len(parts) > 1 else parts[0]


#: Algorithmes du fournisseur Processing « pdal » des modes LAZ : chaque tuple est satisfait par l'un de ses
#: membres (le MNT se replie de exportrastertin sur exportraster, ign/products/mnt.py).
ALGOS_PDAL_MNT = ("pdal:exportrastertin", "pdal:exportraster")
ALGO_PDAL_DENSITE = ("pdal:density",)


def _check_algos_pdal(products: Dict, results: List[CheckResult]) -> None:
    """Fournisseur Processing « pdal » (MNT, densité) — retour de séance Linux 2026-11 : un QGIS construit sans
    PDAL laissait partir le traitement, qui mourait à la première dalle sur « pdal:exportraster »."""
    nom = "Algorithmes PDAL (Processing)"
    # COUVERTURE dérive de la passe densité : elle exige pdal:density comme DENSITE.
    densite = products.get("DENSITE", False) or products.get("COUVERTURE", False)
    requis = [ALGOS_PDAL_MNT] + ([ALGO_PDAL_DENSITE] if densite else [])
    try:
        from qgis.core import QgsApplication  # import différé (standalone → except)

        registre = QgsApplication.processingRegistry()
        manquants = [ids[0] for ids in requis if not any(registre.algorithmById(a) is not None for a in ids)]
        sans_fournisseur = registre.providerById("pdal") is None
    except Exception as e:  # noqa: BLE001 — hors QGIS : non vérifiable, non bloquant
        results.append(CheckResult(name=nom, ok=True, details=f"non vérifiable hors QGIS ({e.__class__.__name__})",
                                   critical=False))
        return
    if not manquants:
        details = ", ".join(ids[0] for ids in requis) + " disponibles"
    elif sans_fournisseur:
        details = ("fournisseur « pdal » absent de la boîte à outils de QGIS : ce QGIS a été construit sans PDAL. "
                   "Installez un QGIS qui l'inclut (Windows : OSGeo4W ou installeur officiel ; Linux : paquets de "
                   "qgis.org ou conda-forge ; macOS : installeur officiel de qgis.org), puis relancez")
    else:
        details = "algorithme(s) introuvable(s) : " + ", ".join(manquants) + " — mettez QGIS à jour"
    results.append(CheckResult(name=nom, ok=not manquants, details=details, critical=True))


def _find_external_cv_runner() -> Optional[Path]:
    """Trouve le runner ONNX externe (délègue à cv.runner)."""
    from .cv.runner import _find_external_cv_runner as _find
    return _find()


def _annonce_decoupe(tuiles, *, mnt: bool) -> str:
    """Ce que le découpage fera des rasters fournis (``app.services.decoupe``), ou vide. ``mnt`` : les dalles
    sont calculées (MNT fournis) ; sinon elles ne servent qu'à la détection (indices fournis)."""
    try:
        try:
            from ..app.services import decoupe
        except ImportError:  # pragma: no cover
            from app.services import decoupe
        sources = [decoupe.Source(Path(t.source_path), tuple(t.bounds),
                                  max(abs(float(t.pixel_size_x)), abs(float(t.pixel_size_y))),
                                  int(t.width_px), int(t.height_px)) for t in tuiles]
        plan = decoupe.plan(sources) if mnt else decoupe.plan(sources, cote=decoupe.KM)
        phrase = decoupe.phrase_decoupe(plan, sources)
        if phrase and not mnt:
            phrase = (phrase.replace("traité en", "analysé en")
                      .replace("traités comme un seul relief", "analysés comme une seule image")
                      .replace(", celles sans donnée sont sautées", " pour la détection"))
        return phrase
    except Exception:  # noqa: BLE001 — une annonce ne bloque jamais les vérifications
        return ""


def _check_raster_crs(dir_path, exts, results: List["CheckResult"], declared_crs: Optional[str] = None,
                      output_dir: Optional[Path] = None) -> None:
    """Valide le CRS des rasters fournis (AUDIT v2 GEO-02).

    Règle 2026-10-31 (MNT et indices étrangers) : tout CRS **projeté en mètres** est
    accepté et les sorties sont étiquetées dans ce CRS (``ingest_plan.crs_des_entrees``,
    sans reprojection). Refusés (bloquant) : CRS géographique, CRS non métrique,
    mélange de CRS entre dalles. Un raster sans CRS n'est jamais refusé ici : le
    déclaré (``declared_crs``) le remplace, sinon EPSG:2154 est supposé (⚠ non
    bloquant) — le refus « CRS introuvable » de ``plan_from_specs`` ne vaut que pour
    un appel sans défaut. ``output_dir`` : une relance dans un dossier calculé dans
    un autre CRS est signalée (⚠ non bloquant, ``alerte_relance_autre_crs``).

    Best-effort : sans backend de lecture raster, on ne bloque pas (l'existence
    des fichiers est déjà vérifiée par ``_check_input_path``).
    """
    if not dir_path:
        return
    try:
        import rasterio  # noqa: F401
    except ImportError:
        try:
            from osgeo import gdal  # noqa: F401
        except ImportError:
            return  # aucun backend → validation impossible, ne pas bloquer
    d = Path(str(dir_path))
    if not d.is_dir():
        return
    norm = {e.lower().lstrip(".") for e in exts}
    try:
        from .ingest_plan import fichiers_raster
        paths = fichiers_raster(d, exts)      # un .vrt de ses propres dalles n'est pas lu deux fois
    except Exception:  # noqa: BLE001
        paths = [p for p in sorted(d.iterdir()) if p.is_file() and p.suffix.lower().lstrip(".") in norm]
    if not paths:
        return
    try:
        from .ingest_plan import (
            CRS_PAR_DEFAUT,
            DEGENERATE_SKIP_REASON,
            alerte_relance_autre_crs,
            normaliser_crs,
            IngestValidationError,
            _metres,
            _short_crs,
            message_resolutions,
            plan_raster_inputs,
        )
        # « declared_crs » (configuration seule, pour un raster sans CRS dans ses métadonnées, un .asc) : lu par
        # build_run_context mais jamais transmis jusqu'ici avant la 0.15.0 ; EPSG:2154 reste le défaut.
        plan = plan_raster_inputs(paths, declared_crs=declared_crs or CRS_PAR_DEFAUT)
        # Raster sans CRS dans ses métadonnées et rien de déclaré : le défaut EPSG:2154 s'applique en
        # silence — on le dit (⚠ non bloquant) plutôt qu'un vert trompeur (recette 65.4, 2026-10-26).
        sans_crs = [t.source_path.name for t in plan.tiles if getattr(t, "crs", "") is None]
        if plan.crs_verified and sans_crs and not declared_crs:
            shown = ", ".join(sans_crs[:3]) + (" …" if len(sans_crs) > 3 else "")
            results.append(CheckResult(
                name="CRS des rasters", ok=False, critical=False,
                details=f"EPSG:2154 supposé · {len(sans_crs)} raster(s) sans système de coordonnées "
                        f"dans leurs métadonnées ({shown})",
            ))
        elif plan.crs_verified:
            results.append(CheckResult(
                name="CRS des rasters", ok=True,
                details=f"{_short_crs(plan.crs)} · {len(plan.tiles)} fichier(s)", critical=True,
            ))
        else:
            # CRS ni interprétable ni confirmé : on avertit sans bloquer (⚠ non critique).
            results.append(CheckResult(
                name="CRS des rasters", ok=False,
                details="; ".join(plan.warnings) or "CRS non vérifiable", critical=False,
            ))
        # Une seule résolution par traitement (audit Fable 2026-11-02, P1-A) : rayons des indices et fenêtres
        # de détection se convertissent à UNE résolution — un lot mêlé est refusé, jamais calculé à moitié faux.
        if len(plan.resolutions) > 1:
            results.append(CheckResult(name="Résolution des rasters", ok=False, critical=True,
                                       details=message_resolutions(plan.resolutions)))
        elif plan.resolutions:
            pas, n = plan.resolutions[0]
            results.append(CheckResult(name="Résolution des rasters", ok=True, critical=True,
                                       details=f"{_metres(pas)} m · {n} fichier(s)"))
        # Grand raster ou fichiers jointifs traités en dalles (2026-12-17) : le fait, sans durée ni mémoire.
        annonce = _annonce_decoupe(plan.tiles, mnt="asc" in norm)
        if annonce:
            results.append(CheckResult(name="Découpage en dalles", ok=True, critical=False, details=annonce))
        if plan.crs_verified and output_dir is not None:
            import json as _json
            from .output_paths import traitement_json_path
            try:
                trace = _json.loads(traitement_json_path(Path(output_dir)).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                trace = None
            alerte = alerte_relance_autre_crs(trace, normaliser_crs(plan.crs))
            if alerte:
                results.append(CheckResult(name="CRS du dossier de sortie", ok=False, critical=False,
                                           details=alerte))
        # Dalles « placeholder » (1×1 px / origine 0) écartées : ⚠ non bloquant — sans
        # ce filtrage elles gonfleraient l'emprise du VRT jusqu'à (0,0) (couches vides).
        n_deg = sum(1 for _, reason in plan.skipped if reason == DEGENERATE_SKIP_REASON)
        if n_deg:
            results.append(CheckResult(
                name="Dalles dégénérées", ok=False, critical=False,
                details=f"{n_deg} dalle(s) 1×1/origine 0 ignorée(s) (exclues de la mosaïque)",
            ))
    except IngestValidationError as e:
        results.append(CheckResult(
            name="CRS des rasters", ok=False, details=str(e), critical=True,
        ))
    except Exception as exc:  # lecture impossible / autre : ne pas bloquer le préflight, mais le dire (R1)
        import logging
        logging.getLogger(__name__).warning("Contrôle des rasters fournis impossible : %s", exc)


def _check_laz_crs(dir_path, results: List["CheckResult"], declared_crs: Optional[str] = None,
                   output_dir: Optional[Path] = None) -> None:
    """Nuages LAZ/LAS fournis (2026-12-01) : même règle que les rasters (``_check_raster_crs``). Tout CRS projeté
    en mètres est accepté et gardé en sortie (Lambert zone compris) ; refus bloquant d'un CRS géographique, non
    métrique, d'un mélange (``laz_crs.analyser``). Un nuage hors d'un carré de 1 km aligné, ou plusieurs nuages
    dans un carré, ne sont plus refusés (2026-12-17) : « Découpage des nuages » ✓ annonce la mise en dalles et
    la copie qu'elle écrit (``mise_en_dalles.annonce``), avec deux ⚠ non bloquants — place libre inférieure à la
    taille des nuages à recopier, emprises qui se recouvrent (points comptés deux fois). Sans PDAL ou sans nuage
    lisible : rien ici (les contrôles d'outil et de dossier le disent déjà)."""
    if not dir_path or not Path(str(dir_path)).is_dir():
        return
    from . import laz_crs

    try:
        a = laz_crs.analyser_dossier(Path(str(dir_path)), declared_crs)
    except Exception as exc:  # noqa: BLE001 — jamais bloquant pour une lecture impossible
        import logging
        logging.getLogger(__name__).warning("Contrôle des nuages fournis impossible : %s", exc)
        return
    if not a.lus:   # PDAL absent, dossier vide ou nuages illisibles : aucun CRS lu, rien à affirmer
        return
    refus_crs = list(a.refus)
    n = a.lus
    if refus_crs:
        results.append(CheckResult(name="CRS des nuages", ok=False, details="; ".join(refus_crs), critical=True))
    elif a.avertissements:
        results.append(CheckResult(name="CRS des nuages", ok=False, details="; ".join(a.avertissements),
                                   critical=False))
    else:
        results.append(CheckResult(name="CRS des nuages", ok=True, details=f"{laz_crs.crs_court(a.crs)} · {n} nuage(s)",
                                   critical=True))
    _check_mise_en_dalles(a.infos, results, output_dir)
    if output_dir is not None and not refus_crs:
        import json as _json
        from .ingest_plan import alerte_relance_autre_crs
        from .output_paths import traitement_json_path
        try:
            trace = _json.loads(traitement_json_path(Path(output_dir)).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            trace = None
        alerte = alerte_relance_autre_crs(trace, a.crs)
        if alerte:
            results.append(CheckResult(name="CRS du dossier de sortie", ok=False, details=alerte, critical=False))


def _check_mise_en_dalles(infos, results: List["CheckResult"], output_dir: Optional[Path]) -> None:
    """Nuages à découper ou à réunir en dalles de 1 km : une annonce, jamais un refus."""
    from . import mise_en_dalles

    try:
        plan = mise_en_dalles.planifier(infos)
    except Exception as exc:  # noqa: BLE001 — une annonce ne bloque pas le préflight
        import logging
        logging.getLogger(__name__).warning("Plan de mise en dalles impossible : %s", exc)
        return
    if not plan.rien_a_faire:
        results.append(CheckResult(name="Découpage des nuages", ok=True, details=mise_en_dalles.annonce(plan),
                                   critical=True))
        libre = None
        if output_dir is not None:
            try:
                sonde = next(p for p in [Path(output_dir), *Path(output_dir).parents] if p.exists())
                libre = shutil.disk_usage(str(sonde)).free
            except Exception:  # noqa: BLE001 — volume illisible : « Dossier de sortie » le dit déjà
                libre = None
        espace = mise_en_dalles.phrase_espace(plan, libre)
        if espace:
            results.append(CheckResult(name="Espace pour la mise en dalles", ok=False, details=espace, critical=False))
    recouvrements = mise_en_dalles.phrase_recouvrements(plan)
    if recouvrements:
        results.append(CheckResult(name="Recouvrement des nuages", ok=False, details=recouvrements, critical=False))


def check_output_dir_creatable(output_dir: Path) -> tuple[bool, str]:
    """Vérifie qu'un dossier de sortie encore inexistant pourra être créé.

    Remonte au premier ancêtre existant : s'il n'y en a aucun (lecteur
    externe débranché, partage réseau démonté — chemin conservé par
    last_ui_config), le ``mkdir`` du lancement échouerait en WinError brut
    alors que le panneau affichait ✓ « sera créé » (AUDIT v2 CFG-05).
    """
    ancestor: Optional[Path] = None
    for cand in [output_dir, *output_dir.parents]:
        try:
            if cand.exists():
                ancestor = cand
                break
        except OSError:
            break
    if ancestor is None:
        return False, f"volume inaccessible ({output_dir.anchor or output_dir})"
    if not os.access(str(ancestor), os.W_OK):
        return False, f"dossier parent non inscriptible ({ancestor})"
    return True, "(sera créé)"


def collect_preflight_results(
    *,
    mode: str,
    cv_config: Dict,
    products: Dict,
    files_config: Optional[Dict] = None,
    output_dir: Optional[Path] = None,
) -> List[CheckResult]:
    """Construit la liste des vérifications préflight (dépendances + chemins).

    Fonction pure (sans logging) : :func:`run_preflight` la logge puis en
    déduit un booléen pour le pipeline ; l'UI (étape 4) l'appelle directement
    pour afficher le panneau « État du système ».
    """
    results: List[CheckResult] = []
    files_cfg = files_config or {}

    cv_enabled = bool((cv_config or {}).get("enabled", False))
    need_pdal_cli = mode in ("ign_laz", "local_laz")
    need_gdalwarp = mode in ("ign_laz", "local_laz", "existing_mnt")
    need_gdal_translate = mode in ("ign_laz", "local_laz", "existing_mnt", "existing_rvt")
    need_gdaladdo = mode in ("ign_laz", "local_laz", "existing_mnt", "existing_rvt")

    need_processing = mode in ("ign_laz", "local_laz", "existing_mnt")

    if need_pdal_cli:
        p = _check_exe("pdal")
        results.append(
            CheckResult(
                name="pdal (CLI)",
                ok=bool(p),
                details=p or "introuvable (PATH et dossiers de QGIS)",
                critical=True,
            )
        )

    if need_processing:
        try:
            _check_import("processing")
            results.append(CheckResult(name="QGIS processing", ok=True, details="import ok", critical=True))
        except Exception as e:
            results.append(CheckResult(name="QGIS processing", ok=False, details=repr(e), critical=True))

    if need_pdal_cli:
        _check_algos_pdal(products, results)

    if need_gdalwarp:
        p = _check_exe("gdalwarp")
        results.append(
            CheckResult(
                name="gdalwarp",
                ok=bool(p),
                details=p or "introuvable (PATH et dossiers de QGIS)",
                critical=True,
            )
        )

    if need_gdal_translate:
        p = _check_exe("gdal_translate")
        results.append(
            CheckResult(
                name="gdal_translate",
                ok=bool(p),
                details=p or "introuvable (PATH et dossiers de QGIS)",
                critical=(mode in ("existing_mnt", "existing_rvt")),
            )
        )

    # Mosaïques index_<PRODUIT>.vrt : sans gdalbuildvrt les dalles restent, mais une par une (non bloquant).
    p = _check_exe("gdalbuildvrt")
    results.append(CheckResult(name="gdalbuildvrt", ok=bool(p), details=p or "introuvable (PATH et dossiers de QGIS)",
                               critical=False))

    if need_gdaladdo:
        p = _check_exe("gdaladdo")
        results.append(
            CheckResult(
                name="gdaladdo",
                ok=bool(p),
                details=p or "introuvable (PATH et dossiers de QGIS)",
                critical=False,
            )
        )

    # Indices de visualisation (0.15.0) : ceux que le moteur intégré calcule (bibliothèque rvt embarquée,
    # ign/products/moteur_indices.py) n'exigent plus l'extension rvt-qgis ; on vérifie que la bibliothèque se
    # charge. Import relatif différé : un import absolu `pipeline.*` ne résout pas dans QGIS.
    try:
        from .ign.products import moteur_indices
    except Exception:  # noqa: BLE001 — paquet introuvable : tout passe par Processing
        moteur_indices = None

    def _par_le_moteur(produit: str) -> bool:
        return moteur_indices is not None and moteur_indices.par_le_moteur(produit)

    coches_moteur = sorted(p for p in (moteur_indices.PRODUITS_MOTEUR if moteur_indices else ())
                           if products.get(p, False) and _par_le_moteur(p))
    if coches_moteur and mode in ("ign_laz", "local_laz", "existing_mnt"):
        raison = moteur_indices.moteur_disponible()
        results.append(CheckResult(
            name="Moteur d'indices intégré",
            ok=not raison,
            details=(f"bibliothèque rvt intégrée : {', '.join(coches_moteur)}" if not raison
                     else f"{raison} — {', '.join(coches_moteur)} non calculable(s)"),
            # CVAT et CRIM seuls : un échec les saute avec un message (comme avant) ; les autres font échouer
            # la dalle, donc bloquent le lancement.
            critical=any(p not in moteur_indices.SANS_PROCESSING for p in coches_moteur),
        ))

    # Vérification RÉELLE des algos rvt:* (bug SRA HDF 2026-08-31) pour les produits qui passent ENCORE par
    # Processing (pas encore dans le moteur, ou ARCHEO_INDICES_MOTEUR=processing) : un rvt-qgis
    # absent/désactivé/trop vieux ne se voyait qu'au premier processing.run("rvt:...") — « Algorithm not
    # found » opaque, après les téléchargements. Hors QGIS (standalone/tests), non vérifiable → non bloquant.
    needed_algos = sorted(
        {algo for prod, algo in RVT_ALGO_BY_PRODUCT.items() if products.get(prod, False) and not _par_le_moteur(prod)}
    )
    if needed_algos and mode in ("ign_laz", "local_laz", "existing_mnt"):
        try:
            from qgis.core import QgsApplication  # import différé (standalone → except)

            registry = QgsApplication.processingRegistry()
            missing = [a for a in needed_algos if registry.algorithmById(f"rvt:{a}") is None]
            if not missing:
                results.append(CheckResult(
                    name="Algorithmes RVT (Processing)",
                    ok=True,
                    details=f"{len(needed_algos)} algorithme(s) rvt:* disponibles",
                    critical=True,
                ))
            elif registry.providerById("rvt") is None:
                results.append(CheckResult(
                    name="Algorithmes RVT (Processing)",
                    ok=False,
                    details=(
                        "plugin « Relief Visualization Toolbox » (rvt-qgis) absent, "
                        "désactivé ou trop ancien pour cette version de QGIS — "
                        "installez-le ou mettez-le à jour via Extensions → "
                        "Installer/Gérer les extensions, puis relancez"
                    ),
                    critical=True,
                ))
            else:
                results.append(CheckResult(
                    name="Algorithmes RVT (Processing)",
                    ok=False,
                    details=(
                        "rvt-qgis trop ancien : algorithme(s) introuvable(s) : "
                        + ", ".join(missing)
                        + " — mettez à jour le plugin Relief Visualization Toolbox"
                    ),
                    critical=True,
                ))
        except Exception as e:
            results.append(CheckResult(
                name="Algorithmes RVT (Processing)",
                ok=True,
                details=f"non vérifiable hors QGIS ({e.__class__.__name__})",
                critical=False,
            ))

    if cv_enabled:
        runner = _find_external_cv_runner()
        if runner is not None:
            results.append(CheckResult(name="cv_runner_onnx (external)", ok=True, details=str(runner), critical=False))
        else:
            from .cv.external_runner import chemin_binaire_cv

            expected = chemin_binaire_cv()
            if sys.platform == "win32":
                results.append(CheckResult(name="cv_runner_onnx (external)", ok=False,
                                           details=f"not found (expected: {expected})", critical=False))
            else:
                # Pas de binaire livré pour ce système (portage macOS/Linux) : l'inférence passe par le Python de
                # QGIS, dont les bibliothèques sont contrôlées juste en dessous. Rien d'anormal à signaler.
                results.append(CheckResult(name="cv_runner_onnx (external)", ok=True,
                                           details="par le Python de QGIS", critical=False))

        # Vérifier les dépendances Python pour le fallback (si pas de runner externe)
        deps_critical = runner is None
        for mod in ("onnxruntime", "PIL", "cv2"):   # cv2 : redimensionnement des fenêtres du secours
            if runner is not None:
                results.append(
                    CheckResult(
                        name=f"python:{mod}",
                        ok=True,
                        details="skipped (external runner present)",
                        critical=False,
                    )
                )
                continue

            try:
                details = _check_import(mod)
                results.append(CheckResult(name=f"python:{mod}", ok=True, details=details, critical=deps_critical))
            except Exception as e:
                results.append(CheckResult(name=f"python:{mod}", ok=False, details=repr(e), critical=deps_critical))

        # Écriture des détections (cv/conversion_shp, importés en tête de module) : bloquants ; scipy ne sert
        # qu'aux regroupements (DBSCAN), d'où l'avertissement seulement (portage macOS/Linux, 2026-11-27).
        for mod, bloquant in (("pandas", True), ("shapely", True), ("geopandas", True), ("scipy", False)):
            try:
                results.append(CheckResult(name=f"python:{mod}", ok=True, details=_check_import(mod), critical=bloquant))
            except Exception as e:
                results.append(CheckResult(name=f"python:{mod}", ok=False, details=repr(e), critical=bloquant))

    # Vérification des chemins selon le mode
    if output_dir is not None:
        # Espace libre du volume cible (seul indicateur réellement mesuré
        # qu'on affiche dans le panneau UI). Best-effort : sur un dossier
        # encore inexistant on interroge le parent.
        free_txt = ""
        try:
            probe = output_dir if output_dir.exists() else output_dir.parent
            free_gb = shutil.disk_usage(str(probe)).free / (1024 ** 3)
            free_txt = f" · {free_gb:.0f} Go libres"
        except Exception:
            free_txt = ""
        if output_dir.exists():
            results.append(CheckResult(name="Dossier de sortie", ok=True, details=f"{output_dir}{free_txt}", critical=True))
        else:
            # Créabilité réelle (AUDIT v2 CFG-05) : un volume disparu doit
            # apparaître en ✗ ici, pas en WinError au lancement.
            ok, why = check_output_dir_creatable(output_dir)
            details = f"{output_dir} {why}{free_txt}" if ok else f"{output_dir} — {why}"
            results.append(CheckResult(name="Dossier de sortie", ok=ok, details=details, critical=True))

    if mode == "ign_laz":
        raw_input = str(files_cfg.get("input_file", "")).strip()
        suffix = Path(raw_input).suffix.lower() if raw_input else ""
        if suffix in (".shp", ".geojson", ".json", ".gpkg"):
            _check_input_path(files_cfg, "input_file", "Zone d'étude (vecteur)", expect_dir=False, results=results)
        else:
            _check_input_path(files_cfg, "input_file", "Fichier liste URLs IGN", expect_dir=False, results=results)
    elif mode == "local_laz":
        _check_input_path(files_cfg, "local_laz_dir", "Dossier LAZ locaux", extensions=["laz", "las", "LAZ", "LAS"], results=results)
        _check_laz_crs(files_cfg.get("local_laz_dir"), results, files_cfg.get("declared_crs"), output_dir=output_dir)
    elif mode == "existing_mnt":
        _check_input_path(files_cfg, "existing_mnt_dir", "Dossier MNT existants", extensions=["tif", "tiff", "asc", "vrt"], results=results)
        _check_raster_crs(files_cfg.get("existing_mnt_dir"), ("tif", "tiff", "asc", "vrt"), results, files_cfg.get("declared_crs"),
                          output_dir=output_dir)
    elif mode == "existing_rvt":
        _check_input_path(files_cfg, "existing_rvt_dir", "Dossier RVT existants", extensions=["tif", "tiff", "vrt"], results=results)
        _check_raster_crs(files_cfg.get("existing_rvt_dir"), ("tif", "tiff", "vrt"), results, files_cfg.get("declared_crs"),
                          output_dir=output_dir)

    return results


def run_preflight(
    *,
    mode: str,
    cv_config: Dict,
    products: Dict,
    log: LogFn,
    files_config: Optional[Dict] = None,
    output_dir: Optional[Path] = None,
    echecs: Optional[list] = None,
) -> bool:
    """``echecs`` reçoit ``(contrôle, détail)`` de chaque contrôle bloquant refusé, pour le journal de lancement."""
    results = collect_preflight_results(
        mode=mode,
        cv_config=cv_config,
        products=products,
        files_config=files_config,
        output_dir=output_dir,
    )

    log("=== Préflight check: dépendances et chemins ===")
    any_critical_fail = False
    for r in results:
        status = "✓" if r.ok else "✗"
        crit = "CRITIQUE" if r.critical else "optionnel"
        log(f"[{status}] {r.name} ({crit}) -> {r.details}")
        if r.critical and not r.ok:
            any_critical_fail = True
            if echecs is not None:
                echecs.append((r.name, r.details))

    try:  # paquet du plugin dans QGIS ; src/ sur le path en standalone
        from ..app.services.bibliotheques import commande_pour
    except ImportError:
        from app.services.bibliotheques import commande_pour
    commande = commande_pour(results)
    if commande:
        log(f"Bibliothèques Python manquantes — à installer dans le dossier du plugin, puis redémarrer QGIS : {commande}")

    if any_critical_fail:
        log("❌ Préflight check: au moins une vérification CRITIQUE a échoué. Arrêt.")
        return False

    log("✅ Préflight check: OK")
    return True
