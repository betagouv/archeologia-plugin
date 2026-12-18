from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional


def run_qgis_algorithm(
    algorithm_id: str,
    parameters: Dict[str, Any],
    *,
    feedback: Optional[Any] = None,
    context: Optional[Any] = None,
    sortie_attendue: Optional[Path] = None,
) -> Dict[str, Any]:
    """``sortie_attendue`` : fichier que l'algorithme doit écrire. PDAL se termine « avec succès » sans rien
    écrire quand aucun point ne passe son filtre (rapport du 2026-12-18) : sans ce contrôle, l'appelant ne
    voyait qu'un fichier absent, sans ce que l'outil avait dit."""
    try:
        import processing  # type: ignore
    except Exception as e:
        raise RuntimeError(
            "Le module 'processing' est indisponible. Cette étape doit être exécutée depuis QGIS (plugin)."
        ) from e

    kwargs: Dict[str, Any] = {}
    if feedback is not None:
        kwargs["feedback"] = feedback
    if context is not None:
        kwargs["context"] = context

    # Le feedback est partagé par tout le run : seul ce que CET appel y a écrit est rapporté.
    texte_log = getattr(feedback, "textLog", None)
    debut = len(texte_log()) if texte_log else 0
    try:
        resultat = processing.run(algorithm_id, parameters, **kwargs)
    except Exception as e:
        # processing.run ne lève que « There were errors executing the algorithm » ; le message de l'outil
        # (PDAL, GDAL…) est dans le feedback (rapport Ubuntu 2026-11-27 : échec de pdal:exportrastertin
        # impossible à diagnostiquer depuis le journal).
        sortie = texte_log()[debut:].strip() if texte_log else ""
        if not sortie:
            raise
        lignes = sortie.splitlines()[-20:]   # la fin : c'est là que l'outil dit pourquoi il s'arrête
        raise RuntimeError(f"{algorithm_id} : {e}\n" + "\n".join(lignes)) from e
    if sortie_attendue is not None and not Path(sortie_attendue).exists():
        try:  # fallback standalone (tests : src/ sur le path)
            from ....app.services.nuage_filtre import message_sortie_absente
        except ImportError:  # pragma: no cover
            from app.services.nuage_filtre import message_sortie_absente
        sortie = texte_log()[debut:] if texte_log else ""
        raise RuntimeError(message_sortie_absente(algorithm_id, Path(sortie_attendue).name, sortie))
    return resultat
