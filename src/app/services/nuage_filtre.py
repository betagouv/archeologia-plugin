"""Nuage fusionné sans aucun point retenu par le filtre des points (rapport du 2026-12-18).

Des nuages régionaux non classés (« Semis_2026_0200_6798_LA93_IGN69.laz ») passés en point de départ
« LiDAR local » : la fusion ne garde que les classes du filtre de l'étape 2, le nuage fusionné est vide,
``pdal:exportrastertin`` se termine « avec succès » sans écrire de MNT, et le journal ne disait que
« Échec création MNT: fichier non créé » en renvoyant à « Erreur PDAL ou mémoire », sans rapport.

Module pur : la lecture de ``pdal info --metadata`` et les messages ; l'appel de PDAL reste dans
``pipeline.ign``.
"""
from __future__ import annotations

import json
from typing import Optional

#: Mots communs aux messages ci-dessous, cherchés par le journal (rubrique de dépannage) et le résumé.
MARQUE = "aucun point ne passe le filtre des points"

#: Titre de la rubrique de ``aide/09-depannage.md``.
RUBRIQUE = "Aucun point ne passe le filtre des points"


def points_du_nuage(sortie_info: str) -> Optional[int]:
    """Nombre de points d'après la sortie JSON de ``pdal info --metadata`` ; ``None`` si illisible."""
    try:
        donnees = json.loads(sortie_info or "")
    except ValueError:
        return None
    meta = donnees.get("metadata") if isinstance(donnees, dict) else None
    if isinstance(meta, list):          # plusieurs lecteurs : le premier porte le nuage
        meta = meta[0] if meta else None
    compte = meta.get("count") if isinstance(meta, dict) else None
    if isinstance(compte, bool) or not isinstance(compte, (int, float)):
        return None
    return int(compte)


def message_sans_point(dalle: str, filtre: str) -> str:
    """Raison d'échec d'une dalle dont le nuage fusionné n'a aucun point."""
    filtre = (filtre or "").strip()
    cite = f" (« {filtre} »)" if filtre else ""
    return (
        f"{MARQUE}{cite} sur la dalle {dalle} : le nuage fusionné est vide, ni MNT ni densité ne peuvent "
        "être calculés. Les nuages ne sont sans doute pas classés (aucun point de sol, classe 2) ou le sont "
        "autrement : vérifiez leurs classes, ou changez le filtre des points à l'étape 2 (réglages du MNT)."
    )


def est_sans_point(message: str) -> bool:
    return MARQUE in (message or "").lower()


def resume_sans_point(n: int, total: int) -> str:
    """Résumé de fin de boucle quand toutes les dalles en échec le sont faute de point."""
    return (
        f"⚠️ {n} dalle(s) sur {total} : {MARQUE} de l'étape 2. Les nuages ne sont sans doute pas classés "
        "(aucun point de sol, classe 2) : vérifiez leurs classes ou changez le filtre."
    )


def message_sortie_absente(algorithme: str, nom_fichier: str, sortie_outil: str) -> str:
    """Un algorithme Processing rendu « avec succès » sans écrire son fichier : la fin de ce qu'il a dit."""
    lignes = (sortie_outil or "").strip().splitlines()[-20:]
    texte = f"{algorithme} s'est terminé sans écrire {nom_fichier}"
    return texte + (" :\n" + "\n".join(lignes) if lignes else " (l'outil n'a rien dit).")
