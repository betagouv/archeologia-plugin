"""Modes de données + stades de la frise + validation de chemin (pur, testable).

La frise de l'étape 1 du wizard V2 EST le sélecteur de mode : chaque stade
cliquable fixe le point d'entrée du pipeline. Les stades AVANT le point d'entrée
sont « sautés », celui d'entrée est mis en avant, ceux d'après sont « exécutés ».

Ce module centralise (pour que l'UI ne réécrive pas la logique) :
- ``DATA_MODES`` : par ``data_mode``, la clé de config de la source, son type
  (fichier/dossier), les libellés du bandeau et du champ, le stade d'entrée.
- ``PIPELINE_STAGES`` : les 5 stades de la frise (4 cliquables + Détection).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple



@dataclass(frozen=True)
class ModeInfo:
    mode: str
    icon: str             # nom d'icône SVG (theme/icons/<icon>.svg)
    entry_stage: int      # id du stade d'entrée dans la frise (1..4)
    config_key: str       # clé dans app.files.* portant la source
    is_file: bool         # True = fichier attendu, False = dossier
    source_label: str     # libellé du champ source (étape 1)
    placeholder: str
    banner_label: str     # LE nom du point de départ : celui de la frise (rail, récapitulatif, rapport)
    description: str      # phrase explicative, en tête du bloc « Votre zone d'étude »
    valid_exts: Tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class StageInfo:
    id: int               # 1..5, ordre de la frise
    icon: str
    label: str
    sub: str
    mode: Optional[str]   # None = stade non cliquable (Détection IA)
    optional: bool = False


DATA_MODES: Dict[str, ModeInfo] = {
    "ign_laz": ModeInfo(
        mode="ign_laz",
        icon="download",
        entry_stage=1,
        config_key="input_file",
        is_file=True,
        source_label="Comment voulez-vous désigner votre zone d'étude ?",
        placeholder="Aucune zone choisie",
        banner_label="Dalles IGN à télécharger",
        description="Le plugin télécharge les dalles LiDAR HD de l'IGN, puis calcule tout : "
        "le MNT, les indices de visualisation et, si vous le demandez, les structures.",
        valid_exts=(".shp", ".dbf", ".geojson", ".json", ".gpkg", ".txt"),
    ),
    "local_laz": ModeInfo(
        mode="local_laz",
        icon="pointcloud",
        entry_stage=2,
        config_key="local_laz_dir",
        is_file=False,
        source_label="Où sont vos nuages de points ?",
        placeholder="Dossier qui contient vos fichiers LAZ ou LAS",
        banner_label="Nuages LiDAR",
        description="Vous avez déjà les nuages de points : le traitement calcule le MNT, "
        "les indices de visualisation et cherche les structures.",
    ),
    "existing_mnt": ModeInfo(
        mode="existing_mnt",
        icon="raster",
        entry_stage=3,
        config_key="existing_mnt_dir",
        is_file=False,
        source_label="Où sont vos MNT ?",
        placeholder="Dossier qui contient vos fichiers TIF ou ASC",
        banner_label="MNT existant",
        description="Vous fournissez un MNT déjà calculé : le traitement calcule les "
        "indices de visualisation puis cherche les structures.",
    ),
    "existing_rvt": ModeInfo(
        mode="existing_rvt",
        icon="indices",
        entry_stage=4,
        config_key="existing_rvt_dir",
        is_file=False,
        source_label="Où sont vos indices de visualisation ?",
        placeholder="Dossier qui contient vos indices en TIF",
        banner_label="Indices de visualisation existants",
        description="Vous avez déjà les indices de visualisation (SVF, LD…) : ce point de départ n'a de sens "
        "que pour y chercher des structures.",
    ),
}

PIPELINE_STAGES: List[StageInfo] = [
    StageInfo(1, "download", "Dalles IGN à télécharger", "connexion Internet", "ign_laz"),
    StageInfo(2, "pointcloud", "Nuages LiDAR", "fichiers LAZ ou LAS", "local_laz"),
    StageInfo(3, "raster", "MNT existant", "TIF projeté en mètres", "existing_mnt"),
    StageInfo(4, "indices", "Indices de visualisation existants", "TIF projeté en mètres", "existing_rvt"),
    StageInfo(5, "detection", "Structures à chercher", "facultatif", None, optional=True),
]

_ORDER = ["ign_laz", "local_laz", "existing_mnt", "existing_rvt"]


def ordered_modes() -> List[str]:
    """Modes dans l'ordre de la frise (gauche → droite)."""
    return list(_ORDER)


def mode_info(mode: str) -> ModeInfo:
    """Métadonnées d'un mode ; retombe sur ``ign_laz`` si inconnu."""
    return DATA_MODES.get(mode, DATA_MODES["ign_laz"])


#: Le texte du « i » de chaque étape de la frise (demande du 2026-12-01) : ce que l'étape attend, ce que le
#: plugin calcule à partir de là, ce dont il a besoin. Jamais de durée ni de volume estimés.
_AIDE_STADES = {
    "download": "Vous désignez une zone : dalles cliquées sur la carte, fichier de zone d'étude (polygone ou "
                "points) ou liste de dalles. Le plugin télécharge les nuages de points LiDAR HD de l'IGN, puis "
                "calcule le modèle de terrain, les indices de visualisation et, si vous le demandez, cherche les "
                "structures. Il faut une connexion Internet ; les sorties sont en Lambert-93.",
    "pointcloud": "Vous fournissez vos propres nuages de points (fichiers LAZ ou LAS, en dalles de 1 km). Le plugin "
                  "fusionne chaque dalle avec ses voisines, calcule le modèle de terrain, la densité de points et "
                  "les indices de visualisation, puis cherche les structures. Il faut PDAL, livré avec QGIS.",
    "raster": "Vous fournissez un modèle numérique de terrain déjà calculé (fichiers TIF projetés en mètres : "
              "Lambert-93, Lambert zone, UTM…). Le plugin calcule les indices de visualisation et cherche les "
              "structures. Les sorties restent dans le système de vos MNT, sans reprojection.",
    "indices": "Vous fournissez des indices de visualisation déjà calculés (SVF, LD… en TIF). Le plugin n'y fait "
               "qu'une chose : chercher les structures, sur l'indice que lit chaque modèle (le plus souvent le LD).",
    "detection": "Facultatif : des modèles de détection cherchent, sur les indices, les structures que vous cochez "
                 "à l'étape 3 (charbonnières, enclos, parcellaire, cratères…). Chaque détection reçoit un niveau "
                 "de fiabilité, de « douteux » à « très probable », et se vérifie sur le relief.",
}


def aide_stade(stage_id: int) -> str:
    """Le texte (HTML simple) du « i » d'une étape de la frise (par son numéro) : son nom en gras, puis ce
    qu'elle fait (textes rangés par icône de l'étape)."""
    st = next((s for s in PIPELINE_STAGES if s.id == stage_id), None)
    if st is None:
        return ""
    return f"<b>{st.label}</b><br>{_AIDE_STADES.get(st.icon, '')}"


def pipeline_stages() -> List[StageInfo]:
    """Les 5 stades de la frise, dans l'ordre."""
    return list(PIPELINE_STAGES)


def path_state(
    text: str,
    *,
    expect_dir: bool,
    allow_create: bool = False,
    valid_exts: Tuple[str, ...] = (),
) -> str:
    """État d'un chemin : ``"ok"`` | ``"warn"`` | ``"error"`` (vide → ``"ok"``).

    - **dossier** : existe → ok ; inexistant + ``allow_create`` → ok ; sinon error.
    - **fichier** : inexistant → error ; existe mais extension hors ``valid_exts``
      → warn (extension inattendue) ; sinon ok.
    """
    text = (text or "").strip()
    if not text:
        return "ok"
    p = Path(text)
    if expect_dir:
        if p.is_dir():
            return "ok"
        if allow_create and not p.exists():
            return "ok"
        return "error"
    if not p.is_file():
        return "error"
    if valid_exts and p.suffix.lower() not in valid_exts:
        return "warn"
    return "ok"


def normalize_vector_input(path: Path) -> Path:
    """Un ``.dbf`` désigné à la place du shapefile → le ``.shp`` voisin.

    Le ``.dbf`` seul ne porte pas la géométrie ; sans ``.shp`` voisin le
    chemin est rendu tel quel (``validate_run_context`` signale l'erreur).
    """
    if path.suffix.lower() == ".dbf":
        shp = path.with_suffix(".shp")
        if shp.exists():
            return shp
    return path


def path_is_valid(text: str, *, expect_dir: bool, allow_create: bool = False) -> bool:
    """Compat : ``True`` si le chemin n'est pas en erreur (ok ou warn)."""
    return path_state(text, expect_dir=expect_dir, allow_create=allow_create) != "error"


def _dans(enfant: Path, parent: Path) -> bool:
    try:
        return enfant.resolve().is_relative_to(parent.resolve())
    except (OSError, ValueError):
        return False


def message_sortie(texte: str, state: str, source: str = "") -> str:
    """Le message sous le dossier des résultats (étape 1) : ce qui manque et le geste, ou rien quand tout va
    bien. ``state`` vient de :func:`path_state` ; ``source`` est le chemin de vos données : un dossier des
    résultats à l'intérieur est refusé, comme au lancement. La source, elle, est dite par ``zone_etude``."""
    texte = (texte or "").strip()
    if not texte:
        return "Choisissez un dossier à part : le plugin y range ce que vous gardez et ses fichiers de travail."
    if state == "error":
        return "Ce chemin n'est pas un dossier : indiquez un dossier, existant ou à créer."
    if source and _dans(Path(texte), Path(source)):
        return "Ce dossier est dans le dossier de vos données : choisissez un dossier à part."
    return ""
