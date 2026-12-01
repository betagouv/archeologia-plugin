"""Axes des linéaires et centres des ponctuelles (demande du 2026-12-01).

Certains utilisateurs veulent, en plus des polygones, une ligne simple qui passe par le centre des
linéaires, et un point au centre des détections ponctuelles (charbonnières, fours, enclos…).
"""
import math

import pytest

pytest.importorskip("shapely")
from shapely.geometry import LineString, Point, Polygon  # noqa: E402

from pipeline.cv.formes import axe, centre  # noqa: E402


def test_axe_d_un_ruban_droit_passe_par_le_milieu():
    ruban = Polygon([(0, 0), (100, 0), (100, 6), (0, 6)])
    ligne = axe(ruban)
    assert isinstance(ligne, LineString)
    assert ligne.length > 85                                   # presque toute la longueur
    assert all(abs(y - 3) < 0.6 for _x, y in ligne.coords)     # au milieu de la largeur
    assert ligne.within(ruban.buffer(0.01))


def test_axe_d_un_ruban_courbe_reste_dedans_et_suit_la_courbe():
    arc = LineString([(50 * math.cos(t / 20), 50 * math.sin(t / 20)) for t in range(0, 32)])
    ruban = arc.buffer(3, cap_style="flat")
    ligne = axe(ruban)
    assert ligne.within(ruban.buffer(0.01))
    assert ligne.length > 0.85 * arc.length
    assert ligne.hausdorff_distance(arc) < 4


def test_axe_d_une_forme_trapue_reste_une_ligne():
    assert isinstance(axe(Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])), LineString)


def test_centre_d_un_enclos_en_anneau_au_milieu_de_l_anneau():
    anneau = Point(0, 0).buffer(20).difference(Point(0, 0).buffer(15))
    c = centre(anneau)
    assert isinstance(c, Point) and c.distance(Point(0, 0)) < 0.5


def test_un_reseau_ramifie_garde_ses_branches():
    """Parcellaire en T (vu sur Fénétrange) : le plus long chemin perdait les embranchements."""
    from shapely.geometry import MultiLineString
    from shapely.ops import unary_union

    t = unary_union([Polygon([(0, 0), (100, 0), (100, 6), (0, 6)]), Polygon([(47, 6), (53, 6), (53, 60), (47, 60)])])
    ligne = axe(t)
    assert isinstance(ligne, (LineString, MultiLineString))
    assert ligne.length > 85 + 45                                  # le tronc ET la branche
    assert ligne.intersects(Polygon([(47, 40), (53, 40), (53, 50), (47, 50)]))   # la branche est là
    assert ligne.within(t.buffer(0.01))


# --- Écriture (finalisation) et correspondance avec la couche source ----------------------------------------
def test_source_du_derive(tmp_path):
    from app.services import axes_centres as ac

    g = tmp_path / "parcellaire" / "parcellaire.gpkg"
    d = tmp_path / "parcellaire" / ac.DOSSIER / "parcellaire.gpkg"
    assert ac.source_du_derive(d, "Parcellaire · axes") == (g, "Parcellaire", True)
    assert ac.source_du_derive(g, "Parcellaire") == (g, "Parcellaire", False)
    assert ac.nom_derive("Charbonnières", ac.SORTE_CENTRES) == "Charbonnières · centres"


def test_ecrire_axes_et_centres_sans_toucher_aux_couches_comptees(tmp_path):
    gpd = pytest.importorskip("geopandas")
    from app.services import axes_centres as ac
    from app.services.contexte_gpkg import couches_de_detections

    det = tmp_path / "detections"
    attrs = {"fiabilite": ["Probable"], "confidence": [0.8], "contexte_moderne": [""]}
    parc = det / "parcellaire" / "parcellaire.gpkg"
    parc.parent.mkdir(parents=True)
    gpd.GeoDataFrame(attrs, geometry=[Polygon([(0, 0), (100, 0), (100, 6), (0, 6)])], crs="EPSG:2154").to_file(
        parc, layer="Parcellaire", driver="GPKG")
    charb = det / "charbonnieres" / "charbonnieres.gpkg"
    charb.parent.mkdir(parents=True)
    gpd.GeoDataFrame(attrs, geometry=[Point(500, 500).buffer(5)], crs="EPSG:2154").to_file(
        charb, layer="Charbonnières", driver="GPKG")

    assert ac.ecrire(det) == 2
    axes = gpd.read_file(det / "parcellaire" / ac.DOSSIER / "parcellaire.gpkg", layer="Parcellaire · axes")
    centres = gpd.read_file(det / "charbonnieres" / ac.DOSSIER / "charbonnieres.gpkg", layer="Charbonnières · centres")
    assert axes.geom_type.iloc[0] == "LineString" and centres.geom_type.iloc[0] == "Point"
    assert axes["fiabilite"].iloc[0] == "Probable" and "confidence" in centres.columns   # attributs repris
    assert centres.geometry.iloc[0].distance(Point(500, 500)) < 0.01
    # Les couches comptées (bilan, contexte, verdicts) ne voient pas les dérivées.
    assert {c for _g, c in couches_de_detections(det)} == {"Parcellaire", "Charbonnières"}
    # Une seconde écriture remplace, sans doublon.
    assert ac.ecrire(det) == 2
    assert len(gpd.read_file(det / "parcellaire" / ac.DOSSIER / "parcellaire.gpkg", layer="Parcellaire · axes")) == 1


def test_axe_d_un_coude_ne_coupe_pas_le_virage():
    """Vu au rendu hors écran (2026-12-01) : l'arrondi sur de longs segments faisait sortir l'axe au coude."""
    coude = LineString([(0, 0), (120, 40), (200, 150)]).buffer(3, join_style="mitre")
    assert axe(coude).within(coude)
