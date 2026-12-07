"""Étape 1 : le message sous le dossier des résultats dit ce qui manque et le geste (lot 2 de l'interface
rationalisée), sans nommer les dossiers internes du plugin (refonte du 2026-12-04). La source, elle, est dite
par l'aperçu : ``test_zone_etude.py``."""
from app.services.source_modes import message_sortie


def test_dossier_des_resultats():
    vide = message_sortie("", "ok")
    assert vide == "Choisissez un dossier à part : le plugin y range ce que vous gardez et ses fichiers de travail."
    assert "livrable" not in vide and "technique" not in vide      # ces noms ne disent rien avant un premier traitement
    assert message_sortie("C:/x/fichier.txt", "error") == (
        "Ce chemin n'est pas un dossier : indiquez un dossier, existant ou à créer."
    )
    assert message_sortie("C:/sortie", "ok") == ""


def test_dossier_des_resultats_dans_la_source(tmp_path):
    source = tmp_path / "laz"
    source.mkdir()
    dedans = source / "sortie"
    assert message_sortie(str(dedans), "ok", str(source)) == (
        "Ce dossier est dans le dossier de vos données : choisissez un dossier à part."
    )
    assert message_sortie(str(tmp_path / "ailleurs"), "ok", str(source)) == ""
