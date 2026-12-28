"""Découpage des grands rasters en dalles (2026-12-17). Module pur : ni GDAL, ni QGIS.

Une question : étant donné les emprises et les pas des rasters d'un dossier, quelles **unités de travail**
traiter ? Deux réponses :

- un fichier **seul** : il suit le chemin qu'il suivait (dalle de 1 km de la grille, avec ou sans voisines ;
  petit raster isolé ; raster isolé sous le seuil) ;
- une **cellule** : une case de la grille du kilomètre (ou moins en résolution très fine), découpée dans la
  mosaïque des rasters fournis avec sa marge, puis traitée par le chemin d'une dalle de 1 km.

Règles à ne pas défaire (``docs/contrats.md`` § Découpage des grands rasters) :

- les lignes de coupe sont les multiples du côté **ramenés au bord de pixel le plus proche** de la source :
  aucune cellule n'est rééchantillonnée, deux voisines partagent exactement leur bord ;
- une bande de moins de ``BANDE_MIN_M`` au bord est absorbée par la cellule voisine ;
- une cellule de bord garde son emprise réelle : elle n'est jamais complétée (c'est ce qui avait fait retirer
  l'ancien pré-découpage, des sous-dalles bordées de vide) ;
- la marge d'une cellule est prise dans les rasters fournis, jamais fabriquée ;
- changer la méthode = changer ``DECOUPE`` (écrit dans les sidecars : les extractions sont refaites).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

Bornes = Tuple[float, float, float, float]          # xmin, ymin, xmax, ymax

DECOUPE = "cellules-1"
KM = 1000.0
#: Une bande plus fine que cela, au bord d'un raster, est absorbée par la cellule voisine (c'est aussi la
#: tolérance au-delà de laquelle une emprise n'est plus « d'environ 1 km »).
BANDE_MIN_M = 50.0
#: Résolution très fine : côté maximal d'une cellule de calcul, en pixels. Au pas de 0,25 m et au-dessus, la
#: cellule reste le kilomètre.
COTE_MAX_PX = 4000
#: Côtés possibles : ils divisent le kilomètre, la grille reste celle du kilomètre.
COTES_M = (1000.0, 500.0, 250.0)
#: Repli de :func:`seuil_bloc_px` si le moteur d'indices ne s'importe pas (même valeur).
_SEUIL_PX = 2801 * 2801


@dataclass(frozen=True)
class Source:
    """Un raster fourni : son emprise et sa grille."""
    chemin: Path
    emprise: Bornes
    pas: float
    largeur_px: int
    hauteur_px: int

    @property
    def pixels(self) -> int:
        return int(self.largeur_px) * int(self.hauteur_px)


@dataclass(frozen=True)
class Cellule:
    """Une dalle à découper : ``nom_xy`` = kilomètre de la convention IGN (coin haut-gauche), ``rang`` vide
    pour une cellule de 1 km, ``c<colonne>l<ligne>`` pour une sous-cellule de son kilomètre."""
    nom_xy: Tuple[int, int]
    rang: str
    emprise: Bornes
    sources: Tuple[Path, ...]


@dataclass(frozen=True)
class Plan:
    seuls: Tuple[Path, ...]
    cellules: Tuple[Cellule, ...]
    decoupes: Tuple[Path, ...]      # fichiers entrés dans un découpage
    cote_m: float = KM

    @property
    def decoupe(self) -> bool:
        return bool(self.cellules)


# ------------------------------------------------------------------------------------------ réglages
def seuil_bloc_px() -> int:
    """Nombre de pixels au-delà duquel un raster isolé n'est plus traité d'un bloc : la borne au-delà de
    laquelle le moteur d'indices cesse de partager ses couches (source unique, import différé)."""
    try:
        try:
            from ...pipeline.ign.products.moteur_indices import PARTAGE_MAX_PX
        except ImportError:
            from pipeline.ign.products.moteur_indices import PARTAGE_MAX_PX
        return int(PARTAGE_MAX_PX)
    except Exception:  # noqa: BLE001 — hors QGIS, sans numpy : la même valeur
        return _SEUIL_PX


def cote_cellule_m(pas: float) -> float:
    """Côté d'une cellule de calcul au pas donné : le plus grand de ``COTES_M`` qui tient dans
    ``COTE_MAX_PX`` pixels ; le plus petit si aucun ne tient."""
    pas = abs(float(pas or 0.0))
    if not pas:
        return COTES_M[0]
    for cote in COTES_M:
        if cote / pas <= COTE_MAX_PX + 1e-9:
            return cote
    return COTES_M[-1]


def est_standard(emprise: Bornes, pas: Optional[float] = None, cote: float = KM) -> bool:
    """La cellule du kilomètre elle-même, chaque bord à un demi-pixel au plus de la grille (dalle LiDAR HD de
    l'IGN : coins à 0,25 m pour des pixels de 0,5 m). ``pas`` inconnu : bords exacts exigés."""
    xmin, ymin, xmax, ymax = emprise
    demi_px = abs(pas or 0.0) / 2 + 1e-6
    x0 = round(xmin / cote) * cote
    y1 = round(ymax / cote) * cote
    return all(abs(bord - grille) <= demi_px for bord, grille in (
        (xmin, x0), (xmax, x0 + cote), (ymax, y1), (ymin, y1 - cote)))


# ------------------------------------------------------------------------------------------ groupes
def _jointifs(a: Bornes, b: Bornes, tol: float) -> bool:
    """Deux emprises qui se recouvrent, ou qui se touchent par un côté (un coin commun ne lie pas)."""
    dx = min(a[2], b[2]) - max(a[0], b[0])      # recouvrement en x (négatif : écart)
    dy = min(a[3], b[3]) - max(a[1], b[1])
    if dx < -tol or dy < -tol:
        return False
    return dx > tol or dy > tol


def groupes(sources: Sequence[Source], tol_px: float = 1.0) -> List[List[Source]]:
    """Composantes connexes des sources par voisinage (côté commun ou recouvrement, à ``tol_px`` pixels près).
    Indexées par case de 1 km : linéaire sur des milliers de fichiers. Ordre stable (nom de fichier)."""
    ordre = sorted(sources, key=lambda s: str(s.chemin))
    parent = list(range(len(ordre)))

    def racine(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    cases: Dict[Tuple[int, int], List[int]] = {}
    for i, s in enumerate(ordre):
        tol = tol_px * (s.pas or 0.0)
        x0, y0, x1, y1 = s.emprise
        vus: Set[int] = set()
        for cx in range(math.floor((x0 - tol) / KM), math.floor((x1 + tol) / KM) + 1):
            for cy in range(math.floor((y0 - tol) / KM), math.floor((y1 + tol) / KM) + 1):
                for j in cases.setdefault((cx, cy), []):
                    if j not in vus:
                        vus.add(j)
                        if _jointifs(s.emprise, ordre[j].emprise, max(tol, tol_px * (ordre[j].pas or 0.0))):
                            parent[racine(i)] = racine(j)
                cases[(cx, cy)].append(i)
    par_racine: Dict[int, List[Source]] = {}
    for i, s in enumerate(ordre):
        par_racine.setdefault(racine(i), []).append(s)
    return sorted(par_racine.values(), key=lambda g: str(g[0].chemin))


def a_decouper(groupe: Sequence[Source], seuil: Optional[int] = None) -> bool:
    """Un groupe de fichiers jointifs est toujours découpé (sinon : une couture à chaque joint) ; un fichier
    isolé ne l'est qu'au-dessus du seuil."""
    if len(groupe) >= 2:
        return True
    return bool(groupe) and groupe[0].pixels > (seuil_bloc_px() if seuil is None else seuil)


# ------------------------------------------------------------------------------------------ cellules
def lignes(lo: float, hi: float, origine: float, pas: float, cote: float = KM,
           bande_min: float = BANDE_MIN_M) -> List[float]:
    """Bornes de coupe sur un axe : ``lo``, ``hi`` et les multiples de ``cote`` entre les deux, chacun ramené
    au bord de pixel le plus proche (``origine + k·pas``). Un multiple à moins de ``bande_min`` d'une extrémité
    est retiré : la bande est absorbée par sa voisine."""
    coupes = [lo]
    k = math.floor(lo / cote) + 1
    while k * cote < hi:
        v = k * cote
        if pas:
            v = origine + round((v - origine) / pas) * pas
        if v - lo >= bande_min - 1e-9 and hi - v >= bande_min - 1e-9 and v > coupes[-1] + 1e-9:
            coupes.append(v)
        k += 1
    coupes.append(hi)
    return coupes


def _enveloppe(emprises: Iterable[Bornes]) -> Bornes:
    e = list(emprises)
    return (min(b[0] for b in e), min(b[1] for b in e), max(b[2] for b in e), max(b[3] for b in e))


def cellules(groupe: Sequence[Source], cote: float = KM, bande_min: float = BANDE_MIN_M,
             occupees: Iterable[Tuple[int, int]] = ()) -> List[Cellule]:
    """Les cellules d'un groupe : pavage de son enveloppe par les :func:`lignes`, restreint aux cases qu'un
    fichier touche, chaque case ramenée à l'enveloppe des fichiers qui la touchent. ``occupees`` : kilomètres
    tenus par une dalle fournie telle quelle, qui fait foi."""
    if not groupe:
        return []
    occupees = set(occupees)
    ref = sorted(groupe, key=lambda s: str(s.chemin))[0]
    x0, y0, x1, y1 = _enveloppe(s.emprise for s in groupe)
    xs = lignes(x0, x1, ref.emprise[0], ref.pas, cote, bande_min)
    ys = lignes(y0, y1, ref.emprise[3], ref.pas, cote, bande_min)
    sorties: List[Cellule] = []
    for cx0, cx1 in zip(xs, xs[1:]):
        for cy0, cy1 in zip(ys, ys[1:]):
            dedans = []
            for s in groupe:
                a, b, c, d = s.emprise
                ix0, iy0, ix1, iy1 = max(a, cx0), max(b, cy0), min(c, cx1), min(d, cy1)
                if ix1 - ix0 > 1e-6 and iy1 - iy0 > 1e-6:
                    dedans.append((s, (ix0, iy0, ix1, iy1)))
            if not dedans:
                continue
            emprise = _enveloppe(b for _s, b in dedans)
            xc, yc = (cx0 + cx1) / 2, (cy0 + cy1) / 2
            km_x, km_y = math.floor(xc / KM), math.floor(yc / KM)
            nom_xy = (km_x, km_y + 1)
            if nom_xy in occupees:
                continue
            rang = ""
            if cote < KM:
                n = int(round(KM / cote))
                col = min(n - 1, int((xc - km_x * KM) // cote))
                lig = min(n - 1, int(((km_y + 1) * KM - yc) // cote))
                rang = f"c{col}l{lig}"
            sorties.append(Cellule(nom_xy, rang, emprise, tuple(sorted(s.chemin for s, _b in dedans))))
    return sorted(sorties, key=lambda c: (c.nom_xy, c.rang))


def plan(sources: Sequence[Source], *, cote: Optional[float] = None, seuil: Optional[int] = None,
         jointifs: bool = True) -> Plan:
    """Le plan de travail d'un dossier. Une dalle de 1 km de la grille reste seule (même code, mêmes
    fichiers, même cache qu'avant) et tient son kilomètre. ``jointifs`` faux : seuls les fichiers isolés
    au-dessus du seuil sont découpés. ``cote`` : côté des cellules (défaut : :func:`cote_cellule_m` au pas
    le plus fin des fichiers découpés)."""
    seuls: List[Path] = []
    autres: List[Source] = []
    occupees: Set[Tuple[int, int]] = set()
    for s in sorted(sources, key=lambda s: str(s.chemin)):
        if est_standard(s.emprise, s.pas):
            seuls.append(s.chemin)
            occupees.add((int(round(s.emprise[0] / KM)), int(round(s.emprise[3] / KM))))
        else:
            autres.append(s)
    cells: List[Cellule] = []
    decoupes: List[Path] = []
    cote_retenu = cote or KM
    for g in (groupes(autres) if jointifs else [[s] for s in autres]):
        if not a_decouper(g, seuil):
            seuls.extend(s.chemin for s in g)
            continue
        c = cote or cote_cellule_m(min(s.pas for s in g if s.pas) if any(s.pas for s in g) else 0.0)
        cote_retenu = min(cote_retenu, c) if cells else c
        nouvelles = cellules(g, c, BANDE_MIN_M, occupees)
        cells.extend(nouvelles)
        decoupes.extend(s.chemin for s in g)
    return Plan(tuple(sorted(seuls)), tuple(sorted(cells, key=lambda c: (c.nom_xy, c.rang))),
                tuple(sorted(decoupes)), cote_retenu)


# ------------------------------------------------------------------------------------------ noms, fenêtres
def nom_de_travail(c: Cellule) -> str:
    """Le nom que le traitement donne déjà à une dalle de 1 km fournie : mêmes intermédiaires, mêmes noms
    publiés."""
    return f"MNT_EXT_{c.nom_xy[0]:04d}_{c.nom_xy[1]:04d}" + (f"_{c.rang}" if c.rang else "")


def suffixe_de_nom(c: Cellule) -> str:
    """Suffixe des fichiers publiés d'une sous-cellule (plusieurs par kilomètre) ; vide au kilomètre."""
    return f"_{c.rang}" if c.rang else ""


def fenetre_de_cellule(emprise: Bornes, marge: float, fournies: Sequence[Bornes]) -> Bornes:
    """Fenêtre « cellule + marge » : la marge n'est prise que du côté où un raster fourni couvre la bande, et
    jamais au-delà de ce que les rasters fournis couvrent."""
    x0, y0, x1, y1 = emprise

    def couvre(bx0: float, by0: float, bx1: float, by1: float) -> Optional[Bornes]:
        t = [(a, b, c, d) for a, b, c, d in fournies if a < bx1 - 1e-6 and c > bx0 + 1e-6 and b < by1 - 1e-6
             and d > by0 + 1e-6]
        return _enveloppe(t) if t else None

    g, b, d, h = (couvre(x0 - marge, y0, x0, y1), couvre(x0, y0 - marge, x1, y0),
                  couvre(x1, y0, x1 + marge, y1), couvre(x0, y1, x1, y1 + marge))
    return (
        max(x0 - marge, g[0]) if g else x0,
        max(y0 - marge, b[1]) if b else y0,
        min(x1 + marge, d[2]) if d else x1,
        min(y1 + marge, h[3]) if h else y1,
    )


# ------------------------------------------------------------------------------------------ mots
def _km(v: float) -> str:
    return f"{v / 1000:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def _cote(cote: float) -> str:
    return "1 km" if cote >= KM else f"{cote:g} m"


def phrase_decoupe(p: Plan, sources: Sequence[Source] = ()) -> str:
    """Ce que le découpage fait, en une phrase de faits (étape 4, journal) ; vide si rien n'est découpé.
    Jamais de durée, de mémoire ni de mot du code."""
    if not p.decoupe:
        return ""
    n = len(p.cellules)
    dalles = f"{n} dalle{'s' if n > 1 else ''} de {_cote(p.cote_m)}"
    par_chemin = {s.chemin: s for s in sources}
    if len(p.decoupes) == 1:
        s = par_chemin.get(p.decoupes[0])
        taille = ""
        if s is not None:
            taille = f" de {_km(s.emprise[2] - s.emprise[0])} × {_km(s.emprise[3] - s.emprise[1])} km"
        return f"1 fichier{taille} traité en {dalles}, celles sans donnée sont sautées"
    return (f"{len(p.decoupes)} fichiers jointifs traités comme un seul relief, en {dalles}, "
            f"celles sans donnée sont sautées")
