"""D'où vient ce que le panneau « Coupe » coupe, et sur quel terrain (2026-12-19).

Jusqu'à la 0.24, le panneau ne connaissait que les détections d'un traitement : le chemin de leur fichier
donnait le dossier du traitement, donc son modèle de terrain. Ce module ouvre l'outil : un trait tracé sur la
carte, une couche de l'archéologue (polygones, lignes, points), une structure ajoutée à la main. Le terrain
se trouve par l'**emprise** : parmi les terrains connus du projet, le plus récent qui couvre la géométrie.

Module pur : pas de QGIS ni de Qt ; shapely dans les fonctions de géométrie.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

Bornes = Tuple[float, float, float, float]          # minx, miny, maxx, maxy

CRS_PAR_DEFAUT = "EPSG:2154"
AUCUN_TERRAIN = ("Aucun modèle de terrain du projet ne couvre cet endroit. Ajoutez un traitement au projet, ou "
                 "choisissez une couche d'altitude dans « Terrain ».")
TERRAIN_PARTIEL = "Le modèle de terrain ne couvre qu'une partie de cet objet."
TERRAIN_AUTO = "Terrain : le plus récent qui couvre l'objet"
TERRAIN_EN_DEGRES = "Ce terrain est en degrés : il faut un modèle de terrain en mètres."

RAYON_POINT_M = 5.0             # un point devient un disque de ce rayon
LARGEUR_LIGNE_M = 2.0           # une ligne devient un ruban de cette largeur
ALLONGEMENT_LINEAIRE = 5.0      # un polygone au moins cinq fois plus long que large se coupe en travers
RAYONS_M = (2, 5, 10, 20)
LARGEURS_M = (1, 2, 5, 10)

DOSSIER_MESURES, FICHIER_MESURES, COUCHE_MESURES = "mesures", "mesures.gpkg", "coupes"
DOSSIER_AJOUTS, FICHIER_AJOUTS, COUCHE_AJOUTS = "ajouts", "ajouts.gpkg", "ajouts"
NOM_COUCHE_MESURES = "Coupes gardées"
NOM_COUCHE_AJOUTS = "Ajouts de l'archéologue"
NOM_TRAIT = "Trait tracé sur la carte"


@dataclass(frozen=True)
class Terrain:
    """Un modèle de terrain que le panneau peut lire. ``dossier`` : le dossier de sortie du traitement dont il
    vient (densité, nuage, mesures gardées) ; ``None`` pour une couche d'altitude quelconque du projet."""
    cle: str
    libelle: str
    bornes: Bornes
    crs: str = CRS_PAR_DEFAUT
    date: float = 0.0
    dossier: Optional[str] = None
    chemin: Optional[str] = None


def dossier_de_sortie(source: str) -> Optional[Path]:
    """Le dossier de sortie du traitement dont vient une couche (tout fichier sous ``…/livrable/``) ; ``None``
    pour une autre couche."""
    chemin = Path(str(source).split("|")[0])
    parts = [p.lower() for p in chemin.parts]
    for i in range(len(parts) - 1, 0, -1):
        if parts[i] == "livrable":
            return Path(*chemin.parts[:i])
    return None


def dossiers_des_traitements(sources: Sequence[str]) -> List[Path]:
    """Les dossiers de sortie des traitements présents dans le projet, sans doublon, dans l'ordre des couches."""
    vus, dossiers = set(), []
    for source in sources:
        dossier = dossier_de_sortie(source)
        if dossier is not None and str(dossier).lower() not in vus:
            vus.add(str(dossier).lower())
            dossiers.append(dossier)
    return dossiers


def trace_du_traitement(dossier) -> Tuple[str, float]:
    """``(CRS, date)`` d'un traitement, lus dans ``livrable/traitement.json`` : le CRS écrit (Lambert-93 à
    défaut), la date de modification du fichier (0 s'il manque)."""
    fichier = Path(dossier) / "livrable" / "traitement.json"
    try:
        date = fichier.stat().st_mtime
        crs = json.loads(fichier.read_text(encoding="utf-8")).get("crs") or CRS_PAR_DEFAUT
    except (OSError, ValueError):
        return CRS_PAR_DEFAUT, 0.0
    return str(crs), float(date)


def bornes_du_raster(raster) -> Bornes:
    """Les bornes d'un :class:`relief_detections.Raster`."""
    return (raster.origine_x, raster.origine_y - raster.hauteur * raster.resolution,
            raster.origine_x + raster.largeur * raster.resolution, raster.origine_y)


def _couvre(t: Bornes, b: Bornes) -> bool:
    return t[0] <= b[0] and t[1] <= b[1] and t[2] >= b[2] and t[3] >= b[3]


def _touche(t: Bornes, b: Bornes) -> bool:
    return t[0] < b[2] and t[2] > b[0] and t[1] < b[3] and t[3] > b[1]


def choisir(terrains: Sequence[Terrain], bornes_dans: Callable[[str], Optional[Bornes]],
            impose: Optional[str] = None) -> Tuple[Optional[Terrain], bool]:
    """``(terrain, couvre-t-il tout l'objet)``. ``bornes_dans(crs)`` rend les bornes de l'objet dans ce CRS
    (``None`` si la conversion échoue). ``impose`` : la clé du terrain choisi par l'utilisateur, pris s'il
    touche l'objet. Sinon le plus récent qui le couvre en entier ; à défaut le plus récent qui le touche."""
    complets, partiels = [], []
    for t in terrains:
        b = bornes_dans(t.crs)
        if b is None:
            continue
        if _couvre(t.bornes, b):
            complets.append(t)
        elif _touche(t.bornes, b):
            partiels.append(t)
    if impose is not None:
        for liste, complet in ((complets, True), (partiels, False)):
            choisi = next((t for t in liste if t.cle == impose), None)
            if choisi is not None:
                return choisi, complet
    for liste, complet in ((complets, True), (partiels, False)):
        if liste:
            return max(liste, key=lambda t: t.date), complet
    return None, False


# ── La géométrie d'un objet quelconque ───────────────────────────────────────────────────────────────

def geometrie_de_coupe(geometrie, rayon: float = RAYON_POINT_M, largeur: float = LARGEUR_LIGNE_M):
    """``(emprise, axe, linéaire)`` pour couper un objet de n'importe quelle couche. Un point devient un disque
    de ``rayon`` mètres ; une ligne, un ruban de ``largeur`` mètres dont elle est l'axe ; un polygone reste
    lui-même, coupé en travers de son grand côté s'il est au moins cinq fois plus long que large. ``(None,
    None, False)`` pour une géométrie vide."""
    from shapely.geometry import LineString

    if geometrie is None or geometrie.is_empty:
        return None, None, False
    sorte = geometrie.geom_type
    if sorte in ("Point", "MultiPoint"):
        point = geometrie if sorte == "Point" else list(geometrie.geoms)[0]
        return point.buffer(rayon), None, False
    if sorte in ("LineString", "MultiLineString", "LinearRing"):
        if geometrie.length <= 0:
            return None, None, False
        return geometrie.buffer(largeur / 2, cap_style=2), geometrie, True
    if sorte in ("Polygon", "MultiPolygon"):
        if geometrie.area <= 0:
            return None, None, False
        rect = list(geometrie.minimum_rotated_rectangle.exterior.coords)
        cotes = [math.hypot(rect[i + 1][0] - rect[i][0], rect[i + 1][1] - rect[i][1]) for i in (0, 1)]
        if min(cotes) > 0 and max(cotes) / min(cotes) >= ALLONGEMENT_LINEAIRE:
            i = 0 if cotes[0] >= cotes[1] else 1         # l'axe : la médiane du rectangle, dans sa longueur
            a, b, c, d = rect[i], rect[i + 1], rect[i + 2], rect[(i + 3) % 4]
            axe = LineString([((a[0] + d[0]) / 2, (a[1] + d[1]) / 2), ((b[0] + c[0]) / 2, (b[1] + c[1]) / 2)])
            return geometrie, axe, True
        return geometrie, None, False
    return None, None, False


def chemin_des_mesures(dossier) -> Path:
    return Path(dossier) / "livrable" / DOSSIER_MESURES / FICHIER_MESURES


def chemin_des_ajouts(dossier) -> Path:
    return Path(dossier) / "livrable" / DOSSIER_AJOUTS / FICHIER_AJOUTS


def est_un_ajout_ou_une_mesure(source: str) -> bool:
    """La couche des coupes gardées ou celle des ajouts : jamais des détections du modèle."""
    parts = [p.lower() for p in Path(str(source).split("|")[0]).parts]
    return any(parts[i] == "livrable" and parts[i + 1] in (DOSSIER_MESURES, DOSSIER_AJOUTS)
               for i in range(len(parts) - 1))


#: Champs d'une coupe gardée (nom, type « texte » ou « réel »).
CHAMPS_MESURES = (("objet", "texte"), ("coupe", "texte"), ("longueur_m", "réel"), ("denivele_m", "réel"),
                  ("mesures", "texte"), ("marques", "texte"), ("note", "texte"), ("date", "texte"))
#: Champs d'une structure ajoutée ; les mesures de relief portent les noms des détections.
CHAMPS_AJOUTS = (("nature", "texte"), ("note", "texte"), ("date", "texte"), ("relief_m", "réel"), ("forme", "texte"),
                 ("relief_bruit_m", "réel"), ("diametre_m", "réel"), ("largeur_m", "réel"), ("sol_mesure_pct", "réel"))
