"""Mode local_laz : la mise en dalles remplace le refus « Découpage des nuages » (2026-12-17).

L'acquisition (``LocalLazStrategy.acquire``) lit les en-têtes une fois, puis : dossier déjà en dalles → le
chemin d'avant, sans rien écrire de plus ; sinon une dalle par carré de 1 km (nuage découpé, nuages réunis), la
liste triée désigne chaque dalle par son chemin, et le runner transmet leurs coordonnées à la fusion.
PDAL est simulé ici ; le vrai PDAL est dans ``test_mise_en_dalles_pdal.py``.
"""
from __future__ import annotations

import json
import threading
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("shapely")

from app.cancel_token import CancelToken
from app.progress_reporter import NullProgressReporter
from app.run_context import build_run_context
from app.runners.input_strategy import LocalLazStrategy
from app.runners.progress_plan import build_progress_plan
from pipeline import laz_crs as lc
from pipeline.cancellation import PipelineCancelled


class Journal(NullProgressReporter):
    def __init__(self):
        self.infos, self.alertes, self.erreurs, self.etapes = [], [], [], []

    def user_info(self, msg):
        self.infos.append(msg)

    def user_warning(self, msg):
        self.alertes.append(msg)

    def error(self, msg):
        self.erreurs.append(msg)

    def stage_id(self, stage):
        self.etapes.append(stage)


def _dalle(x, y):
    return (x * 1000.0, (y - 1) * 1000.0, x * 1000 + 999.99, (y - 1) * 1000 + 999.99)


GRAND = (605000.0, 6842000.0, 606999.99, 6843999.99)
QUATRE = [(605, 6842), (605, 6843), (606, 6842), (606, 6843)]


@pytest.fixture
def banc(config_with_output_dir, tmp_path, monkeypatch):
    """Un dossier de nuages factices, leurs en-têtes, et un PDAL simulé (``b.commandes``)."""
    import pipeline.ign.pdal_validation as pv

    src = tmp_path / "nuages"
    src.mkdir()
    cfg = config_with_output_dir
    cfg["app"]["files"]["data_mode"] = "local_laz"
    cfg["app"]["files"]["local_laz_dir"] = str(src)
    cfg["processing"]["products"] = {k: False for k in cfg["processing"]["products"]}
    cfg["computer_vision"] = {"enabled": False}
    b = SimpleNamespace(src=src, emprises={}, cellules={}, commandes=[], annuler=False, lectures=[],
                        cancel=threading.Event())

    def poser(nom, bornes, crs="EPSG:2154", cellules=()):
        (src / nom).write_text(nom, encoding="utf-8")
        b.emprises[nom] = (bornes, crs)
        b.cellules[nom] = list(cellules)

    def lire(p, cancel=None):
        b.lectures.append(Path(p).name)
        bornes, crs = b.emprises[Path(p).name]
        st = Path(p).stat()
        return lc.InfoLaz(nom=Path(p).name, crs=crs, bornes=bornes, taille=st.st_size, mtime_ns=st.st_mtime_ns,
                          chemin=str(p))

    def pdal(cmd, *, cancel=None, timeout_s=None, **_k):
        b.commandes.append(cmd[1])
        if b.annuler:
            b.cancel.set()
            raise PipelineCancelled("Annulation demandée")
        if cmd[1] == "tile":
            for i, j in b.cellules[Path(cmd[2]).name]:
                Path(cmd[3].replace("#", f"{i}_{j}")).write_text(f"{Path(cmd[2]).name}@{i}_{j}", encoding="utf-8")
        else:
            etapes = json.loads(Path(cmd[3]).read_text(encoding="utf-8"))["pipeline"]
            Path(etapes[-1]["filename"]).write_text(
                "+".join(Path(e["filename"]).read_text(encoding="utf-8") for e in etapes[:-1]), encoding="utf-8")
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(lc, "lire_laz", lire)
    monkeypatch.setattr(pv, "run_pdal_command_cancellable", pdal)
    monkeypatch.setattr(pv, "validate_las_or_laz_with_pdal", lambda p, **k: (True, "ok"))
    monkeypatch.setattr("pipeline.coords.infer_xy_from_pdal",
                        lambda p, cancel=None: (_ for _ in ()).throw(AssertionError("en-tête relu")))
    b.poser = poser
    b.cfg = cfg
    b.journal = Journal()

    def acquerir():
        ctx = build_run_context(cfg)
        b.out = ctx.output_dir
        return LocalLazStrategy(build_progress_plan("local_laz", False)).acquire(
            ctx=ctx, reporter=b.journal, cancel=CancelToken(b.cancel), slog=None, processing=ctx.processing)

    b.acquerir = acquerir
    return b


def _lignes(resultat):
    return [ligne.split(",", 1) for ligne in resultat.sorted_list_file.read_text(encoding="utf-8").splitlines()]


def test_dossier_deja_en_dalles_rien_n_est_ecrit_en_plus(banc):
    banc.poser("nord.laz", _dalle(605, 6844))
    banc.poser("sud.laz", _dalle(605, 6843))
    r = banc.acquerir()
    # même liste, même ordre (x puis y) et mêmes chemins qu'avant : les nuages de l'utilisateur, à leur place
    assert _lignes(r) == [["sud.laz", str(banc.src / "sud.laz")], ["nord.laz", str(banc.src / "nord.laz")]]
    assert r.dalles_dir == banc.src and r.coords == {} and r.mise_en_dalles is None
    assert banc.commandes == [] and not (banc.out / "technique" / "sources" / "dalles_decoupees").exists()
    assert sorted(banc.lectures) == ["nord.laz", "sud.laz"]              # un en-tête lu une fois par nuage
    assert banc.journal.infos == ["📂 2 dalles locales trouvées"] and not banc.journal.alertes


def test_deux_nuages_du_meme_carre_deviennent_une_dalle(banc):
    """Avant : deux lignes pour le même carré, donc deux fusions qui écrivaient le même ``_merged.laz``."""
    banc.poser("ouest.laz", (605000.0, 6842000.0, 605499.99, 6842999.99))
    banc.poser("est.laz", (605500.0, 6842000.0, 605999.99, 6842999.99))
    r = banc.acquerir()
    decoupees = banc.out / "technique" / "sources" / "dalles_decoupees"
    assert _lignes(r) == [["LHD_FXX_0605_6843.laz", str(decoupees / "LHD_FXX_0605_6843.laz")]]
    assert r.total == 1 and r.coords == {"LHD_FXX_0605_6843.laz": ("0605", "6843")}
    assert (decoupees / "LHD_FXX_0605_6843.laz").read_text(encoding="utf-8") == "est.laz+ouest.laz"
    assert r.mise_en_dalles == {"methode": "dalles-1", "nuages": 2, "decoupes": 0, "reunis": 2, "dalles": 1,
                                "recouvrements": 0}
    assert sorted(p.name for p in banc.src.iterdir()) == ["est.laz", "ouest.laz"]     # rien chez l'utilisateur


def test_grand_nuage_et_dalle_conforme(banc):
    banc.poser("grand.laz", GRAND, cellules=QUATRE)
    banc.poser("voisine.laz", _dalle(607, 6843))
    r = banc.acquerir()
    decoupees = banc.out / "technique" / "sources" / "dalles_decoupees"
    assert [nom for nom, _ in _lignes(r)] == ["LHD_FXX_0605_6843.laz", "LHD_FXX_0605_6844.laz",
                                              "LHD_FXX_0606_6843.laz", "LHD_FXX_0606_6844.laz", "voisine.laz"]
    assert _lignes(r)[-1][1] == str(banc.src / "voisine.laz")            # deux dossiers dans la même liste
    assert _lignes(r)[0][1] == str(decoupees / "LHD_FXX_0605_6843.laz")
    assert r.coords["voisine.laz"] == ("0607", "6843") and r.coords["LHD_FXX_0606_6844.laz"] == ("0606", "6844")
    assert r.mise_en_dalles["decoupes"] == 1 and r.mise_en_dalles["dalles"] == 5
    assert banc.journal.infos == [
        "✂️ Mise en dalles de 1 km : 1 nuage sera découpé en dalles de 1 km (au plus 4 dalles)…",
        "✓ 5 dalles de 1 km prêtes", "📂 5 dalles locales trouvées"]
    assert banc.journal.etapes == ["products"]                           # sous la pastille « Produits »
    # relance : rien n'est relancé, et on le dit
    banc.commandes.clear()
    banc.journal.infos.clear()
    r2 = banc.acquerir()
    assert banc.commandes == [] and _lignes(r2) == _lignes(r)
    assert "✓ 5 dalles de 1 km prêtes (dont 4 reprises du lancement précédent)" in banc.journal.infos


def test_annulation_pendant_la_mise_en_dalles_puis_relance(banc):
    banc.poser("grand.laz", GRAND, cellules=QUATRE)
    banc.annuler = True
    with pytest.raises(PipelineCancelled):
        banc.acquerir()
    decoupees = banc.out / "technique" / "sources" / "dalles_decoupees"
    assert list(decoupees.rglob("*.laz")) == []                          # aucune dalle partielle prise pour bonne
    assert not (banc.out / "technique" / "sources" / "fichier_tri.txt").exists()
    banc.annuler = False
    banc.cancel.clear()
    assert banc.acquerir().total == 4


def test_annulation_remonte_du_runner_sans_finaliser(banc, monkeypatch):
    """L'acquisition est hors du try/finally du runner : l'annulation remonte au contrôleur (arrêt « annulé »),
    sans finalisation — il n'y a encore aucun produit de ce lancement."""
    from app.runners.ign_local_runner import IgnOrLocalRunner

    banc.poser("grand.laz", GRAND, cellules=QUATRE)
    banc.annuler = True
    finalise = []
    monkeypatch.setattr("app.runners.ign_local_runner.finalize_pipeline", lambda **kw: finalise.append(kw))
    monkeypatch.setattr("pipeline.laz_crs.crs_des_laz", lambda d, declared=None: "EPSG:2154")
    with pytest.raises(PipelineCancelled):
        IgnOrLocalRunner().run(ctx=build_run_context(banc.cfg), reporter=banc.journal, cancel=CancelToken(banc.cancel))
    assert finalise == []


def test_nuage_illisible_ignore_et_dit(banc, monkeypatch):
    banc.poser("grand.laz", GRAND, cellules=QUATRE)
    (banc.src / "casse.laz").write_bytes(b"")
    lire = lc.lire_laz
    monkeypatch.setattr(lc, "lire_laz", lambda p, cancel=None: None if Path(p).name == "casse.laz" else lire(p))
    r = banc.acquerir()
    assert r.total == 4 and r.mise_en_dalles["nuages"] == 1
    assert any("casse.laz" in a and "illisible" in a for a in banc.journal.alertes)


def test_les_fusionnes_des_dalles_reecrites_et_de_leurs_voisines_sont_refaits(banc):
    banc.poser("petit.laz", (605000.0, 6842000.0, 605400.0, 6842400.0))
    banc.poser("autre.laz", (605500.0, 6842000.0, 605900.0, 6842400.0))
    banc.poser("voisine.laz", _dalle(606, 6843))
    banc.poser("loin.laz", _dalle(620, 6843))
    banc.acquerir()
    inter = banc.out / "technique" / "intermediaires"
    inter.mkdir(parents=True, exist_ok=True)
    noms = ("LHD_FXX_0605_6843", "LHD_FXX_0606_6843", "LHD_FXX_0620_6843")
    for nom in noms:
        (inter / f"{nom}_merged.laz").write_bytes(b"x")
        (inter / f"{nom}_merged.inputs.json").write_text("{}", encoding="utf-8")
    # relance à l'identique : aucune dalle réécrite, aucun fusionné touché
    banc.acquerir()
    assert all((inter / f"{nom}_merged.laz").exists() for nom in noms)
    # un nuage du carré change : sa dalle est refaite, son fusionné et celui de la voisine aussi — pas le lointain
    (banc.src / "petit.laz").write_text("petit, modifié", encoding="utf-8")
    banc.acquerir()
    assert not (inter / "LHD_FXX_0605_6843_merged.laz").exists()
    assert not (inter / "LHD_FXX_0606_6843_merged.laz").exists()        # « voisine.laz » → dalle LHD_FXX_0606_6843
    assert not (inter / "LHD_FXX_0606_6843_merged.inputs.json").exists()
    assert (inter / "LHD_FXX_0620_6843_merged.laz").exists()


def test_dossier_redevenu_conforme_retire_les_dalles_decoupees(banc):
    banc.poser("ouest.laz", (605000.0, 6842000.0, 605499.99, 6842999.99))
    banc.poser("est.laz", (605500.0, 6842000.0, 605999.99, 6842999.99))
    banc.acquerir()
    decoupees = banc.out / "technique" / "sources" / "dalles_decoupees"
    assert decoupees.is_dir()
    (banc.src / "est.laz").unlink()
    del banc.emprises["est.laz"]
    r = banc.acquerir()
    assert _lignes(r) == [["ouest.laz", str(banc.src / "ouest.laz")]] and r.mise_en_dalles is None
    assert not decoupees.exists()


def test_le_runner_transmet_les_coordonnees_connues_a_la_fusion(config_with_output_dir, tmp_path, monkeypatch):
    from app.runners.ign_local_runner import IgnOrLocalRunner

    cfg = config_with_output_dir
    cfg["app"]["files"]["data_mode"] = "local_laz"
    cfg["app"]["files"]["local_laz_dir"] = str(tmp_path)
    cfg["processing"]["products"] = {k: False for k in cfg["processing"]["products"]}
    cfg["computer_vision"] = {"enabled": False}
    ctx = build_run_context(cfg)
    coords = {"LHD_FXX_0605_6843.laz": ("0605", "6843")}
    bilan = {"methode": "dalles-1", "nuages": 1, "decoupes": 1, "reunis": 0, "dalles": 1, "recouvrements": 0}

    class _Strategie:
        def acquire(self, **kw):
            return SimpleNamespace(sorted_list_file=tmp_path / "tri.txt", dalles_dir=tmp_path, coords=coords,
                                   mise_en_dalles=bilan)

        def merge_progress_start(self):
            return 0

        def merge_progress_end(self):
            return None

        def products_progress_start(self):
            return 0

        def products_progress_for_tile(self, i, n):
            return 0

    monkeypatch.setattr("app.runners.ign_local_runner.select_input_strategy", lambda mode, plan: _Strategie())
    monkeypatch.setattr("pipeline.laz_crs.crs_des_laz", lambda d, declared=None: "EPSG:2154")
    vus, finalise = {}, []

    def fusion(**kw):
        vus.update(kw)
        return SimpleNamespace(merged_dir=tmp_path, temp_dir=tmp_path, merged_files=[], failed=[])

    monkeypatch.setattr("pipeline.ign.preprocess.prepare_merged_tiles", fusion)
    monkeypatch.setattr("app.runners.ign_local_runner.finalize_pipeline", lambda **kw: finalise.append(kw))
    IgnOrLocalRunner().run(ctx=ctx, reporter=Journal(), cancel=CancelToken(threading.Event()))
    assert vus["coords_connues"] == coords
    assert finalise[0]["mise_en_dalles"] == bilan                       # → trace et rapport
