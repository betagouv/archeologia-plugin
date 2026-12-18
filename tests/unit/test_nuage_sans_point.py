"""Nuage fusionné vide : un message qui dit pourquoi (rapport du 2026-12-18).

Six nuages « Semis_2026_…_LA93_IGN69.laz » en LiDAR local : fusion réussie, puis chaque dalle en échec en une
demi-seconde sur « Échec création MNT: fichier non créé », et un renvoi à « Erreur PDAL ou mémoire ». Reproduit :
avec un filtre qui ne garde aucun point, ``pdal:exportrastertin`` se termine « avec succès » sans écrire de fichier.
"""
from __future__ import annotations

import ast
import json
import sys
import types
from pathlib import Path

import pytest

from app.services import nuage_filtre as nf
from app.services.aide import rubrique_depannage
from pipeline.ign.products import density, mnt
from pipeline.ign.products.qgis_processing import run_qgis_algorithm

RACINE = Path(__file__).resolve().parents[2]
FILTRE = "Classification = 2 OR Classification = 6 OR Classification = 66"


# ── lecture de pdal info --metadata ──────────────────────────────────────────────────────────────────

def test_compte_lu_dans_la_sortie_de_pdal_info():
    sortie = json.dumps({"filename": "x.laz", "metadata": {"count": 0, "minx": 1.0}, "pdal_version": "2.8"})
    assert nf.points_du_nuage(sortie) == 0
    assert nf.points_du_nuage(json.dumps({"metadata": [{"count": 12}]})) == 12


@pytest.mark.parametrize("sortie", ["", "pas du json", "[]", json.dumps({"metadata": {}}),
                                    json.dumps({"metadata": {"count": True}})])
def test_compte_illisible_vaut_none(sortie):
    assert nf.points_du_nuage(sortie) is None


def test_le_message_cite_le_filtre_et_la_dalle():
    msg = nf.message_sans_point("Semis_0200_6798", FILTRE)
    assert nf.est_sans_point(msg) and FILTRE in msg and "Semis_0200_6798" in msg and "étape 2" in msg


def test_le_journal_renvoie_a_la_rubrique_du_filtre_et_non_a_pdal():
    ligne = "Dalle Semis_0200_6798_merged en échec, ignorée : " + nf.message_sans_point("Semis", FILTRE)
    assert rubrique_depannage(ligne) == nf.RUBRIQUE
    assert rubrique_depannage(nf.resume_sans_point(6, 6)) == nf.RUBRIQUE
    # Un échec de PDAL ordinaire garde sa rubrique.
    assert rubrique_depannage("Dalle X en échec, ignorée : pdal crashed") == "Erreur PDAL ou mémoire"


# ── MNT et densité : refus avant PDAL ────────────────────────────────────────────────────────────────

@pytest.fixture
def nuage_vide(tmp_path, monkeypatch):
    laz = tmp_path / "Semis_merged.laz"
    laz.write_bytes(b"laz")
    appels: list = []

    def faux_algo(algo, parametres, **_k):
        appels.append(algo)          # PDAL « réussit » sans rien écrire

    for mod in (mnt, density):
        monkeypatch.setattr(mod, "validate_las_or_laz_with_pdal", lambda p: (True, ""))
    monkeypatch.setattr(mnt, "_run_under_watchdog", faux_algo)
    monkeypatch.setattr(density, "run_qgis_algorithm", faux_algo)
    monkeypatch.setattr(mnt, "points_du_laz", lambda p: 0)
    monkeypatch.setattr(mnt, "_bornes_du_nuage", lambda p: None)
    return laz, appels


def test_mnt_d_un_nuage_vide_le_dit_sans_lancer_pdal(nuage_vide, tmp_path):
    laz, appels = nuage_vide
    with pytest.raises(RuntimeError) as exc:
        mnt.create_terrain_model(input_laz_path=laz, temp_dir=tmp_path / "i", current_tile_name="Semis_merged",
                                 mnt_resolution=0.5, tile_overlap_percent=20, filter_expression=FILTRE)
    assert nf.est_sans_point(str(exc.value)) and FILTRE in str(exc.value)
    assert appels == []


def test_densite_d_un_nuage_vide_le_dit_sans_lancer_pdal(nuage_vide, tmp_path):
    laz, appels = nuage_vide
    with pytest.raises(RuntimeError) as exc:
        density.create_density_map(input_laz_path=laz, temp_dir=tmp_path / "i", current_tile_name="Semis_merged",
                                   density_resolution=1.0, tile_overlap_percent=20, filter_expression=FILTRE)
    assert nf.est_sans_point(str(exc.value))
    assert appels == []


def test_un_compte_illisible_ne_bloque_pas_le_mnt(nuage_vide, tmp_path, monkeypatch):
    laz, appels = nuage_vide
    monkeypatch.setattr(mnt, "points_du_laz", lambda p: None)
    monkeypatch.setattr(mnt, "assign_crs_if_missing", lambda *a, **k: None)
    monkeypatch.setattr(mnt, "_run_under_watchdog",
                        lambda a, p, **k: (appels.append(a), Path(p["OUTPUT"]).write_bytes(b"tif")))
    mnt.create_terrain_model(input_laz_path=laz, temp_dir=tmp_path / "i", current_tile_name="Semis_merged",
                             mnt_resolution=0.5, tile_overlap_percent=20, filter_expression=FILTRE)
    assert appels == ["pdal:exportrastertin"]


# ── un algorithme qui « réussit » sans écrire son fichier ────────────────────────────────────────────

class _Feedback:
    def __init__(self):
        self._log = "dalle précédente\n"

    def textLog(self):
        return self._log


def test_une_sortie_absente_rapporte_ce_que_l_outil_a_dit(monkeypatch, tmp_path):
    mod = types.ModuleType("processing")

    def run(algo, params, feedback=None, context=None):
        feedback._log += "pdal_wrench to_raster_tin\nProcess completed successfully\n"
        return {}

    mod.run = run
    monkeypatch.setitem(sys.modules, "processing", mod)
    sortie = tmp_path / "Semis_MNT.tif"
    with pytest.raises(RuntimeError) as exc:
        run_qgis_algorithm("pdal:exportrastertin", {"OUTPUT": str(sortie)}, feedback=_Feedback(),
                           sortie_attendue=sortie)
    msg = str(exc.value)
    assert "Semis_MNT.tif" in msg and "Process completed successfully" in msg and "précédente" not in msg


def test_le_chien_de_garde_et_la_densite_attendent_leur_fichier():
    for chemin in ("src/pipeline/ign/products/mnt.py", "src/pipeline/ign/products/density.py"):
        arbre = ast.parse((RACINE / chemin).read_text(encoding="utf-8"))
        appels = [n for n in ast.walk(arbre) if isinstance(n, ast.Call)
                  and getattr(n.func, "id", "") == "run_qgis_algorithm"]
        assert appels and all(any(k.arg == "sortie_attendue" for k in c.keywords) for c in appels), chemin


def test_le_resume_des_dalles_dit_le_filtre_quand_c_est_la_cause():
    source = (RACINE / "src/app/runners/ign_local_runner.py").read_text(encoding="utf-8")
    assert "resume_sans_point" in source and "est_sans_point" in source
