"""Mesures et sorties de la coupe (2026-12-19) : ce que le panneau « Coupe » calcule au-delà du profil simple.

Mesures automatiques (hauteur, largeur à mi-hauteur, pentes des flancs), coupe en bande, profil le long d'un
trait brisé, coupes empilées d'un linéaire, volume d'une structure compacte, ordre et lot du parcours,
comparaison de deux coupes, profil type, exports en tableau et en dessin, échelle verticale.

Module pur : numpy et shapely dans les fonctions de calcul, jamais QGIS ni Qt. Rien n'est inventé : une
mesure impossible rend ``None`` et le panneau le dit.
"""
from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass, replace
from statistics import median
from typing import List, Optional, Sequence, Tuple

from . import coupe as cp
from . import relief_detections as rd


def _fr(v: float, decimales: int = 1) -> str:
    return f"{v:.{decimales}f}".replace(".", ",")


def _signe(v: float, decimales: int = 2) -> str:
    signe = "" if round(abs(v), decimales) == 0 else "+" if v > 0 else "−"      # jamais « −0,00 »
    return f"{signe}{_fr(abs(v), decimales)}"


# ── Mesures automatiques (A1) ────────────────────────────────────────────────────────────────────────

PIED_PART = 0.10            # le pied d'un flanc : là où l'écart au sol retombe sous 10 % de l'extrême
TETE_PART = 0.90            # et sa tête : au-delà commence le sommet ou le fond, qui peut être plat


@dataclass
class MesuresAuto:
    i_extreme: int
    i_gauche: int               # mi-hauteur côté A
    i_droite: int               # mi-hauteur côté B
    hauteur: float              # écart au sol de l'extrême, signé
    largeur_mi_hauteur: Optional[float]     # ``None`` : le terrain s'interrompt avant
    pente_gauche_pct: Optional[float]
    pente_droite_pct: Optional[float]

    def marques(self) -> List[int]:
        return sorted({self.i_gauche, self.i_extreme, self.i_droite})

    def texte(self) -> str:
        mot = "Hauteur" if self.hauteur >= 0 else "Profondeur"
        morceaux = [f"{mot} max {_signe(self.hauteur)} m"]
        if self.largeur_mi_hauteur is not None:
            morceaux.append(f"largeur à mi-hauteur {_fr(self.largeur_mi_hauteur)} m")
        for cote, pente in (("A", self.pente_gauche_pct), ("B", self.pente_droite_pct)):
            if pente is not None:
                morceaux.append(f"flanc côté {cote} {_fr(pente, 0)} %")
        return " · ".join(morceaux)


def descente(p: cp.Profil, k: int, pas: int, part: float) -> Tuple[int, float, bool]:
    """Depuis l'extrême ``k``, vers A (``pas`` −1) ou vers B (1), où l'écart au sol retombe à ``part`` de sa valeur :
    l'échantillon le plus proche, la distance (interpolée), et si ce point existe (``False`` : trou de donnée ou bout
    de la coupe atteint avant ; l'échantillon est alors le dernier lu)."""
    h = p.ecart_au_sol(k) or 0.0
    s, seuil, n, i = (1.0 if h > 0 else -1.0), abs(h) * part, len(p.distances), k
    while 0 <= i + pas < n and p.ecart_au_sol(i + pas) is not None and s * p.ecart_au_sol(i + pas) > seuil:
        i += pas
    j = i + pas
    if not (0 <= j < n) or p.ecart_au_sol(j) is None:
        return i, p.distances[i], False
    haut, bas = s * p.ecart_au_sol(i), s * p.ecart_au_sol(j)
    t = 0.0 if haut == bas else min(max((haut - seuil) / (haut - bas), 0.0), 1.0)
    return (j if t >= 0.5 else i), p.distances[i] + t * (p.distances[j] - p.distances[i]), True


def flanc(p: cp.Profil, k: int, pas: int) -> Optional[Tuple[Tuple[float, float], Tuple[float, float]]]:
    """``(tête, pied)`` du flanc côté A (``pas`` −1) ou B (1), chacun ``(distance, écart au sol)`` : là où le terrain
    passe à neuf dixièmes et à un dixième de l'extrême ``k``, entre deux points du terrain (pris au plus proche, ils
    changeaient la pente d'un talus court de dix points). Un sommet ou un fond plat n'y compte pas : il tirait la pente
    d'un seul côté vers zéro. ``None`` : pas de flanc lu."""
    s = 1.0 if (p.ecart_au_sol(k) or 0.0) > 0 else -1.0
    h, n = abs(p.ecart_au_sol(k) or 0.0), len(p.distances)

    def ecart(i: int) -> Optional[float]:
        e = p.ecart_au_sol(i) if 0 <= i < n else None
        return None if e is None else s * e

    def passage(i: int, seuil: float) -> Tuple[float, float]:
        haut, bas = ecart(i), ecart(i + pas)        # au-dessus du seuil, puis au plus à son niveau
        t = (haut - seuil) / (haut - bas)
        return p.distances[i] + t * (p.distances[i + pas] - p.distances[i]), s * seuil

    i = k
    while ecart(i + pas) is not None and ecart(i + pas) > PIED_PART * h:
        i += pas
    atteint = ecart(i + pas) is not None
    pied = passage(i, PIED_PART * h) if atteint else (p.distances[i], s * ecart(i))
    j = i + pas if atteint else i                   # de ce point vers l'extrême, le premier à neuf dixièmes
    while j != k and ecart(j) < TETE_PART * h:
        j -= pas
    if j == i and not atteint:
        return None
    tete = passage(j, TETE_PART * h)
    return (tete, pied) if abs(pied[1]) <= h / 2 else None


def mesures_auto(p: cp.Profil) -> Optional[MesuresAuto]:
    """L'extrême de l'écart au sol dans l'emprise, les deux points à mi-hauteur de part et d'autre, et la
    pente moyenne de chaque flanc (:func:`flanc`). ``None`` sans ligne de sol, sans emprise, ou pour un relief nul."""
    if p.sol is None or not any(p.dedans):
        return None
    n = len(p.distances)
    e = [p.ecart_au_sol(i) for i in range(n)]
    dedans = [i for i in range(n) if p.dedans[i] and e[i] is not None]
    if not dedans:
        return None
    k = max(dedans, key=lambda i: abs(e[i]))
    h = e[k]
    if abs(h) < 0.01:
        return None
    (ig, dg, a_gauche), (id_, dd, a_droite) = descente(p, k, -1, 0.5), descente(p, k, 1, 0.5)

    def pente(pas: int) -> Optional[float]:
        bouts = flanc(p, k, pas)
        if bouts is None:
            return None
        (d0, e0), (d1, e1) = bouts
        return round(100.0 * abs(e0 - e1) / abs(d0 - d1), 1)

    return MesuresAuto(k, ig, id_, round(h, 2), round(dd - dg, 1) if a_gauche and a_droite else None, pente(-1), pente(1))


# ── Cadrer la carte sur l'objet montré ───────────────────────────────────────────────────────────────

CADRE_FACTEUR = 4.0             # la carte montre quatre fois la taille de l'objet, dans chaque dimension
CADRE_MINIMUM_M = 120.0         # … et jamais moins de 120 m
METRES_PAR_DEGRE = 111320.0


def cadre(bornes: Tuple[float, float, float, float], en_degres: bool = False) -> Tuple[float, float, float, float]:
    """Le cadre de la carte autour d'un objet de ``bornes`` (minx, miny, maxx, maxy), **données dans le système
    de la carte** : centré sur lui, quatre fois sa largeur et quatre fois sa hauteur, 120 m au moins dans
    chaque dimension. Dimension par dimension : un talus de 140 m sur 6 n'est pas noyé dans un carré de 560 m.
    ``en_degres`` : la carte est en degrés, le minimum de 120 m y est converti."""
    x0, y0, x1, y1 = bornes
    minimum = CADRE_MINIMUM_M / METRES_PAR_DEGRE if en_degres else CADRE_MINIMUM_M
    demi_l, demi_h = max((x1 - x0) * CADRE_FACTEUR, minimum) / 2, max((y1 - y0) * CADRE_FACTEUR, minimum) / 2
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return cx - demi_l, cy - demi_h, cx + demi_l, cy + demi_h


# ── Retirer la pente d'un trait tracé ────────────────────────────────────────────────────────────────

AIDE_PENTE_D_ENSEMBLE = ("Hauteurs par rapport à la pente d'ensemble du trait (tirets), ajustée sur tout le trait : une "
                         "structure qui en occupe une bonne part la tire vers elle, et son relief est sous-estimé. "
                         "« Mesurer ▾ » demande ses deux pieds et trace une vraie ligne de sol.")
OUBLIER_LA_STRUCTURE = "Oublier les limites de la structure"
# « Mesures automatiques » sur un trait tracé : la consigne écrite dans le dessin, un clic après l'autre.
MESURER_UN_PIED = "Cliquez un pied de la structure"
MESURER_L_AUTRE_PIED = "Cliquez l'autre pied"
MESURER_TROP_PRES_DU_BOUT = "Trop près du bout du trait : cliquez un pied en laissant du terrain au-delà"
MESURER_SANS_RELIEF = "Aucun relief entre ces deux points : cliquez un pied de la structure"


def avec_pente_d_ensemble(p: cp.Profil) -> cp.Profil:
    """``p`` (un trait sans emprise), muni de sa pente d'ensemble comme ligne de sol : la droite des moindres
    carrés sur tout le terrain mesuré du trait. Inchangé s'il a déjà une ligne de sol, ou moins de quatre
    points mesurés."""
    import numpy as np

    if p.sol is not None or p.en_ecarts:
        return p
    d, alt = np.asarray(p.distances, dtype="float64"), np.asarray(p.altitudes, dtype="float64")
    fini = np.isfinite(alt)
    if fini.sum() < 4:
        return p
    p.sol = [float(v) for v in np.polyval(np.polyfit(d[fini], alt[fini], 1), d)]
    p.sol_d_ensemble = True
    return p


def pour_comparer(p: cp.Profil) -> cp.Profil:
    """``p``, ou sa copie munie de sa pente d'ensemble s'il n'a pas de ligne de sol : comparée à d'autres pente
    retirée, une coupe trop courte gardait la pente du versant et les écrasait."""
    return p if p.sol is not None or p.en_ecarts else avec_pente_d_ensemble(replace(p))


def avec_structure_entre(p: cp.Profil, de: float, a: float, resolution: float) -> cp.Profil:
    """``p`` (un trait sans emprise), où l'utilisateur a désigné la structure entre les distances ``de`` et
    ``a`` : cet intervalle devient son emprise, et la ligne de sol s'ajuste de part et d'autre, comme pour une
    détection (``None`` s'il reste moins de quatre points mesurés d'un côté)."""
    de, a = min(de, a), max(de, a)
    p.dedans = [de <= d <= a for d in p.distances]
    p.bords = (de, a) if any(p.dedans) else None
    p.sol = cp.ligne_de_sol(p.distances, p.altitudes, p.dedans, resolution)
    p.sol_d_ensemble = False
    return p


# ── Lecture du terrain le long de positions quelconques ──────────────────────────────────────────────

def _lire(mnt: rd.Raster, xs, ys):
    """Altitudes (bilinéaire) aux positions données ; ``nan`` hors du raster."""
    import numpy as np

    r = mnt.resolution
    z, _X, _Y, (ox, oy) = mnt.fenetre(float(np.min(xs)) - 2 * r, float(np.min(ys)) - 2 * r,
                                      float(np.max(xs)) + 2 * r, float(np.max(ys)) + 2 * r)
    if z.shape[0] < 2 or z.shape[1] < 2:
        return np.full(len(xs), np.nan)
    return rd._bilineaire(z, (oy - ys) / r - 0.5, (xs - ox) / r - 0.5)


# ── Coupe en bande (A2) ──────────────────────────────────────────────────────────────────────────────

BANDES_M = (0, 2, 5, 10)        # largeurs proposées ; 0 = la ligne seule
AIDE_BANDE = ("Coupe en bande : le terrain est moyenné sur cette largeur autour du trait ; le voile montre le plus "
              "bas et le plus haut de la bande. Un relief de quelques décimètres ressort du bruit.")


#: Terrain montré par « Carte sous la coupe », en mètres de large, quand la coupe suit la ligne seule ; avec une
#: coupe en bande, la carte montre exactement la bande (retour de l'utilisateur, 2026-12-23).
CARTE_SANS_BANDE_M = 5
AIDE_CARTE = ("Sous la coupe, une bande de la carte le long du trait : aussi large que la coupe en bande, ou "
              f"{CARTE_SANS_BANDE_M} m sans bande. Chaque tache est à sa place sous la courbe ; en travers du trait, "
              "l'image est resserrée ou étirée pour tenir dans sa hauteur.")


def largeur_de_la_carte(bande: int) -> int:
    return int(bande) or CARTE_SANS_BANDE_M


def taille_de_rendu(longueur: float, largeur: float, px_long: int, px_haut: int, maximum: int = 4000) -> Tuple[int, int]:
    """La taille, en pixels, où rendre ``longueur`` × ``largeur`` mètres de carte **sans déformation**, avant de
    ramener l'image à ``px_long`` × ``px_haut`` : au moins aussi fine que la place à remplir, bornée à
    ``maximum`` pixels de long."""
    haut = px_long * largeur / longueur
    k = min(max(1.0, px_haut / haut), max(1.0, maximum / px_long))
    return max(1, round(px_long * k)), max(1, round(haut * k))


def contour_de_la_bande(segment: cp.Segment, largeur: float) -> List[Tuple[float, float]]:
    """Les quatre coins de la bande de ``largeur`` mètres autour de ``segment`` (le rectangle que la coupe en
    bande moyenne), dans l'ordre du tour ; vide pour une largeur ou un trait nuls."""
    (x0, y0), (x1, y1) = segment
    longueur = math.hypot(x1 - x0, y1 - y0)
    if largeur <= 0 or longueur <= 0:
        return []
    nx, ny = -(y1 - y0) / longueur * largeur / 2, (x1 - x0) / longueur * largeur / 2
    return [(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)]


def profil_en_bande(mnt: rd.Raster, segment: cp.Segment, emprise, largeur: float,
                    densite: Optional[rd.Raster] = None) -> cp.Profil:
    """Le profil de :func:`coupe.profil`, où chaque altitude est la moyenne des traits parallèles pris tous
    les pas du MNT au plus, sur ``largeur`` mètres exactement ; ``enveloppe`` porte leur mini et leur maxi. Deux
    traits à même distance de part et d'autre comptent ensemble ou pas du tout : sur un versant, la moitié restante
    d'une bande serait toute plus haute, ou toute plus basse. ``largeur`` nulle : le profil simple."""
    import warnings

    import numpy as np

    p = cp.profil(mnt, segment, emprise, densite)
    r = mnt.resolution
    k = math.ceil(largeur / 2 / r - 1e-9)
    if k < 1 or not p.xy:
        return p
    (x0, y0), (x1, y1) = segment
    longueur = math.hypot(x1 - x0, y1 - y0) or 1.0
    nx, ny = -(y1 - y0) / longueur, (x1 - x0) / longueur
    xs, ys = np.array([q[0] for q in p.xy]), np.array([q[1] for q in p.xy])
    pas = largeur / 2 / k
    pile = np.vstack([_lire(mnt, xs + j * pas * nx, ys + j * pas * ny) for j in range(-k, k + 1)])
    pile[~np.isfinite(pile) | ~np.isfinite(pile[::-1])] = np.nan
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)       # colonne entièrement sans donnée
        moyenne, bas, haut = np.nanmean(pile, axis=0), np.nanmin(pile, axis=0), np.nanmax(pile, axis=0)
    p.altitudes = [float(v) for v in moyenne]
    p.enveloppe = ([float(v) for v in bas], [float(v) for v in haut])
    p.sol = cp.ligne_de_sol(p.distances, moyenne, p.dedans, r)
    return p


# ── Profil le long d'un trait brisé (trait tracé, profil en long) (A4) ───────────────────────────────

def lettre(i: int) -> str:
    """Le nom du point de rang ``i`` d'un trait : A, B, C… ; au-delà de Z, son numéro."""
    return "ABCDEFGHIJKLMNOPQRSTUVWXYZ"[i] if 0 <= i < 26 else str(i + 1)


def profil_le_long(mnt: rd.Raster, points: Sequence[Tuple[float, float]], emprise=None,
                   densite: Optional[rd.Raster] = None, nommer_les_sommets: bool = False) -> cp.Profil:
    """Le terrain le long de la ligne brisée ``points``, échantillonné au pas du MNT. Deux points : le profil
    de :func:`coupe.profil` (avec sa bande de densité). ``emprise`` absente : ni emprise ni ligne de sol."""
    import numpy as np
    import shapely

    points = [tuple(map(float, q)) for q in points]
    if len(points) == 2:
        return cp.profil(mnt, (points[0], points[1]), emprise, densite)
    r = mnt.resolution
    xs, ys, ds, cumul, sommets = [], [], [], 0.0, [0.0]
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        troncon = math.hypot(bx - ax, by - ay)
        sommets.append(cumul + troncon)
        if troncon <= 0:
            continue
        n = max(1, int(round(troncon / r)))
        for i in range(n):
            t = i / n
            xs.append(ax + t * (bx - ax))
            ys.append(ay + t * (by - ay))
            ds.append(cumul + t * troncon)
        cumul += troncon
    xs.append(points[-1][0])
    ys.append(points[-1][1])
    ds.append(cumul)
    xs, ys = np.array(xs), np.array(ys)
    alt = _lire(mnt, xs, ys)
    dedans = (shapely.contains_xy(emprise, xs, ys) if emprise is not None and not emprise.is_empty
              else np.zeros(len(xs), dtype=bool))
    p = cp.Profil(distances=[float(v) for v in ds], altitudes=[float(v) for v in alt], dedans=[bool(v) for v in dedans],
                  orientation=cp.orientation((points[0], points[-1])), xy=[(float(x), float(y)) for x, y in zip(xs, ys)])
    if dedans.any():
        p.bords = cp.bords_de_l_emprise(points, emprise, *p.emprise())
    p.sol = cp.ligne_de_sol(ds, alt, dedans, r)
    if nommer_les_sommets:          # un trait tracé en plusieurs clics : chaque point a sa lettre, sur la carte et la coupe
        p.sommets = sommets
    return p


# ── Coupe en travers déplacée le long d'un tracé ─────────────────────────────────────────────────────

POSITIONS_RAPIDES = (0.25, 0.5, 0.75)       # « Au quart », « Au milieu », « Aux trois quarts »
TITRE_GLISSIERE = "Le long du tracé"
AIDE_GLISSIERE = ("Déplace la coupe le long du tracé, d'un bout à l'autre : la coupe en travers (« Au quart », « Au milieu » "
                  "et « Aux trois quarts » en sont trois positions), ou le centre de la coupe libre.")


def longueur_du_trace(axe) -> float:
    """La longueur du plus long tronçon de ``axe`` : celui que parcourent les coupes en travers ; 0 sans axe."""
    lignes = rd._lignes(axe) if axe is not None else []
    return max((ligne.length for ligne in lignes), default=0.0)


def point_du_trace(axe, part: float) -> Optional[Tuple[float, float]]:
    """Le point du plus long tronçon de ``axe`` à la ``part`` (0 à 1) de sa longueur ; ``None`` sans tracé."""
    lignes = rd._lignes(axe) if axe is not None else []
    if not lignes:
        return None
    ligne = max(lignes, key=lambda li: li.length)
    point = ligne.interpolate(min(max(part, 0.0), 1.0) * ligne.length)
    return point.x, point.y


def _cote_du_depart(segment: cp.Segment, axe) -> float:
    """De quel côté du tracé part ``segment`` : positif à gauche du tracé parcouru de son début à sa fin,
    négatif à droite, 0 pour un trait qui le longe (ou sans tracé)."""
    lignes = rd._lignes(axe) if axe is not None else []
    if not lignes:
        return 0.0
    from shapely.geometry import Point

    ligne = max(lignes, key=lambda li: li.length)
    (x0, y0), (x1, y1) = segment
    s = ligne.project(Point((x0 + x1) / 2, (y0 + y1) / 2))
    a, b = ligne.interpolate(max(s - 1, 0)), ligne.interpolate(min(s + 1, ligne.length))
    norme, longueur = math.hypot(b.x - a.x, b.y - a.y), math.hypot(x1 - x0, y1 - y0)
    if norme == 0 or longueur == 0:
        return 0.0
    cote = ((x0 - x1) * -(b.y - a.y) + (y0 - y1) * (b.x - a.x)) / (norme * longueur)
    return cote if abs(cote) > 0.05 else 0.0        # à moins de 3° du tracé : ni d'un côté ni de l'autre


def a_est_a_gauche(axe) -> bool:
    """Le côté de A pour toutes les coupes d'un tracé, fixé une fois : celui qui fait lire la coupe du milieu
    d'ouest en est. Sur un tracé courbe, orienter chaque coupe d'ouest en est faisait passer A d'un côté à
    l'autre du talus, et les flancs A et B ne se comparaient plus (décision de l'utilisateur, 2026-12-22)."""
    lignes = rd._lignes(axe) if axe is not None else []
    if not lignes:
        return True
    ligne = max(lignes, key=lambda li: li.length)
    s = ligne.length / 2
    a, b = ligne.interpolate(max(s - 1, 0)), ligne.interpolate(min(s + 1, ligne.length))
    c, nx, ny = ligne.interpolate(s), -(b.y - a.y), b.x - a.x
    return _cote_du_depart(cp.de_gauche_a_droite(((c.x + nx, c.y + ny), (c.x - nx, c.y - ny))), axe) >= 0


def orienter(segment: cp.Segment, axe) -> cp.Segment:
    """``segment`` avec A du même côté du tracé que toutes ses autres coupes ; d'ouest en est sans tracé, ou
    pour un trait qui le longe."""
    lu = cp.de_gauche_a_droite(segment)
    cote = _cote_du_depart(lu, axe)
    return lu if cote == 0 or (cote > 0) == a_est_a_gauche(axe) else (lu[1], lu[0])


def distance_en_travers(part: float, longueur: float) -> float:
    """À quelle distance du début du tracé passe la coupe en travers demandée à la ``part`` (0 à 1) de sa longueur :
    tenue à 1 m des deux bouts."""
    return min(max(part * longueur, min(1.0, longueur / 2)), max(longueur - 1.0, longueur / 2))


def coupe_en_travers(emprise, axe, part: float, resolution: float,
                     origine: Tuple[float, float] = (0.0, 0.0)) -> Optional[cp.Segment]:
    """La coupe en travers du plus long tronçon de ``axe``, à la ``part`` (0 à 1) de sa longueur : la même
    que celles de :func:`relief_detections.coupes_d_une_emprise`, qui en sont les positions 0,25, 0,5 et 0,75.
    Tenue à 1 m des deux bouts ; ``None`` sans tracé."""
    lignes = rd._lignes(axe) if axe is not None else []
    if not lignes:
        return None
    ligne = max(lignes, key=lambda li: li.length)
    s = distance_en_travers(part, ligne.length)
    a, b, c = ligne.interpolate(max(s - 1, 0)), ligne.interpolate(min(s + 1, ligne.length)), ligne.interpolate(s)
    norme = math.hypot(b.x - a.x, b.y - a.y)
    if norme == 0:
        return None
    demi = max(15.0, emprise.area / max(emprise.length, 1e-9) + 10.0)
    nx, ny = -(b.y - a.y) / norme, (b.x - a.x) / norme
    return rd.hors_limite_de_pixel(((c.x - demi * nx, c.y - demi * ny), (c.x + demi * nx, c.y + demi * ny)), resolution, origine)


def nom_en_travers(part: float, longueur: float) -> str:
    """« Au milieu » pour une position rapide ; sinon « En travers à 34 m »."""
    for rapide, nom in zip(POSITIONS_RAPIDES, ("Au quart", "Au milieu", "Aux trois quarts")):
        if abs(part - rapide) < 5e-4:
            return nom
    return f"En travers à {_fr(distance_en_travers(part, longueur), 0)} m"


# ── Coupes empilées d'un linéaire (A3) ───────────────────────────────────────────────────────────────

PAS_EMPILEES_M = 5.0
EMPILEES_MIN = 3
NOM_EMPILEES, NOM_EN_LONG = "Empilées", "En long"
AIDE_EMPILEES = ("En travers : toutes les coupes en travers du tracé, une tous les 5 m (le peigne dessiné sur la carte), "
                 "ramenées à leur ligne de sol et superposées ; le trait épais est leur médiane. Pour lire la forme "
                 "du talus ou du fossé, et si elle est la même d'un bout à l'autre.")
AIDE_EN_LONG = ("Dans la longueur : le terrain le long de l'axe du tracé (le trait dessiné sur la carte), d'un bout à "
                "l'autre. Pour lire la pente du tracé, ses ruptures et ses interruptions.")


def coupes_empilees(mnt: rd.Raster, emprise, axe, pas: float = PAS_EMPILEES_M) -> Optional[cp.Profil]:
    """Les coupes en travers du plus long tronçon de ``axe``, une tous les ``pas`` mètres, chacune ramenée à sa
    ligne de sol : ``empilees`` les porte toutes, ``altitudes`` leur médiane (des écarts au sol, pas des
    altitudes). A est du même côté du tracé que pour ses coupes prises une à une (:func:`orienter`). ``None`` avec
    moins de :data:`EMPILEES_MIN` coupes mesurables."""
    import warnings

    import numpy as np

    lignes = rd._lignes(axe) if axe is not None else []
    if not lignes:
        return None
    ligne = max(lignes, key=lambda li: li.length)
    demi = rd._demi_coupe(emprise)
    nombre = int(ligne.length // pas)
    coupes, traits, extremes, modele, a_gauche = [], [], [], None, a_est_a_gauche(axe)
    for j in range(nombre):
        s = (j + 0.5) * pas
        a, b, c = ligne.interpolate(max(s - 1, 0)), ligne.interpolate(min(s + 1, ligne.length)), ligne.interpolate(s)
        norme = math.hypot(b.x - a.x, b.y - a.y)
        if norme == 0:
            continue
        nx, ny = -(b.y - a.y) / norme, (b.x - a.x) / norme
        trait = ((c.x + demi * nx, c.y + demi * ny), (c.x - demi * nx, c.y - demi * ny))
        if not a_gauche:
            trait = trait[1], trait[0]
        p = cp.profil(mnt, trait, emprise)
        if p.sol is None:
            continue
        coupes.append([z - sol for z, sol in zip(p.altitudes, p.sol)])
        traits.append(trait)
        extremes.append(max((e for e, dans in zip(coupes[-1], p.dedans) if dans and e == e), key=abs, default=math.nan))
        modele = modele or p
    if len(coupes) < EMPILEES_MIN:
        return None
    n = min(len(c) for c in coupes)
    pile = np.array([c[:n] for c in coupes])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        mediane = np.nanmedian(pile, axis=0)
    return cp.Profil(distances=modele.distances[:n], altitudes=[float(v) for v in mediane], dedans=modele.dedans[:n],
                     sol=[0.0] * n, orientation=cp.orientation(traits[len(traits) // 2]), empilees=[[float(v) for v in c] for c in pile],
                     traits=traits, bords=modele.bords, extremes=extremes)


def constance(p: cp.Profil) -> str:
    """« 14 coupes · relief médian +0,42 m · de +0,20 à +0,61 m selon la coupe ». Vide sans coupes empilées. Le relief
    de chaque coupe est son écart au sol le plus fort dans l'emprise, où qu'il soit : lu à une même distance pour
    toutes, un talus qui serpente semblait disparaître par endroits."""
    if not p.empilees:
        return ""
    dedans = [i for i, d in enumerate(p.dedans) if d and p.altitudes[i] == p.altitudes[i]]
    if not dedans:
        return f"{len(p.empilees)} coupes"
    extremes = p.extremes if p.extremes is not None else [
        max((c[i] for i in dedans if c[i] == c[i]), key=abs, default=math.nan) for c in p.empilees]
    valeurs = sorted(v for v in extremes if v == v)
    if not valeurs:
        return f"{len(p.empilees)} coupes"
    return (f"{len(p.empilees)} coupes · relief médian {_signe(median(valeurs))} m · de {_signe(valeurs[0])} à "
            f"{_signe(valeurs[-1])} m selon la coupe")


# ── Volume d'une structure compacte (A5) ─────────────────────────────────────────────────────────────

@dataclass
class Volume:
    remblai_m3: float           # au-dessus du plan de sol
    deblai_m3: float            # au-dessous
    incertitude_m3: float       # irrégularité du terrain voisin × surface de l'emprise
    sans_donnee_pct: float = 0.0        # part du contour où il n'y a pas de terrain : elle manque au volume

    @property
    def partiel(self) -> bool:
        """Trop de terrain manque pour un volume : la règle de la mesure du relief."""
        return self.sans_donnee_pct > 100 * rd.PART_NODATA_MAX

    def manque(self) -> str:
        """« 5 % du contour sans donnée » ; vide quand rien ne manque."""
        return f"{_fr(max(self.sans_donnee_pct, 1), 0)} % du contour sans donnée" if self.sans_donnee_pct >= 0.5 else ""

    def l_autre_cote(self) -> str:
        """« 77 m³ au-dessous » quand la terre de l'autre côté du sol sort elle aussi de sa marge (une plateforme
        taillée d'un côté et remblayée de l'autre) ; vide sinon."""
        haut = self.remblai_m3 >= self.deblai_m3
        autre = self.deblai_m3 if haut else self.remblai_m3
        return (f"{_fr(autre, 0 if autre >= 10 else 1)} m³ {'au-dessous' if haut else 'au-dessus'}"
                if autre > max(self.incertitude_m3, 0.05) else "")

    def texte(self) -> str:
        """« Volume ≈ 85 m³ au-dessus du sol (± 12) » ; dit quand le relief est dans le bruit."""
        valeur, raison = self.court()
        return f"Volume {valeur}" if valeur else f"Volume non mesurable : {raison}"

    def court(self) -> Tuple[str, str]:
        """``(valeur, raison)`` : l'une des deux est vide."""
        if self.partiel:
            return "", self.manque()
        haut = self.remblai_m3 >= self.deblai_m3
        principal = self.remblai_m3 if haut else self.deblai_m3
        if principal <= self.incertitude_m3:
            return "", "le relief ne sort pas de l'irrégularité du terrain"
        chiffres = 0 if principal >= 10 else 1
        plancher = 1.0 if chiffres == 0 else 0.1
        marge = (f"± {_fr(self.incertitude_m3, chiffres)}" if self.incertitude_m3 >= plancher / 2
                 else f"± moins de {_fr(plancher, chiffres)}")        # jamais « ± 0 » : une mesure a toujours une marge
        cotes = " et ".join(filter(None, (f"{_fr(principal, chiffres)} m³ {'au-dessus' if haut else 'au-dessous'}", self.l_autre_cote())))
        return f"≈ {cotes} du sol ({marge})" + (f", {self.manque()}" if self.manque() else ""), ""


def volume(mnt: rd.Raster, emprise) -> Optional[Volume]:
    """Le volume de l'emprise par rapport au plan ajusté sur sa couronne (la règle de la mesure du relief).
    ``None`` quand le plan n'est pas mesurable (emprise trop petite, couronne insuffisante)."""
    import numpy as np
    import shapely

    r = mnt.resolution
    marge = rd.marge_compacte(r)
    x0, y0, x1, y1 = emprise.bounds
    z, X, Y, _coin = mnt.fenetre(x0 - marge, y0 - marge, x1 + marge, y1 + marge)
    contour = shapely.contains_xy(emprise, X, Y)
    dedans = contour & np.isfinite(z)
    if dedans.sum() < rd.EMPRISE_MIN_CELLULES:
        return None
    ecart, largeur = max(rd.ANNEAU_ECART_M, rd.ANNEAU_ECART_PX * r), max(rd.ANNEAU_LARGEUR_M, rd.ANNEAU_LARGEUR_PX * r)
    anneau = shapely.contains_xy(emprise.buffer(ecart + largeur), X, Y) & ~shapely.contains_xy(emprise.buffer(ecart), X, Y)
    fini = anneau & np.isfinite(z)
    if fini.sum() < rd.ANNEAU_MIN_CELLULES or fini.sum() < anneau.sum() / 2:
        return None
    (co, cx, cy), bruit = rd._plan(X[fini], Y[fini], z[fini])
    residu = z[dedans] - (co[0] + co[1] * (X[dedans] - cx) + co[2] * (Y[dedans] - cy))
    cellule = r * r
    return Volume(round(float(residu[residu > 0].sum()) * cellule, 1), round(float(-residu[residu < 0].sum()) * cellule, 1),
                  round(float(bruit) * float(dedans.sum()) * cellule, 1), round(100.0 * float(1 - dedans.sum() / contour.sum()), 1))


# ── Parcours : ordre et lot (A13) ────────────────────────────────────────────────────────────────────

ORDRES = (("couche", "Dans l'ordre de la couche"),
          ("douteux", "Du plus douteux au plus sûr"),
          ("relief", "Du relief le plus fort au plus faible"),
          ("proche", "De proche en proche sur la carte"))
LOTS = (("toutes", "Toutes les détections affichées"),
        ("oui", "Les « oui », à relire"),
        ("non", "Les « non », à relire"),
        ("peut-etre", "Les « peut-être », à revoir"),
        ("note", "Celles avec une note"),
        ("douteux", "Les « douteux »"),
        ("sans-forme", "Celles sans relief net (ni bosse ni creux)"),
        ("double", "Celles vues aussi comme une autre structure"),
        ("contexte", "Celles proches d'un élément connu"),
        ("visibles", "Celles visibles sur la carte"))
#: Le titre posé au-dessus de la première option de chaque famille.
TITRES_DES_LOTS = {"oui": "Votre verdict", "douteux": "La détection", "visibles": "La carte"}
#: Les lots faits d'un verdict : ils ignorent « Passer les détections déjà validées », qui les viderait.
VERDICT_DU_LOT = {"oui": "oui", "non": "non", "peut-etre": "peut-être"}


def titre_des_lots(lot: str) -> str:
    """L'entrée de « Parcours » qui ouvre les lots : elle dit celui en cours, sous-menu fermé."""
    libelle = dict(LOTS)[lot]
    return f"Ne parcourir que : {libelle[0].lower()}{libelle[1:]}" if lot != LOTS[0][0] else "Ne parcourir que…"


def lot_vide(lot: str) -> str:
    """Le dessin vide d'une couche où le lot en cours n'a rien ; son bouton revient à toutes les détections."""
    libelle = dict(LOTS)[lot]
    return f"Aucune détection à montrer dans cette couche : vous ne parcourez que {libelle[0].lower()}{libelle[1:]}. Pour les revoir toutes :"


_RANG_FIABILITE = {"douteux": 0, "possible": 1, "probable": 2, "très probable": 3, "quasi_certain": 3}


@dataclass
class Fiche:
    fid: int
    x: float = 0.0
    y: float = 0.0
    fiabilite: str = ""
    confiance: Optional[float] = None
    relief: Optional[float] = None
    validation: str = ""
    forme: str = ""
    note: str = ""
    aussi: str = ""             # l'autre structure sous laquelle le même objet est vu
    contexte: str = ""          # ce que le contexte moderne ou les sites connus disent de lui
    sur_la_carte: bool = False


def _niveau(f: Fiche) -> str:
    """Le niveau de fiabilité, sans sa casse : les couches écrivent le libellé de la légende (« Douteux »)."""
    return f.fiabilite.strip().casefold()


_GARDE = {"toutes": lambda f: True,
          "oui": lambda f: f.validation == "oui",
          "non": lambda f: f.validation == "non",
          "peut-etre": lambda f: f.validation == "peut-être",
          "note": lambda f: bool(f.note.strip()),
          "douteux": lambda f: _niveau(f) == "douteux",
          "sans-forme": lambda f: not f.forme,
          "double": lambda f: bool(f.aussi),
          "contexte": lambda f: bool(f.contexte),
          "visibles": lambda f: f.sur_la_carte}


def compte_des_lots(fiches: Sequence[Fiche]) -> dict:
    return {cle: sum(1 for f in fiches if _GARDE[cle](f)) for cle, _libelle in LOTS}


def parcours(fiches: Sequence[Fiche], ordre: str = "couche", lot: str = "toutes") -> List[int]:
    """Les identifiants à parcourir : ceux du ``lot``, rangés selon ``ordre``. Une valeur inconnue (confiance,
    relief) va à la fin ; à égalité, l'ordre de la couche."""
    garde = _GARDE.get(lot, _GARDE["toutes"])
    lot_ = sorted((f for f in fiches if garde(f)), key=lambda f: f.fid)
    if ordre == "douteux":
        lot_.sort(key=lambda f: (_RANG_FIABILITE.get(_niveau(f), 9), f.confiance if f.confiance is not None else 9.0, f.fid))
    elif ordre == "relief":
        lot_.sort(key=lambda f: (-(abs(f.relief)) if f.relief is not None else 1.0, f.fid))
    elif ordre == "proche" and len(lot_) > 2:
        import numpy as np

        xy = np.array([(f.x, f.y) for f in lot_])
        libre = np.ones(len(lot_), dtype=bool)
        i, tournee = 0, []
        for _ in range(len(lot_)):
            tournee.append(lot_[i])
            libre[i] = False
            if not libre.any():
                break
            d = np.hypot(xy[:, 0] - xy[i, 0], xy[:, 1] - xy[i, 1])
            d[~libre] = np.inf
            i = int(np.argmin(d))
        lot_ = tournee
    return [f.fid for f in lot_]


# ── Comparer deux coupes, profil type (A10) ──────────────────────────────────────────────────────────

Fantome = Tuple[List[float], List[float], str]      # distances centrées, valeurs, légende
PROFIL_TYPE_MIN = 5
PROFIL_TYPE_MAX = 60


def centre(p: cp.Profil) -> float:
    """La distance, depuis A, du milieu de l'emprise ; à défaut, du milieu du trait."""
    e = p.emprise()
    return (e[0] + e[1]) / 2 if e else p.longueur / 2


def valeurs_comparables(p: cp.Profil) -> List[float]:
    """Ce qui se compare d'une coupe à l'autre : les écarts au sol ; sans ligne de sol, à la pente d'ensemble du
    trait ; à défaut, les altitudes ramenées à leur médiane."""
    p = pour_comparer(p)
    if p.sol is not None:
        return [z - s for z, s in zip(p.altitudes, p.sol)]
    finis = sorted(z for z in p.altitudes if z == z)
    mediane = finis[len(finis) // 2] if finis else 0.0
    return [z - mediane for z in p.altitudes]


def fantome(p: cp.Profil, legende: str) -> Fantome:
    """La coupe ``p`` gardée pour être dessinée derrière une autre, centrée sur son emprise."""
    c = centre(p)
    return [d - c for d in p.distances], valeurs_comparables(p), legende


def profil_type(profils: Sequence[cp.Profil], pas: float = 0.5, nom: str = "") -> Optional[Fantome]:
    """La médiane des coupes données, centrées sur leur emprise et rééchantillonnées au même pas. ``None``
    avec moins de :data:`PROFIL_TYPE_MIN` coupes. ``nom`` : la couche d'où elles viennent, dite dans la légende (le
    profil type reste affiché quand on passe à une autre)."""
    import warnings

    import numpy as np

    profils = [p for p in profils if p is not None and p.mesure and p.sol is not None]
    if len(profils) < PROFIL_TYPE_MIN:
        return None
    demi = min(min(centre(p), p.longueur - centre(p)) for p in profils)
    grille = np.arange(-demi, demi + pas / 2, pas)
    pile = []
    for p in profils:
        d = np.array(p.distances) - centre(p)
        v = np.array(valeurs_comparables(p))
        ok = np.isfinite(v)
        if ok.sum() >= 2:
            pile.append(np.interp(grille, d[ok], v[ok]))
    if len(pile) < PROFIL_TYPE_MIN:
        return None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        mediane = np.nanmedian(np.vstack(pile), axis=0)
    return [float(v) for v in grille], [float(v) for v in mediane], f"profil type{f' de « {nom} »' if nom else ''} ({len(pile)} validées « oui »)"


# ── Échelle verticale (A7) ───────────────────────────────────────────────────────────────────────────

EXAGERATIONS = (0, 1, 2, 5, 10, 20)     # 0 = ajustée au dessin


def fois(exageration: float) -> str:
    """« 5 », « 2,5 » : une exagération telle qu'elle s'écrit. Arrondie à l'entier, « × 2 » valait parfois 2,48, un quart
    d'écart pour qui mesure sur le dessin."""
    return _fr(exageration, 0 if round(exageration, 1) >= 10 else 1).replace(",0", "")


def libelle_exageration(e: int) -> str:
    return "Hauteurs : ajustées au dessin" if e == 0 else "Hauteurs : sans exagération" if e == 1 else f"Hauteurs × {e}"


def plage_a_exageration(p: cp.Profil, largeur_px: float, hauteur_px: float, exag: float) -> Optional[Tuple[float, float]]:
    """``(bas, haut)`` des altitudes montrées pour que les hauteurs soient exagérées ``exag`` fois, la plage
    des données au milieu. ``None`` sans donnée."""
    plage = p.plage()
    if plage is None or p.longueur <= 0 or largeur_px <= 0 or hauteur_px <= 0 or exag <= 0:
        return None
    etendue = hauteur_px / (exag * largeur_px / p.longueur)
    milieu = (plage[0] + plage[1]) / 2
    return milieu - etendue / 2, milieu + etendue / 2


def barre(etendue_m: float, part: float = 0.25) -> float:
    """Une longueur « ronde » (1, 2 ou 5 × 10ⁿ) d'au plus ``part`` de ``etendue_m`` : la barre d'échelle."""
    visee = max(etendue_m * part, 1e-9)
    ordre = 10 ** math.floor(math.log10(visee))
    return max(m * ordre for m in (1, 2, 5) if m * ordre <= visee + 1e-12)


def libelle_barre(v: float) -> str:
    return f"{_fr(v, 0)} m" if v >= 1 else f"{_fr(v * 100, 0)} cm"


# ── Exports des valeurs (A11) ────────────────────────────────────────────────────────────────────────

COLONNES_CSV = ("distance_m", "x", "y", "altitude_m", "sol_m", "ecart_au_sol_m", "dans_l_emprise", "points_sol_par_m2")
#: Un trait sans limites n'a pas de ligne de sol : ses écarts se prennent à sa pente d'ensemble, et la colonne le dit.
COLONNES_D_UN_TRAIT = {"sol_m": "pente_d_ensemble_m", "ecart_au_sol_m": "ecart_a_la_pente_m"}


def csv_du_profil(p: cp.Profil) -> str:
    """Le tableau de la coupe : une ligne par échantillon, séparateur « ; » et virgule décimale (il s'ouvre
    tel quel dans un tableur français). Une valeur absente reste vide."""
    def n(v, decimales: int) -> str:
        return "" if v is None or v != v else _fr(v, decimales)

    lignes = [";".join(COLONNES_D_UN_TRAIT.get(c, c) if p.sol_d_ensemble else c for c in COLONNES_CSV)]
    for i, d in enumerate(p.distances):
        xy = p.xy[i] if p.xy else (None, None)
        sol = p.sol[i] if p.sol is not None else None
        densite = next((v for de, a, v in p.densite if de <= d <= a), None)
        z = None if p.en_ecarts else p.altitudes[i]
        ecart = p.altitudes[i] if p.en_ecarts else p.ecart_au_sol(i)
        lignes.append(";".join((n(d, 2), n(xy[0], 2), n(xy[1], 2), n(z, 3), n(None if p.en_ecarts else sol, 3),
                                n(ecart, 3), "oui" if p.dedans[i] else "non", n(densite, 1))))
    return "\n".join(lignes) + "\n"


def nature_du_dessin(p: cp.Profil, exageration: float = 1.0, retiree: bool = False) -> str:
    """Ce que sont les ordonnées d'un dessin exporté : « altitudes », « écarts à la ligne de sol, hauteurs × 10 »."""
    quoi = ("écarts à la pente d'ensemble" if p.sol_d_ensemble else "écarts à la ligne de sol") if retiree or p.en_ecarts else "altitudes"
    return quoi + (f", hauteurs × {fois(exageration)}" if exageration != 1 else "")


def dxf_du_profil(p: cp.Profil, exageration: float = 1.0, titre: str = "", retiree: bool = False) -> str:
    """La coupe en DXF (R12, texte) : le terrain sur le calque TERRAIN, la ligne de sol sur SOL, les deux
    limites de l'emprise sur EMPRISE. Abscisse : la distance depuis A ; ordonnée : l'altitude × ``exageration``.
    Le calque NOTE porte ``titre`` et la nature des hauteurs : sans elle, un dessin exagéré passerait pour vrai."""
    def ascii_seul(mot: str) -> str:
        mot = mot.replace("×", "x").replace("→", "->").replace("—", "-").replace("·", "-").replace("n°", "no")
        return unicodedata.normalize("NFKD", mot).encode("ascii", "ignore").decode("ascii")

    def ligne(calque: str, points: Sequence[Tuple[float, float]]) -> List[str]:
        sortie = ["0", "POLYLINE", "8", calque, "66", "1", "70", "0"]
        for x, y in points:
            sortie += ["0", "VERTEX", "8", calque, "10", f"{x:.3f}", "20", f"{y * exageration:.3f}", "30", "0.0"]
        return sortie + ["0", "SEQEND"]

    corps: List[str] = []
    troncon: List[Tuple[float, float]] = []
    for d, z in zip(p.distances, p.altitudes):
        if z == z:
            troncon.append((d, z))
        elif troncon:
            corps += ligne("TERRAIN", troncon) if len(troncon) > 1 else []
            troncon = []
    if len(troncon) > 1:
        corps += ligne("TERRAIN", troncon)
    if p.sol is not None:
        corps += ligne("SOL", [(p.distances[0], p.sol[0]), (p.distances[-1], p.sol[-1])])
    plage, emprise = p.plage(), p.emprise()
    if plage and emprise:
        for d in emprise:
            corps += ligne("EMPRISE", [(d, plage[0]), (d, plage[1])])
    if plage:
        haut = max(p.longueur / 80.0, 0.05)
        for rang, mot in enumerate(m for m in (nature_du_dessin(p, exageration, retiree), titre) if m):
            corps += ["0", "TEXT", "8", "NOTE", "10", "0.000", "20", f"{plage[1] * exageration + haut * (2 + 1.6 * rang):.3f}",
                      "30", "0.0", "40", f"{haut:.3f}", "1", ascii_seul(mot)]
    return "\n".join(["0", "SECTION", "2", "ENTITIES", *corps, "0", "ENDSEC", "0", "EOF"]) + "\n"


FORMATS_VALEURS = (("csv", "Exporter les valeurs de la coupe affichée en CSV…", "Tableau CSV (*.csv)"),
                   ("dxf", "Exporter le dessin de la coupe affichée en DXF…", "Dessin DXF (*.dxf)"))


# ── Nuage : hauteur de la végétation (A9) ────────────────────────────────────────────────────────────

TOLERANCES_M = (0.5, 1.0, 2.0, 5.0)     # distance au trait des points du nuage montrés


def libelle_tolerance(t: float) -> str:
    return f"Points du nuage à moins de {_fr(t, 1).replace(',0', '')} m du trait"


def hauteur_de_vegetation(p: cp.Profil, points: Sequence[Tuple[float, float, str]], couleur_sol: str) -> Optional[float]:
    """La plus grande hauteur, au-dessus du terrain de la coupe, d'un point du nuage qui n'est pas du sol ;
    ``None`` sans un tel point."""
    if p.en_ecarts or not p.distances:
        return None
    pas = (p.distances[-1] - p.distances[0]) / max(len(p.distances) - 1, 1) or 1.0
    haut = None
    for d, z, couleur in points:
        if couleur == couleur_sol:
            continue
        i = min(max(int(round((d - p.distances[0]) / pas)), 0), len(p.distances) - 1)
        terrain = p.altitudes[i]
        if terrain == terrain and (haut is None or z - terrain > haut):
            haut = z - terrain
    return None if haut is None or haut <= 0 else round(haut, 1)


# ── Planche d'une structure (A12) ────────────────────────────────────────────────────────────────────

PLANCHES_MAX = 200
FORMATS_PLANCHE = (("comparaison", "Planche de la comparaison, toutes ses coupes (PDF)…"),
                   ("une", "Planche de cette structure (PDF)…"),
                   ("oui", "Planches de toutes les validées « oui » (PDF)…"))


def bouts_du_trait(points: Sequence[Tuple[float, float]], crs: str = "") -> str:
    """« De A : 600070 ; 6800100 à B : 600130 ; 6800100 (EPSG:2154) » : où refaire le même trait."""
    (xa, ya), (xb, yb) = points[0], points[-1]
    return (f"De A : {_fr(xa, 0)} ; {_fr(ya, 0)} à {lettre(len(points) - 1)} : {_fr(xb, 0)} ; {_fr(yb, 0)}" + (f" ({crs})" if crs else ""))


def lignes_de_planche(structure: str, numero, attributs, mesures: str = "", volume: str = "",
                      centre: Optional[Tuple[float, float]] = None, crs: str = "") -> List[str]:
    """Le texte d'une planche, une information par ligne ; rien pour ce qui n'est pas renseigné."""
    def texte(cle: str) -> str:
        v = attributs.get(cle)
        return "" if v is None or v != v or str(v) in ("", "NULL") else str(v)

    lignes = [f"{structure} · n° {numero}" if numero is not None else structure]
    if texte("fiabilite"):
        lignes.append(f"Fiabilité : {texte('fiabilite')}")
    relief = " · ".join(rd.formate(attributs))
    if relief:
        lignes.append(relief[:1].upper() + relief[1:])
    if mesures:
        lignes.append(mesures)
    if volume:
        lignes.append(volume)
    if texte("validation"):
        raison = f" ({texte(cp.CHAMP_RAISON)})" if texte(cp.CHAMP_RAISON) else ""
        lignes.append(f"Verdict : {texte('validation')}{raison}")
    if texte(cp.CHAMP_NATURE):
        lignes.append(f"Autre nature : {texte(cp.CHAMP_NATURE)}")
    if texte(cp.CHAMP_NOTE):
        lignes.append(f"Note : {texte(cp.CHAMP_NOTE)}")
    if centre is not None:
        lignes.append(f"Centre : {_fr(centre[0], 0)} ; {_fr(centre[1], 0)}" + (f" ({crs})" if crs else ""))
    return lignes
