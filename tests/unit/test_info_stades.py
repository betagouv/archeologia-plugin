"""Un « i » par étape de la frise de « Vos données » (demande du 2026-12-01) : ce que l'étape attend, ce que le
plugin calcule à partir de là, ce dont il a besoin — sans avoir à choisir le point de départ pour le lire."""
import re
from pathlib import Path

from app.services.source_modes import aide_stade, pipeline_stages

RACINE = Path(__file__).resolve().parents[2]


def test_chaque_etape_a_son_texte():
    for st in pipeline_stages():
        texte = aide_stade(st.id)
        assert texte.startswith(f"<b>{st.label}</b>") and len(texte) > 120, st.id


def test_jamais_d_estimation_de_duree_ni_de_volume():
    # règle du dépôt : aucune durée ni RAM estimée dans l'interface
    for st in pipeline_stages():
        assert not re.search(r"\d+\s*(min|h|heures?|Go|Mo|secondes?)\b", aide_stade(st.id)), st.id


def test_la_frise_pose_un_i_sur_chaque_etape():
    src = (RACINE / "src/ui/steps/step_1_source.py").read_text(encoding="utf-8")
    assert "aide=aide_stade(st.id)" in src
    bouton = (RACINE / "src/ui/widgets/stage_button.py").read_text(encoding="utf-8")
    assert "InfoButton(" in bouton and "QToolTip.showText(" in bouton
