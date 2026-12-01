"""Une détection qui lit un indice non coché à l'étape 2 bloque le lancement (2026-11-27).

Constat (ign_laz) : LD décoché, 4 modèles sur LD gardés ; l'étape 4 laissait lancer, chaque modèle échouait
après le calcul sur « dossier RVT/TIF non trouvé pour LD », puis « ✅ Traitement terminé ».
"""
import pytest

from app.run_context import build_run_context, cle_produit_rvt, validate_run_context
from app.services.validation_ui import ETAPE_IMAGES, champ_de_l_erreur, classer_erreurs

MODELES = ["crateres_seg_ld_v1", "enclos_fr_seg_ld_v1", "lineaires_seg_v3_1", "ponctuelles_2cl_det_ld_v1"]


def _ctx(tmp_path, *, mode="ign_laz", ld=False, runs=None, cv=True):
    entree = tmp_path / "dalles.txt"
    entree.write_text("x")
    (tmp_path / "rvt").mkdir(exist_ok=True)
    files = {"data_mode": mode, "output_dir": str(tmp_path / "sortie"), "input_file": str(entree),
             "existing_mnt_dir": str(tmp_path), "existing_rvt_dir": str(tmp_path / "rvt")}
    if runs is None:
        runs = [{"model": m, "target_rvt": "LD", "selected_classes": ["c"]} for m in MODELES]
    return build_run_context({
        "app": {"files": files},
        "processing": {"products": {"MNT": True, "LD": ld, "SVF": True}},
        "computer_vision": {"enabled": cv, "runs": runs},
    })


def _erreurs_indice(ctx):
    return [e for e in validate_run_context(ctx)[0] if "lisent l'indice" in e or "lit l'indice" in e]


def test_ld_decoche_bloque_une_ligne_par_indice(tmp_path):
    # Modèles fabriqués : la CI n'a pas les modèles installés (data/models est gitignoré).
    runs = []
    for i, nom in enumerate(["Cratères d'obus (LD)", "Enclos (LD)", "Structures linéaires", "Ponctuelles"]):
        dossier = tmp_path / "modeles" / f"modele_{i}"
        dossier.mkdir(parents=True)
        (dossier / "model_card.yaml").write_text(f'display_name: "{nom}"' + chr(10), encoding="utf-8")
        runs.append({"model": str(dossier), "target_rvt": "LD", "selected_classes": ["c"]})
    erreurs = _erreurs_indice(_ctx(tmp_path, runs=runs))
    assert len(erreurs) == 1
    e = erreurs[0]
    assert "4 modèles" in e and "LD" in e and "étape 2" in e and "étape 3" in e
    assert "Cratères d'obus (LD)" in e and "modele_0" not in e   # nom d'affichage, pas l'identifiant du dossier


def test_ld_coche_rien(tmp_path):
    assert _erreurs_indice(_ctx(tmp_path, ld=True)) == []


@pytest.mark.parametrize("mode", ["local_laz", "existing_mnt"])
def test_autres_modes_calcules(tmp_path, mode):
    assert len(_erreurs_indice(_ctx(tmp_path, mode=mode))) == 1


def test_existing_rvt_rien(tmp_path):
    assert _erreurs_indice(_ctx(tmp_path, mode="existing_rvt")) == []


def test_detection_desactivee_rien(tmp_path):
    assert _erreurs_indice(_ctx(tmp_path, cv=False)) == []


def test_analyse_a_zero_classe_ignoree(tmp_path):
    runs = [{"model": "crateres_seg_ld_v1", "target_rvt": "LD", "selected_classes": []}]
    assert _erreurs_indice(_ctx(tmp_path, runs=runs)) == []


def test_un_seul_modele_au_singulier_et_cle_normalisee(tmp_path):
    runs = [{"model": "m", "target_rvt": "m-hs", "selected_classes": ["c"]}]
    ctx = _ctx(tmp_path, runs=runs)   # M_HS non coché
    erreurs = _erreurs_indice(ctx)
    assert len(erreurs) == 1 and "« m »" in erreurs[0] and "M-HS" in erreurs[0]


@pytest.mark.parametrize("brut, cle", [("LD", "LD"), ("ld", "LD"), ("ldo", "LD"), ("M-HS", "M_HS"),
                                       ("m_hs", "M_HS"), ("mdh", "M_HS"), ("SLO", "SLO"), ("slope", "SLO")])
def test_cle_produit_rvt(brut, cle):
    assert cle_produit_rvt(brut) == cle


def test_les_modeles_installes_portent_une_cle_produit():
    """Le contrôle compare target_rvt aux produits : un modèle installé dont l'indice n'est pas une clé produit
    bloquerait à tort."""
    from app.run_context import _ALL_PRODUCTS
    from app.services.model_orchestrator import discover_installed_models

    from pathlib import Path

    modeles = discover_installed_models(Path(__file__).resolve().parents[2] / "data" / "models")
    if not modeles:
        pytest.skip("aucun modèle installé sur ce poste")
    for m in modeles:
        assert cle_produit_rvt(m.target_rvt) in _ALL_PRODUCTS, (m.name, m.target_rvt)


def test_rangee_sous_l_etape_2(tmp_path):
    erreurs = _erreurs_indice(_ctx(tmp_path))
    assert classer_erreurs(erreurs) == {ETAPE_IMAGES: erreurs}
    assert champ_de_l_erreur(erreurs[0]) == "images"
