"""``dev/controle_flux.py`` doit tourner sur un poste sans ``data/demo_catalogue`` (clone neuf, dossier restauré le
2026-12-11 : ni ce catalogue ni ``local_catalogue`` ne sont dans git ou dans le ZIP). Le script s'arrêtait sur
``FileNotFoundError`` avant d'avoir contrôlé un seul fond public ; il fait maintenant comme l'onglet
(``visualisation_tab``) : catalogue vide quand le fichier manque."""
import ast
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "dev" / "controle_flux.py"


def test_le_catalogue_des_indices_absent_n_arrete_pas_le_controle():
    arbre = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    main = next(n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == "main")
    affectations = [n for n in ast.walk(main) if isinstance(n, ast.Assign)
                    and any(isinstance(c, ast.Name) and c.id == "cat" for c in n.targets)]
    premiere = min(affectations, key=lambda n: n.lineno)
    assert isinstance(premiere.value, ast.IfExp), "le catalogue par défaut se lit seulement s'il existe"
    assert "is_file" in ast.dump(premiere.value.test) and "Catalogue" in ast.dump(premiere.value.orelse)
