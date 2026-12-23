"""Le terrain trouvé par l'emprise, et la géométrie de coupe d'un objet quelconque (2026-12-19)."""
from __future__ import annotations

import json

import pytest

shapely = pytest.importorskip("shapely")
from shapely.geometry import LineString, MultiPoint, Point, Polygon, box  # noqa: E402

from app.services import coupe_sources as cs  # noqa: E402

ANCIEN = cs.Terrain("a", "Analyse de mars", (0, 0, 1000, 1000), date=10.0, dossier="D:/a")
RECENT = cs.Terrain("b", "Analyse de juin", (500, 0, 1500, 1000), date=20.0, dossier="D:/b")
LOINTAIN = cs.Terrain("c", "Autre secteur", (9000, 9000, 9500, 9500), date=30.0)


def _bornes(b):
    return lambda _crs: b


def test_le_plus_recent_qui_couvre_tout_l_objet():
    assert cs.choisir([ANCIEN, RECENT, LOINTAIN], _bornes((600, 100, 700, 200))) == (RECENT, True)
    assert cs.choisir([ANCIEN, RECENT, LOINTAIN], _bornes((100, 100, 200, 200))) == (ANCIEN, True)


def test_un_terrain_complet_passe_avant_un_plus_recent_partiel():
    assert cs.choisir([ANCIEN, RECENT], _bornes((400, 100, 600, 200))) == (ANCIEN, True)


def test_a_defaut_un_terrain_partiel_et_c_est_dit():
    assert cs.choisir([RECENT], _bornes((400, 100, 600, 200))) == (RECENT, False)
    assert cs.choisir([ANCIEN, RECENT], _bornes((5000, 5000, 5100, 5100))) == (None, False)


def test_le_terrain_impose_gagne_s_il_touche_l_objet():
    assert cs.choisir([ANCIEN, RECENT], _bornes((600, 100, 700, 200)), impose="a") == (ANCIEN, True)
    assert cs.choisir([ANCIEN, RECENT], _bornes((1200, 100, 1300, 200)), impose="a") == (RECENT, True)


def test_un_crs_inconvertible_ecarte_le_terrain():
    assert cs.choisir([ANCIEN], lambda _crs: None) == (None, False)


def test_dossier_de_sortie_de_toute_couche_du_livrable():
    assert str(cs.dossier_de_sortie("D:/x/run/livrable/indices/MNT/tif/index_MNT.vrt")).replace("\\", "/") == "D:/x/run"
    assert str(cs.dossier_de_sortie("D:/x/run/livrable/detections/tumulus/t.gpkg|layername=t")).replace("\\", "/") == "D:/x/run"
    assert cs.dossier_de_sortie("C:/sig/sites.gpkg|layername=sites") is None
    assert len(cs.dossiers_des_traitements(["D:/r/livrable/a.gpkg", "d:/R/livrable/b.vrt", "C:/sig/s.shp"])) == 1


def test_trace_du_traitement(tmp_path):
    assert cs.trace_du_traitement(tmp_path) == (cs.CRS_PAR_DEFAUT, 0.0)
    (tmp_path / "livrable").mkdir()
    (tmp_path / "livrable" / "traitement.json").write_text(json.dumps({"crs": "EPSG:25832"}), encoding="utf-8")
    crs, date = cs.trace_du_traitement(tmp_path)
    assert crs == "EPSG:25832" and date > 0


def test_un_point_devient_un_disque():
    emprise, axe, lineaire = cs.geometrie_de_coupe(Point(10, 10), rayon=5.0)
    assert axe is None and not lineaire and emprise.area == pytest.approx(78.5, rel=0.02)
    assert cs.geometrie_de_coupe(MultiPoint([(0, 0), (50, 50)]))[0].centroid.x == pytest.approx(0.0, abs=1e-6)


def test_une_ligne_devient_un_ruban_dont_elle_est_l_axe():
    ligne = LineString([(0, 0), (100, 0)])
    emprise, axe, lineaire = cs.geometrie_de_coupe(ligne, largeur=2.0)
    assert lineaire and axe is ligne and emprise.area == pytest.approx(200.0)


def test_un_polygone_trapu_reste_compact_un_polygone_allonge_se_coupe_en_travers():
    assert cs.geometrie_de_coupe(box(0, 0, 20, 12))[1:] == (None, False)
    emprise, axe, lineaire = cs.geometrie_de_coupe(box(0, 0, 100, 4))
    assert lineaire and axe.length == pytest.approx(100.0) and list(axe.coords)[0][1] == pytest.approx(2.0)


def test_une_geometrie_vide_n_a_pas_de_coupe():
    assert cs.geometrie_de_coupe(Polygon()) == (None, None, False)
    assert cs.geometrie_de_coupe(None) == (None, None, False)


def test_chemin_des_coupes_gardees_hors_des_detections(tmp_path):
    mesures = cs.chemin_des_mesures(tmp_path)
    assert mesures.parent.parent.name == "livrable" and "detections" not in mesures.parts
    assert cs.est_une_coupe_gardee(f"{mesures}|layername=coupes")
    assert not cs.est_une_coupe_gardee(str(tmp_path / "livrable" / "detections" / "t" / "t.gpkg"))


def test_plus_d_ajout_de_structure():
    """Retiré à la demande de l'utilisateur (2026-12-19) : le panneau coupe et mesure, il ne crée pas de structure."""
    assert not hasattr(cs, "chemin_des_ajouts") and not hasattr(cs, "CHAMPS_AJOUTS")


def test_nom_d_un_objet():
    from src.app.services import coupe_sources as cs

    assert cs.nom_d_objet("  grand tertre ", 1) == "grand tertre"
    assert cs.nom_d_objet(None, 1) == cs.nom_d_objet("NULL", 1) == cs.nom_d_objet("", 1) == ""
    assert cs.nom_d_objet(7, 7) == "" and cs.nom_d_objet("37", 7) == "37"        # l'identifiant ne se répète pas
    assert cs.nom_d_objet("x" * 90, 1) == "x" * 39 + "…"
    assert " n° " not in cs.nom_d_objet("Fosse n° 3", 1)      # « n° » sépare la couche de l'objet dans la comparaison
