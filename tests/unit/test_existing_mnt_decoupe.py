"""Grands MNT découpés en dalles (2026-12-17), mode « MNT fournis ».

Un MNT au-dessus du seuil, ou des fichiers jointifs qui ne sont pas des dalles de 1 km de la grille, sont traités
en dalles extraites de la mosaïque des MNT fournis avec leur marge (``app.services.decoupe``), puis par le chemin
d'une dalle de 1 km : mêmes noms, mêmes pixels que si l'utilisateur avait fourni les dalles.

GDAL et gdalwarp exigés : sautés dans le venv de développement, joués sous le Python de QGIS
(``python-qgis.bat run_tests.py tests/unit/test_existing_mnt_decoupe.py``).
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

gdal = pytest.importorskip("osgeo.gdal")
if shutil.which("gdalwarp") is None:
    pytest.skip("gdalwarp absent du PATH", allow_module_level=True)

import numpy as np  # noqa: E402

import pipeline.modes.existing_mnt as em  # noqa: E402
from pipeline.coords import extract_xy_from_tile_name, get_raster_bounds  # noqa: E402
from pipeline.ign.products.results import needs_refresh  # noqa: E402
from pipeline.ign.products.rvt_naming import get_rvt_source_and_dest_filenames  # noqa: E402
from pipeline.output_paths import intermediaires_dir  # noqa: E402

PAS = 10.0
NW = (700000.0, 6601000.0)   # coin NW du bloc 2 × 2 km
ND = -9999.0


def _valeur(x, y):
    """Rampe continue : une couture ou un décalage d'un pixel se verrait."""
    return (x - 699000.0) / 10.0 + (y - 6598000.0) / 100.0


def _raster(chemin: Path, x0: float, ymax: float, cote_x: float, cote_y: float, *, pas=PAS, nodata=ND, trou=None):
    from osgeo import osr

    nx, ny = int(round(cote_x / pas)), int(round(cote_y / pas))
    chemin.parent.mkdir(parents=True, exist_ok=True)
    ds = gdal.GetDriverByName("GTiff").Create(str(chemin), nx, ny, 1, gdal.GDT_Float32)
    ds.SetGeoTransform((x0, pas, 0.0, ymax, 0.0, -pas))
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(2154)
    ds.SetProjection(srs.ExportToWkt())
    xs = x0 + pas * (np.arange(nx) + 0.5)
    ys = ymax - pas * (np.arange(ny) + 0.5)
    a = _valeur(xs[None, :], ys[:, None]).astype("float32")
    if trou is not None:        # (x0, y0, x1, y1) mis à « sans donnée »
        a[(ys[:, None] > trou[1]) & (ys[:, None] < trou[3]) & (xs[None, :] > trou[0]) & (xs[None, :] < trou[2])] = nodata
    b = ds.GetRasterBand(1)
    b.WriteArray(a)
    if nodata is not None:
        b.SetNoDataValue(nodata)
    ds = None
    return chemin


def _faux_indices(temp_dir, current_tile_name, products, rvt_params, log, feedback=None):
    """create_visualization_products remplacé : chaque indice = copie du MNT de travail."""
    x, y = extract_xy_from_tile_name(current_tile_name)
    mnt = temp_dir / f"{current_tile_name}_MNT.tif"
    for p, actif in products.items():
        if not actif or p == "MNT":
            continue
        src, _ = get_rvt_source_and_dest_filenames(p, current_tile_name, x, y, rvt_params)
        if needs_refresh(mnt, temp_dir / src):
            shutil.copy(mnt, temp_dir / src)


@pytest.fixture(autouse=True)
def _seuil_bas(monkeypatch):
    """Rasters d'essai à 10 m : un bloc de 2 × 2 km fait 200 × 200 px. Le seuil est abaissé d'autant."""
    monkeypatch.setattr(em.decoupe, "seuil_bloc_px", lambda: 120 * 120)


def _lancer(mnt_dir: Path, out: Path, monkeypatch, journal=None, annonces=None, **plus):
    monkeypatch.setattr(em, "create_visualization_products", _faux_indices)
    lignes = journal if journal is not None else []
    return em.run_existing_mnt(
        existing_mnt_dir=mnt_dir, output_dir=out, products={"MNT": True, "LD": True},
        output_structure={}, output_formats={}, rvt_params={}, log=lignes.append, crs="EPSG:2154",
        decoupe_log=(annonces.append if annonces is not None else None), **plus,
    ), lignes


def _publies(out: Path, produit: str) -> dict:
    return {f.name: f for f in (out / "livrable" / "indices").glob(f"{produit}*/tif/*.tif")}


def _lire(p: Path):
    ds = gdal.Open(str(p))          # la bande ne garde pas son jeu de données vivant
    return ds.GetRasterBand(1).ReadAsArray()


def _dalles(dossier: Path, cote=1000.0):
    n = int(round(2000 / cote))
    return [_raster(dossier / f"d_{i}_{j}.tif", NW[0] + cote * i, NW[1] - cote * j, cote, cote)
            for i in range(n) for j in range(n)]


def test_grand_mnt_publie_les_memes_dalles_que_quatre_dalles(tmp_path, monkeypatch):
    _dalles(tmp_path / "dalles")
    _raster(tmp_path / "grand" / "fusion.tif", NW[0], NW[1], 2000, 2000)
    ref, _ = _lancer(tmp_path / "dalles", tmp_path / "s_ref", monkeypatch)
    annonces = []
    res, journal = _lancer(tmp_path / "grand", tmp_path / "s_grand", monkeypatch, annonces=annonces)
    assert (ref.total, res.total, res.candidates, res.vides, res.decoupes, res.dalles) == (4, 4, 4, 0, 1, 4)
    assert annonces == ["1 fichier de 2 × 2 km traité en 4 dalles de 1 km, celles sans donnée sont sautées."]
    for produit in ("MNT", "LD"):
        a, b = _publies(tmp_path / "s_ref", produit), _publies(tmp_path / "s_grand", produit)
        assert sorted(a) == sorted(b) and len(a) == 4
        for nom in a:
            assert get_raster_bounds(a[nom]) == get_raster_bounds(b[nom])
            assert np.array_equal(_lire(a[nom]), _lire(b[nom]))
    # mêmes fenêtres « dalle + marge » que le chemin des dalles fournies, sous le même nom
    for nom in ("MNT_EXT_0700_6601_MNT.tif", "MNT_EXT_0701_6600_MNT.tif"):
        x, y = intermediaires_dir(tmp_path / "s_ref") / nom, intermediaires_dir(tmp_path / "s_grand") / nom
        assert get_raster_bounds(x) == get_raster_bounds(y) and np.array_equal(_lire(x), _lire(y))
    assert any("4 dalles découpées dans 1 fichier" in m for m in journal)


def test_la_marge_vient_de_la_source_jamais_fabriquee(tmp_path, monkeypatch):
    _raster(tmp_path / "grand" / "fusion.tif", NW[0], NW[1], 2000, 2000)
    out = tmp_path / "s"
    _lancer(tmp_path / "grand", out, monkeypatch)
    ext = intermediaires_dir(out) / "MNT_EXT_0700_6601_MNT.tif"      # coin NW : marge à l'est et au sud seulement
    assert get_raster_bounds(ext) == pytest.approx((700000.0, 6599950.0, 701050.0, 6601000.0))
    a = _lire(ext)
    assert not np.any(a == ND) and not np.any(a == 0)
    assert a[0, 100] == pytest.approx(_valeur(701000.0 + PAS / 2, 6601000.0 - PAS / 2))


def test_quart_vide_saute_sans_echec(tmp_path, monkeypatch):
    _raster(tmp_path / "grand" / "troue.tif", NW[0], NW[1], 2000, 2000,
            trou=(NW[0] + 1000, NW[1] - 1000, NW[0] + 2000, NW[1]))
    annonces = []
    res, journal = _lancer(tmp_path / "grand", tmp_path / "s", monkeypatch, annonces=annonces)
    assert (res.total, res.candidates, res.vides) == (3, 3, 1)
    assert len(_publies(tmp_path / "s", "LD")) == 3 and not [n for n in _publies(tmp_path / "s", "LD") if "0701_6601" in n]
    assert annonces[-1] == "1 dalle sans donnée sautée."
    assert not any("échec" in m for m in journal)


def test_sans_nodata_declare_rien_n_est_saute(tmp_path, monkeypatch):
    _raster(tmp_path / "grand" / "plein.tif", NW[0], NW[1], 2000, 2000, nodata=None)
    res, _ = _lancer(tmp_path / "grand", tmp_path / "s", monkeypatch)
    assert (res.total, res.vides) == (4, 0)


def test_relance_ne_recalcule_rien_puis_source_touchee_re_extrait(tmp_path, monkeypatch):
    src = _raster(tmp_path / "grand" / "fusion.tif", NW[0], NW[1], 2000, 2000)
    out = tmp_path / "s"
    _lancer(tmp_path / "grand", out, monkeypatch)
    ext = intermediaires_dir(out) / "MNT_EXT_0700_6601_MNT.tif"
    avant = ext.stat().st_mtime_ns
    _lancer(tmp_path / "grand", out, monkeypatch)
    assert ext.stat().st_mtime_ns == avant
    plus_tard = ext.stat().st_mtime + 10
    os.utime(src, (plus_tard, plus_tard))
    _lancer(tmp_path / "grand", out, monkeypatch)
    assert ext.stat().st_mtime_ns != avant


@pytest.mark.parametrize("cote", [2000.0, 1000.0], ids=["grand fichier", "dalles fournies"])
def test_relance_ne_refait_ni_rognage_ni_publication_quand_la_marge_depasse_le_halo(tmp_path, monkeypatch, cote):
    """Recette 109.5 (2026-12-28) : ramener l'indice brut au halo de la détection le « rajeunissait » ; plus récent que
    son rogné, il faisait refaire tous les rognages et toutes les publications à chaque relance."""
    monkeypatch.setattr(em, "marge_requise_m", lambda products, rvt_params: 200.0)
    entree = tmp_path / "mnt"
    if cote == 2000.0:
        _raster(entree / "fusion.tif", NW[0], NW[1], 2000, 2000)
    else:
        _dalles(entree)
    out = tmp_path / "s"
    _lancer(entree, out, monkeypatch)
    suivis = [*intermediaires_dir(out).glob("*.tif"), *(out / "livrable" / "indices").rglob("*.tif")]
    assert any("_LD" in p.name and p.parent.name == "tif" for p in suivis)
    for p in suivis:        # tout recule d'une heure, écarts gardés : une réécriture se voit même dans la même seconde
        t = p.stat().st_mtime_ns - 3600 * 10**9
        os.utime(p, ns=(t, t))
    for p in entree.glob("*.tif"):
        os.utime(p, (1_000_000_000, 1_000_000_000))
    avant = {p: p.stat().st_mtime_ns for p in suivis}
    _lancer(entree, out, monkeypatch)
    assert [p.name for p in suivis if p.stat().st_mtime_ns != avant[p]] == []


def test_relance_apres_un_traitement_d_un_bloc_retire_l_ancien(tmp_path, monkeypatch):
    src = _raster(tmp_path / "grand" / "fusion.tif", NW[0], NW[1], 2000, 2000)
    out = tmp_path / "s"
    monkeypatch.setattr(em.decoupe, "seuil_bloc_px", lambda: 10 ** 9)      # comme une version précédente
    _lancer(tmp_path / "grand", out, monkeypatch)
    (bloc,) = _publies(out, "LD")
    assert bloc.endswith("_fusion.tif")
    monkeypatch.setattr(em.decoupe, "seuil_bloc_px", lambda: 120 * 120)
    annonces = []
    _lancer(tmp_path / "grand", out, monkeypatch, annonces=annonces)
    assert len(_publies(out, "LD")) == 4 and bloc not in _publies(out, "LD")
    assert len(_publies(out, "MNT")) == 4
    assert not list(intermediaires_dir(out).glob("*_EXT_fusion_*"))
    assert any("remplacées par les dalles" in a for a in annonces)
    assert src.is_file()                                                  # jamais rien dans le dossier source


def test_cellule_de_bord_partielle_non_completee(tmp_path, monkeypatch):
    # 1,5 km décalé de 250 m : quatre dalles de 750 m, chacune à son emprise réelle
    _raster(tmp_path / "grand" / "decale.tif", NW[0] + 250, NW[1] - 250, 1500, 1500)
    out = tmp_path / "s"
    res, _ = _lancer(tmp_path / "grand", out, monkeypatch)
    assert res.total == 4
    pub = _publies(out, "LD")
    (no,) = [p for n, p in pub.items() if "0700_6601" in n]
    assert get_raster_bounds(no) == pytest.approx((700250.0, 6600000.0, 701000.0, 6600750.0))
    for p in pub.values():
        a = _lire(p)
        assert a.shape == (75, 75) and not np.any(a == ND)


def test_grille_au_demi_pixel_les_pixels_sont_recopies(tmp_path, monkeypatch):
    # bords à km + 5 m (un demi-pixel de 10 m) : les dalles restent sur la grille de la source, rien n'est
    # rééchantillonné
    src = _raster(tmp_path / "grand" / "demi.tif", NW[0] + PAS / 2, NW[1] + PAS / 2, 2000, 2000)
    out = tmp_path / "s"
    res, _ = _lancer(tmp_path / "grand", out, monkeypatch)
    assert res.total == 4
    source = _lire(src)
    (no,) = [p for n, p in _publies(out, "LD").items() if "0700_6601" in n]
    assert get_raster_bounds(no) == pytest.approx((700005.0, 6600005.0, 701005.0, 6601005.0))
    assert np.array_equal(_lire(no), source[:100, :100])


def test_dalles_de_500_m_donnent_les_dalles_du_kilometre_sans_couture(tmp_path, monkeypatch):
    _dalles(tmp_path / "dalles")
    _dalles(tmp_path / "d500", cote=500.0)
    _lancer(tmp_path / "dalles", tmp_path / "s_ref", monkeypatch)
    res, journal = _lancer(tmp_path / "d500", tmp_path / "s_500", monkeypatch)
    assert (res.total, res.decoupes, res.dalles) == (4, 16, 4)
    a, b = _publies(tmp_path / "s_ref", "LD"), _publies(tmp_path / "s_500", "LD")
    assert sorted(a) == sorted(b)
    for nom in a:
        assert np.array_equal(_lire(a[nom]), _lire(b[nom]))
    # l'intermédiaire d'une dalle porte la marge prise dans ses voisines de 500 m : la rampe continue
    ext = _lire(intermediaires_dir(tmp_path / "s_500") / "MNT_EXT_0700_6601_MNT.tif")
    assert ext.shape == (105, 105) and np.allclose(np.diff(ext[0, :]), 1.0, atol=1e-3)


def test_sous_dalles_en_resolution_fine(tmp_path, monkeypatch):
    # côté maximal abaissé à 50 px : à 10 m, des dalles de 500 m, quatre par kilomètre, nommées par leur rang
    monkeypatch.setattr(em.decoupe, "COTE_MAX_PX", 50)
    src = _raster(tmp_path / "grand" / "fin.tif", NW[0], NW[1], 2000, 2000)
    out = tmp_path / "s"
    res, _ = _lancer(tmp_path / "grand", out, monkeypatch)
    assert res.total == 16
    pub = _publies(out, "LD")
    assert len(pub) == 16 and len([n for n in pub if "0700_6601" in n]) == 4
    assert all(n[:-4].rsplit("_", 1)[-1] in {"c0l0", "c0l1", "c1l0", "c1l1"} for n in pub)
    mosaique = gdal.BuildVRT("", [str(p) for p in pub.values()])
    assert (mosaique.RasterXSize, mosaique.RasterYSize) == (200, 200)
    assert np.array_equal(mosaique.GetRasterBand(1).ReadAsArray(), _lire(src))


def test_annulation_entre_deux_dalles(tmp_path, monkeypatch):
    from pipeline.cancellation import PipelineCancelled

    _raster(tmp_path / "grand" / "fusion.tif", NW[0], NW[1], 2000, 2000)
    out = tmp_path / "s"
    vus = {"n": 0}

    def progression(i, n, nom):
        vus["n"] = i

    try:
        _lancer(tmp_path / "grand", out, monkeypatch, mnt_progress=progression, cancel_check=lambda: vus["n"] >= 2)
    except PipelineCancelled:
        pass
    assert 1 <= len(_publies(out, "LD")) <= 2
    for tif in intermediaires_dir(out).glob("MNT_EXT_*_MNT.tif"):       # jamais d'extraction sans son sidecar
        assert tif.with_suffix(".inputs.json").is_file()


# ------------------------------------------------------------------ mosaïque virtuelle (.vrt) fournie
def _vrt(chemin: Path, fichiers):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    ds = gdal.BuildVRT(str(chemin), [str(f) for f in fichiers])
    ds = None  # noqa: F841 — fermeture = écriture
    return chemin


def test_vrt_de_dalles_rangees_ailleurs_traite_comme_le_grand_mnt(tmp_path, monkeypatch):
    dalles = _dalles(tmp_path / "dalles")
    _vrt(tmp_path / "src" / "departement.vrt", dalles)
    ref, _ = _lancer(tmp_path / "dalles", tmp_path / "s_ref", monkeypatch)
    res, _ = _lancer(tmp_path / "src", tmp_path / "s_vrt", monkeypatch)
    assert (res.total, res.decoupes, res.dalles, res.vides) == (4, 1, 4, 0)
    for produit in ("MNT", "LD"):
        a, b = _publies(tmp_path / "s_ref", produit), _publies(tmp_path / "s_vrt", produit)
        assert sorted(a) == sorted(b) and len(a) == 4
        for nom in a:
            assert np.array_equal(_lire(a[nom]), _lire(b[nom]))


def test_vrt_a_trou_la_dalle_absente_est_sautee(tmp_path, monkeypatch):
    dalles = _dalles(tmp_path / "dalles")
    _vrt(tmp_path / "src" / "trois.vrt", dalles[:3])
    res, _ = _lancer(tmp_path / "src", tmp_path / "s", monkeypatch)
    assert (res.dalles, res.vides, res.total) == (4, 1, 3)
    assert len(_publies(tmp_path / "s", "MNT")) == 3


def test_vrt_pose_a_cote_de_ses_dalles_n_est_pas_lu_deux_fois(tmp_path, monkeypatch):
    from pipeline.ingest_plan import EXTENSIONS_MNT, fichiers_raster

    dalles = _dalles(tmp_path / "src")
    _vrt(tmp_path / "src" / "index_MNT.vrt", dalles)
    assert [p.name for p in fichiers_raster(tmp_path / "src", EXTENSIONS_MNT)] == sorted(d.name for d in dalles)
    res, _ = _lancer(tmp_path / "src", tmp_path / "s", monkeypatch)
    assert (res.candidates, res.total, res.decoupes) == (4, 4, 0)
    assert len(_publies(tmp_path / "s", "MNT")) == 4


def test_petit_vrt_isole_traite_seul(tmp_path, monkeypatch):
    site = _raster(tmp_path / "ailleurs" / "site.tif", NW[0] + 100, NW[1] - 100, 300, 300)
    _vrt(tmp_path / "src" / "site.vrt", [site])
    res, _ = _lancer(tmp_path / "src", tmp_path / "s", monkeypatch)
    assert (res.total, res.decoupes) == (1, 0)
    (publie,) = _publies(tmp_path / "s", "MNT").values()
    assert np.array_equal(_lire(publie), _lire(site))
