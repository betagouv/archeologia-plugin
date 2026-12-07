"""Plancher des contours du moteur (décision de l'utilisateur, 2026-12-03).

La segmentation RF-DETR jetait tout contour de moins de 10 px² (2,5 m² à 0,5 m) avant même d'écrire les couches,
sans passer par « Écartées ». Mesuré sur 700 tuiles de test de cratères avec la fonction du plugin
(D:/brouillons/etude_plancher/rapport.md) : rappel 0,34 avec ce plancher, 0,65 sans ; les cratères perdus avaient
une confiance médiane de 0,61. Les cratères n'ont plus qu'un garde-fou géométrique (trois points, aire non nulle) ;
les autres classes gardent leur plancher. La clé du cache des détections change pour les seuls modèles concernés.
"""
from __future__ import annotations

import json

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("shapely")

from pipeline.cv.computer_vision_onnx import PLANCHER_CONTOUR_PX, plancher_contour_px  # noqa: E402
from pipeline.cv.runner_cache import cle_cache_detections  # noqa: E402


def test_les_crateres_n_ont_plus_de_plancher():
    for nom in ("cratere", "cratere_obus", "Cratères", "crater"):
        assert plancher_contour_px(nom) == 0.0, nom
    for nom in ("tranchees_et_boyaux", "parcellaire", "depression_circulaire_grande", "enclos", "regroupement_crateres"):
        assert plancher_contour_px(nom) == PLANCHER_CONTOUR_PX == 10.0, nom


def _modele(tmp_path, classes):
    w = tmp_path / "m" / "weights"
    w.mkdir(parents=True)
    (w / "best.onnx").write_bytes(b"onnx")
    (tmp_path / "m" / "classes.txt").write_text("\n".join(classes), encoding="utf-8")
    return w / "best.onnx"


def test_la_cle_du_cache_change_pour_les_seuls_modeles_de_crateres(tmp_path):
    cfg = {"confidence_threshold": 0.29}
    crateres = cle_cache_detections(cfg, _modele(tmp_path / "a", ["cratere"]), "binaire")
    tranchees = cle_cache_detections(cfg, _modele(tmp_path / "b", ["tranchees_et_boyaux"]), "binaire")
    assert crateres["plancher_px"] == {"cratere": 0.0}
    assert "plancher_px" not in tranchees          # cache des autres modèles inchangé : pas de ré-inférence
    json.dumps(crateres)


def test_l_extraction_garde_un_petit_cratere_et_jette_une_petite_tranchee():
    """Une tache de 3 × 3 pixels a un contour de 4 px² : gardée sans plancher, jetée à 10 px² ; un contour sans
    aire ou de moins de trois points ne fait jamais un polygone."""
    from pipeline.cv.computer_vision_onnx import _contour_retenu
    assert _contour_retenu(4.0, 4, plancher_contour_px("cratere"))
    assert not _contour_retenu(4.0, 4, plancher_contour_px("tranchees_et_boyaux"))
    assert not _contour_retenu(0.0, 2, 0.0) and not _contour_retenu(0.0, 4, 0.0) and not _contour_retenu(4.0, 2, 0.0)
    assert _contour_retenu(10.0, 4, 10.0)                       # 10 px² passaient déjà
