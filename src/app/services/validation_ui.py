"""Rangement des erreurs de configuration sur l'étape et le champ qui les corrigent.

Pur : les messages viennent de :func:`app.run_context.validate_run_context` (et des
contrôles de bornes de :mod:`app.services.rvt_kernel_context`) ; le rail de
l'assistant pose sa pastille « à corriger » sur l'étape rendue ici, et l'étape 4
peut dire « Étape 2 : … ». Un message qu'aucune règle ne reconnaît va sous la
clé ``0`` : il reste listé à l'étape 4, sans pastille — le test
``tests/unit/test_validation_ui.py`` exige qu'il n'y en ait aucun.
"""
from __future__ import annotations

import re
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

ETAPE_DONNEES = 1
ETAPE_IMAGES = 2
ETAPE_STRUCTURES = 3

#: (motif, étape, champ) — la première règle qui reconnaît le message gagne.
_REGLES: Tuple[Tuple[str, int, str], ...] = (
    (r"^Indiquez le dossier de sortie", ETAPE_DONNEES, "sortie"),
    (r"^Le dossier de sortie est (dans|trop profond)", ETAPE_DONNEES, "sortie"),
    (r"^Choisissez un point de départ", ETAPE_DONNEES, "source"),
    (r"^Point de départ inconnu", ETAPE_DONNEES, "source"),
    (r"^Indiquez (la zone d'étude|le dossier)", ETAPE_DONNEES, "source"),
    (r"^Ce (fichier|dossier) est introuvable", ETAPE_DONNEES, "source"),
    (r"^Ce fichier \.dbf", ETAPE_DONNEES, "source"),
    (r"^Cochez au moins un (produit|indice)", ETAPE_IMAGES, "images"),
    (r"^(Image|Indice) [A-Z0-9-]+ / «", ETAPE_IMAGES, "images"),
    (r"^MSTP / «", ETAPE_IMAGES, "images"),
    (r"^Marge entre dalles", ETAPE_IMAGES, "images"),
    # Une détection lit un indice non coché : se corrige d'abord en le cochant (le message propose aussi l'étape 3).
    (r"^Les détections d(u|e) ", ETAPE_IMAGES, "images"),
    (r"^(Analyse|Modèle|Structure) ", ETAPE_STRUCTURES, "structures"),
)


def _regle(message: str) -> Tuple[int, str]:
    for motif, etape, champ in _REGLES:
        if re.search(motif, message):
            return etape, champ
    return 0, ""


def classer_erreurs(errors: Sequence[str]) -> Dict[int, List[str]]:
    """``{étape: [messages…]}`` ; ``0`` = non reconnu."""
    out: Dict[int, List[str]] = {}
    for message in errors:
        out.setdefault(_regle(message)[0], []).append(message)
    return out


def champ_de_l_erreur(message: str) -> str:
    """``"source"`` | ``"sortie"`` | ``"images"`` | ``"structures"`` | ``""``."""
    return _regle(message)[1]


def etat_rail(etape: int, courante: int, erreurs: Mapping[int, Sequence[str]]) -> str:
    """État d'une étape du rail : ``active`` (affichée), ``a_corriger`` (porte une
    erreur), ``ok`` (déjà parcourue, sans erreur), ``a_venir``."""
    if etape == courante:
        return "active"
    if erreurs.get(etape):
        return "a_corriger"
    return "ok" if etape < courante else "a_venir"


def bandeau_pret(avertissements_poste: Sequence[str], avertissements_config: Sequence[str]) -> Tuple[str, str]:
    """(état, texte) du bandeau de l'étape 4 quand rien ne bloque : vert « Prêt à lancer. », ou orange avec les
    contrôles du poste en avertissement (nommés) et les avertissements de ``validate_run_context`` (rayon réduit à
    1-2 px par des données grossières, crash test it_piemonte 2026-11-02 ; avant, ils n'apparaissaient qu'au
    journal, après le lancement). Texte riche : les messages sont échappés."""
    from html import escape
    if not avertissements_poste and not avertissements_config:
        return "ok", "Prêt à lancer."
    if not avertissements_config:
        return "warn", f"Prêt à lancer, avec un avertissement : {', '.join(avertissements_poste)}."
    tous = [*avertissements_poste, *avertissements_config]
    titre = "un avertissement" if len(tous) == 1 else f"{len(tous)} avertissements"
    return "warn", f"<b>Prêt à lancer, avec {titre} :</b><br>" + "<br>".join(f"• {escape(m)}" for m in tous)


def blocage_lancement(erreurs: Sequence[str], verifications_en_echec: Sequence[str]) -> Optional[Tuple[str, str]]:
    """``(indice sous le bouton, infobulle)`` quand le lancement est impossible, sinon ``None``. Les points de
    configuration sont rangés par étape ; un contrôle bloquant de l'environnement (outil manquant, données
    refusées) compte aussi (2026-12-03 : il laissait le bouton actif, et le lancement s'arrêtait sans dire pourquoi)."""
    if not erreurs and not verifications_en_echec:
        return None
    morceaux = []
    if erreurs:
        etapes = sorted(n for n in classer_erreurs(erreurs) if n)
        ou = f" (étape{'s' if len(etapes) > 1 else ''} {', '.join(str(n) for n in etapes)})" if etapes else ""
        morceaux.append(f"{len(erreurs)} point{'s' if len(erreurs) > 1 else ''} à corriger{ou}")
    if verifications_en_echec:
        n = len(verifications_en_echec)
        morceaux.append(f"{n} vérification{'s' if n > 1 else ''} en échec (étape 4)")
    infobulle = "Corrigez avant de lancer :\n• " + "\n• ".join(list(erreurs) + list(verifications_en_echec))
    return "Lancement impossible : " + ", ".join(morceaux), infobulle
