"""Erreurs de configuration rangées sur l'étape et le champ qui les corrigent (lot 2 de
l'interface rationalisée) : plus de tri par mot-clé qui envoyait les erreurs MSTP sur
l'étape 1. Chaque message de ``validate_run_context`` doit avoir sa place."""
import ast
from pathlib import Path

from app.services.indices_metres import en_px
from app.services.rvt_kernel_context import bornes_errors, mstp_scale_errors
from app.services.validation_ui import champ_de_l_erreur, classer_erreurs, etat_rail

RACINE = Path(__file__).resolve().parents[2]


def messages_litteraux_de_validate_run_context():
    arbre = ast.parse((RACINE / "src" / "app" / "run_context.py").read_text(encoding="utf-8"))
    for node in ast.walk(arbre):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr == "append" and getattr(node.func.value, "id", "") == "errors":
            arg = node.args[0]
            if isinstance(arg, ast.Constant):
                yield arg.value
            elif isinstance(arg, ast.JoinedStr):
                yield "".join(v.value for v in arg.values if isinstance(v, ast.Constant)) + " x"


def test_chaque_message_de_validate_run_context_est_classe():
    msgs = list(messages_litteraux_de_validate_run_context())
    assert len(msgs) >= 13
    non_classes = [m for m in msgs if 0 in classer_erreurs([m])]
    assert not non_classes, f"messages sans étape : {non_classes}"


def test_erreurs_de_bornes_et_mstp_vont_a_l_etape_2():
    msgs = bornes_errors({"LD": True, "SLRM": True},
                         en_px({"ldo": {"min_radius_m": 15, "max_radius_m": 10}, "slrm": {"radius_m": 40}}, 0.5))
    msgs += mstp_scale_errors({"MSTP": True}, en_px({"mstp": {"local_scale_min_m": 15}}, 0.5))
    assert len(msgs) == 3
    assert classer_erreurs(msgs) == {2: msgs}
    assert all(champ_de_l_erreur(m) == "images" for m in msgs)


def test_messages_de_bornes_parlent_d_images():
    msgs = bornes_errors({"SLRM": True}, en_px({"slrm": {"radius_m": 40}}, 0.5))
    assert msgs[0].startswith("Image SLRM / «"), msgs


def test_dossier_de_sortie_et_source_vont_a_l_etape_1():
    out = classer_erreurs([
        "Indiquez le dossier de sortie",
        "Le dossier de sortie est dans le dossier source (C:/x) : choisissez un dossier de sortie à part",
        "Indiquez la zone d'étude ou choisissez des dalles sur la carte",
        "Ce dossier est introuvable : C:/mnt",
        "Point de départ inconnu : 'x'",
    ])
    assert set(out) == {1}
    assert champ_de_l_erreur("Indiquez le dossier de sortie") == "sortie"
    assert champ_de_l_erreur("Ce dossier est introuvable : C:/mnt") == "source"


def test_images_vont_a_l_etape_2_et_inconnu_a_zero():
    out = classer_erreurs(["Cochez au moins un produit à calculer à l'étape 2", "Une phrase que personne n'attend"])
    assert out == {2: ["Cochez au moins un produit à calculer à l'étape 2"], 0: ["Une phrase que personne n'attend"]}
    assert champ_de_l_erreur("Une phrase que personne n'attend") == ""


def test_etat_rail():
    erreurs = {2: ["Cochez au moins un produit à calculer à l'étape 2"]}
    assert [etat_rail(n, 1, erreurs) for n in range(1, 6)] == ["active", "a_corriger", "a_venir", "a_venir", "a_venir"]
    assert [etat_rail(n, 4, erreurs) for n in range(1, 6)] == ["ok", "a_corriger", "ok", "active", "a_venir"]
    assert [etat_rail(n, 3, {}) for n in range(1, 6)] == ["ok", "ok", "active", "a_venir", "a_venir"]


def test_bandeau_pret_liste_les_avertissements_de_configuration():
    """Crash test it_piemonte (2026-11-02) : « LD : rayon de 1 à 2 px à 5 m/pixel… » n'apparaissait qu'au journal,
    après le lancement ; l'étape 4 jetait les avertissements de validate_run_context. Ils passent au bandeau,
    orange, sans bloquer."""
    from app.services.validation_ui import bandeau_pret
    assert bandeau_pret([], []) == ("ok", "Prêt à lancer.")
    assert bandeau_pret(["Carte graphique"], []) == ("warn", "Prêt à lancer, avec un avertissement : Carte graphique.")
    etat, texte = bandeau_pret([], ["LD : rayon de 1 à 2 px à 5 m/pixel, l'indice ne distingue plus les structures "
                                    "de moins de ~10 m."])
    assert etat == "warn" and texte.startswith("<b>Prêt à lancer, avec un avertissement :</b><br>• LD : rayon de 1")
    etat, texte = bandeau_pret(["Carte graphique"], ["a < b", "c"])
    assert texte == "<b>Prêt à lancer, avec 3 avertissements :</b><br>• Carte graphique<br>• a &lt; b<br>• c"


def test_dossier_trop_profond_va_a_l_etape_1():
    """Recette § 92.1 (2026-12-03) : le refus des chemins trop longs n'était rangé sur aucune étape (clé 0) —
    ni pastille sur « Vos données », ni « (étape 1) » sous le bouton."""
    from src.app.services.sorties_prevues import erreur_chemin_trop_long
    msg = erreur_chemin_trop_long("D:/" + "x" * 150, 140)
    assert msg
    assert classer_erreurs([msg]) == {1: [msg]}
    assert champ_de_l_erreur(msg) == "sortie"


def test_le_bouton_lancer_dit_ce_qui_bloque():
    """2026-12-03 : un contrôle bloquant de l'étape 4 (données refusées, outil manquant) laissait le bouton actif ;
    le lancement s'arrêtait ensuite sans dire pourquoi."""
    from src.app.services.validation_ui import blocage_lancement
    assert blocage_lancement([], []) is None
    indice, infobulle = blocage_lancement([], ["Découpage des nuages en dalles de 1 km"])
    assert indice == "Lancement impossible : 1 vérification en échec (étape 4)"
    assert "Découpage des nuages en dalles de 1 km" in infobulle
    indice, _ = blocage_lancement(["Cochez au moins un produit à calculer à l'étape 2"], ["Lecteur LAZ"])
    assert indice == "Lancement impossible : 1 point à corriger (étape 2), 1 vérification en échec (étape 4)"
