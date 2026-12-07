"""Dossier de sortie trop profond pour Windows : refusé avant le lancement.

Constat du 2026-12-02 : dossier de sortie de 131 caractères, cinq modèles. Les fichiers des deux modèles au
nom le plus long dépassaient 259 caractères (265 et 269) : leurs détections ont été perdues après vingt minutes
de calcul, les trois autres (258, 258, 259) sont passés. Les longueurs ci-dessous sont celles de ce traitement.
"""
from __future__ import annotations

from pathlib import Path

from app.services.sorties_prevues import (
    LIMITE_CHEMIN_WINDOWS,
    erreur_chemin_trop_long,
    plus_long_chemin,
)

LD = "LD_A15_Rmin10_Rmax20_H1p7_V1"
MSTP = "MSTP_L3-21_M23-203_B100-400_Li1p2"
RACINE = "C:/" + "x" * 128   # 131 caractères, comme le dossier du constat


def test_longueurs_mesurees_sur_le_traitement_du_constat():
    # \technique\detection\depressions_grandes_seg_ld_v1\annotated_images\LHD_FXX_0780_6350_LD_…_A_LAMB93_detections.pgw
    assert plus_long_chemin([LD], [("depressions_grandes_seg_ld_v1", LD)], images_annotees=True, nuages=True) == 138
    assert plus_long_chemin([LD], [("tranchees_seg_ld_v1", LD)], images_annotees=True, nuages=True) == 128
    # sans images annotées : \technique\detection\<modèle>\raw_detections\<dalle>_<indice>_A_LAMB93.json
    assert plus_long_chemin([LD], [("depressions_grandes_seg_ld_v1", LD)], images_annotees=False, nuages=True) == 126
    # sans détection : \livrable\indices\MSTP_…\tif\LHD_FXX_0780_6350_MSTP_…_A_LAMB93.tif
    assert plus_long_chemin([LD, MSTP], [], images_annotees=False, nuages=True) == 120


def test_refus_au_dela_de_la_limite_seulement():
    assert LIMITE_CHEMIN_WINDOWS == 259
    assert erreur_chemin_trop_long(Path(RACINE), 128) is None            # 259 : écrit, vu le 2026-12-02
    erreur = erreur_chemin_trop_long(Path(RACINE), 138)                   # 269 : refusé
    assert erreur and "269" in erreur and "259" in erreur and "10 caractères" in erreur


def _config(sortie: str) -> dict:
    return {
        "app": {"files": {"data_mode": "ign_laz", "output_dir": sortie}},
        "processing": {"products": {"LD": True}},
        "computer_vision": {
            "enabled": True,
            "generate_annotated_images": True,
            "runs": [{"model": "depressions_grandes_seg_ld_v1", "target_rvt": "LD", "selected_classes": None}],
        },
    }


def test_verification_avant_lancement(monkeypatch):
    from app import run_context as rc

    def erreurs(sortie: str):
        return [e for e in rc.validate_run_context(rc.build_run_context(_config(sortie)))[0] if "trop profond" in e]

    monkeypatch.setattr(rc, "_WINDOWS", True)
    assert len(erreurs(RACINE)) == 1 and "269" in erreurs(RACINE)[0]
    assert erreurs("C:/" + "x" * 118) == []      # 121 + 138 = 259 : accepté
    monkeypatch.setattr(rc, "_WINDOWS", False)   # macOS, Linux : pas de limite à 260
    assert erreurs(RACINE) == []
