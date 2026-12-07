"""Résolveur des exécutables pdal/GDAL (portage macOS/Linux, 2026-11-27).

Retour de séance (Mac) : pdal et gdalwarp « manquants » alors que le bundle QGIS les porte — hors Windows,
le lanceur ne met pas son dossier ``bin`` dans le PATH. Le résolveur cherche aussi à côté du Python de QGIS.
"""
import ast
import os
import stat
import sys
from pathlib import Path

import pytest

from src.pipeline import executables

RACINE = Path(__file__).resolve().parents[2]


def _faux_exe(dossier: Path, nom: str) -> Path:
    dossier.mkdir(parents=True, exist_ok=True)
    p = dossier / (nom + (".exe" if os.name == "nt" else ""))
    p.write_text("")
    p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return p


def test_trouve_dans_le_bin_du_prefixe_hors_path(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", "")
    exe = _faux_exe(tmp_path / "MacOS" / "bin", "pdal")
    monkeypatch.setattr(executables, "_dossiers_qgis", lambda: [tmp_path / "MacOS" / "bin"])
    assert Path(executables.trouver_executable("pdal")) == exe


def test_le_path_passe_en_premier(tmp_path, monkeypatch):
    du_path = _faux_exe(tmp_path / "path", "gdalwarp")
    _faux_exe(tmp_path / "qgis", "gdalwarp")
    monkeypatch.setenv("PATH", str(tmp_path / "path"))
    monkeypatch.setattr(executables, "_dossiers_qgis", lambda: [tmp_path / "qgis"])
    assert Path(executables.trouver_executable("gdalwarp")) == du_path


def test_absent_partout(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(executables, "_dossiers_qgis", lambda: [tmp_path])
    assert executables.trouver_executable("pdal") is None


def test_dossiers_qgis_voisins_du_python(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "executable", str(tmp_path / "Contents" / "MacOS" / "bin" / "python3"))
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "Contents" / "MacOS"))
    dossiers = executables._dossiers_qgis()
    assert tmp_path / "Contents" / "MacOS" / "bin" in dossiers


def test_plus_aucun_which_direct_dans_src():
    """Tout exécutable externe passe par le résolveur : un ``shutil.which`` oublié redevient « manquant » sur Mac."""
    fautifs = []
    for f in (RACINE / "src").rglob("*.py"):
        if f.name == "executables.py":
            continue
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call):
                nom = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
                if nom == "which":
                    fautifs.append(f"{f.relative_to(RACINE)}:{n.lineno}")
    assert not fautifs, fautifs


def test_plus_de_chemin_osgeo4w_en_dur():
    fautifs = [str(f.relative_to(RACINE)) for f in (RACINE / "src").rglob("*.py")
               if "C:\\OSGeo4W" in f.read_text(encoding="utf-8").replace("\\\\", "\\")]
    assert not fautifs, fautifs


@pytest.mark.skipif(os.name != "nt", reason="poste Windows")
def test_extension_windows(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", "")
    exe = _faux_exe(tmp_path, "gdal_translate")
    monkeypatch.setattr(executables, "_dossiers_qgis", lambda: [tmp_path])
    assert Path(executables.trouver_executable("gdal_translate")) == exe
