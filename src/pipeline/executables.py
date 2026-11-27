"""Où trouver pdal et les outils GDAL (portage macOS/Linux, 2026-11-27).

Sous Windows le lanceur OSGeo4W met son ``bin`` dans le PATH ; le QGIS de macOS (bundle ``QGIS.app``), et
parfois celui de Linux, ne le font pas : ``shutil.which`` seul les déclarait « manquants » alors qu'ils sont
livrés avec QGIS. On cherche donc dans le PATH, puis à côté du Python et du préfixe de QGIS.
Seul point d'accès aux exécutables externes du pipeline (``test_executables`` y veille).
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path
from typing import List, Optional


def _dossiers_qgis() -> List[Path]:
    """Dossiers ``bin`` probables de l'installation de QGIS, du plus sûr au moins sûr."""
    exe = Path(sys.executable)
    prefixe = Path(sys.prefix)
    dossiers = [exe.parent, prefixe / "bin", prefixe / "Library" / "bin"]   # Library/bin : conda sous Windows
    if os.environ.get("OSGEO4W_ROOT"):
        dossiers.append(Path(os.environ["OSGEO4W_ROOT"]) / "bin")
    try:
        from qgis.core import QgsApplication  # import différé : absent hors QGIS

        qgis_prefixe = Path(QgsApplication.prefixPath())
        dossiers += [qgis_prefixe / "bin", qgis_prefixe.parent / "bin"]
    except Exception:  # noqa: BLE001 — hors QGIS, ou QgsApplication non initialisée
        pass
    # Bundle macOS : …/QGIS.app/Contents/MacOS/bin, quel que soit le Python qui tourne dans le bundle.
    for parent in exe.parents:
        if parent.name == "Contents" and parent.parent.suffix == ".app":
            dossiers += [parent / "MacOS" / "bin", parent / "MacOS"]
            break
    return dossiers


def trouver_executable(nom: str) -> Optional[str]:
    """Chemin de ``nom`` (``pdal``, ``gdalwarp``…) ou None. Le PATH d'abord, puis les dossiers de QGIS."""
    trouve = shutil.which(nom)
    if trouve:
        return trouve
    dossiers = os.pathsep.join(str(d) for d in _dossiers_qgis() if d.is_dir())
    return shutil.which(nom, path=dossiers) if dossiers else None
