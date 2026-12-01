"""Aperçu de la couverture des dalles LiDAR HD, montré quand la grille est masquée (demande du 2026-12-01).

Trop dézoomé (au-delà de 1:1 500 000), la grille de 525 000 dalles n'est pas dessinée : sans repère, on ne
sait pas où zoomer. On dessine à la place un aplat de carrés de 10 km là où il y a des dalles. Le nom de
chaque dalle porte son coin haut-gauche en km (``LHD_FXX_0371_6389_…``) : un passage sur le ``.dbf`` suffit,
sans lire les géométries (0,75 s pour toute la France). Métropole seulement (``FXX``, Lambert-93) : les
dalles d'outre-mer sont dans un autre système et la vue cadre la métropole.

Pur : aucun import Qt ni QGIS.
"""
from __future__ import annotations

import re
import struct
from pathlib import Path
from typing import Iterable, List, Set, Tuple

PAS_KM = 10
_NOM = re.compile(r"LHD_FXX_(\d{4})_(\d{4})_")


def noms_du_dbf(chemin: Path, champ: str = "nom_pkk") -> List[str]:
    """Valeurs du champ ``champ`` d'un ``.dbf`` (dBase III), lues d'un bloc."""
    with open(chemin, "rb") as f:
        entete = f.read(32)
        n, longueur_entete, longueur_ligne = struct.unpack("<IHH", entete[4:12])
        debut, largeur, position = None, 0, 1   # l'octet 0 de chaque ligne : marque d'effacement
        while True:
            d = f.read(32)
            if not d or d[0] == 0x0D:
                break
            nom = d[:11].split(b"\0")[0].decode("ascii", "replace")
            if nom == champ:
                debut, largeur = position, d[16]
            position += d[16]
        if debut is None:
            return []
        f.seek(longueur_entete)
        donnees = f.read(n * longueur_ligne)
    return [donnees[i * longueur_ligne + debut:i * longueur_ligne + debut + largeur].decode("ascii", "replace").strip()
            for i in range(len(donnees) // longueur_ligne)]


def cellules(noms: Iterable[str], pas_km: int = PAS_KM) -> Set[Tuple[int, int]]:
    """Cellules ``(x, y)`` de ``pas_km`` qui contiennent au moins une dalle de métropole."""
    out = set()
    for nom in noms:
        m = _NOM.match(nom)
        if m:   # coin haut-gauche : la dalle couvre y de (Y - 1) à Y km
            out.add((int(m.group(1)) // pas_km, (int(m.group(2)) - 1) // pas_km))
    return out


def bandes(cases: Set[Tuple[int, int]], pas_km: int = PAS_KM) -> List[Tuple[int, int, int, int]]:
    """Rectangles ``(xmin, ymin, xmax, ymax)`` en mètres : les cellules voisines d'une rangée fusionnées
    (une couche de quelques centaines de bandes au lieu de milliers de carrés)."""
    pas = pas_km * 1000
    out = []
    for y in sorted({c[1] for c in cases}):
        xs = sorted(c[0] for c in cases if c[1] == y)
        debut = precedent = xs[0]
        for x in xs[1:] + [None]:
            if x is not None and x == precedent + 1:
                precedent = x
                continue
            out.append((debut * pas, y * pas, (precedent + 1) * pas, (y + 1) * pas))
            if x is not None:
                debut = precedent = x
    return out
