"""Relief, forme et dimension de chaque détection, mesurés sur le MNT du traitement (2026-12-12).

L'image d'un indice ne dit ni si une structure est une bosse ou un creux, ni de combien : ces champs le
disent, à côté de la fiabilité. Ce sont des **mesures**, jamais un filtre ni une entrée de la fiabilité.

Deux méthodes (``METHODE`` ; changer une règle = changer ce nom) :

* structure **compacte** (tumulus, charbonnière, cratère, enclos…) : un plan est ajusté sur un anneau de
  terrain autour de l'emprise ; le relief est l'écart le plus fort de l'emprise à ce plan (95ᵉ ou 5ᵉ
  centile du résidu). La règle « cœur contre anneau » se trompait de signe sur un enclos (talus annulaire,
  intérieur plat) et n'avait aucun seuil : sur 2 460 détections réelles, une forme sur quatre était du bruit ;
* structure **linéaire** (talus, fossé, chemin creux, parcellaire…) : des coupes en travers le long de
  l'axe, une ligne de base ajustée de part et d'autre de l'emprise, la médiane des extrêmes signés.

Une forme n'est écrite qu'au-dessus d'un seuil de signification (trois fois l'irrégularité du terrain
alentour, 10 cm au moins) ; en dessous, elle reste vide : « relief trop faible pour trancher ».

Module pur : numpy et shapely seulement pour le calcul ; GDAL, pyogrio et ``pipeline.cv.formes`` ne sont
importés que par les fonctions qui lisent des fichiers (fil de travail, jamais QGIS ni Qt).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

METHODE = "anneau-plan-1"

BOSSE, CREUX, BOSSE_ET_CREUX = "bosse", "creux", "bosse et creux"
FORMES = (BOSSE, CREUX, BOSSE_ET_CREUX)

#: Champs écrits et leur type SQLite. ``diametre_m`` : structures compactes ; ``largeur_m`` : linéaires.
TYPES_COMMUNS = {"relief_m": "REAL", "forme": "TEXT", "relief_bruit_m": "REAL"}
TYPES_COMPACTE = {**TYPES_COMMUNS, "diametre_m": "REAL"}
TYPES_LINEAIRE = {**TYPES_COMMUNS, "largeur_m": "REAL"}
TYPE_QUALITE = {"sol_mesure_pct": "INTEGER"}
CHAMPS = (*TYPES_COMMUNS, "diametre_m", "largeur_m", *TYPE_QUALITE)

SEUIL_PLANCHER_M = 0.10        # jamais de forme pour un relief de moins de 10 cm
SEUIL_BRUITS = 3.0             # … ni de moins de trois fois l'irrégularité du terrain alentour
ANNEAU_ECART_M, ANNEAU_ECART_PX = 2.0, 2       # l'anneau commence à 2 m (2 px au moins) du bord
ANNEAU_LARGEUR_M, ANNEAU_LARGEUR_PX = 6.0, 6   # et fait 6 m (6 px au moins) de large
ANNEAU_MIN_CELLULES = 20
EMPRISE_MIN_CELLULES = 4
PART_NODATA_MAX = 0.20
PAS_COUPES_M = 5.0             # linéaires : une coupe en travers tous les 5 m
DEMI_COUPE_M = 15.0
BASE_DE_M, BASE_A_M = 1.0, 7.0  # ligne de base : de 1 à 7 m hors de l'emprise, de chaque côté
COUPES_MIN = 3
COHERENCE_MIN = 0.8            # part des coupes du même signe que la médiane
#: Couches de synthèse des briques (enclos, axes) : elles portent déjà leurs propres dimensions.
COLONNES_DE_SYNTHESE = ("nb_detect", "nb_sources", "nb_brins")


@dataclass
class Mesure:
    """Ce qui est écrit pour une détection ; ``None`` = non mesurable (champ vide)."""
    relief_m: Optional[float] = None
    forme: Optional[str] = None
    relief_bruit_m: Optional[float] = None
    diametre_m: Optional[float] = None
    largeur_m: Optional[float] = None
    sol_mesure_pct: Optional[int] = None

    def valeurs(self, types) -> dict:
        return {nom: getattr(self, nom) for nom in types}


@dataclass
class Bilan:
    mesurees: int = 0
    non_mesurables: int = 0
    couches: int = 0
    qualite: bool = False
    motif: str = ""

    @property
    def phrase(self) -> str:
        if self.motif:
            return self.motif
        total = self.mesurees + self.non_mesurables
        if not total:
            return ""
        texte = f"Relief mesuré : {self.mesurees} détection{'s' if self.mesurees > 1 else ''}"
        if self.non_mesurables:
            texte += f", {self.non_mesurables} sans mesure (bord de zone, sans donnée ou emprise trop petite)"
        return texte

    def en_dict(self) -> dict:
        return {"methode": METHODE, "mesurees": self.mesurees, "non_mesurables": self.non_mesurables,
                "qualite": self.qualite, **({"motif": self.motif} if self.motif else {})}


# ── Raster : une fenêtre de valeurs autour d'une emprise ─────────────────────────────────────────────


class Raster:
    """Un raster nord en haut, à pixels carrés, lu par fenêtres. ``lire(c0, l0, largeur, hauteur)`` rend
    le tableau des valeurs (sans donnée déjà en ``nan`` ou égal à ``nodata``), telles qu'elles sont rangées :
    ``echelle`` et ``decalage`` en font des mètres."""

    def __init__(self, lire: Callable, largeur: int, hauteur: int, origine_x: float, origine_y: float,
                 resolution: float, nodata: Optional[float] = None, echelle: float = 1.0, decalage: float = 0.0):
        self._lire, self.largeur, self.hauteur = lire, int(largeur), int(hauteur)
        self.origine_x, self.origine_y, self.resolution, self.nodata = origine_x, origine_y, float(resolution), nodata
        self.echelle, self.decalage = float(echelle), float(decalage)

    @classmethod
    def depuis_tableau(cls, z, origine_x: float, origine_y: float, resolution: float) -> "Raster":
        """``z[0, 0]`` est la cellule en haut à gauche, dont le coin est ``(origine_x, origine_y)``."""
        return cls(lambda c, lig, w, h: z[lig:lig + h, c:c + w], z.shape[1], z.shape[0], origine_x, origine_y, resolution)

    def fenetre(self, minx: float, miny: float, maxx: float, maxy: float):
        """``(z, X, Y, (x, y) du coin haut gauche)`` : valeurs et centres des cellules de la fenêtre ; ce qui
        déborde du raster est ``nan``."""
        import numpy as np

        r = self.resolution
        c0, c1 = math.floor((minx - self.origine_x) / r), math.ceil((maxx - self.origine_x) / r)
        l0, l1 = math.floor((self.origine_y - maxy) / r), math.ceil((self.origine_y - miny) / r)
        z = np.full((max(l1 - l0, 0), max(c1 - c0, 0)), np.nan)
        cc0, ll0, cc1, ll1 = max(c0, 0), max(l0, 0), min(c1, self.largeur), min(l1, self.hauteur)
        if cc1 > cc0 and ll1 > ll0:
            v = np.asarray(self._lire(cc0, ll0, cc1 - cc0, ll1 - ll0), dtype="float64").copy()
            if self.nodata is not None:
                v[v == self.nodata] = np.nan
            v[~np.isfinite(v)] = np.nan
            if (self.echelle, self.decalage) != (1.0, 0.0):
                v = v * self.echelle + self.decalage
            z[ll0 - l0:ll1 - l0, cc0 - c0:cc1 - c0] = v
        X, Y = np.meshgrid(self.origine_x + (np.arange(c0, c1) + 0.5) * r, self.origine_y - (np.arange(l0, l1) + 0.5) * r)
        return z, X, Y, (self.origine_x + c0 * r, self.origine_y - l0 * r)


#: Unités d'altitude autres que le mètre, telles que GDAL les écrit, et ce qu'elles valent en mètres.
PIEDS = {"ft": 0.3048, "foot": 0.3048, "feet": 0.3048, "us-ft": 1200 / 3937, "us survey foot": 1200 / 3937, "ftus": 1200 / 3937}


def _pixels_carres(ds):
    """``ds``, ou sa grille ramenée en mémoire à des pixels carrés, nord en haut ; ``None`` si elle ne s'y ramène pas."""
    from osgeo import gdal

    gt = ds.GetGeoTransform()
    dx, dy = math.hypot(gt[1], gt[4]), math.hypot(gt[2], gt[5])
    droit = gt[2] == 0 and gt[4] == 0
    if droit and gt[1] > 0 and gt[5] < 0 and abs(dx - dy) <= 1e-6 * dx:
        return ds
    if dx <= 0 or dy <= 0:
        return None
    options = {"format": "VRT", "xRes": min(dx, dy), "yRes": min(dx, dy), "resampleAlg": "bilinear",
               "outputType": gdal.GDT_Float64, "dstNodata": float("nan")}
    if droit:
        xs, ys = sorted((gt[0], gt[0] + ds.RasterXSize * gt[1])), sorted((gt[3], gt[3] + ds.RasterYSize * gt[5]))
        options["outputBounds"] = (xs[0], ys[0], xs[1], ys[1])
    try:
        return gdal.Warp("", ds, **options)
    except RuntimeError:
        return None


def ouvrir(chemin) -> Optional[Raster]:
    """Le raster GDAL ``chemin`` (fichier ou ``/vsimem/``), lu à la demande ; ``None`` s'il ne s'ouvre pas.
    Lecture seule : rien n'est écrit à côté de la source. Des pixels rectangulaires, une image tournée ou rangée
    du sud au nord sont ramenés, en mémoire, à des pixels carrés nord en haut ; l'échelle et le décalage déclarés par
    la bande sont appliqués, et des altitudes déclarées en pieds deviennent des mètres."""
    from osgeo import gdal

    try:
        ds = gdal.OpenEx(str(chemin), gdal.OF_RASTER | gdal.OF_READONLY)
    except RuntimeError:
        ds = None
    if ds is None:
        return None
    bande = ds.GetRasterBand(1)
    metre = PIEDS.get((bande.GetUnitType() or "").strip().casefold(), 1.0)
    echelle, decalage = bande.GetScale() or 1.0, bande.GetOffset() or 0.0       # la grille redressée ne les garde pas toujours
    ds = _pixels_carres(ds)
    if ds is None:
        return None
    gt, bande = ds.GetGeoTransform(), ds.GetRasterBand(1)

    def lire(c, lig, w, h, _ds=ds, _b=bande):     # ``_ds`` garde le jeu de données ouvert
        return _b.ReadAsArray(c, lig, w, h)

    return Raster(lire, ds.RasterXSize, ds.RasterYSize, gt[0], gt[3], abs(gt[1]), bande.GetNoDataValue(),
                  echelle * metre, decalage * metre)


def rasters_du_traitement(output_dir) -> Tuple[Optional[Raster], Optional[Raster]]:
    """``(MNT, Densité)`` du traitement : les mosaïques du livrable ; à défaut (produit décoché à l'étape 2),
    une mosaïque en mémoire des fichiers par dalle de ``technique/intermediaires``. ``None`` = absent."""
    from osgeo import gdal

    try:
        from ...pipeline.output_paths import index_vrt_filename, indice_tif_dir, intermediaires_dir
    except ImportError:  # pragma: no cover — src/ sur le path (tests, outils)
        from pipeline.output_paths import index_vrt_filename, indice_tif_dir, intermediaires_dir

    def un(produit: str, motif: str) -> Optional[Raster]:
        vrt = indice_tif_dir(Path(output_dir), produit) / index_vrt_filename(produit)
        if vrt.is_file():
            return ouvrir(vrt)
        dalles = sorted(str(p) for p in intermediaires_dir(Path(output_dir)).glob(motif))
        if not dalles:
            return None
        memoire = f"/vsimem/relief_{produit}_{abs(hash(str(output_dir)))}.vrt"
        try:
            if gdal.BuildVRT(memoire, dalles) is None:
                return None
        except RuntimeError:
            return None
        return ouvrir(memoire)

    return un("MNT", "*_MNT.tif"), un("DENSITE", "*_densite.tif")


# ── Structures compactes ─────────────────────────────────────────────────────────────────────────────


def _plan(X, Y, z):
    """Plan des moindres carrés sur les cellules données, une passe de rejet à 2,5 écarts absolus médians ;
    rend ``(coefficients, x0, y0)`` et l'irrégularité (1,4826 × écart absolu médian du résidu)."""
    import numpy as np

    x0, y0 = float(X.mean()), float(Y.mean())
    A = np.c_[np.ones(len(z)), X - x0, Y - y0]
    co = np.linalg.lstsq(A, z, rcond=None)[0]
    r = z - A @ co
    ecart = 1.4826 * float(np.median(np.abs(r - np.median(r))))
    garde = np.abs(r - np.median(r)) < 2.5 * max(ecart, 1e-9)
    if garde.sum() > 10:
        co = np.linalg.lstsq(A[garde], z[garde], rcond=None)[0]
        r = z - A @ co
        ecart = 1.4826 * float(np.median(np.abs(r - np.median(r))))
    return (co, x0, y0), ecart


def _forme(haut: float, bas: float, seuil: float) -> Optional[str]:
    if haut > seuil and -bas > seuil:
        return BOSSE_ET_CREUX
    if haut > seuil:
        return BOSSE
    if -bas > seuil:
        return CREUX
    return None


def mesurer_compacte(z, X, Y, emprise, resolution: float) -> Mesure:
    """Mesure d'une structure compacte sur la fenêtre ``z`` (centres des cellules ``X``, ``Y``), qui doit
    dépasser l'emprise de :func:`marge_compacte`. Le diamètre est toujours écrit ; le reste est vide quand
    la mesure n'est pas possible (emprise trop petite, trop de sans donnée, anneau insuffisant)."""
    import numpy as np
    import shapely

    m = Mesure(diametre_m=round(2 * math.sqrt(emprise.area / math.pi), 1))
    dedans = shapely.contains_xy(emprise, X, Y)
    if dedans.sum() < 9:                                         # très petite emprise : un demi-pixel de plus
        dedans = shapely.contains_xy(emprise.buffer(resolution / 2), X, Y)
    if dedans.sum() < EMPRISE_MIN_CELLULES:
        return m
    zi = z[dedans]
    if np.isnan(zi).mean() > PART_NODATA_MAX:
        return m
    ecart = max(ANNEAU_ECART_M, ANNEAU_ECART_PX * resolution)
    largeur = max(ANNEAU_LARGEUR_M, ANNEAU_LARGEUR_PX * resolution)
    anneau = shapely.contains_xy(emprise.buffer(ecart + largeur), X, Y) & ~shapely.contains_xy(emprise.buffer(ecart), X, Y)
    fini = anneau & np.isfinite(z)
    if fini.sum() < ANNEAU_MIN_CELLULES or fini.sum() < anneau.sum() / 2:
        return m
    (co, x0, y0), bruit = _plan(X[fini], Y[fini], z[fini])
    residu = zi[np.isfinite(zi)] - (co[0] + co[1] * (X[dedans][np.isfinite(zi)] - x0) + co[2] * (Y[dedans][np.isfinite(zi)] - y0))
    haut, bas = float(np.percentile(residu, 95)), float(np.percentile(residu, 5))
    m.relief_m = round(haut if abs(haut) >= abs(bas) else bas, 2)
    m.relief_bruit_m = round(bruit, 2)
    m.forme = _forme(haut, bas, max(SEUIL_BRUITS * bruit, SEUIL_PLANCHER_M))
    return m


def marge_compacte(resolution: float) -> float:
    """Ce dont la fenêtre lue doit dépasser l'emprise pour contenir l'anneau."""
    return (max(ANNEAU_ECART_M, ANNEAU_ECART_PX * resolution) + max(ANNEAU_LARGEUR_M, ANNEAU_LARGEUR_PX * resolution)
            + 2 * resolution)


# ── Structures linéaires ─────────────────────────────────────────────────────────────────────────────


def _bilineaire(z, lig, col):
    """Valeurs de ``z`` aux positions fractionnaires (en cellules, centre de la cellule 0 = 0) ; ``nan`` hors
    du tableau ou dès qu'une des quatre cellules voisines est sans donnée."""
    import numpy as np

    h, w = z.shape
    l0, c0 = np.floor(lig).astype(int), np.floor(col).astype(int)
    ok = (l0 >= 0) & (c0 >= 0) & (l0 < h - 1) & (c0 < w - 1)
    l0, c0 = np.clip(l0, 0, max(h - 2, 0)), np.clip(c0, 0, max(w - 2, 0))
    fl, fc = lig - l0, col - c0
    v = (z[l0, c0] * (1 - fl) * (1 - fc) + z[l0, c0 + 1] * (1 - fl) * fc
         + z[l0 + 1, c0] * fl * (1 - fc) + z[l0 + 1, c0 + 1] * fl * fc)
    return np.where(ok, v, np.nan)


def _lignes(axe) -> list:
    return [ligne for ligne in (axe.geoms if axe.geom_type.startswith("Multi") else [axe]) if ligne.length > 0]


def _demi_coupe(emprise) -> float:
    """Demi-longueur des coupes en travers : assez pour la ligne de base de part et d'autre d'un ruban large."""
    largeur = 2 * emprise.area / max(emprise.length, 1e-9)
    return max(DEMI_COUPE_M, largeur / 2 + BASE_A_M + 1)


def marge_lineaire(emprise, resolution: float) -> float:
    return _demi_coupe(emprise) + 2 * resolution


def mesurer_lineaire(z, origine: Tuple[float, float], resolution: float, emprise, axe) -> Mesure:
    """Mesure d'une structure linéaire : coupes en travers tous les 5 m le long de ``axe``, sur la fenêtre
    ``z`` dont le coin haut gauche est ``origine``. Moins de trois coupes exploitables : tout est vide."""
    import numpy as np
    import shapely

    if z.shape[0] < 2 or z.shape[1] < 2:
        return Mesure()
    ox, oy = origine
    demi = _demi_coupe(emprise)
    t = np.arange(-demi, demi + 1e-6, resolution)
    centre = len(t) // 2
    n_de = max(1, round(BASE_DE_M / resolution))
    n_a = max(n_de + 4, round(BASE_A_M / resolution))
    reliefs, largeurs = [], []
    for ligne in _lignes(axe):
        longueur = ligne.length
        if longueur < PAS_COUPES_M:
            continue
        for s in np.arange(PAS_COUPES_M / 2, longueur, PAS_COUPES_M):
            p, q, c = ligne.interpolate(max(s - 1, 0)), ligne.interpolate(min(s + 1, longueur)), ligne.interpolate(s)
            norme = math.hypot(q.x - p.x, q.y - p.y)
            if norme == 0:
                continue
            nx, ny = -(q.y - p.y) / norme, (q.x - p.x) / norme
            xs, ys = c.x + t * nx, c.y + t * ny
            zz = _bilineaire(z, (oy - ys) / resolution - 0.5, (xs - ox) / resolution - 0.5)
            if np.isnan(zz).any():                              # la coupe touche du sans donnée ou sort du MNT
                continue
            dedans = shapely.contains_xy(emprise, xs, ys)
            if not dedans.any():
                continue
            # L'emprise le long de la coupe : le tronçon contigu qui contient l'axe (ou le plus proche de lui),
            # jamais une branche voisine d'un tracé ramifié.
            i = centre if dedans[centre] else int(np.argmin(np.where(dedans, np.abs(np.arange(len(t)) - centre), len(t))))
            i0 = i1 = i
            while i0 > 0 and dedans[i0 - 1]:
                i0 -= 1
            while i1 < len(t) - 1 and dedans[i1 + 1]:
                i1 += 1
            rang = np.arange(len(t))
            gauche = (rang < i0 - n_de + 1) & (rang >= i0 - n_a) & ~dedans
            droite = (rang > i1 + n_de - 1) & (rang <= i1 + n_a) & ~dedans
            if gauche.sum() < 4 or droite.sum() < 4:
                continue
            base = gauche | droite
            residu = (zz - np.polyval(np.polyfit(t[base], zz[base], 1), t))[i0:i1 + 1]
            haut, bas = float(residu.max()), float(residu.min())
            reliefs.append(haut if abs(haut) >= abs(bas) else bas)
            largeurs.append((i1 - i0 + 1) * resolution)
    if len(reliefs) < COUPES_MIN:
        return Mesure()
    v = np.array(reliefs)
    mediane = float(np.median(v))
    m = Mesure(relief_m=round(mediane, 2), largeur_m=round(float(np.median(largeurs)), 1),
               relief_bruit_m=round(float(np.percentile(v, 75) - np.percentile(v, 25)) / 2, 2))
    if abs(mediane) > SEUIL_PLANCHER_M and float((np.sign(v) == np.sign(mediane)).mean()) >= COHERENCE_MIN:
        m.forme = BOSSE if mediane > 0 else CREUX
    return m


# ── Qualité : la part de l'emprise réellement mesurée ────────────────────────────────────────────────


def sol_mesure(densite, X, Y, emprise) -> Optional[int]:
    """Part, en pour cent, des cellules de la Densité situées dans l'emprise qui ont au moins un point sol ;
    une emprise plus petite qu'une cellule prend celle de son centre. ``None`` hors de la Densité."""
    import numpy as np
    import shapely

    dedans = shapely.contains_xy(emprise, X, Y)
    if not dedans.any() and densite.size:
        c = emprise.representative_point()
        proche = np.argmin((X - c.x) ** 2 + (Y - c.y) ** 2)
        dedans = np.zeros(densite.shape, dtype=bool)
        dedans.flat[proche] = True
    v = densite[dedans]
    v = v[np.isfinite(v)]
    return int(round(100 * float((v > 0).mean()))) if len(v) else None


# ── Coupes à montrer (panneau « Coupe ») ─────────────────────────────────────────────────────────────

Segment = Tuple[Tuple[float, float], Tuple[float, float]]


def hors_limite_de_pixel(segment: Segment, resolution: float, origine: Tuple[float, float] = (0.0, 0.0)) -> Segment:
    """Le profil d'élévation de QGIS ne rend aucun point pour un trait exactement horizontal ou vertical posé
    pile sur une limite entre deux pixels (essayé sous 3.44 et 4.0.3) : un tel trait est décalé d'un quart de
    pixel ; tout autre trait est rendu tel quel."""
    (x0, y0), (x1, y1) = segment

    def sur_limite(v: float, o: float) -> bool:
        q = (v - o) / resolution
        return abs(q - round(q)) < 1e-6

    if abs(y1 - y0) < 1e-9 and sur_limite(y0, origine[1]):
        y0 = y1 = y0 + resolution / 4
    if abs(x1 - x0) < 1e-9 and sur_limite(x0, origine[0]):
        x0 = x1 = x0 + resolution / 4
    return (x0, y0), (x1, y1)


def coupes_d_une_emprise(emprise, resolution: float, origine: Tuple[float, float] = (0.0, 0.0), axe=None) -> List[Segment]:
    """Les coupes à montrer pour une détection. Compacte (``axe`` absent) : deux coupes perpendiculaires par
    le centre, selon les côtés du rectangle englobant orienté, la plus longue d'abord. Linéaire : trois coupes
    en travers de ``axe``, au quart, à la moitié et aux trois quarts de son plus long tronçon. Chaque coupe
    dépasse l'emprise de 10 m de chaque côté (15 m de demi-longueur au moins)."""
    segments: List[Segment] = []
    if axe is None:
        rect = list(emprise.minimum_rotated_rectangle.exterior.coords)
        c = emprise.minimum_rotated_rectangle.centroid
        cotes = sorted(((math.hypot(rect[i + 1][0] - rect[i][0], rect[i + 1][1] - rect[i][1]), i) for i in (0, 1)), reverse=True)
        for longueur, i in cotes:
            if longueur == 0:
                continue
            ux, uy = (rect[i + 1][0] - rect[i][0]) / longueur, (rect[i + 1][1] - rect[i][1]) / longueur
            demi = max(15.0, longueur / 2 + 10.0)
            segments.append(((c.x - demi * ux, c.y - demi * uy), (c.x + demi * ux, c.y + demi * uy)))
    else:
        lignes = _lignes(axe)
        if lignes:
            ligne = max(lignes, key=lambda li: li.length)
            demi = max(15.0, emprise.area / max(emprise.length, 1e-9) + 10.0)
            for part in (0.25, 0.5, 0.75):
                s = part * ligne.length
                p, q, c = ligne.interpolate(max(s - 1, 0)), ligne.interpolate(min(s + 1, ligne.length)), ligne.interpolate(s)
                norme = math.hypot(q.x - p.x, q.y - p.y)
                if norme == 0:
                    continue
                nx, ny = -(q.y - p.y) / norme, (q.x - p.x) / norme
                segments.append(((c.x - demi * nx, c.y - demi * ny), (c.x + demi * nx, c.y + demi * ny)))
    return [hors_limite_de_pixel(s, resolution, origine) for s in segments]


# ── Écriture dans les GeoPackages d'un traitement ────────────────────────────────────────────────────


def _colonnes(gpkg: Path, couche: str) -> set:
    import sqlite3

    with sqlite3.connect(f"file:{Path(gpkg).as_posix()}?mode=ro", uri=True) as con:
        return {r[1] for r in con.execute(f'PRAGMA table_info("{couche}")')}


def mesurer(geometrie, lineaire: bool, mnt: Raster, densite: Optional[Raster] = None, axe_de: Optional[Callable] = None) -> Mesure:
    """La mesure d'une détection, lue dans les rasters du traitement."""
    if geometrie is None or geometrie.is_empty:
        return Mesure()
    minx, miny, maxx, maxy = geometrie.bounds
    if lineaire:
        marge = marge_lineaire(geometrie, mnt.resolution)
        z, _X, _Y, origine = mnt.fenetre(minx - marge, miny - marge, maxx + marge, maxy + marge)
        m = mesurer_lineaire(z, origine, mnt.resolution, geometrie, axe_de(geometrie))
    else:
        marge = marge_compacte(mnt.resolution)
        z, X, Y, _origine = mnt.fenetre(minx - marge, miny - marge, maxx + marge, maxy + marge)
        m = mesurer_compacte(z, X, Y, geometrie, mnt.resolution)
    if densite is not None:
        r = densite.resolution
        d, Xd, Yd, _o = densite.fenetre(minx - r, miny - r, maxx + r, maxy + r)
        m.sol_mesure_pct = sol_mesure(d, Xd, Yd, geometrie)
    return m


def ecrire(det_dir, mnt: Optional[Raster], densite: Optional[Raster] = None, *,
           annule: Callable[[], bool] = lambda: False) -> Bilan:
    """Mesure chaque détection de ``det_dir`` et écrit ses champs (``ALTER TABLE`` + ``UPDATE`` par ``fid`` :
    la couche n'est pas réécrite, aucun autre champ ne bouge). Sans MNT, rien n'est écrit : pas de colonnes
    vides. Les zones de regroupement et les couches de synthèse sont laissées."""
    from . import contexte_gpkg
    from .contexte_moderne import est_lineaire

    det_dir = Path(det_dir)
    if mnt is None:
        return Bilan(motif="Relief non mesuré : ce traitement n'a pas de modèle numérique de terrain.")
    bilan = Bilan(qualite=densite is not None)
    axe_de = None
    for gpkg, couche in contexte_gpkg.couches_de_detections(det_dir):
        if annule():
            break
        if _colonnes(gpkg, couche) & set(COLONNES_DE_SYNTHESE):
            continue
        fids, geoms = contexte_gpkg.lire_geometries(gpkg, couche)
        if not fids:
            continue
        lineaire = est_lineaire(contexte_gpkg._structure(det_dir, gpkg, couche))
        if lineaire and axe_de is None:
            try:
                from ...pipeline.cv.formes import axe as axe_de
            except ImportError:  # pragma: no cover — src/ sur le path (tests, outils)
                from pipeline.cv.formes import axe as axe_de
        types = {**(TYPES_LINEAIRE if lineaire else TYPES_COMPACTE), **(TYPE_QUALITE if densite is not None else {})}
        valeurs = []
        for i, g in enumerate(geoms):
            if i % 200 == 0 and annule():
                return bilan
            try:
                m = mesurer(g, lineaire, mnt, densite, axe_de)
            except Exception:  # noqa: BLE001 — une géométrie dégénérée ne prive pas les autres de leur mesure
                m = Mesure()
            valeurs.append(m.valeurs(types))
            if m.relief_m is None:
                bilan.non_mesurables += 1
            else:
                bilan.mesurees += 1
        contexte_gpkg.ecrire_champs(gpkg, couche, fids, valeurs, types)
        bilan.couches += 1
    return bilan


def formate(valeurs: Dict[str, object]) -> Sequence[str]:
    """Les mesures d'une détection en morceaux de phrase, pour un titre : « relief +0,71 m », « bosse »,
    « diamètre 15 m », « sol mesuré 100 % ». Rien pour un champ vide ou absent."""
    def nombre(v, decimales: int) -> str:
        return f"{float(v):.{decimales}f}".replace(".", ",")

    def present(cle: str) -> bool:
        v = valeurs.get(cle)
        return v is not None and v == v and str(v) not in ("", "NULL")

    morceaux = []
    if present("relief_m"):
        r = float(valeurs["relief_m"])
        morceaux.append(f"relief {'+' if r > 0 else '−' if r < 0 else ''}{nombre(abs(r), 2)} m")
    if present("forme"):
        morceaux.append(str(valeurs["forme"]))
    if present("diametre_m"):
        morceaux.append(f"diamètre {nombre(valeurs['diametre_m'], 0 if float(valeurs['diametre_m']) >= 10 else 1)} m")
    if present("largeur_m"):
        morceaux.append(f"largeur {nombre(valeurs['largeur_m'], 0 if float(valeurs['largeur_m']) >= 10 else 1)} m")
    if present("sol_mesure_pct"):
        morceaux.append(f"sol mesuré {int(float(valeurs['sol_mesure_pct']))} %")
    return morceaux
