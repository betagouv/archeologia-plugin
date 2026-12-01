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
