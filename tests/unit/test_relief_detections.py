"""Relief, forme et dimension des détections (``app/services/relief_detections``, 2026-12-12).

Reliefs synthétiques dont la réponse est connue : la mesure doit la retrouver, se taire quand le relief ne
sort pas du bruit, et ne jamais inventer (emprise trop petite, sans donnée). Module pur : ni QGIS ni GDAL."""
from __future__ import annotations

import ast
import sqlite3
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import LineString, Point, box

from app.services import relief_detections as rd

SRC = Path(__file__).resolve().parents[2] / "src"


def _terrain(resolution=0.5, cote_m=120.0, pente=0.10, bruit=0.0, graine=1):
    """Plan incliné de ``pente`` (vers l'est), bruit gaussien ; rend ``(z, X, Y, raster)``."""
    n = int(cote_m / resolution)
    x = (np.arange(n) + 0.5) * resolution
    y = cote_m - (np.arange(n) + 0.5) * resolution
    X, Y = np.meshgrid(x, y)
    z = 100 + pente * X + 0.03 * Y
    if bruit:
        z = z + np.random.default_rng(graine).normal(0, bruit, z.shape)
    return z, X, Y


def _raster(z, resolution, cote_m=120.0):
    return rd.Raster.depuis_tableau(z, 0.0, cote_m, resolution)


def _calotte(X, Y, cx, cy, rayon, hauteur):
    d2 = ((X - cx) ** 2 + (Y - cy) ** 2) / rayon ** 2
    return np.where(d2 < 1, hauteur * (1 - d2), 0.0)


def _mesure(z, resolution, emprise, lineaire=False, axe=None, densite=None):
    return rd.mesurer(emprise, lineaire, _raster(z, resolution), densite, (lambda g: axe) if axe is not None else None)


# ── Structures compactes ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("resolution", [0.5, 1.0])
def test_calotte_d_un_metre_sur_une_pente(resolution):
    z, X, Y = _terrain(resolution)
    emprise = Point(60, 60).buffer(8)
    m = _mesure(z + _calotte(X, Y, 60, 60, 8, 1.0), resolution, emprise)
    assert 0.90 <= m.relief_m <= 1.00 and m.forme == "bosse"
    assert m.diametre_m == pytest.approx(16.0, abs=0.1) and m.largeur_m is None
    c = _mesure(z - _calotte(X, Y, 60, 60, 8, 1.0), resolution, emprise)
    assert -1.00 <= c.relief_m <= -0.90 and c.forme == "creux"


def test_terrain_bruite_sans_structure_reste_sans_forme():
    z, _X, _Y = _terrain(bruit=0.05)
    m = _mesure(z, 0.5, Point(60, 60).buffer(8))
    assert m.forme is None                                     # le relief ne sort pas du bruit : on se tait
    assert m.relief_m is not None and abs(m.relief_m) < 0.15   # … mais la mesure est écrite
    assert m.relief_bruit_m == pytest.approx(0.05, abs=0.015)


def test_enclos_talus_annulaire_interieur_plat():
    """Le cas que « cœur contre anneau » ratait : le cœur de l'enclos est au niveau du terrain."""
    z, X, Y = _terrain()
    d = np.hypot(X - 60, Y - 60)
    talus = np.where((d > 9) & (d < 12), 0.4 * np.sin(np.pi * (d - 9) / 3), 0.0)
    m = _mesure(z + talus, 0.5, Point(60, 60).buffer(12))
    assert m.forme == "bosse" and 0.30 <= m.relief_m <= 0.40


def test_cratere_avec_bourrelet():
    z, X, Y = _terrain()
    d = np.hypot(X - 60, Y - 60)
    forme = np.where(d < 5, -0.8 * (1 - (d / 5) ** 2), 0.0) + np.where((d >= 5) & (d < 8), 0.35 * np.sin(np.pi * (d - 5) / 3), 0.0)
    m = _mesure(z + forme, 0.5, Point(60, 60).buffer(8))
    assert m.forme == "bosse et creux" and m.relief_m < -0.5    # le plus fort des deux écarts, signé


def test_emprise_minuscule_et_sans_donnee():
    z, X, Y = _terrain()
    zb = z + _calotte(X, Y, 60, 60, 1.0, 0.5)
    assert _mesure(zb, 0.5, box(59.6, 59.6, 60.6, 60.4)).relief_m is not None       # 3 cellules : élargie, mesurée
    une = _mesure(zb, 0.5, box(60.05, 60.05, 60.45, 60.45))                         # une cellule : rien
    assert une.relief_m is None and une.forme is None and une.diametre_m is not None
    troue = z.copy()
    troue[(X > 62) | (Y > 62)] = np.nan                                             # plus de la moitié de l'anneau sans donnée
    assert _mesure(troue, 0.5, Point(60, 60).buffer(1.5)).relief_m is None
    trou_dedans = z.copy()
    trou_dedans[(np.abs(X - 60) < 3) & (np.abs(Y - 60) < 3)] = np.nan               # plus de 20 % de l'emprise
    assert _mesure(trou_dedans, 0.5, Point(60, 60).buffer(5)).relief_m is None


def test_emprise_au_bord_du_raster_sans_exception():
    z, X, Y = _terrain()
    m = _mesure(z + _calotte(X, Y, 3, 60, 4, 0.6), 0.5, Point(3, 60).buffer(4))     # anneau tronqué à l'ouest
    assert m.relief_m is None or m.forme in (None, "bosse")
    dehors = _mesure(z, 0.5, Point(-50, 60).buffer(4))
    assert dehors.relief_m is None and dehors.diametre_m == pytest.approx(8.0, abs=0.1)


def test_geometrie_vide():
    assert rd.mesurer(None, False, _raster(_terrain()[0], 0.5)) == rd.Mesure()


# ── Structures linéaires ─────────────────────────────────────────────────────────────────────────────

def _ruban(hauteur_ouest, hauteur_est=None, largeur=4.0):
    """Talus (ou fossé) nord-sud de x = 58 à 62, de y = 20 à 100 ; hauteur différente au nord si donnée."""
    z, X, Y = _terrain()
    profil = np.where(np.abs(X - 60) < largeur / 2, np.cos(np.pi * (X - 60) / largeur), 0.0)
    h = np.where(Y < 60, hauteur_ouest, hauteur_ouest if hauteur_est is None else hauteur_est)
    z = z + np.where((Y > 20) & (Y < 100), h * profil, 0.0)
    return z, box(58, 20, 62, 100), LineString([(60, 20), (60, 100)])


def test_talus_et_fosse_rectilignes():
    z, emprise, axe = _ruban(0.3)
    m = _mesure(z, 0.5, emprise, True, axe)
    assert m.forme == "bosse" and 0.25 <= m.relief_m <= 0.31
    assert m.largeur_m == pytest.approx(4.0, abs=0.5) and m.diametre_m is None
    z, emprise, axe = _ruban(-0.3)
    f = _mesure(z, 0.5, emprise, True, axe)
    assert f.forme == "creux" and -0.31 <= f.relief_m <= -0.25


def test_moitie_talus_moitie_fosse_sans_forme():
    z, emprise, axe = _ruban(0.3, -0.3)
    m = _mesure(z, 0.5, emprise, True, axe)
    assert m.forme is None and m.relief_m is not None


def test_axe_trop_court_tout_vide():
    z, _e, _a = _ruban(0.3)
    m = _mesure(z, 0.5, box(58, 56, 62, 64), True, LineString([(60, 56), (60, 64)]))   # une seule coupe possible
    assert m == rd.Mesure()


def test_lineaire_qui_touche_du_sans_donnee():
    z, emprise, axe = _ruban(0.3)
    z[:, :] = np.where(np.arange(z.shape[1])[None, :] > 140, np.nan, z)                # l'est sans donnée, à 10 m de l'axe
    assert _mesure(z, 0.5, emprise, True, axe) == rd.Mesure()


# ── Qualité ──────────────────────────────────────────────────────────────────────────────────────────

def test_sol_mesure_part_des_cellules_avec_un_point_sol():
    densite = np.ones((120, 120))
    densite[:, 60:] = 0                                                                # l'est sans point sol
    raster = rd.Raster.depuis_tableau(densite, 0.0, 120.0, 1.0)
    z, _X, _Y = _terrain()
    assert rd.mesurer(Point(60, 60).buffer(8), False, _raster(z, 0.5), raster).sol_mesure_pct == 50
    assert rd.mesurer(Point(30, 60).buffer(8), False, _raster(z, 0.5), raster).sol_mesure_pct == 100
    assert rd.mesurer(Point(30.4, 60.4).buffer(0.2), False, _raster(z, 0.5), raster).sol_mesure_pct == 100   # sous la cellule
    assert rd.mesurer(Point(500, 60).buffer(8), False, _raster(z, 0.5), raster).sol_mesure_pct is None      # hors Densité


# ── Tracés des coupes ────────────────────────────────────────────────────────────────────────────────

def test_coupes_d_une_compacte_deux_axes_par_le_centre():
    coupes = rd.coupes_d_une_emprise(box(100.2, 200.2, 130.2, 210.2), 0.5)
    assert len(coupes) == 2
    (a, b), (c, d) = coupes
    assert LineString([a, b]).length == pytest.approx(50.0) and LineString([c, d]).length == pytest.approx(30.0)
    for p, q in coupes:
        assert ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2) == pytest.approx((115.2, 205.2))


def test_coupes_d_un_lineaire_en_travers_de_l_axe():
    axe = LineString([(0, 0.3), (100, 0.3)])
    coupes = rd.coupes_d_une_emprise(box(0, -1.7, 100, 2.3), 0.5, axe=axe)
    assert [round((p[0] + q[0]) / 2) for p, q in coupes] == [25, 50, 75]
    assert all(abs(p[0] - q[0]) < 1 and LineString([p, q]).length >= 30 for p, q in coupes)


def test_trait_sur_une_limite_de_pixel_decale_d_un_quart():
    assert rd.hors_limite_de_pixel(((0, 10.5), (40, 10.5)), 0.5) == ((0, 10.625), (40, 10.625))
    assert rd.hors_limite_de_pixel(((7.0, 0), (7.0, 40)), 0.5) == ((7.125, 0), (7.125, 40))
    assert rd.hors_limite_de_pixel(((0, 10.3), (40, 10.3)), 0.5) == ((0, 10.3), (40, 10.3))      # pas sur une limite
    assert rd.hors_limite_de_pixel(((0, 10.5), (40, 12.0)), 0.5) == ((0, 10.5), (40, 12.0))      # oblique
    assert rd.hors_limite_de_pixel(((0, 10.75), (40, 10.75)), 0.5, (0.25, 0.25)) == ((0, 10.875), (40, 10.875))


# ── Écriture dans les GeoPackages ────────────────────────────────────────────────────────────────────

def _gpkg(det_dir: Path, slug: str, couche: str, geoms, extra=None):
    import geopandas as gpd

    dossier = det_dir / slug
    dossier.mkdir(parents=True, exist_ok=True)
    gdf = gpd.GeoDataFrame({"fiabilite": ["probable"] * len(geoms), **(extra or {})}, geometry=list(geoms), crs="EPSG:2154")
    gdf.to_file(dossier / f"{slug}.gpkg", layer=couche, driver="GPKG", engine="pyogrio")
    return dossier / f"{slug}.gpkg"


def _table(gpkg, couche):
    with sqlite3.connect(gpkg) as con:
        colonnes = [r[1] for r in con.execute(f'PRAGMA table_info("{couche}")')]
        return colonnes, [dict(zip(colonnes, ligne)) for ligne in con.execute(f'SELECT * FROM "{couche}" ORDER BY fid')]


def test_ecriture_colonnes_valeurs_et_idempotence(tmp_path):
    z, X, Y = _terrain()
    z = z + _calotte(X, Y, 40, 60, 8, 1.0)
    zt, emprise_talus, _axe = _ruban(0.3)
    z = z + (zt - _terrain()[0])
    det = tmp_path / "detections"
    tumulus = _gpkg(det, "tumulus", "Tumulus", [Point(40, 60).buffer(8), Point(90, 30).buffer(6)])
    talus = _gpkg(det, "talus_et_fosses", "Talus et fossés", [emprise_talus])
    zones = _gpkg(det, "regroupement", "Zones", [box(0, 0, 50, 50)], {"nb_detect": [12]})
    avant, _ = _table(tumulus, "Tumulus")

    bilan = rd.ecrire(det, _raster(z, 0.5))
    assert (bilan.mesurees, bilan.non_mesurables, bilan.couches, bilan.qualite) == (3, 0, 2, False)
    assert bilan.phrase == "Relief mesuré : 3 détections"
    colonnes, lignes = _table(tumulus, "Tumulus")
    assert colonnes == avant + ["relief_m", "forme", "relief_bruit_m", "diametre_m"]            # pas de largeur, pas de qualité
    assert lignes[0]["forme"] == "bosse" and 0.9 <= lignes[0]["relief_m"] <= 1.0 and lignes[0]["fiabilite"] == "probable"
    assert lignes[1]["forme"] is None and lignes[1]["diametre_m"] == pytest.approx(12.0, abs=0.1)
    colonnes_t, lignes_t = _table(talus, "Talus et fossés")
    assert "largeur_m" in colonnes_t and "diametre_m" not in colonnes_t and lignes_t[0]["forme"] == "bosse"
    assert "relief_m" not in _table(zones, "Zones")[0]                                           # regroupement laissé

    assert rd.ecrire(det, _raster(z, 0.5)).mesurees == 3                                         # seconde passe
    assert _table(tumulus, "Tumulus") == (colonnes, lignes)
    import geopandas as gpd

    relu = gpd.read_file(tumulus, layer="Tumulus")                                               # toujours lisible par OGR
    assert len(relu) == 2 and relu.geometry.notna().all()


def test_sans_mnt_aucune_colonne(tmp_path):
    det = tmp_path / "detections"
    gpkg = _gpkg(det, "tumulus", "Tumulus", [Point(40, 60).buffer(8)])
    bilan = rd.ecrire(det, None)
    assert bilan.motif and bilan.en_dict()["mesurees"] == 0 and "relief_m" not in _table(gpkg, "Tumulus")[0]


def test_qualite_ecrite_avec_la_densite(tmp_path):
    det = tmp_path / "detections"
    gpkg = _gpkg(det, "tumulus", "Tumulus", [Point(60, 60).buffer(8)])
    densite = np.ones((120, 120))
    densite[:, 60:] = 0
    bilan = rd.ecrire(det, _raster(_terrain()[0], 0.5), rd.Raster.depuis_tableau(densite, 0.0, 120.0, 1.0))
    assert bilan.qualite and _table(gpkg, "Tumulus")[1][0]["sol_mesure_pct"] == 50


def test_annulation_n_ecrit_rien(tmp_path):
    det = tmp_path / "detections"
    gpkg = _gpkg(det, "tumulus", "Tumulus", [Point(60, 60).buffer(8)])
    rd.ecrire(det, _raster(_terrain()[0], 0.5), annule=lambda: True)
    assert "relief_m" not in _table(gpkg, "Tumulus")[0]


def test_axes_et_centres_heritent_des_mesures(tmp_path):
    from app.services import axes_centres

    z, X, Y = _terrain()
    det = tmp_path / "detections"
    _gpkg(det, "tumulus", "Tumulus", [Point(40, 60).buffer(8)])
    rd.ecrire(det, _raster(z + _calotte(X, Y, 40, 60, 8, 1.0), 0.5))
    assert axes_centres.ecrire(det) == 1
    _c, lignes = _table(det / "tumulus" / "_axes_centres" / "tumulus.gpkg", "Tumulus · centres")
    assert lignes[0]["forme"] == "bosse" and lignes[0]["relief_m"] > 0.9


# ── Phrase et contrat du module ──────────────────────────────────────────────────────────────────────

def test_morceaux_de_titre():
    assert rd.formate({"relief_m": 0.71, "forme": "bosse", "diametre_m": 15.2, "sol_mesure_pct": 100}) == [
        "relief +0,71 m", "bosse", "diamètre 15 m", "sol mesuré 100 %"]
    assert rd.formate({"relief_m": -0.3, "forme": None, "largeur_m": 4.5}) == ["relief −0,30 m", "largeur 4,5 m"]
    assert rd.formate({"relief_m": None, "forme": ""}) == [] and rd.formate({}) == []


def test_module_pur_et_hors_du_binaire_de_detection():
    """Importable sans QGIS ni GDAL ; rien sous ``pipeline/cv`` : le binaire de détection n'est pas à recompiler."""
    arbre = ast.parse((SRC / "app" / "services" / "relief_detections.py").read_text(encoding="utf-8"))
    haut = [n for n in arbre.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    noms = {a.name.split(".")[0] for n in haut if isinstance(n, ast.Import) for a in n.names} | {
        (n.module or "").split(".")[0] for n in haut if isinstance(n, ast.ImportFrom)}
    assert noms <= {"__future__", "math", "dataclasses", "pathlib", "typing"}
    assert not (SRC / "pipeline" / "cv" / "relief_detections.py").exists()
