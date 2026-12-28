"""Ce que l'assistant dit après avoir changé toute la configuration (import, chargement, remise à zéro).

Jusqu'au 2026-12-28, rien ne le signalait : les réglages changeaient sous l'étape affichée, et un ``.json`` qui
n'était pas une configuration était fusionné avec les défauts, donc remettait tout à zéro sans un mot.

Module pur : ni Qt, ni QGIS. Le câblage vit dans ``ui/wizard_dialog.py``.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping

from .source_modes import DATA_MODES

#: Les blocs que porte toute configuration écrite par le plugin ; un seul suffit (configuration partielle).
_BLOCS = ("app", "processing", "computer_vision")

PAS_UNE_CONFIGURATION = ("Ce fichier n'est pas une configuration du plugin. Vos réglages n'ont pas changé.\n\n"
                         "Une configuration s'obtient par « Configuration ▾ › Enregistrer sous… ».")


def est_une_configuration(charge: Any) -> bool:
    """Vrai pour une configuration, ou pour la trace d'un traitement qui en porte une (``ui_config``)."""
    if not isinstance(charge, dict):
        return False
    if isinstance(charge.get("ui_config"), dict):
        charge = charge["ui_config"]
    presents = [charge[b] for b in _BLOCS if b in charge]
    return bool(presents) and all(isinstance(b, dict) for b in presents)


def _pluriel(n: int, mot: str) -> str:
    return f"{n} {mot}{'s' if n > 1 else ''}"


def _existe(chemin: str) -> bool:
    try:
        return Path(chemin).exists()
    except OSError:         # chemin mal formé, lecteur réseau absent
        return False


def source_introuvable(config: Mapping[str, Any], existe: Callable[[str], bool] = _existe) -> str:
    """Chemin de la source quand il n'existe pas sur ce poste, sinon ``""`` (source vide comprise)."""
    fichiers: Dict[str, Any] = (config.get("app") or {}).get("files") or {}
    info = DATA_MODES.get(str(fichiers.get("data_mode") or ""))
    chemin = str(fichiers.get(info.config_key) or "").strip() if info else ""
    return chemin if chemin and not existe(chemin) else ""


def lignes_annonce(titre: str, config: Mapping[str, Any], existe: Callable[[str], bool] = _existe) -> List[str]:
    """``titre``, puis l'essentiel de la configuration, puis la source si elle manque sur ce poste."""
    mode = str(((config.get("app") or {}).get("files") or {}).get("data_mode") or "")
    essentiel = [DATA_MODES[mode].banner_label] if mode in DATA_MODES else []
    if mode != "existing_rvt":      # rien n'est calculé à partir d'indices existants
        produits = (config.get("processing") or {}).get("products") or {}
        n = sum(1 for v in produits.values() if v)
        essentiel.append(_pluriel(n, "produit") if n else "aucun produit")
    detection = config.get("computer_vision") or {}
    n = len(detection.get("selected_entities") or []) if detection.get("enabled") else 0
    essentiel.append(_pluriel(n, "structure") + " à chercher" if n else "sans détection")
    lignes = [titre, " · ".join(essentiel)]
    if source_introuvable(config, existe):      # le chemin est déjà en rouge à l'étape 1 ; ici il serait coupé
        lignes.append("⚠ Source introuvable sur ce poste : indiquez la vôtre.")
    return lignes
