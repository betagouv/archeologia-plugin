"""Bibliothèques Python manquantes : un dossier propre au plugin et la commande pour le remplir.

Portage macOS/Linux (2026-11-27). Retours de séance : QGIS n'utilise pas le Python du système, donc ce qu'on
installe « sur le système » ne se voit pas, et le QGIS de macOS n'embarque plus scipy ni matplotlib. On
n'écrit ni dans le Python du système (Debian et Ubuntu récents le refusent à pip) ni dans celui de QGIS :
les bibliothèques vont dans ``<profil QGIS>/archeologia/bibliotheques``, posé en **fin** de ``sys.path`` au
chargement du plugin — ce que QGIS livre (numpy, GDAL) reste prioritaire.

Pur : aucun import Qt ni QGIS en tête de module.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Iterable, List, Optional

#: Module importé → paquet pip.
PAQUETS_PIP = {
    "PIL": "Pillow",
    "cv2": "opencv-python-headless",
    "yaml": "PyYAML",
    "osgeo": "GDAL",
}

#: Ce que le binaire de détection Linux (``onnxruntime-gpu``, CUDA 12 / cuDNN 9) cherche pour ouvrir une carte
#: NVIDIA — la liste de l'extra ``onnxruntime-gpu[cuda,cudnn]``, relevée le 2026-12-08 (≈ 3 Go installés).
PAQUETS_CUDA = ("nvidia-cudnn-cu12", "nvidia-cublas-cu12", "nvidia-cuda-runtime-cu12", "nvidia-cuda-nvrtc-cu12",
                "nvidia-cufft-cu12", "nvidia-curand-cu12", "nvidia-nvjitlink-cu12")

_MODULE_ABSENT = re.compile(r"No module named '([\w.]+)'")


def dossier_bibliotheques(dossier_profil: Optional[Path] = None) -> Path:
    """``<profil QGIS>/archeologia/bibliotheques`` ; hors QGIS, sous le dossier personnel."""
    if dossier_profil is None:
        try:
            from qgis.core import QgsApplication  # import différé

            dossier_profil = Path(QgsApplication.qgisSettingsDirPath())
        except Exception:  # noqa: BLE001 — hors QGIS
            dossier_profil = Path.home()
    return Path(dossier_profil) / "archeologia" / "bibliotheques"


def ajouter_au_chemin(dossier: Path) -> bool:
    """Pose ``dossier`` en fin de ``sys.path`` s'il existe (une fois)."""
    d = str(dossier)
    if Path(d).is_dir() and d not in sys.path:
        sys.path.append(d)
        return True
    return False


def modules_manquants(resultats: Iterable) -> List[str]:
    """Modules Python absents d'après les contrôles en échec : ``python:<module>``, ou un « No module named »
    dans le détail (moteur d'indices intégré : scipy, matplotlib…)."""
    mods: List[str] = []
    for r in resultats:
        if r.ok:
            continue
        if r.name.startswith("python:"):
            mod = r.name.split(":", 1)[1]
        else:
            trouve = _MODULE_ABSENT.search(r.details or "")
            mod = trouve.group(1).split(".")[0] if trouve else ""
        if mod and mod not in mods:
            mods.append(mod)
    return mods


def python_de_qgis() -> str:
    """L'interpréteur Python de QGIS (``sys.executable`` est souvent l'exécutable de QGIS lui-même)."""
    exe = Path(sys.executable)
    if exe.name.lower().startswith("python"):
        return str(exe)
    prefixe = Path(sys.prefix)
    for candidat in (prefixe / "bin" / "python3", exe.parent / "bin" / "python3", prefixe / "python.exe",
                     exe.parent / "python3"):
        if candidat.is_file():
            return str(candidat)
    return "python3"


def commande_installation(modules: Iterable[str], dossier: Path, python: Optional[str] = None,
                          numpy_version: Optional[str] = None) -> str:
    """La commande pip qui installe ``modules`` dans ``dossier`` ; vide s'il n'y a rien à installer.

    ``numpy_version`` (celle de QGIS) est épinglée : pip choisit alors des versions compilées pour ce numpy-là,
    celui qui sera chargé (il passe avant le dossier dans ``sys.path``)."""
    paquets = [PAQUETS_PIP.get(m, m) for m in modules]
    if not paquets:
        return ""
    if numpy_version:
        paquets.append(f"numpy=={numpy_version}")
    return f'"{python or python_de_qgis()}" -m pip install --target "{dossier}" ' + " ".join(paquets)


def commande_pour(resultats: Iterable) -> str:
    """La commande à proposer pour les contrôles d'avant lancement ``resultats`` ; vide si rien ne manque."""
    mods = modules_manquants(resultats)
    if not mods:
        return ""
    try:
        import numpy

        version = numpy.__version__
    except ImportError:
        version = None
    return commande_installation(mods, dossier_bibliotheques(), numpy_version=version)


def dossiers_cuda(dossier: Optional[Path] = None) -> List[str]:
    """Les ``nvidia/*/lib`` posés par pip dans le dossier des bibliothèques (``PAQUETS_CUDA``) : à mettre dans
    ``LD_LIBRARY_PATH`` du binaire de détection, qui ne les trouve pas seul. Vide s'il n'y en a pas."""
    racine = Path(dossier) if dossier is not None else dossier_bibliotheques()
    return sorted(str(d) for d in racine.glob("nvidia/*/lib") if d.is_dir())


def commande_cuda(dossier: Optional[Path] = None, python: Optional[str] = None) -> str:
    """La commande pip qui pose CUDA 12 et cuDNN 9 dans le dossier des bibliothèques (manuel, Linux)."""
    cible = dossier if dossier is not None else dossier_bibliotheques()
    return f'"{python or python_de_qgis()}" -m pip install --target "{cible}" ' + " ".join(PAQUETS_CUDA)
