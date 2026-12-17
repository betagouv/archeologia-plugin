"""Mise en dalles des nuages fournis : découpe et réunion par le VRAI PDAL (2026-12-17).

Sauté quand ``pdal`` est introuvable (pytest hors QGIS) ; à jouer sous le Python des deux QGIS. Les nuages sont
fabriqués par ``readers.faux`` (quelques milliers de points) : on vérifie ce que le PDAL simulé des tests
unitaires ne peut pas dire — aucun point perdu ni doublé, chaque dalle dans son carré, système gardé, système
posé quand un contributeur n'en a pas, annulation sans fichier partiel.
"""
import json
import subprocess
from pathlib import Path

import pytest

from pipeline import laz_crs as lc
from pipeline import mise_en_dalles as md
from pipeline.executables import trouver_executable

PDAL = trouver_executable("pdal")
pytestmark = pytest.mark.skipif(not PDAL, reason="pdal introuvable (à jouer sous le Python de QGIS)")


def _fabriquer(chemin: Path, bornes, n=20000, srs="EPSG:2154", seed=1):
    xmin, ymin, xmax, ymax = bornes
    ecrivain = {"type": "writers.las", "filename": str(chemin), "scale_x": 0.01, "scale_y": 0.01, "scale_z": 0.01,
                "offset_x": "auto", "offset_y": "auto", "offset_z": "auto"}
    if chemin.suffix == ".laz":
        ecrivain["compression"] = "laszip"
    if srs:
        ecrivain["a_srs"] = srs
    pipeline = {"pipeline": [{"type": "readers.faux", "mode": "uniform", "count": n, "seed": seed,
                              "bounds": f"([{xmin},{xmax}],[{ymin},{ymax}],[100,120])"}, ecrivain]}
    f = chemin.with_suffix(".json")
    f.write_text(json.dumps(pipeline), encoding="utf-8")
    r = subprocess.run([PDAL, "pipeline", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    f.unlink()
    return chemin


def _meta(chemin: Path) -> dict:
    r = subprocess.run([PDAL, "info", "--metadata", str(chemin)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)["metadata"]


def _plan(dossier: Path) -> md.Plan:
    infos = [lc.lire_laz(p) for p in lc.lister_laz(dossier)]
    assert all(i is not None for i in infos)
    return md.planifier(infos)


GRAND = (605000.0, 6842000.0, 606999.99, 6843999.99)
ATTENDUS = [(605, 6843), (605, 6844), (606, 6843), (606, 6844)]


def test_un_grand_nuage_devient_quatre_dalles_sans_perdre_un_point(tmp_path):
    src, out = tmp_path / "nuages", tmp_path / "decoupees"
    src.mkdir()
    _fabriquer(src / "grand.laz", GRAND)
    plan = _plan(src)
    assert [i.nom for i in plan.a_decouper] == ["grand.laz"] and plan.dalles_max == 4
    r = md.executer(plan, dossier=out, crs="EPSG:2154")
    assert sorted(r.dalles) == ATTENDUS and not r.echecs and r.decoupes == 1
    total = 0
    for carre, dalle in r.dalles.items():
        m = _meta(dalle)
        total += m["count"]
        info = lc.depuis_metadata(dalle.name, {"metadata": m})
        assert info.crs == "EPSG:2154"                                    # système gardé
        x, y = carre                                                      # chaque point dans SON carré, strictement
        assert x * 1000 <= m["minx"] and m["maxx"] < (x + 1) * 1000
        assert (y - 1) * 1000 <= m["miny"] and m["maxy"] < y * 1000
        assert (m["scale_x"], m["scale_y"]) == (0.01, 0.01)
    assert total == 20000                                                 # ni perdu, ni doublé
    assert sorted(p.name for p in src.iterdir()) == ["grand.laz"]         # rien n'est écrit chez l'utilisateur
    # relance : aucune dalle réécrite
    dates = {p: p.stat().st_mtime_ns for p in r.dalles.values()}
    r2 = md.executer(_plan(src), dossier=out, crs="EPSG:2154")
    assert r2.reutilisees == 4 and not r2.ecrites and dates == {p: p.stat().st_mtime_ns for p in r2.dalles.values()}


def test_un_las_non_compresse_a_cheval_est_decoupe_en_laz(tmp_path):
    src, out = tmp_path / "nuages", tmp_path / "decoupees"
    src.mkdir()
    _fabriquer(src / "a_cheval.las", (605900.0, 6842900.0, 606099.99, 6843099.99), n=4000, srs="")
    plan = _plan(src)
    r = md.executer(plan, dossier=out, crs="EPSG:2154")
    assert sorted(r.dalles) == ATTENDUS and all(p.suffix == ".laz" for p in r.dalles.values())
    assert sum(_meta(p)["count"] for p in r.dalles.values()) == 4000
    assert lc.depuis_metadata("x", {"metadata": _meta(r.dalles[(605, 6843)])}).crs is None   # sans système, comme la source


def test_des_morceaux_de_500_m_sont_reunis_en_une_dalle(tmp_path):
    src, out = tmp_path / "nuages", tmp_path / "decoupees"
    src.mkdir()
    k = 0
    for i in (0, 1):
        for j in (0, 1):
            k += 1
            _fabriquer(src / f"m_{i}_{j}.laz", (605000.0 + 500 * i, 6842000.0 + 500 * j,
                                                605499.99 + 500 * i, 6842499.99 + 500 * j), n=1000 * k, seed=k)
    plan = _plan(src)
    assert plan.nuages_a_reunir == 4 and not plan.a_decouper and plan.recouvrements == ()
    r = md.executer(plan, dossier=out, crs="EPSG:2154")
    assert list(r.dalles) == [(605, 6843)] and r.reunies == 1 and not r.echecs
    m = _meta(r.dalles[(605, 6843)])
    assert m["count"] == 10000 and lc.dans_un_km((m["minx"], m["miny"], m["maxx"], m["maxy"]))
    assert not list(out.glob("*.partial*")) and not (out / "_travail").exists()


def test_reunion_d_un_nuage_sans_systeme_et_d_un_nuage_qui_en_a_un(tmp_path):
    """Sans ``a_srs``, PDAL prévient (« multiple point spatial references ») et garde le système du premier
    lecteur : ici « a_sans.las », donc aucun. Le système lu sur les autres nuages est posé sur la dalle."""
    src, out = tmp_path / "nuages", tmp_path / "decoupees"
    src.mkdir()
    _fabriquer(src / "a_sans.las", (605000.0, 6842000.0, 605400.0, 6842400.0), n=500, srs="")
    _fabriquer(src / "b_avec.laz", (605500.0, 6842500.0, 605900.0, 6842900.0), n=700)
    r = md.executer(_plan(src), dossier=out, crs="EPSG:2154")
    m = _meta(r.dalles[(605, 6843)])
    assert m["count"] == 1200 and lc.depuis_metadata("x", {"metadata": m}).crs == "EPSG:2154"


def test_annulation_pendant_la_decoupe_puis_relance(tmp_path):
    from pipeline.cancellation import PipelineCancelled

    src, out = tmp_path / "nuages", tmp_path / "decoupees"
    src.mkdir()
    _fabriquer(src / "grand.laz", GRAND, n=400000)
    plan = _plan(src)
    appels = [0]

    def annuler():
        appels[0] += 1
        return appels[0] >= 2          # pas à l'entrée, mais dès que PDAL tourne

    with pytest.raises(PipelineCancelled):
        md.executer(plan, dossier=out, crs="EPSG:2154", cancel=annuler)
    assert list(out.rglob("*.laz")) == []                                 # rien sous un nom final, ni morceau
    r = md.executer(plan, dossier=out, crs="EPSG:2154")
    assert sorted(r.dalles) == ATTENDUS and sum(_meta(p)["count"] for p in r.dalles.values()) == 400000


def test_un_nuage_illisible_est_rapporte_et_les_autres_traites(tmp_path):
    src, out = tmp_path / "nuages", tmp_path / "decoupees"
    src.mkdir()
    _fabriquer(src / "bon.laz", (620000.0, 6842000.0, 621999.99, 6842999.99), n=2000)
    sain = _fabriquer(tmp_path / "sain.laz", GRAND, n=50000)
    (src / "tronque.laz").write_bytes(sain.read_bytes()[: sain.stat().st_size // 2])   # en-tête sain, points coupés
    plan = _plan(src)
    assert len(plan.a_decouper) == 2
    r = md.executer(plan, dossier=out, crs="EPSG:2154")
    assert sorted(r.dalles) == [(620, 6843), (621, 6843)]
    assert any(e.startswith("tronque.laz : découpage impossible") for e in r.echecs)
    assert not list(out.rglob("*.en_cours"))
