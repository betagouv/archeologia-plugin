"""Détection par dalle des grands indices (2026-12-17), mode « indices fournis » et détection après calcul.

Un indice au-dessus du seuil, ou des fichiers jointifs qui ne sont pas des dalles de 1 km de la grille, ne donnent
plus une image de détection par fichier (image entière en mémoire, objets coupés aux joints) mais une image par
dalle de 1 km, prise dans la mosaïque des fichiers avec le halo. La publication des TIF reste par fichier.

GDAL exigé : sauté dans le venv de développement, joué sous le Python de QGIS.
"""
from __future__ import annotations

from pathlib import Path

import pytest

gdal = pytest.importorskip("osgeo.gdal")
pytest.importorskip("shapely")  # pipeline.cv.__init__

import numpy as np  # noqa: E402

import pipeline.cv.runner as cv_runner  # noqa: E402
import pipeline.modes.existing_rvt as er  # noqa: E402
from pipeline.coords import get_raster_bounds  # noqa: E402

PAS = 10.0
NW = (700000.0, 6601000.0)


def _indice(chemin: Path, x0: float, ymax: float, cote: float, *, bandes=1, trou=None):
    from osgeo import osr

    n = int(round(cote / PAS))
    chemin.parent.mkdir(parents=True, exist_ok=True)
    ds = gdal.GetDriverByName("GTiff").Create(str(chemin), n, n, bandes, gdal.GDT_Byte)
    ds.SetGeoTransform((x0, PAS, 0.0, ymax, 0.0, -PAS))
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(2154)
    ds.SetProjection(srs.ExportToWkt())
    xs = x0 + PAS * (np.arange(n) + 0.5)
    ys = ymax - PAS * (np.arange(n) + 0.5)
    a = (1 + ((xs[None, :] - NW[0]) / PAS + (NW[1] - ys[:, None]) / PAS) % 200).astype("uint8")
    for k in range(bandes):
        b = ds.GetRasterBand(k + 1)
        v = a.copy()
        if trou is not None:
            v[(ys[:, None] > trou[1]) & (ys[:, None] < trou[3]) & (xs[None, :] > trou[0]) & (xs[None, :] < trou[2])] = 0
            b.SetNoDataValue(0)
        b.WriteArray(v)
    ds = None
    return chemin


@pytest.fixture
def cv(monkeypatch):
    appels = []
    monkeypatch.setattr(cv_runner, "run_cv_on_folder", lambda **k: appels.append(k))
    monkeypatch.setattr(er.decoupe, "seuil_bloc_px", lambda: 120 * 120)
    monkeypatch.setattr(er, "_filtrer_aires_par_entite", lambda *a, **k: None)
    monkeypatch.setattr(er, "_recompter_effectifs", lambda *a, **k: None)
    return appels


def _lancer(src: Path, out: Path, journal=None, **plus):
    lignes = journal if journal is not None else []
    return er.run_existing_rvt(
        existing_rvt_dir=src, output_dir=out, cv_config={"enabled": True, "target_rvt": "LD"},
        output_structure={}, indices_folder_name="RVT", log=lignes.append, crs="EPSG:2154", **plus)


def _png(out: Path):
    return sorted(p.name for p in (out / "technique" / "png" / "RVT").glob("*.png"))


def test_grand_indice_une_image_par_dalle(tmp_path, cv):
    _indice(tmp_path / "src" / "grand_LD.tif", NW[0], NW[1], 2000)
    journal = []
    _lancer(tmp_path / "src", tmp_path / "out", journal)
    assert _png(tmp_path / "out") == [f"LHD_FXX_{x}_{y}_LD_dalle.png" for x, y in (
        ("0700", "6600"), ("0700", "6601"), ("0701", "6600"), ("0701", "6601"))]
    (appel,) = cv
    cellules = appel["cell_bounds_by_stem"]
    assert cellules["LHD_FXX_0700_6601_LD_dalle"] == (700000.0, 6600000.0, 701000.0, 6601000.0)
    assert sorted(appel["valid_region_bounds"]) == sorted(cellules.values()) and len(cellules) == 4
    # l'image est « dalle + 50 m » des quatre côtés, comme celle d'une dalle fournie avec ses voisines
    assert appel["tif_transform_data"]["LHD_FXX_0700_6601_LD_dalle"] == (PAS, -PAS, 699950.0, 6601050.0)
    assert appel["tif_transform_data"]["LHD_FXX_0701_6600_LD_dalle"] == (PAS, -PAS, 700950.0, 6600050.0)
    halo = tmp_path / "out" / "technique" / "intermediaires" / "halo" / "RVT" / "LHD_FXX_0701_6600_LD_dalle.tif"
    assert get_raster_bounds(halo) == pytest.approx((700950.0, 6598950.0, 702050.0, 6600050.0))
    # la publication reste le fichier fourni, entier
    (publie,) = (tmp_path / "out" / "livrable" / "indices" / "RVT" / "tif").glob("*.tif")
    assert publie.name == "grand_LD.tif" and get_raster_bounds(publie)[2] - get_raster_bounds(publie)[0] == 2000
    assert any("analysé en 4 dalles de 1 km" in m for m in journal)


def test_image_entiere_d_un_lancement_precedent_retiree(tmp_path, cv, monkeypatch):
    _indice(tmp_path / "src" / "grand_LD.tif", NW[0], NW[1], 2000)
    monkeypatch.setattr(er.decoupe, "seuil_bloc_px", lambda: 10 ** 9)      # comme une version précédente
    _lancer(tmp_path / "src", tmp_path / "out")
    assert _png(tmp_path / "out") == ["grand_LD.png"]
    cache = tmp_path / "out" / "technique" / "detection" / "modele" / "raw_detections"
    cache.mkdir(parents=True)
    (cache / "grand_LD.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(er.decoupe, "seuil_bloc_px", lambda: 120 * 120)
    _lancer(tmp_path / "src", tmp_path / "out")
    assert "grand_LD.png" not in _png(tmp_path / "out") and len(_png(tmp_path / "out")) == 4
    assert not (cache / "grand_LD.json").exists()
    assert (tmp_path / "src" / "grand_LD.tif").is_file()


def test_relance_ne_refait_pas_les_images(tmp_path, cv):
    _indice(tmp_path / "src" / "grand_LD.tif", NW[0], NW[1], 2000)
    _lancer(tmp_path / "src", tmp_path / "out")
    png = tmp_path / "out" / "technique" / "png" / "RVT" / "LHD_FXX_0700_6601_LD_dalle.png"
    avant = png.stat().st_mtime_ns
    _lancer(tmp_path / "src", tmp_path / "out")
    assert png.stat().st_mtime_ns == avant


def test_indice_trois_bandes(tmp_path, cv):
    _indice(tmp_path / "src" / "grand_VAT.tif", NW[0], NW[1], 2000, bandes=3)
    _lancer(tmp_path / "src", tmp_path / "out")
    halo = tmp_path / "out" / "technique" / "intermediaires" / "halo" / "RVT" / "LHD_FXX_0700_6601_LD_dalle.tif"
    assert gdal.Open(str(halo)).RasterCount == 3 and len(_png(tmp_path / "out")) == 4


def test_dalle_sans_donnee_sans_image(tmp_path, cv):
    _indice(tmp_path / "src" / "grand_LD.tif", NW[0], NW[1], 2000,
            trou=(NW[0] + 1000, NW[1] - 1000, NW[0] + 2000, NW[1]))
    journal = []
    _lancer(tmp_path / "src", tmp_path / "out", journal)
    assert len(_png(tmp_path / "out")) == 3 and "LHD_FXX_0701_6601_LD_dalle.png" not in _png(tmp_path / "out")
    assert any("1 dalle(s) sans donnée sautée(s)" in m for m in journal)


def test_fichiers_de_500_m_jointifs_analyses_par_dalle_de_1_km(tmp_path, cv):
    for i in range(4):
        for j in range(4):
            _indice(tmp_path / "src" / f"m_{i}_{j}.tif", NW[0] + 500 * i, NW[1] - 500 * j, 500)
    _lancer(tmp_path / "src", tmp_path / "out")
    assert len(_png(tmp_path / "out")) == 4 and all(n.endswith("_dalle.png") for n in _png(tmp_path / "out"))
    assert len(list((tmp_path / "out" / "livrable" / "indices" / "RVT" / "tif").glob("*.tif"))) == 16


def test_dalles_de_1_km_de_la_grille_inchangees(tmp_path, cv):
    for i in range(2):
        for j in range(2):
            _indice(tmp_path / "src" / f"LHD_FXX_{700 + i:04d}_{6601 - j:04d}_LD_A_LAMB93.tif",
                    NW[0] + 1000 * i, NW[1] - 1000 * j, 1000)
    _lancer(tmp_path / "src", tmp_path / "out")
    noms = _png(tmp_path / "out")
    assert len(noms) == 4 and not any("_dalle" in n for n in noms)
    (appel,) = cv
    assert set(appel["cell_bounds_by_stem"]) == {n[:-4] for n in noms}      # halo des voisines, comme avant


def test_indice_fourni_en_vrt_publie_en_tif_et_analyse_par_dalle(tmp_path, cv):
    dalles = [_indice(tmp_path / "ailleurs" / f"d{i}{j}.tif", NW[0] + 1000 * i, NW[1] - 1000 * j, 1000)
              for i in range(2) for j in range(2)]
    (tmp_path / "src").mkdir()
    ds = gdal.BuildVRT(str(tmp_path / "src" / "grand_LD.vrt"), [str(d) for d in dalles])
    ds = None  # noqa: F841
    _lancer(tmp_path / "src", tmp_path / "out")
    assert len(_png(tmp_path / "out")) == 4
    publies = list((tmp_path / "out" / "livrable" / "indices" / "RVT" / "tif").iterdir())
    assert [p.name for p in publies] == ["grand_LD.tif"]          # jamais un .vrt copié : ses chemins casseraient
    b = get_raster_bounds(publies[0])
    assert (b[2] - b[0], b[3] - b[1]) == (2000, 2000)
    _lancer(tmp_path / "src", tmp_path / "out")                    # relance : rien n'est réécrit
    assert not list((tmp_path / "out" / "livrable" / "indices" / "RVT" / "tif").glob("*.partiel"))


def test_memes_images_que_les_dalles_de_1_km_fournies(tmp_path, cv):
    """Les fenêtres d'analyse tombent aux mêmes endroits que si l'utilisateur avait fourni les dalles : même
    emprise d'image, mêmes pixels (banc du 2026-12-17 : une marge du seul côté couvert donnait d'autres objets)."""
    from PIL import Image

    for i in range(2):
        for j in range(2):
            _indice(tmp_path / "dalles" / f"d{i}{j}_LD.tif", NW[0] + 1000 * i, NW[1] - 1000 * j, 1000)
    _indice(tmp_path / "grand" / "grand_LD.tif", NW[0], NW[1], 2000)
    _lancer(tmp_path / "dalles", tmp_path / "o_dalles")
    _lancer(tmp_path / "grand", tmp_path / "o_grand")
    ref, grand = cv
    a = sorted((tmp_path / "o_dalles" / "technique" / "png" / "RVT").glob("*.png"))
    b = sorted((tmp_path / "o_grand" / "technique" / "png" / "RVT").glob("*.png"))
    assert len(a) == len(b) == 4
    for x, y in zip(a, b):
        assert ref["tif_transform_data"][x.stem] == grand["tif_transform_data"][y.stem]
        assert np.array_equal(np.asarray(Image.open(x)), np.asarray(Image.open(y)))
    assert sorted(ref["cell_bounds_by_stem"].values()) == sorted(grand["cell_bounds_by_stem"].values())
