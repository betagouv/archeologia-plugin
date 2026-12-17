"""Système de coordonnées et emprise des nuages LAZ/LAS fournis (mode ``local_laz``, 2026-12-01).

Même règle que pour les MNT et indices existants (``docs/contrats.md`` § Système de coordonnées) : tout CRS
**projeté en mètres** est accepté (Lambert-93, Lambert zone I à IV et II étendu, UTM…) et toutes les sorties
restent dans ce CRS, sans reprojection. Refus avant le lancement : CRS géographique, CRS non métrique,
plusieurs CRS dans le lot. Un LAZ sans CRS : le CRS déclaré, sinon « EPSG:2154 supposé » (⚠ non bloquant).
Un nuage qui ne tient pas dans un carré de 1 km aligné sur le kilomètre (la fusion avec les voisines, le rognage
et le halo raisonnent par carré de 1 km) n'est plus refusé depuis le 2026-12-17 : ``hors_km`` les nomme, et
``mise_en_dalles`` les découpe avant la fusion.

Tout se lit dans ``pdal info --metadata`` (un appel par fichier) : ``srs.json.id`` (code EPSG, composante
horizontale d'un CRS composé NTF + NGF-IGN69), ``srs.isgeographic``, ``srs.units.horizontal``, les bornes.
L'analyse est pure (testable sans PDAL ni GDAL) ; seule :func:`lire_laz` lance PDAL.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Iterable, List, Mapping, Optional, Tuple

CRS_PAR_DEFAUT = "EPSG:2154"
TOLERANCE_KM_M = 5.0      # bords d'une dalle IGN à quelques mètres du kilomètre (même tolérance que coords)

Bornes = Tuple[float, float, float, float]   # xmin, ymin, xmax, ymax


@dataclass(frozen=True)
class InfoLaz:
    nom: str
    crs: Optional[str]                 # « EPSG:27572 », ou le WKT horizontal sans code ; None sans CRS
    geographique: bool = False
    metrique: bool = True
    unite: str = ""
    bornes: Optional[Bornes] = None
    taille: int = 0                    # octets du fichier (mise en dalles : espace à recopier, fraîcheur)
    mtime_ns: int = 0
    chemin: str = ""                   # chemin complet ; vide pour un InfoLaz construit hors disque


@dataclass
class Analyse:
    crs: str = CRS_PAR_DEFAUT
    refus: List[str] = field(default_factory=list)            # bloquants
    avertissements: List[str] = field(default_factory=list)   # ⚠ non bloquants
    hors_km: List[str] = field(default_factory=list)          # nuages hors d'un carré de 1 km : à découper
    lus: int = 0                                              # nuages dont PDAL a rendu les métadonnées
    infos: List[InfoLaz] = field(default_factory=list)        # ces nuages (pour ``mise_en_dalles.planifier``)


_EPSG_FINAL = re.compile(r'AUTHORITY\["EPSG","(\d+)"\]\]\s*$')


def _code_epsg(j: Any, horizontal: str = "") -> Optional[str]:
    """Code EPSG de la projection. Un CRS composé (Lambert-93 + NGF-IGN69 = EPSG:5698) porte son propre code,
    que PDAL ne donne pas à ses composantes : c'est la composante HORIZONTALE qui vaut, lue dans le PROJJSON
    sinon à la fin du WKT ``srs.horizontal`` — jamais le code du composé (dalles nommées EPSG_5698_…, mélange
    refusé à côté d'un nuage en EPSG:2154)."""
    if not isinstance(j, Mapping):
        return None
    composantes = j.get("components")
    if isinstance(composantes, list) and composantes:
        fin = _EPSG_FINAL.search(horizontal)
        return _code_epsg(composantes[0]) or (f"EPSG:{fin.group(1)}" if fin else None)
    ident = j.get("id")
    if isinstance(ident, Mapping) and str(ident.get("authority", "")).upper() == "EPSG" and ident.get("code"):
        return f"EPSG:{ident['code']}"
    return None


def depuis_metadata(nom: str, sortie_pdal: Mapping) -> InfoLaz:
    """L'``InfoLaz`` d'un fichier depuis le JSON de ``pdal info --metadata``."""
    meta = sortie_pdal.get("metadata", sortie_pdal) if isinstance(sortie_pdal, Mapping) else {}
    srs = meta.get("srs") if isinstance(meta.get("srs"), Mapping) else {}
    j = srs.get("json")
    if isinstance(j, str) and j.strip():
        try:
            j = json.loads(j)
        except ValueError:
            j = None
    horizontal = str(srs.get("horizontal") or srs.get("wkt") or meta.get("spatialreference") or "").strip()
    crs = _code_epsg(j, horizontal) or (horizontal or None)
    unite = str((srs.get("units") or {}).get("horizontal", "") if isinstance(srs.get("units"), Mapping) else "")
    bornes = None
    try:
        bornes = (float(meta["minx"]), float(meta["miny"]), float(meta["maxx"]), float(meta["maxy"]))
    except (KeyError, TypeError, ValueError):
        pass
    return InfoLaz(nom=nom, crs=crs, geographique=bool(srs.get("isgeographic")),
                   metrique=unite.lower() in ("metre", "meter", "metres", "meters", "m"), unite=unite, bornes=bornes)


def lire_laz(path: Path, cancel=None) -> Optional[InfoLaz]:
    """Lance ``pdal info --metadata`` sur un fichier ; ``None`` si PDAL manque ou échoue."""
    from .executables import trouver_executable
    from .subprocess_utils import run_subprocess_cancellable

    pdal = trouver_executable("pdal")
    if not pdal:
        return None
    try:
        r = run_subprocess_cancellable([pdal, "info", "--metadata", str(path)], cancel=cancel, timeout_s=120)
        if r.returncode != 0:
            return None
        info = depuis_metadata(Path(path).name, json.loads(r.stdout or "{}"))
        try:
            st = Path(path).stat()
            return replace(info, taille=st.st_size, mtime_ns=st.st_mtime_ns, chemin=str(path))
        except OSError:
            return replace(info, chemin=str(path))
    except Exception:  # noqa: BLE001 — fichier illisible : rien à dire ici, la validation PDAL le signalera
        return None


def _km(valeur: float) -> int:
    proche = round(valeur / 1000.0)
    return int(proche) if abs(valeur - proche * 1000.0) <= TOLERANCE_KM_M else int(math.floor(valeur / 1000.0))


def carre_km(bornes: Bornes) -> Tuple[int, int]:
    """``(x, y)`` en km du carré de la dalle, à la convention des noms IGN : xmin et ymax (coin haut-gauche)."""
    xmin, _ymin, _xmax, ymax = bornes
    proche = round(ymax / 1000.0)
    y = int(proche) if abs(ymax - proche * 1000.0) <= TOLERANCE_KM_M else int(math.ceil(ymax / 1000.0))
    return _km(xmin), y


def dans_un_km(bornes: Bornes) -> bool:
    """La dalle tient-elle dans UN carré de 1 km aligné sur le kilomètre (à 5 m près) ?"""
    x, y = carre_km(bornes)
    xmin, ymin, xmax, ymax = bornes
    t = TOLERANCE_KM_M
    return (xmin >= x * 1000 - t and xmax <= (x + 1) * 1000 + t
            and ymax <= y * 1000 + t and ymin >= (y - 1) * 1000 - t)


def crs_court(crs: str) -> str:
    return crs if crs.upper().startswith("EPSG:") else "un système sans code EPSG"


def analyser(infos: Iterable[InfoLaz], declared_crs: Optional[str] = None) -> Analyse:
    """Le CRS retenu pour le lot et ce qui bloque ou avertit (pur). ``infos`` : un ``InfoLaz`` par fichier lu."""
    infos = [i for i in infos if i is not None]
    a = Analyse(lus=len(infos), infos=list(infos))
    lus = [i for i in infos if i.crs]
    geo = [i.nom for i in lus if i.geographique]
    non_metriques = [i for i in lus if not i.geographique and not i.metrique]
    if geo:
        a.refus.append(f"système géographique (en degrés) : {', '.join(geo[:3])}{' …' if len(geo) > 3 else ''} — "
                       "reprojetez les nuages dans un système projeté en mètres")
    if non_metriques:
        i = non_metriques[0]
        a.refus.append(f"le système de {i.nom} n'est pas en mètres ({i.unite or 'unité inconnue'}) — reprojetez "
                       "les nuages dans un système projeté en mètres")
    distincts = list(dict.fromkeys(i.crs for i in lus))
    if len(distincts) > 1:
        a.refus.append("plusieurs systèmes de coordonnées dans le dossier (" + ", ".join(crs_court(c) for c in distincts)
                       + ") — un traitement par système")
    sans = [i.nom for i in infos if not i.crs]
    if distincts:
        a.crs = distincts[0]
        if sans:
            a.avertissements.append(f"{len(sans)} nuage(s) sans système de coordonnées, traité(s) en "
                                    f"{crs_court(a.crs)} comme les autres")
    elif declared_crs:
        a.crs = declared_crs
    elif sans:
        a.avertissements.append(f"EPSG:2154 supposé · {len(sans)} nuage(s) sans système de coordonnées dans leurs "
                                "métadonnées")
    # Plus un refus depuis le 2026-12-17 : ces nuages sont découpés en dalles de 1 km (``mise_en_dalles``).
    a.hors_km = [i.nom for i in infos if i.bornes is not None and not dans_un_km(i.bornes)]
    return a


def lister_laz(dossier: Path) -> List[Path]:
    d = Path(dossier)
    return sorted({*d.glob("*.laz"), *d.glob("*.las"), *d.glob("*.LAZ"), *d.glob("*.LAS")})


def analyser_dossier(dossier: Path, declared_crs: Optional[str] = None, cancel=None) -> Analyse:
    """Lit chaque nuage du dossier et l'analyse (préflight)."""
    return analyser([lire_laz(p, cancel=cancel) for p in lister_laz(dossier)], declared_crs)


def crs_des_infos(infos: Iterable[Optional[InfoLaz]], declared_crs: Optional[str] = None) -> str:
    """La règle de :func:`crs_des_laz` sur des en-têtes déjà lus, dans l'ordre de ``lister_laz``."""
    try:
        for info in infos:
            if info is not None and info.crs:
                from .ingest_plan import normaliser_crs   # WKT sans code → EPSG si identifiable
                return normaliser_crs(info.crs)
    except Exception:  # noqa: BLE001
        pass
    return declared_crs or CRS_PAR_DEFAUT


def crs_des_laz(dossier: Path, declared_crs: Optional[str] = None) -> str:
    """CRS d'un run ``local_laz`` : SOURCE UNIQUE, calculée une fois par le runner (homologue de
    ``ingest_plan.crs_des_entrees``). Le premier nuage qui en porte un (le préflight a refusé le mélange),
    sinon le déclaré, sinon EPSG:2154. Ne lève jamais."""
    try:
        return crs_des_infos((lire_laz(p) for p in lister_laz(dossier)), declared_crs)
    except Exception:  # noqa: BLE001
        return declared_crs or CRS_PAR_DEFAUT
