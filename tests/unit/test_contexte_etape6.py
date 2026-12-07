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


def test_seules_les_donnees_du_fichier_sont_proposees(tmp_path):
    """Séance du 2026-12-07 : le fichier de contexte d'un traitement ne garde que les données qui ont un objet
    dans la zone (7 couches sur 20 ici). Les 13 autres étaient tentées quand même, échouaient, et le message
    les disait « Indisponibles (service sans réponse) » alors qu'aucun service n'est interrogé."""
    import sqlite3

    from src.app.services.contexte_gpkg import COUCHE_PAR_FOND, sources_du_fichier

    gpkg = tmp_path / "contexte_moderne.gpkg"
    base = sqlite3.connect(gpkg)
    base.execute("create table gpkg_contents (table_name text)")
    base.executemany("insert into gpkg_contents values (?)", [("batiment",), ("haie",), ("inconnue",)])
    base.commit()
    base.close()
    sources = sources_du_fichier(gpkg)
    assert sorted(v.rsplit("=", 1)[1] for v in sources.values()) == ["batiment", "haie"]
    assert set(sources) < set(COUCHE_PAR_FOND) and all(v.startswith(f"{gpkg}|layername=") for v in sources.values())
    assert sources_du_fichier(tmp_path / "absent.gpkg") == {}
    page = (RACINE / "src" / "ui" / "fonds_page.py").read_text(encoding="utf-8")
    assert "locales = sources_du_fichier(gpkg)" in page
