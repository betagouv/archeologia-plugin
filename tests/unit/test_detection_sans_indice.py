"""Détection dont l'indice n'a pas été produit (2026-11-27).

Constat : un indice absent faisait écrire, une fois par modèle, « Computer Vision: dossier RVT/TIF non trouvé
pour LD: D:\…\tif », puis « Détection terminée : aucune zone d'intérêt détectée » et « ✅ Traitement terminé »,
alors qu'aucun modèle n'avait tourné.
"""
from types import SimpleNamespace

from app.run_context import build_run_context
from app.services.cv_post_service import run_cv_post_loop


class _Reporter:
    def __init__(self):
        self.lignes = []

    def __getattr__(self, nom):
        return lambda *a, **k: self.lignes.append((nom, " ".join(str(x) for x in a)))


def _lancer(tmp_path, runs, monkeypatch, executes=()):
    ctx = build_run_context({
        "app": {"files": {"data_mode": "ign_laz", "output_dir": str(tmp_path)}},
        "processing": {"products": {"MNT": True, "LD": True}},
        "computer_vision": {"enabled": True, "runs": runs},
    })
    for rvt in executes:   # indice produit : le dossier existe, l'inférence est simulée
        from pipeline.output_paths import resolve_rvt_tif_dir
        resolve_rvt_tif_dir(tmp_path, rvt, {}, {}).mkdir(parents=True)
    monkeypatch.setattr("pipeline.modes.existing_rvt.run_existing_rvt",
                        lambda **kw: SimpleNamespace(total_detections=0, cv_stats={"images_inferees": 1}))
    rep, stats = _Reporter(), []
    run_cv_post_loop(ctx=ctx, output_structure={}, rvt_params={}, reporter=rep,
                     cancel=SimpleNamespace(is_cancelled=lambda: False), slog=None, stats_out=stats)
    return rep.lignes, stats


RUNS = [{"model": "modele_a", "target_rvt": "LD", "selected_classes": ["c"]},
        {"model": "modele_b", "target_rvt": "LD", "selected_classes": ["c"]}]


def test_une_phrase_par_indice_et_pas_de_chemin(tmp_path, monkeypatch):
    lignes, _ = _lancer(tmp_path, RUNS, monkeypatch)
    vues = [t for k, t in lignes if k in ("user_warning", "error", "user_info")]
    phrases = [t for t in vues if "n'a pas été produit" in t]
    assert len(phrases) == 1
    assert "« modele_a »" in phrases[0] and "« modele_b »" in phrases[0] and "LD" in phrases[0]
    assert not any("RVT/TIF non trouvé" in t for k, t in lignes if k != "info")   # le chemin : journal complet


def test_aucune_analyse_n_a_tourne(tmp_path, monkeypatch):
    lignes, stats = _lancer(tmp_path, RUNS, monkeypatch)
    textes = [t for _k, t in lignes]
    assert not any("aucune zone d'intérêt" in t for t in textes)
    assert any("Aucune détection n'a tourné" in t for t in textes)
    # Fin non ✓ : la finalisation lit moteur "none" (Détection impossible, rapport, traitement.json).
    assert [s["moteur"] for s in stats] == ["none", "none"]
    assert all("LD" in s["motif"] for s in stats)


def test_une_analyse_a_tourne_message_habituel(tmp_path, monkeypatch):
    runs = RUNS + [{"model": "modele_c", "target_rvt": "SVF", "selected_classes": ["c"]}]
    lignes, stats = _lancer(tmp_path, runs, monkeypatch, executes=("SVF",))
    textes = [t for _k, t in lignes]
    assert not any("Aucune détection n'a tourné" in t for t in textes)
    assert sum(1 for s in stats if s.get("moteur") == "none") == 2


def test_renvoi_au_depannage(tmp_path, monkeypatch):
    from app.services.aide import rubrique_depannage

    lignes, _ = _lancer(tmp_path, RUNS, monkeypatch)
    for texte in (t for _k, t in lignes if "n'a pas été produit" in t or "Aucune détection n'a tourné" in t):
        assert rubrique_depannage(texte) == "Un modèle n'a pas tourné", texte


def test_fin_ne_pretend_pas_des_produits_absents():
    """Recette 86.4 en séance (2026-11-27) : la panne de LD fait échouer la dalle entière ; la fin disait
    « Les produits sont calculés » à côté de « 0 dalle traitée, sur 1 prévues »."""
    from app.services.rapport_run import fin_detection_impossible

    runs = [{"moteur": "none"}]
    assert fin_detection_impossible(runs, data_mode="existing_mnt", tiles_processed=1, tiles_total=1).startswith(
        "Les produits sont calculés ; aucune détection")
    rien = fin_detection_impossible(runs, data_mode="existing_mnt", tiles_processed=0, tiles_total=1)
    assert "Les produits sont calculés" not in rien and "aucune dalle" in rien.lower()
    # Indices fournis : rien à calculer, les images comptées sont celles de la détection.
    assert fin_detection_impossible(runs, data_mode="existing_rvt", tiles_processed=0, tiles_total=2).startswith("Les produits")
    # Nombre de dalles inconnu : on ne conclut pas à leur absence.
    assert fin_detection_impossible(runs, data_mode="", tiles_processed=0, tiles_total=None).startswith("Les produits")
    assert "autres modèles ont détecté" in fin_detection_impossible(
        [{"moteur": "none"}, {"moteur": "binaire"}], data_mode="ign_laz", tiles_processed=3, tiles_total=3)
