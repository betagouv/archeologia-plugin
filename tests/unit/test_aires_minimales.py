"""Aires minimales par défaut des structures (décision de l'utilisateur du 2026-12-03, étude du même jour :
D:/brouillons/etude_aires_min/rapport.md — la plus grande aire qui ne perd presque aucun objet réel du corpus ni
aucun vrai positif à l'évaluation, ajustée par l'utilisateur). Une détection plus petite n'est pas supprimée :
elle passe dans « Écartées » avec sa raison. Cratères et tranchées : rien (le moteur jette les contours de moins de
10 px des tranchées ; les cratères n'ont plus ce plancher depuis le 2026-12-03, test_plancher_contours)."""
import ast
import json
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
ATTENDUES = {
    "depression_circulaire_grande": 5, "charbonniere": 20, "four": 20, "enclos": 30, "enclos_circulaire": 40,
    "chemin_creux": 20, "parcellaire": 70, "talus_fosse": 20,     # parcellaire : 70 m², décision du 2026-12-11
}


def test_aires_minimales_par_defaut_du_catalogue():
    entites = json.loads((RACINE / "data" / "entities_catalog.json").read_text(encoding="utf-8"))["entities"]
    aires = {e["id"]: e.get("min_area_m2") for e in entites}
    for ident, aire in ATTENDUES.items():
        assert aires[ident] == aire, ident
    for ident in ("cratere", "tranchees_et_boyaux", "regroupement_crateres"):
        assert aires.get(ident) is None, ident          # défaut du modèle (0) ; un regroupement a sa propre aire


def test_le_filtre_d_aire_passe_apres_la_fusion():
    """Demande de l'utilisateur : pour les linéaires, le filtre d'aire s'applique après la fusion des fragments.
    La fusion (entre dalles, en deux passes autour du seuil) se fait à la conversion ; le filtre du run vient
    ensuite sur les GeoPackages écrits, puis celui de chaque structure après le run."""
    src = (RACINE / "src" / "pipeline" / "cv" / "runner_shapefiles.py").read_text(encoding="utf-8")
    arbre = ast.parse(src)
    appels = [(n.lineno, n.func.id if isinstance(n.func, ast.Name) else getattr(n.func, "attr", ""))
              for n in ast.walk(arbre) if isinstance(n, ast.Call)]
    conversion = min(ligne for ligne, nom in appels if nom == "create_shapefile_from_detections")
    filtre = min(ligne for ligne, nom in appels if nom == "_filter_gpkg_by_min_area")
    assert conversion < filtre
    conv = (RACINE / "src" / "pipeline" / "cv" / "conversion_shp.py").read_text(encoding="utf-8")
    assert "data_by_class_name = postprocess_geo_detections(" in conv   # la fusion vit dans la conversion
    rvt = (RACINE / "src" / "pipeline" / "modes" / "existing_rvt.py").read_text(encoding="utf-8")
    assert rvt.index("_filtrer_aires_par_entite(output_dir, cv_config, log)") > rvt.index("= run_cv_on_folder(")
