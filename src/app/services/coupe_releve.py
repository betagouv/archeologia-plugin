"""Les mesures nommées d'une coupe (2026-12-23) : ce que propose « Mesurer ▾ » et ce qu'écrit le bandeau.

Onze mesures, toujours dans le même ordre quelle que soit la structure : le panneau ne dit jamais laquelle
convient (décision de l'utilisateur du 2026-12-23). Chacune porte sa valeur, ou la raison pour laquelle elle ne
se mesure pas, et les traits qui la montrent sur la coupe. Les pieds de la structure sont les bords du contour,
ou ceux que l'utilisateur a déplacés.

Module pur : numpy et shapely dans les fonctions, jamais QGIS ni Qt.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import List, Optional, Sequence, Tuple

from . import coupe as cp
from . import coupe_mesures as cm
from . import relief_detections as rd

#: (clé, nom dans le menu, nom court du bandeau quand la place manque)
MESURES = (("haut", "Hauteur ou profondeur", "Hauteur"),
           ("mi", "Largeur à mi-hauteur", "Mi-hauteur"),
           ("flanc", "Pente des flancs", "Flancs"),
           ("vol", "Volume", "Volume"),
           ("corde", "Profondeur entre les bords", "Entre bords"),
           ("base", "Largeur au pied", "Au pied"),
           ("section", "Aire de la section", "Section"),
           ("reliefs", "Bosse et creux", "Bosse, creux"),
           ("replat", "Replat", "Replat"),
           ("marche", "Dénivelé de la marche", "Marche"),
           ("sillons", "Espacement des sillons", "Sillons"))
AIDES = {
    "haut": "L'écart le plus fort à la ligne de sol, entre les pieds, suivi de l'irrégularité du terrain autour (±)",
    "mi": "La largeur de la structure à la moitié de sa hauteur",
    "flanc": "La pente moyenne de chaque flanc, d'un dixième à neuf dixièmes de la hauteur : un sommet plat n'y compte pas",
    "vol": "Le volume au-dessus ou au-dessous du plan de sol, sur toute la surface du contour",
    "corde": "L'écart le plus fort à une droite tendue d'un pied à l'autre, comme un cordeau",
    "base": "La largeur là où la structure rejoint le sol (un dixième de sa hauteur)",
    "section": "La surface de terre au-dessus et au-dessous de la ligne de sol, soit le volume par mètre de longueur",
    "reliefs": "Le point le plus haut et le point le plus bas, tous deux par rapport au sol, et leur distance",
    "replat": "La plus longue partie au moins deux fois moins pentue que le versant, 3 m au moins (une plateforme de charbonnière)",
    "marche": "La différence de niveau entre les terrains de part et d'autre, lus sur 13 m et prolongés jusqu'au milieu (terrasse, rideau)",
    "sillons": "La distance d'un billon au suivant, quand le relief se répète",
}
BANDEAU = ("haut", "mi", "flanc")       # toujours là ; la mesure demandée vient après
SANS_PIEDS = "Aucune mesure : « Mesurer ▾ » demande les deux pieds de la structure, dans le dessin"
AU_CONTOUR, AUX_PIEDS, AUX_LIMITES = "mesuré au contour", "mesuré à vos pieds", "mesuré à vos limites"
REVENIR_AU_CONTOUR = "Revenir au contour"
DANS_LE_BRUIT = "dans le bruit"
INTERROMPU = "la coupe s'arrête ou s'interrompt avant"
SIGNES_CONTRAIRES = "signe contraire au relief de la surface"
TIRER_UN_PIED = "Tirez ce pied pour dire où la structure s'arrête"

REPLAT_PENTE_MIN = 0.07         # sous 7 %, pas de versant à aplanir
REPLAT_LONGUEUR_MIN_M = 3.0
REPLAT_ECART_M = 0.15           # le replat reste à moins de 15 cm d'une droite
MARCHE_PORTEE_M = 13.0          # le terrain lu de part et d'autre d'une marche
SILLONS_RELIEF_MIN_M = 0.01    # sous le centimètre, ce n'est pas un relief
SILLONS_NETTETE = 0.4           # ressemblance minimale du relief à lui-même, décalé d'un pas

Point = Tuple[float, float]


@dataclass
class Releve:
    """Une mesure : ``valeur`` écrite, ou ``raison`` quand il n'y en a pas. ``traits`` : des lignes brisées
    (distance, altitude) à dessiner sur la coupe."""
    cle: str
    valeur: str = ""
    raison: str = ""
    traits: List[List[Point]] = field(default_factory=list)

    @property
    def nom(self) -> str:
        return next(n for c, n, _k in MESURES if c == self.cle)

    @property
    def court(self) -> str:
        return next(k for c, _n, k in MESURES if c == self.cle)

    def texte(self) -> str:
        return f"{self.nom} : {self.valeur or '— (' + self.raison + ')'}"


# ── Les pieds ────────────────────────────────────────────────────────────────────────────────────────

def bornes_des_pieds(p: cp.Profil, resolution: float) -> Optional[Tuple[float, float]]:
    """Entre quelles distances un pied se déplace : au-delà, il ne reste plus les quatre points de terrain
    dont la ligne de sol a besoin. ``None`` pour un trait trop court."""
    ecart = max(1, round(rd.BASE_DE_M / resolution))
    finis = [i for i, z in enumerate(p.altitudes) if z == z]
    if len(finis) < 9:
        return None
    i0, i1 = finis[3] + ecart, finis[-4] - ecart
    return (p.distances[i0], p.distances[i1]) if i1 - i0 >= 2 else None


def avec_pieds(p: cp.Profil, de: float, a: float, resolution: float) -> cp.Profil:
    """Une copie de ``p`` dont la structure va de ``de`` à ``a``, ligne de sol réajustée ; ``p`` reste tel quel."""
    return cm.avec_structure_entre(replace(p), de, a, resolution)


def deplacer(pieds: Tuple[float, float], lequel: int, d: float, bornes: Tuple[float, float], pas: float) -> Tuple[float, float]:
    """Les pieds après avoir tiré le ``lequel`` (0 : côté A, 1 : côté B) jusqu'à ``d`` : jamais hors des bornes,
    jamais l'un au-delà de l'autre."""
    de, a = pieds
    if lequel == 0:
        return max(bornes[0], min(d, a - 2 * pas)), a
    return de, min(bornes[1], max(d, de + 2 * pas))


def contour_ajuste(emprise, segment: cp.Segment, avant: Tuple[float, float], apres: Tuple[float, float]):
    """Le contour, agrandi et glissé le long du trait comme les pieds l'ont été : ce qui sert au volume. Une
    supposition (la structure change de taille en gardant sa forme), donc dite avec le volume."""
    from shapely import affinity

    large = avant[1] - avant[0]
    if large <= 0:
        return emprise
    (x0, y0), (x1, y1) = segment
    longueur = math.hypot(x1 - x0, y1 - y0) or 1.0
    ux, uy = (x1 - x0) / longueur, (y1 - y0) / longueur
    k = (apres[1] - apres[0]) / large
    m0, m1 = (avant[0] + avant[1]) / 2, (apres[0] + apres[1]) / 2
    centre = (x0 + ux * m0, y0 + uy * m0)
    return affinity.translate(affinity.scale(emprise, k, k, origin=centre), ux * (m1 - m0), uy * (m1 - m0))


def cote_sur_la_carte(p: Optional[cp.Profil]) -> List[List[Point]]:
    """La ligne de cote reportée sur la carte et la vue 3D : ``[chemin d'un pied à l'autre, tiret côté A, tiret
    côté B]``, dans le système du terrain. Vide sans pieds, ou sans position (coupes empilées)."""
    pieds = p.emprise() if p is not None and not p.en_ecarts else None
    if pieds is None or not p.xy or len(p.xy) != len(p.distances):
        return []
    i0, i1 = (min(range(len(p.distances)), key=lambda i: abs(p.distances[i] - v)) for v in pieds)
    points = [(float(x), float(y)) for x, y in p.xy]
    demi = max(p.longueur / 28, 1.0)                # la moitié d'un tiret, à l'échelle du trait

    def tiret(i: int) -> List[Point]:
        (xa, ya), (xb, yb), (x, y) = points[max(i - 1, 0)], points[min(i + 1, len(points) - 1)], bouts[0 if i == i0 else 1]
        n = math.hypot(xb - xa, yb - ya) or 1.0
        ux, uy = (xb - xa) / n * demi, (yb - ya) / n * demi
        return [(x + uy, y - ux), (x - uy, y + ux)]

    def sur_le_trait(v: float) -> Point:            # le bord lui-même, entre deux points du terrain
        return tuple(cp._entre(p.distances, [q[axe] for q in points], v) for axe in (0, 1))

    bouts = sur_le_trait(pieds[0]), sur_le_trait(pieds[1])
    chemin = [bouts[0]]
    for i in range(i0 + 1, i1):                     # seulement les coudes : un trait droit n'a que ses deux bouts
        (xa, ya), (xb, yb), (x, y) = chemin[-1], points[i + 1], points[i]
        if abs((xb - xa) * (y - ya) - (yb - ya) * (x - xa)) > 1e-3 * (math.hypot(xb - xa, yb - ya) or 1.0):
            chemin.append(points[i])
    return [[*chemin, bouts[1]], tiret(i0), tiret(i1)]


# ── Le bruit ─────────────────────────────────────────────────────────────────────────────────────────

def irregularite(p: cp.Profil) -> Optional[float]:
    """L'irrégularité du terrain autour de la structure, en mètres : l'écart habituel à la ligne de sol, hors
    des pieds (la même estimation que pour le relief de la surface)."""
    import numpy as np

    if p.sol is None or p.sol_d_ensemble or not any(p.dedans):
        return None
    e = np.array([p.altitudes[i] - p.sol[i] for i in range(len(p.sol)) if not p.dedans[i] and p.altitudes[i] == p.altitudes[i]])
    return float(1.4826 * np.median(np.abs(e - np.median(e)))) if len(e) >= 8 else None


def dans_le_bruit(h: float, bruit: Optional[float]) -> bool:
    """La règle déjà appliquée à la forme : moins de 10 cm, ou de trois fois l'irrégularité du terrain."""
    return abs(h) < max(rd.SEUIL_PLANCHER_M, rd.SEUIL_BRUITS * (bruit or 0.0))


def _avec_marge(h: float, bruit: Optional[float]) -> str:
    texte = f"{cm._signe(h)} m"
    if bruit is not None:
        texte += f" ± {cm._fr(max(bruit, 0.01), 2)}"
    return texte + (f" ({DANS_LE_BRUIT})" if dans_le_bruit(h, bruit) else "")


# ── Les mesures ──────────────────────────────────────────────────────────────────────────────────────

def _droite(xs, ys) -> Tuple[float, float]:
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    pente = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else 0.0
    return pente, my - pente * mx


def largeur_au_pied(p: cp.Profil, m: cm.MesuresAuto) -> Optional[Tuple[float, float]]:
    """Les deux distances où la structure retombe à un dixième de sa hauteur ; ``None`` si le terrain s'interrompt avant."""
    (_i, g, a_gauche), (_j, d, a_droite) = (cm.descente(p, m.i_extreme, pas, cm.PIED_PART) for pas in (-1, 1))
    return (g, d) if a_gauche and a_droite else None


def section(p: cp.Profil) -> Optional[Tuple[float, float]]:
    """``(au-dessus, au-dessous)`` de la ligne de sol, en m², entre les pieds ; ``None`` avec un trou de données."""
    d = [i for i, x in enumerate(p.dedans) if x]
    if p.sol is None or p.sol_d_ensemble or len(d) < 2:
        return None
    e = [p.ecart_au_sol(i) for i in range(d[0], d[-1] + 1)]
    if any(v is None for v in e):
        return None
    x = p.distances[d[0]:d[-1] + 1]
    de, a = p.emprise()                             # jusqu'aux bords, qui tombent entre deux points du terrain
    for v, premier in ((de, True), (a, False)):
        ecart = p.altitude_a(v) - p.sol_a(v)
        if ecart == ecart and abs(v - x[0 if premier else -1]) > 1e-9:
            x, e = ([v, *x], [ecart, *e]) if premier else ([*x, v], [*e, ecart])
    haut = bas = 0.0
    for k in range(len(e) - 1):
        u, v, pas = e[k], e[k + 1], x[k + 1] - x[k]
        if u * v >= 0:
            aires = [(u + v) / 2 * pas]
        else:                                       # la courbe traverse le sol : un triangle de chaque côté
            t = u / (u - v)
            aires = [u * t * pas / 2, v * (1 - t) * pas / 2]
        for q in aires:
            haut, bas = haut + max(q, 0.0), bas + max(-q, 0.0)
    return haut, bas


def replat(p: cp.Profil) -> Optional[Tuple[int, int, float]]:
    """``(début, fin, pente)`` de la plus longue partie, entre les pieds, au moins deux fois moins pentue que le
    versant et proche d'une droite ; ``None`` s'il n'y en a pas, ou pas de versant."""
    import numpy as np

    d = [i for i, x in enumerate(p.dedans) if x]
    if p.sol is None or len(d) < 3 or p.longueur <= 0:
        return None
    versant = abs((p.sol[-1] - p.sol[0]) / p.longueur)
    if versant < REPLAT_PENTE_MIN:
        return None
    x, z = np.array(p.distances[d[0]:d[-1] + 1]), np.array(p.altitudes[d[0]:d[-1] + 1])
    if not np.isfinite(z).all():
        return None
    x0, z0 = x - x[0], z - z[0]
    cumul = [np.concatenate(([0.0], np.cumsum(v))) for v in (x0, z0, x0 * z0, x0 * x0)]
    n, meilleur = len(x), None
    for i in range(n - 1):
        j = np.arange(n - 1, i, -1)
        longueurs = x[j] - x[i]
        garde = longueurs >= max(REPLAT_LONGUEUR_MIN_M, (x[meilleur[1]] - x[meilleur[0]] + 1e-9) if meilleur else 0.0)
        j = j[garde]
        if not len(j):
            continue
        sx, sz, sxz, sxx = (c[j + 1] - c[i] for c in cumul)
        m = j - i + 1
        pentes = (m * sxz - sx * sz) / np.maximum(m * sxx - sx * sx, 1e-12)
        for k in np.nonzero(np.abs(pentes) <= versant / 2)[0]:
            fin, pente = int(j[k]), float(pentes[k])
            origine = float((sz[k] - pente * sx[k]) / m[k])
            if np.abs(z0[i:fin + 1] - pente * x0[i:fin + 1] - origine).max() < REPLAT_ECART_M:
                meilleur = (i, fin, pente)
                break                               # de la plus longue à la plus courte : la première suffit
    return (d[0] + meilleur[0], d[0] + meilleur[1], meilleur[2]) if meilleur else None


def marche(p: cp.Profil, resolution: float) -> Optional[Tuple[Tuple[float, float], Tuple[float, float], float]]:
    """``(droite côté A, droite côté B, milieu)`` : les deux terrains, chacun sa droite (pente, origine)."""
    pieds = p.emprise()
    if pieds is None:
        return None
    ecart = max(rd.BASE_DE_M, resolution)
    lus = [(d, z) for d, z in zip(p.distances, p.altitudes) if z == z]
    g = [(d, z) for d, z in lus if pieds[0] - MARCHE_PORTEE_M <= d <= pieds[0] - ecart + 1e-9]
    b = [(d, z) for d, z in lus if pieds[1] + ecart - 1e-9 <= d <= pieds[1] + MARCHE_PORTEE_M]
    if len(g) < 4 or len(b) < 4:
        return None
    return _droite(*zip(*g)), _droite(*zip(*b)), (pieds[0] + pieds[1]) / 2


def sillons(p: cp.Profil) -> Optional[Tuple[float, float]]:
    """``(pas, relief)`` d'un relief qui se répète entre les pieds : la distance à laquelle il se ressemble le
    plus, et l'écart moyen d'un creux à une crête ; ``None`` quand rien ne se répète nettement."""
    import numpy as np

    d = [i for i, x in enumerate(p.dedans) if x]
    if len(d) < 12:
        return None
    x, z = np.array(p.distances[d[0]:d[-1] + 1]), np.array(p.altitudes[d[0]:d[-1] + 1])
    if not np.isfinite(z).all():
        return None
    pas = (x[-1] - x[0]) / (len(x) - 1)
    if np.abs(np.diff(x) - pas).max() > 1e-3 * pas:         # un trait en plusieurs clics : chaque tronçon a son pas
        regulier = np.linspace(x[0], x[-1], len(x))
        x, z = regulier, np.interp(regulier, x, z)
    e = z - np.polyval(np.polyfit(x, z, 1), x)
    n, c = len(e), []
    for k in range(n // 2):
        u, v = e[:n - k], e[k:]
        norme = math.sqrt(float(u @ u) * float(v @ v))
        c.append(float(u @ v) / norme if norme > 0 else 0.0)
    k = next((i for i in range(1, len(c)) if c[i] <= 0), len(c))
    mieux = None
    for i in range(k, len(c) - 1):
        if c[i] > c[i - 1] and c[i] >= c[i + 1] and (mieux is None or c[i] > c[mieux] + 0.05):
            mieux = i
    if mieux is None or c[mieux] < SILLONS_NETTETE:
        return None
    return mieux * float(pas), 2 * math.sqrt(2) * float(np.sqrt((e ** 2).mean()))


SANS_SOL = "pas de ligne de sol : trop peu de terrain de chaque côté"
SANS_RELIEF = "aucun relief entre les pieds"
MARCHE_NULLE = "nul, même niveau des deux côtés"
VOLUME_D_UN_TRAIT = "un trait seul ne donne pas de volume"
VOLUME_D_UN_LINEAIRE = "structure longue : prenez l'aire de la section"
VOLUME_ABSENT = "pas assez de terrain autour du contour"


def relever(cle: str, p: Optional[cp.Profil], resolution: float, volume: Optional[cm.Volume] = None,
            sans_volume: str = VOLUME_ABSENT) -> Releve:
    """La mesure ``cle`` de la coupe ``p``, prise entre ses pieds."""
    r = Releve(cle)
    if cle == "vol":
        if volume is None:
            r.raison = sans_volume
        else:
            r.valeur, r.raison = volume.court()
        return r
    pieds = p.emprise() if p is not None else None
    if pieds is None:
        r.raison = "les pieds de la structure ne sont pas donnés"
        return r
    d, z = p.distances, p.altitudes
    if cle == "marche":
        m = marche(p, resolution)
        if m is None:
            r.raison = SANS_SOL
            return r
        (pa, oa), (pb, ob), milieu = m
        ya, yb = pa * milieu + oa, pb * milieu + ob
        r.valeur = (f"{cm._fr(abs(yb - ya), 2)} m, plus {'haut' if yb > ya else 'bas'} côté B"
                    if round(abs(yb - ya), 2) > 0 else MARCHE_NULLE)
        r.traits = [[(d[0], pa * d[0] + oa), (milieu, ya), (milieu, yb), (d[-1], pb * d[-1] + ob)]]
        return r
    if cle == "sillons":
        s = sillons(p)
        if s is None or s[1] < SILLONS_RELIEF_MIN_M:
            r.raison = "rien ne se répète nettement entre les pieds"
        else:
            r.valeur = f"un tous les {cm._fr(s[0])} m, relief moyen {cm._fr(s[1], 2)} m"
        return r
    if cle == "corde":
        (de, a), (za, zb) = pieds, (p.altitude_a(v) for v in pieds)
        lus = [i for i, x in enumerate(d) if de <= x <= a and z[i] == z[i]]
        if za != za or zb != zb or a <= de or not lus:
            r.raison = "un pied est sans donnée"
            return r
        corde = {i: za + (zb - za) / (a - de) * (d[i] - de) for i in lus}
        k = max(lus, key=lambda i: abs(z[i] - corde[i]))
        r.valeur = f"{cm._signe(z[k] - corde[k])} m"
        r.traits = [[(de, za), (a, zb)], [(d[k], corde[k]), (d[k], z[k])]]
        return r
    if p.sol is None or p.sol_d_ensemble:
        r.raison = SANS_SOL
        return r
    if cle == "replat":
        if abs((p.sol[-1] - p.sol[0]) / (p.longueur or 1.0)) < REPLAT_PENTE_MIN:
            r.raison = "terrain presque plat autour : pas de versant à aplanir"
            return r
        t = replat(p)
        if t is None:
            r.raison = "le versant ne s'aplanit pas entre les pieds"
            return r
        i, j, pente = t
        r.valeur = f"{cm._fr(d[j] - d[i])} m, pente {cm._fr(100 * abs(pente), 0)} %"
        milieu, moyenne = (d[i] + d[j]) / 2, sum(z[i:j + 1]) / (j - i + 1)
        r.traits = [[(x, moyenne + pente * (x - milieu)) for x in (d[i], d[j])]]
        return r
    if cle == "section":
        s = section(p)
        if s is None:
            r.raison = "une partie est sans donnée entre les pieds"
        else:
            r.valeur = f"{cm._fr(s[0])} m² au-dessus, {cm._fr(s[1])} m² au-dessous"
        return r
    if cle == "reliefs":
        dedans = [i for i, x in enumerate(p.dedans) if x and p.ecart_au_sol(i) is not None]
        if not dedans:
            r.raison = SANS_RELIEF
            return r
        haut, bas = max(dedans, key=p.ecart_au_sol), min(dedans, key=p.ecart_au_sol)
        h, b = p.ecart_au_sol(haut), p.ecart_au_sol(bas)
        bosse, creux = f"{cm._signe(h)} m" if h >= 0.01 else "", f"{cm._signe(b)} m" if b <= -0.01 else ""
        if bosse and creux:
            r.valeur = f"{bosse} et {creux}, à {cm._fr(abs(d[haut] - d[bas]))} m l'un de l'autre"
        elif bosse or creux:
            r.valeur = f"{bosse}, pas de creux" if bosse else f"{creux}, pas de bosse"
        else:
            r.raison = SANS_RELIEF
        r.traits = [[(d[i], p.sol[i]), (d[i], z[i])] for i, vu in ((haut, bosse), (bas, creux)) if vu]
        return r
    m = cm.mesures_auto(p)
    if m is None:
        r.raison = SANS_RELIEF
        return r
    k = m.i_extreme
    if cle == "haut":
        r.valeur = _avec_marge(m.hauteur, irregularite(p))
        r.traits = [[(d[k], p.sol[k]), (d[k], z[k])]]
    elif cle == "mi":
        if m.largeur_mi_hauteur is None:
            r.raison = INTERROMPU
            return r
        r.valeur = f"{cm._fr(m.largeur_mi_hauteur)} m"
        r.traits = [[(x, p.sol_a(x) + m.hauteur / 2) for x in (cm.descente(p, k, pas, 0.5)[1] for pas in (-1, 1))]]
    elif cle == "base":
        pied = largeur_au_pied(p, m)
        if pied is None:
            r.raison = INTERROMPU
            return r
        g, b = pied
        r.valeur = f"{cm._fr(b - g)} m"
        pente = (p.sol[-1] - p.sol[0]) / (p.longueur or 1.0)
        r.traits = [[(x, p.sol[0] + pente * (x - d[0]) + m.hauteur * cm.PIED_PART) for x in (g, b)]]
    elif cle == "flanc":
        cotes = [f"{cote} {cm._fr(v, 0)} %" for cote, v in (("A", m.pente_gauche_pct), ("B", m.pente_droite_pct)) if v is not None]
        r.valeur, r.raison = " · ".join(cotes), "" if cotes else SANS_RELIEF
        bouts = [sorted(b) for b in (cm.flanc(p, k, -1), cm.flanc(p, k, 1)) if b is not None]
        r.traits = [[(x, p.sol_a(x) + e) for x, e in b] for b in bouts]
    return r


def regrouper(releves: Sequence[Releve], courts: bool = True) -> List[Tuple[str, str, str]]:
    """``(nom, valeur, raison)`` de chaque mesure ; celles qui manquent pour la même raison n'en font qu'une :
    « Hauteur, Mi-hauteur, Flancs : — (pas de ligne de sol) » plutôt que trois fois la même phrase."""
    lignes: List[Tuple[str, str, str]] = []
    for r in releves:
        nom = r.court if courts else r.nom
        k = next((k for k, (_n, valeur, raison) in enumerate(lignes) if not r.valeur and not valeur and raison == r.raison), None)
        if k is None:
            lignes.append((nom, r.valeur, r.raison))
        else:
            lignes[k] = (f"{lignes[k][0]}, {nom if courts else nom[:1].lower() + nom[1:]}", "", r.raison)
    return lignes


def du_bandeau(demandee: str) -> Tuple[str, ...]:
    return BANDEAU + ((demandee,) if demandee and demandee not in BANDEAU else ())


def toutes(p: cp.Profil, resolution: float, volume: Optional[cm.Volume] = None) -> str:
    """Tout ce qui se mesure sur la coupe, en une ligne : ce que retient « Coupes gardées »."""
    return " · ".join(r.texte() for r in (relever(c, p, resolution, volume) for c, _n, _k in MESURES) if r.valeur)


def signes_contraires(relief_surface, p: Optional[cp.Profil]) -> bool:
    """Le relief de la surface (titre) et la hauteur de cette coupe se contredisent, tous deux hors du bruit."""
    try:
        relief = float(relief_surface)
    except (TypeError, ValueError):
        return False
    m = cm.mesures_auto(p) if p is not None and not p.sol_d_ensemble else None
    if m is None or relief != relief or abs(relief) < rd.SEUIL_PLANCHER_M or dans_le_bruit(m.hauteur, irregularite(p)):
        return False
    return relief * m.hauteur < 0


# ── Le terrain voisin ────────────────────────────────────────────────────────────────────────────────

VOISINS_MIN = 4


PRIS, SANS_TERRAIN = "une autre détection y est", "il y manque du terrain"


@dataclass
class Place:
    """Un emplacement où la mesure est refaite : le contour de la structure, glissé. ``raison`` : pourquoi il est écarté."""
    numero: int
    contour: object
    relief: Optional[float] = None
    volume: Optional[float] = None
    raison: str = ""


@dataclass
class Voisinage:
    """La même mesure, sur la structure puis sur les emplacements voisins où rien n'est détecté."""
    relief: Optional[float]
    volume: Optional[float]                         # au-dessus du sol moins au-dessous, en m³
    voisins: List[Tuple[Optional[float], Optional[float]]] = field(default_factory=list)
    ecartes: int = 0                                # emplacements pris par une autre détection, ou sans terrain
    places: List[Place] = field(default_factory=list)       # les huit, écartés compris, numérotés comme sur le plan

    def barres(self, quoi: str) -> List[Tuple[int, float]]:
        """``(numéro, valeur)`` de chaque barre ; 0 : la structure elle-même."""
        toutes_ = [(0, getattr(self, quoi)), *((p.numero, getattr(p, quoi)) for p in self.places)]
        return [(n, v) for n, v in toutes_ if v is not None]

    def ecartes_en_clair(self) -> str:
        """« Écartés : 2, 5 (une autre détection y est) ; 7 (il y manque du terrain). »"""
        morceaux = [f"{', '.join(str(p.numero) for p in self.places if p.raison == r)} ({r})"
                    for r in (PRIS, SANS_TERRAIN) if any(p.raison == r for p in self.places)]
        return f"Écartés : {' ; '.join(morceaux)}." if morceaux else ""

    def serie(self, quoi: str) -> Tuple[Optional[float], List[float]]:
        rang = 0 if quoi == "relief" else 1
        return (self.relief, self.volume)[rang], [v[rang] for v in self.voisins if v[rang] is not None]

    def conclusion(self, quoi: str) -> str:
        moi, autres = self.serie(quoi)
        if moi is None:
            return "Cette structure ne se mesure pas : il manque du terrain autour d'elle."
        if len(autres) < VOISINS_MIN:
            return (f"Seulement {len(autres)} emplacement{'s' if len(autres) > 1 else ''} vide{'s' if len(autres) > 1 else ''} "
                    "autour : trop peu pour comparer.")
        fort = max(abs(v) for v in autres)
        rapport = abs(moi) / fort if fort > 0 else math.inf
        debut = ("La structure sort nettement du terrain voisin" if rapport >= 3 else
                 "La structure dépasse le terrain voisin, sans l'écraser" if rapport >= 1.5 else
                 "Le terrain voisin donne presque autant : cette mesure ne prouve rien")
        fois = f" : {cm._fr(rapport)} fois le plus fort des {len(autres)} emplacements vides" if rapport != math.inf else ""
        return debut + fois + "."


def terrain_voisin(mnt: rd.Raster, emprise, autres: Sequence = ()) -> Voisinage:
    """Le contour est glissé dans huit directions, au-delà de la couronne qui sert au plan de sol, et la même
    mesure y est refaite. Un emplacement qui touche une autre détection (``autres``) est écarté."""
    from shapely import affinity

    def mesure(e) -> Tuple[Optional[float], Optional[float]]:
        v = cm.volume(mnt, e)
        return rd.mesurer(e, False, mnt).relief_m, None if v is None else round(v.remblai_m3 - v.deblai_m3, 1)

    x0, y0, x1, y1 = emprise.bounds
    pas = math.hypot(x1 - x0, y1 - y0) + rd.marge_compacte(mnt.resolution)
    relief, volume = mesure(emprise)
    sortie = Voisinage(relief, volume)
    for k in range(8):
        glisse = affinity.translate(emprise, pas * math.cos(k * math.pi / 4), pas * math.sin(k * math.pi / 4))
        place = Place(k + 1, glisse)
        sortie.places.append(place)
        if any(glisse.intersects(a) for a in autres):
            place.raison = PRIS
        else:
            place.relief, place.volume = mesure(glisse)
            if place.relief is None and place.volume is None:
                place.raison = SANS_TERRAIN
        if place.raison:
            sortie.ecartes += 1
        else:
            sortie.voisins.append((place.relief, place.volume))
    return sortie
