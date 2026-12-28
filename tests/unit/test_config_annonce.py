"""Annonce d'une configuration importée, chargée ou remise par défaut (demande du 2026-12-28)."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.services.config_annonce import est_une_configuration, lignes_annonce, source_introuvable

WIZARD = Path(__file__).resolve().parents[2] / "src" / "ui" / "wizard_dialog.py"


def _config(mode="existing_mnt", cle="existing_mnt_dir", source="D:/mnt", produits=("MNT", "SVF"), structures=()):
    return {"app": {"files": {"data_mode": mode, cle: source}},
            "processing": {"products": {"MNT": "MNT" in produits, "SVF": "SVF" in produits, "LD": False}},
            "computer_vision": {"enabled": bool(structures), "selected_entities": list(structures)}}


@pytest.mark.parametrize("charge", [
    [], "texte", 3, None, {}, {"type": "FeatureCollection", "features": []}, {"app": []},
    {"ui_config": {"autre": 1}}, {"app": {}, "processing": "MNT"},
])
def test_un_autre_json_est_refuse(charge):
    assert not est_une_configuration(charge)


@pytest.mark.parametrize("charge", [
    _config(), {"processing": {"products": {}}}, {"ui_config": _config(), "plugin_version": "x"},
])
def test_une_configuration_partielle_ou_une_trace_est_acceptee(charge):
    assert est_une_configuration(charge)


def test_l_annonce_dit_le_mode_les_produits_et_la_detection():
    assert lignes_annonce("T", _config(), lambda c: True) == ["T", "MNT existant · 2 produits · sans détection"]
    un = _config(produits=("MNT",), structures=("enclos",))
    assert lignes_annonce("T", un, lambda c: True)[1] == "MNT existant · 1 produit · 1 structure à chercher"
    assert "aucun produit" in lignes_annonce("T", _config(produits=()), lambda c: True)[1]


def test_des_indices_existants_n_annoncent_pas_de_produits():
    c = _config("existing_rvt", "existing_rvt_dir", structures=("enclos", "tumulus"))
    assert lignes_annonce("T", c, lambda c: True)[1] == "Indices de visualisation existants · 2 structures à chercher"


def test_des_structures_cochees_detection_eteinte_ne_comptent_pas():
    c = _config(structures=("enclos",))
    c["computer_vision"]["enabled"] = False
    assert lignes_annonce("T", c, lambda c: True)[1].endswith("sans détection")


def test_la_source_absente_du_poste_est_dite_la_source_vide_non(tmp_path):
    absente = str(tmp_path / "chez_un_collegue")
    c = _config(source=absente)
    assert source_introuvable(c) == absente
    assert lignes_annonce("T", c)[-1] == "⚠ Source introuvable sur ce poste : indiquez la vôtre."
    assert source_introuvable(_config(source=str(tmp_path))) == ""
    assert source_introuvable(_config(source="")) == ""
    assert source_introuvable({}) == ""


def test_enregistrer_renommer_supprimer_se_confirment():
    src = WIZARD.read_text(encoding="utf-8")
    corps = src[src.index("def _save_config_file("):src.index("def _rebuild_config_menu(")]
    # « existait déjà » se lit AVANT d'écrire, sinon tout enregistrement serait un remplacement.
    assert corps.index("self._store.exists(nom)") < corps.index("self._store.save(") < corps.index("show_toast(")
    gestion = (WIZARD.parent / "dialogs" / "config_dialogs.py").read_text(encoding="utf-8")
    for debut, fin in (("def _rename(", "def _delete("), ("def _delete(", "def _open_folder(")):
        assert "show_toast(" in gestion[gestion.index(debut):gestion.index(fin)]


def test_les_trois_entrees_du_menu_annoncent():
    src = WIZARD.read_text(encoding="utf-8")
    for debut, fin in (("def _load_saved_config(", "def _reset_to_defaults("), ("def _reset_to_defaults(", "def _manage_configs("),
                       ("def _load_config_file(", "def _remplacer_la_config(")):
        assert "self._remplacer_la_config(" in src[src.index(debut):src.index(fin)]
    corps = src[src.index("def _remplacer_la_config("):src.index("def _signaler_ecretages(")]
    assert corps.index("est_une_configuration(") < corps.index("self._apply_config(") < corps.index("self._goto_step(1)")
