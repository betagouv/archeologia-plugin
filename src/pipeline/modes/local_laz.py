from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from ..coords import extract_xy_from_filename, infer_xy_from_file
from ..types import LogFn


@dataclass(frozen=True)
class LocalLazResult:
    sorted_list_file: Path
    dalles_dir: Path
    total: int
    # Carré de chaque dalle de la liste quand il est déjà connu (mise en dalles) : nom de fichier → (x, y) au
    # format « 0605 ». Transmis à ``prepare_merged_tiles(coords_connues=…)`` ; vide = lu dans les en-têtes.
    coords: Dict[str, Tuple[str, str]] = field(default_factory=dict)
    # Bilan de la mise en dalles pour la trace et le rapport ; None quand le dossier était déjà en dalles.
    mise_en_dalles: Optional[Dict[str, Any]] = None


def build_sorted_list_from_local_laz(
    *,
    local_dir: Path,
    sorted_list_file: Path,
    log: LogFn = lambda _: None,
    xy_connus: Optional[Mapping[str, Tuple[int, int]]] = None,
) -> LocalLazResult:
    """``xy_connus`` (nom de fichier → carré en km) : carrés déjà lus par l'appelant dans les en-têtes
    (``laz_crs.carre_km``, la règle même de ``infer_xy_from_file``) — évite de relire chaque nuage."""
    from ..laz_crs import lister_laz   # mêmes fichiers que le préflight, *.LAZ compris (Linux/macOS)
    laz_files = lister_laz(local_dir)
    if not laz_files:
        raise FileNotFoundError(f"Aucun fichier LAZ/LAS trouvé dans {local_dir}")

    temp_data: List[Tuple[int, int, str, str]] = []
    for path in laz_files:
        if xy_connus is not None and path.name in xy_connus:
            x, y = (int(v) for v in xy_connus[path.name])
        else:
            xy = infer_xy_from_file(path)
            if xy is None:
                xy = extract_xy_from_filename(path.name)
                if xy is None:
                    continue
            x, y = int(xy.x_km), int(xy.y_km)
        temp_data.append((x, y, path.name, str(path)))

    if not temp_data:
        raise ValueError("Aucun nuage local avec coordonnées valides trouvé")

    temp_data.sort(key=lambda r: (r[0], r[1]))

    sorted_list_file.parent.mkdir(parents=True, exist_ok=True)
    with sorted_list_file.open("w", encoding="utf-8") as f:
        for _, _, name, full_path in temp_data:
            f.write(f"{name},{full_path}\n")

    log(f"Fichier trié généré (mode local_laz): {sorted_list_file}")

    return LocalLazResult(sorted_list_file=sorted_list_file, dalles_dir=local_dir, total=len(temp_data))


def run_local_laz(
    *,
    local_laz_dir: Path,
    output_dir: Path,
    log: LogFn = lambda _: None,
    xy_connus: Optional[Mapping[str, Tuple[int, int]]] = None,
) -> LocalLazResult:
    if not local_laz_dir.exists() or not local_laz_dir.is_dir():
        raise FileNotFoundError(f"Dossier nuages locaux inexistant ou invalide: {local_laz_dir}")

    from ..output_paths import fichier_tri_path
    sorted_list_file = fichier_tri_path(output_dir)
    sorted_list_file.parent.mkdir(parents=True, exist_ok=True)
    return build_sorted_list_from_local_laz(local_dir=local_laz_dir, sorted_list_file=sorted_list_file, log=log,
                                            xy_connus=xy_connus)
