"""Lissage des détections linéaires (demande du 2026-12-01 : « petites dents visibles tout le long »).

Mesuré sur Fénétrange (parcellaire, 0,5 m/pixel) : segments de 0,5 m à 0/45/90°, 314 sommets médians par
polygone — l'escalier des pixels du masque. Le lissage retire l'escalier sans déplacer la forme.
"""
import math

import pytest

shapely = pytest.importorskip("shapely")
from shapely.geometry import MultiPolygon, Polygon  # noqa: E402

from pipeline.cv.formes import chaikin, lisser  # noqa: E402


def _ruban_en_escalier(longueur=60.0, largeur=6.0, pas=0.5, pente=0.25):
    """Ruban oblique dessiné en escalier de pixels (comme un masque vectorisé)."""
    haut, bas = [], []
    x = 0.0
    while x <= longueur:
        y = math.floor(x * pente / pas) * pas
        haut += [(x, y + largeur), (x + pas, y + largeur)]
        bas += [(x, y), (x + pas, y)]
        x += pas
    return Polygon(bas + haut[::-1]).buffer(0)


def _angles_droits(poly) -> int:
    xy = list(poly.exterior.coords)[:-1]
    n = 0
    for i in range(len(xy)):
        (ax, ay), (bx, by), (cx, cy) = xy[i - 1], xy[i], xy[(i + 1) % len(xy)]
        u, v = (bx - ax, by - ay), (cx - bx, cy - by)
        nu, nv = math.hypot(*u), math.hypot(*v)
        if nu and nv and abs((u[0] * v[0] + u[1] * v[1]) / (nu * nv)) < 0.05:
            n += 1
    return n


def test_l_escalier_disparait_sans_deplacer_la_forme():
    brut = _ruban_en_escalier()
    lisse = lisser(brut, pas_pixel_m=0.5)
    assert lisse.is_valid and lisse.geom_type == "Polygon"
    assert _angles_droits(brut) > 100 and _angles_droits(lisse) < 5          # plus de dents
    assert abs(lisse.area - brut.area) / brut.area < 0.05                   # même surface à 5 % près
    assert brut.hausdorff_distance(lisse) < 1.0                             # aucun point déplacé de plus d'1 m
    assert lisse.length < brut.length                                       # contour moins dentelé


def test_multipolygone_et_trous_conserves():
    a = _ruban_en_escalier()
    b = Polygon([(100, 0), (120, 0), (120, 20), (100, 20)], [[(105, 5), (115, 5), (115, 15), (105, 15)]])
    lisse = lisser(MultiPolygon([a, b]), pas_pixel_m=0.5)
    assert lisse.geom_type == "MultiPolygon" and len(lisse.geoms) == 2
    assert any(len(p.interiors) == 1 for p in lisse.geoms)


def test_petite_forme_jamais_effacee():
    minuscule = Polygon([(0, 0), (0.5, 0), (0.5, 0.5), (0, 0.5)])
    assert lisser(minuscule, pas_pixel_m=0.5).equals(minuscule)


def test_chaikin_garde_les_extremites_d_une_ligne_ouverte():
    pts = chaikin([(0, 0), (10, 0), (10, 10)], ferme=False, iterations=2)
    assert pts[0] == (0, 0) and pts[-1] == (10, 10) and len(pts) > 3


def test_la_conversion_lisse_les_lineaires_apres_la_fusion():
    from pathlib import Path

    src = (Path(__file__).resolve().parents[2] / "src/pipeline/cv/conversion_shp.py").read_text(encoding="utf-8")
    i_fusion = src.index("data_by_class_name = postprocess_geo_detections(")
    i_lissage = src.index('det["geometry"] = lisser(geom, pas_pixel_m)')
    i_bins = src.index("# Recalculer conf_bin/conf_color après post-processing")
    assert i_fusion < i_lissage < i_bins
    assert "if not a_lisser(str(class_name)):" in src            # linéaires, enclos, grandes dépressions


def test_axe_d_une_forme_carree_passe_par_son_centre():
    """Carré : le squelette est entièrement élagué, repli sur le rectangle minimal. À côtés égaux, le tri
    prenait deux côtés ADJACENTS : l'axe partait du centre vers un coin (demi-diagonale)."""
    from shapely.geometry import box

    from pipeline.cv.formes import axe

    carre = box(0, 0, 10, 10)
    ligne = axe(carre)
    assert ligne.centroid.distance(carre.centroid) < 1e-6
    assert abs(ligne.length - 10) < 1e-6


def test_a_lisser_linéaires_enclos_et_grandes_depressions():
    """2026-12-03 (demande de l'utilisateur) : les enclos et les dépressions circulaires grandes sont lissés comme
    les linéaires ; les cratères, les boîtes des ponctuelles et les regroupements gardent leur contour."""
    from pipeline.cv.formes import a_lisser
    for classe in ("talus_fosse", "chemin_creux", "parcellaire", "tranchees_et_boyaux",
                   "enclos", "enclos_circulaire", "depression_circulaire_grande"):
        assert a_lisser(classe), classe
    for classe in ("cratere", "charbonniere", "four", "regroupement_crateres", "zone_crateres"):
        assert not a_lisser(classe), classe
