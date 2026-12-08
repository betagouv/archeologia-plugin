"""Binaire de détection : un dossier par OS (portage macOS/Linux, 2026-11-27).

macOS cherchait le binaire dans ``linux/`` ; et un ZIP extrait hors Windows perd le droit d'exécution.
"""
import os
import stat
from pathlib import Path

import pytest

from src.pipeline.cv import external_runner as er

RACINE = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("plateforme, attendu", [
    ("win32", "windows/cv_runner_onnx.exe"),
    ("darwin", "macos/cv_runner_onnx"),
    ("linux", "linux/cv_runner_onnx"),
])
def test_un_dossier_par_os(plateforme, attendu, tmp_path):
    assert er.chemin_binaire_cv(tmp_path, plateforme) == tmp_path / "data/third_party/cv_runner_onnx" / attendu


def test_un_seul_endroit_nomme_le_chemin():
    """runner.py et preflight.py écrivaient le chemin attendu à la main, sans macOS."""
    fautifs = [str(f.relative_to(RACINE)) for f in (RACINE / "src").rglob("*.py")
               if "cv_runner_onnx/linux" in f.read_text(encoding="utf-8")]
    assert not fautifs, fautifs


@pytest.mark.skipif(os.name == "nt", reason="droit d'exécution POSIX")
def test_droit_d_execution_retabli(tmp_path, monkeypatch):
    exe = er.chemin_binaire_cv(tmp_path)
    exe.parent.mkdir(parents=True)
    exe.write_text("")
    exe.chmod(0o644)
    monkeypatch.setattr(er, "chemin_binaire_cv", lambda *a, **k: exe)
    assert er.find_external_cv_runner() == exe
    assert exe.stat().st_mode & stat.S_IXUSR


def test_cuda_du_dossier_du_plugin_dans_l_environnement_du_binaire(tmp_path, monkeypatch):
    """Binaire Linux CUDA (2026-12-08) : il n'embarque pas CUDA (≈ 3 Go) ; ce que pip pose dans le dossier des
    bibliothèques du plugin doit lui être indiqué, sinon la carte est écartée alors que tout est installé."""
    from app.services import bibliotheques as bib
    from pipeline.cv.external_runner import env_binaire

    for nom in ("cudnn", "cublas"):
        (tmp_path / "nvidia" / nom / "lib").mkdir(parents=True)
    (tmp_path / "nvidia" / "cudnn" / "include").mkdir()
    dossiers = bib.dossiers_cuda(tmp_path)
    assert [d.replace("\\", "/").split("nvidia/")[1] for d in dossiers] == ["cublas/lib", "cudnn/lib"]
    assert bib.dossiers_cuda(tmp_path / "absent") == []

    monkeypatch.setenv("LD_LIBRARY_PATH", "/opt/x")
    env = env_binaire(dossiers, "linux")
    assert env["LD_LIBRARY_PATH"].split(os.pathsep) == [*dossiers, "/opt/x"] and env["PATH"]
    assert env_binaire([], "linux") is None                      # rien d'installé : environnement hérité
    assert env_binaire(dossiers, "win32") is None and env_binaire(dossiers, "darwin") is None

    commande = bib.commande_cuda(tmp_path, python="python3")
    assert commande.startswith('"python3" -m pip install --target') and all(p in commande for p in bib.PAQUETS_CUDA)
    assert "onnxruntime" not in commande                         # jamais le moteur lui-même dans ce dossier
