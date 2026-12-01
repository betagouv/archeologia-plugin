"""« Ajouter le contexte moderne » depuis l'étape 6, pour les traitements anciens (demande du 2026-12-01).

Le bouton n'existait qu'en fin de traitement ; sa logique (fichier local, sinon lecture en direct sur la zone
étudiée, groupe de l'analyse, message) est extraite dans ``fonds_page.ajouter_contexte_du_traitement``,
partagée par la fin de traitement et l'étape 6.
"""
from pathlib import Path

from src.app.services.fonds_publics import message_ajout_contexte

RACINE = Path(__file__).resolve().parents[2]


def test_message_local_direct_deja_et_rien():
    local = message_ajout_contexte(6, 0, local=True)
    assert local.startswith("Contexte moderne : 6 données ajoutées") and "livrable/contexte" in local
    direct = message_ajout_contexte(1, 0, local=False, absentes=["Pistes d'aérodrome"])
    assert "1 donnée ajoutée" in direct and "Sans objet dans la zone étudiée, donc pas ajoutée : Pistes" in direct
    assert message_ajout_contexte(0, 4, local=True) == "Contexte moderne : ces données sont déjà dans le projet."
    assert "aucune donnée n'a pu être ajoutée" in message_ajout_contexte(0, 0, local=False)
    assert "Indisponible (service sans réponse) : Bâtiments." in message_ajout_contexte(
        2, 0, local=False, indisponibles=["Bâtiments"])


def test_une_seule_logique_pour_la_fin_de_traitement_et_l_etape_6():
    vue = (RACINE / "src/ui/run_view.py").read_text(encoding="utf-8")
    etape6 = (RACINE / "src/ui/steps/step_6_resultats.py").read_text(encoding="utf-8")
    page = (RACINE / "src/ui/fonds_page.py").read_text(encoding="utf-8")
    assert "def ajouter_contexte_du_traitement(" in page
    assert "ajouter_contexte_du_traitement(" in vue and "ajouter_contexte_du_traitement(" in etape6
    assert 'QPushButton("Ajouter le contexte moderne")' in etape6
