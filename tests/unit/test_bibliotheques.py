"""Bibliothèques manquantes hors Windows : dossier du plugin + commande pip (portage macOS/Linux, 2026-11-27)."""
import sys
from pathlib import Path

from app.services import bibliotheques as b
from pipeline.preflight import CheckResult


def _r(name, ok, details=""):
    return CheckResult(name=name, ok=ok, details=details, critical=True)


def test_modules_manquants_des_controles():
    res = [
        _r("python:geopandas", False, "ModuleNotFoundError(\"No module named 'geopandas'\")"),
        _r("python:PIL", True),
        _r("Moteur d'indices intégré", False, "ModuleNotFoundError: No module named 'scipy.ndimage' — LD non calculable"),
        _r("pdal (CLI)", False, "introuvable (PATH et dossiers de QGIS)"),
        _r("python:cv2", False, "x"),
    ]
    assert b.modules_manquants(res) == ["geopandas", "scipy", "cv2"]


def test_commande_installe_dans_le_dossier_du_plugin(tmp_path):
    cmd = b.commande_installation(["cv2", "scipy", "PIL"], tmp_path, python="/q/python3", numpy_version="1.26.4")
    assert cmd == f'"/q/python3" -m pip install --target "{tmp_path}" opencv-python-headless scipy Pillow numpy==1.26.4'


def test_rien_a_installer():
    assert b.commande_installation([], Path("x")) == ""
    assert b.commande_pour([_r("pdal (CLI)", False, "introuvable")]) == ""


def test_dossier_dans_le_profil(tmp_path):
    assert b.dossier_bibliotheques(tmp_path) == tmp_path / "archeologia" / "bibliotheques"


def test_ajoute_en_fin_de_chemin_une_fois(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "path", ["a", "b"])
    assert b.ajouter_au_chemin(tmp_path)
    assert not b.ajouter_au_chemin(tmp_path)
    assert sys.path == ["a", "b", str(tmp_path)]
    assert not b.ajouter_au_chemin(tmp_path / "absent")


def test_python_de_qgis_quand_sys_executable_est_qgis(tmp_path, monkeypatch):
    py = tmp_path / "Contents" / "MacOS" / "bin" / "python3"
    py.parent.mkdir(parents=True)
    py.write_text("")
    monkeypatch.setattr(sys, "executable", str(tmp_path / "Contents" / "MacOS" / "QGIS"))
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "ailleurs"))
    assert b.python_de_qgis() == str(py)


def test_le_plugin_charge_le_dossier_au_demarrage():
    src = (Path(__file__).resolve().parents[2] / "main.py").read_text(encoding="utf-8")
    assert "ajouter_au_chemin(dossier_bibliotheques(" in src


def test_bandeau_porte_la_commande_echappee():
    from app.services.vocabulaire import bandeau_controles_en_echec

    texte = bandeau_controles_en_echec(["python:scipy"], '"/q/python3" -m pip install scipy<2')
    assert "<code>&quot;/q/python3&quot; -m pip install scipy&lt;2</code>" in texte
    assert "<code>" not in bandeau_controles_en_echec(["python:scipy"])
