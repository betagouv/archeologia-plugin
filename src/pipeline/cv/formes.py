"""Formes des détections : lissage des linéaires, axe central, centre (demandes du 2026-12-01).

Les polygones viennent de masques vectorisés : leur contour suit l'escalier des pixels (Fénétrange,
parcellaire à 0,5 m : segments de 0,5 m à 0/45/90°, 314 sommets médians), « des petites dents tout le
long » que les utilisateurs n'aiment pas. :func:`lisser` les retire sans déplacer la forme.

Pur : shapely seulement (côté QGIS ; le binaire de détection n'en dépend pas).
"""
from __future__ import annotations

from typing import List, Sequence, Tuple

Point2 = Tuple[float, float]

#: Tolérance de simplification, en pixels : au-delà d'une marche d'escalier (1 px), en deçà de la forme.
TOLERANCE_PX = 1.5
ITERATIONS = 3


def chaikin(points: Sequence[Point2], *, ferme: bool, iterations: int = ITERATIONS) -> List[Point2]:
    """Arrondi de Chaikin : chaque segment est remplacé par ses points au quart et aux trois quarts. Une
    ligne ouverte garde ses extrémités ; un anneau fermé reste fermé (premier point répété en dernier)."""
    pts = list(points[:-1]) if ferme and len(points) > 1 and points[0] == points[-1] else list(points)
    for _ in range(iterations):
        if len(pts) < 3:
            break
        n = len(pts)
        paires = range(n) if ferme else range(n - 1)
        nouveaux: List[Point2] = [] if ferme else [pts[0]]
        for i in paires:
            (ax, ay), (bx, by) = pts[i], pts[(i + 1) % n]
            nouveaux += [(0.75 * ax + 0.25 * bx, 0.75 * ay + 0.25 * by), (0.25 * ax + 0.75 * bx, 0.25 * ay + 0.75 * by)]
        if not ferme:
            nouveaux.append(pts[-1])
        pts = nouveaux
    return pts + [pts[0]] if ferme and pts else pts


def _lisser_polygone(poly, tolerance_m: float):
    from shapely.geometry import Polygon

    simple = poly.simplify(tolerance_m, preserve_topology=True)
    if simple.is_empty or simple.geom_type != "Polygon":
        return poly
    # Segments courts avant l'arrondi : Chaikin coupe chaque coin au quart des segments voisins ; sur un
    # côté de 60 m laissé par la simplification, il rognait l'extrémité d'un ruban (−14 % de surface).
    simple = simple.segmentize(2 * tolerance_m)
    anneaux = [chaikin(list(simple.exterior.coords), ferme=True)]
    trous = [chaikin(list(t.coords), ferme=True) for t in simple.interiors]
    # Arrondi puis sommets superflus retirés (à un dixième de la tolérance, invisible) : sans cela, 7 fois
    # plus de sommets que le contour brut (mesuré sur Fénétrange).
    lisse = Polygon(anneaux[0], [t for t in trous if len(t) >= 4]).simplify(tolerance_m / 10, preserve_topology=True)
    if not lisse.is_valid:
        lisse = lisse.buffer(0)
    if lisse.is_empty or lisse.geom_type != "Polygon":
        return poly
    return lisse


def a_lisser(classe: str) -> bool:
    """Les classes dont le contour est lissé : les linéaires (2026-12-01), les enclos et les dépressions circulaires
    grandes (2026-12-03, demande de l'utilisateur). Les cratères, les boîtes des ponctuelles et les regroupements
    gardent leur contour."""
    try:
        from ...app.services.contexte_moderne import est_depression, est_lineaire
    except ImportError:  # pragma: no cover — tests : src/ sur le path
        from app.services.contexte_moderne import est_depression, est_lineaire  # type: ignore[no-redef]
    c = str(classe or "").lower()
    return est_lineaire(c) or est_depression(c) or "enclos" in c


def lisser(geom, pas_pixel_m: float = 0.5, tolerance_px: float = TOLERANCE_PX):
    """Le polygone (ou multipolygone) sans l'escalier des pixels : simplification à ``tolerance_px`` pixels
    puis arrondi de Chaikin. Garde-fous : une forme plus petite que la tolérance, une géométrie que le
    lissage viderait ou dont il changerait la surface de plus d'un quart, est rendue telle quelle."""
    from shapely.geometry import MultiPolygon

    tolerance_m = max(float(pas_pixel_m or 0.5), 0.01) * tolerance_px
    if geom is None or geom.is_empty or geom.area <= tolerance_m * tolerance_m * 4:
        return geom
    if geom.geom_type == "Polygon":
        lisse = _lisser_polygone(geom, tolerance_m)
    elif geom.geom_type == "MultiPolygon":
        lisse = MultiPolygon([_lisser_polygone(p, tolerance_m) for p in geom.geoms])
    else:
        return geom
    if lisse.is_empty or abs(lisse.area - geom.area) > 0.25 * geom.area:
        return geom
    return lisse


def centre(geom):
    """Le point au centre d'une détection ponctuelle (centroïde : pour un enclos en anneau, le milieu de
    l'anneau, et non un point du fossé)."""
    return geom.centroid


def _squelette_elague(aretes, seuil_m: float):
    """Le squelette (arêtes de Voronoï intérieures) sans ses barbes : on retire, de proche en proche, chaque
    bout qui va d'une extrémité à un embranchement en moins de ``seuil_m``. Les vraies branches d'un réseau
    (parcellaire en T, vu sur Fénétrange) restent ; les barbes vers les coins et les bosses du contour
    partent. Rend les lignes fusionnées (``linemerge``)."""
    from shapely.geometry import LineString
    from shapely.ops import linemerge

    adj: dict = {}
    for ligne in aretes:
        coords = [(round(x, 3), round(y, 3)) for x, y in ligne.coords]
        for a, b in zip(coords, coords[1:]):
            if a != b:
                adj.setdefault(a, set()).add(b)
                adj.setdefault(b, set()).add(a)

    def long(a, b) -> float:
        return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5

    change = True
    while change:
        change = False
        # Toutes les barbes d'un passage AVANT d'en retirer : à un bout de ruban deux barbes se rejoignent ;
        # retirer la première d'abord rattachait la seconde à toute la ligne (trop longue pour partir).
        barbes = []
        for feuille in [n for n, v in adj.items() if len(v) == 1]:
            chaine, longueur, prec, cour = [feuille], 0.0, None, feuille
            while True:
                suivants = [m for m in adj[cour] if m != prec]
                if not suivants:
                    break
                prec, cour = cour, suivants[0]
                longueur += long(prec, cour)
                chaine.append(cour)
                if len(adj[cour]) != 2:
                    break
            if len(adj[cour]) > 2 and longueur < seuil_m:   # barbe : de la feuille à un embranchement
                barbes.append(chaine)
        for chaine in barbes:
            for a, b in zip(chaine, chaine[1:]):
                adj[a].discard(b)
                adj[b].discard(a)
            for n in chaine[:-1]:
                if not adj.get(n):
                    adj.pop(n, None)
            change = True
    restes = {tuple(sorted((a, b))) for a, v in adj.items() for b in v}
    if not restes:
        return []
    fusion = linemerge([LineString(e) for e in restes])
    return list(getattr(fusion, "geoms", [fusion]))


def axe(geom):
    """Les lignes qui passent par le centre d'une détection linéaire (demande du 2026-12-01) : squelette du
    polygone (arêtes de Voronoï du contour densifié, gardées à l'intérieur) sans ses barbes, lissé. Une
    ``LineString`` pour un ruban, une ``MultiLineString`` pour un réseau ramifié ; une forme trapue ou un
    squelette vide donne l'axe long du rectangle minimal."""
    from shapely import voronoi_polygons
    from shapely.geometry import LineString, MultiLineString, MultiPoint

    poly = max(geom.geoms, key=lambda p: p.area) if geom.geom_type == "MultiPolygon" else geom
    largeur = 2 * poly.area / max(poly.length, 1e-9)        # demi-périmètre × largeur ≈ aire d'un ruban
    pas = min(max(largeur / 4, 0.25), 2.0)
    points = MultiPoint([c for anneau in [poly.exterior, *poly.interiors] for c in anneau.segmentize(pas).coords])
    try:
        aretes = [e for e in voronoi_polygons(points, only_edges=True).geoms if e.within(poly)]
        lignes = _squelette_elague(aretes, 1.5 * largeur)
    except Exception:  # noqa: BLE001 — géométrie dégénérée : repli sur l'axe du rectangle minimal
        lignes = []
    lignes = [ligne for ligne in lignes if ligne.length > 0]
    if not lignes:
        rect = list(poly.minimum_rotated_rectangle.exterior.coords)
        # Deux côtés OPPOSÉS (i et i + 2), jamais les deux premiers d'un tri par longueur : à côtés égaux
        # (forme carrée) le tri rendait deux côtés adjacents, et l'axe allait du centre à un coin.
        cotes = [(rect[i], rect[i + 1]) for i in range(4)]
        i = 0 if LineString(cotes[0]).length >= LineString(cotes[1]).length else 1
        (a1, a2), (b1, b2) = cotes[i], cotes[i + 2]
        return LineString([((a1[0] + b2[0]) / 2, (a1[1] + b2[1]) / 2), ((a2[0] + b1[0]) / 2, (a2[1] + b1[1]) / 2)])
    # Segments courts avant l'arrondi, comme pour les contours : sur un long segment, Chaikin coupait le virage
    # et l'axe sortait du polygone au coude (vu au rendu hors écran, 2026-12-01).
    lisses = [LineString(chaikin(list(ligne.simplify(pas / 2).segmentize(pas).coords), ferme=False))
              for ligne in lignes]
    return lisses[0] if len(lisses) == 1 else MultiLineString(lisses)
