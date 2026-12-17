"""Mise en dalles de 1 km des nuages fournis (mode ``local_laz``, 2026-12-17).

Le reste du traitement raisonne par carré de 1 km aligné sur le kilomètre (fusion avec les voisines, rognage,
halo). Plutôt que de refuser un dossier qui ne s'y plie pas, on en tire **une dalle par carré, quoi qu'on
fournisse** :

- un nuage qui tient dans un carré, seul dans ce carré : utilisé à sa place, rien n'est écrit ;
- un nuage plus grand que 1 km ou à cheval : découpé par ``pdal tile`` (en flux, ``--driver readers.las`` pour
  lire dans l'ordre du fichier, origine 0/0, cellules semi-ouvertes bord bas et bord gauche inclus — la
  convention des dalles IGN) ;
- plusieurs contributions à un même carré (morceaux de 500 m, lisières d'un nuage à cheval, bandes de vol) :
  réunies par un ``pdal pipeline --stream`` (``readers.las`` dans l'ordre des noms de source, un ``writers.las``).

Les nuages fournis ne sont jamais modifiés : les dalles écrites vont sous ``technique/sources/dalles_decoupees/``.
Les points de deux nuages qui se recouvrent ne sont **pas** dédoublonnés (aucun moyen sûr en flux) : annoncé.

Ce module n'importe jamais ``qgis`` ; la planification est pure (testable sans PDAL), seule
:func:`executer` lance PDAL.
"""
from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

from .laz_crs import Bornes, InfoLaz, carre_km, dans_un_km

#: Méthode de mise en dalles, inscrite dans les sidecars : la changer refait les dalles écrites autrement.
DECOUPAGE = "dalles-1"
COTE_M = 1000
#: Dalles ouvertes à la fois par ``pdal tile`` (≈ 5,5 Mio chacune, mesuré le 2026-12-17 : 13,6 Gio à 2 500).
MAX_PAR_PASSE = 128
#: Au-delà, découpe emboîtée : blocs de 10 km (puis 100 km…), chacun redécoupé — mêmes fichiers qu'en une passe.
FACTEUR = 10
#: Au-delà de ce nombre de carrés touchés, on ne les énumère plus pour les compter (majorant par somme).
_MAX_ENUMERES = 200_000

Carre = Tuple[int, int]           # (x_km, y_km), y = bord HAUT (convention IGN, comme ``laz_crs.carre_km``)


# ------------------------------------------------------------------------------------------------ carrés
def _indices(bornes: Bornes, cote: int = COTE_M) -> Tuple[int, int, int, int]:
    xmin, ymin, xmax, ymax = bornes
    return (math.floor(xmin / cote), math.floor(xmax / cote), math.floor(ymin / cote), math.floor(ymax / cote))


def nombre_de_carres(bornes: Bornes, cote: int = COTE_M) -> int:
    """Nombre de cellules de ``cote`` mètres que l'emprise touche (sans les énumérer)."""
    i0, i1, j0, j1 = _indices(bornes, cote)
    return (i1 - i0 + 1) * (j1 - j0 + 1)


def carres_couverts(bornes: Bornes) -> List[Carre]:
    """Carrés de 1 km que l'emprise touche, par ``floor`` (bord bas et bord gauche inclus, comme ``pdal tile``) :
    un majorant des dalles produites — une emprise n'est pas forcément pleine."""
    i0, i1, j0, j1 = _indices(bornes)
    return [(i, j + 1) for i in range(i0, i1 + 1) for j in range(j0, j1 + 1)]


def couvre(bornes: Bornes, carre: Carre) -> bool:
    """L'emprise touche-t-elle ce carré (même règle que :func:`carres_couverts`, sans énumérer) ?"""
    i0, i1, j0, j1 = _indices(bornes)
    return i0 <= carre[0] <= i1 and j0 <= carre[1] - 1 <= j1


def longueurs_de_passe(bornes: Bornes, max_par_passe: int = MAX_PAR_PASSE) -> List[int]:
    """Côtés des passes de ``pdal tile`` : ``[1000]`` si l'emprise touche au plus ``max_par_passe`` carrés ;
    sinon ``[10000, 1000]``, ``[100000, 10000, 1000]``… La mémoire de ``pdal tile`` suit le nombre de dalles
    ouvertes : chaque passe en ouvre au plus ``max_par_passe`` (la première), puis ``FACTEUR²`` par bloc."""
    longueurs = [COTE_M]
    while nombre_de_carres(bornes, longueurs[0]) > max_par_passe:
        longueurs.insert(0, longueurs[0] * FACTEUR)
    return longueurs


_MORCEAU = re.compile(r"_(-?\d+)_(-?\d+)\.laz$", re.IGNORECASE)


def carre_du_morceau(nom: str) -> Optional[Carre]:
    """``m_605_6842.laz`` (indices ``i_j`` de ``pdal tile`` à 1000 m, j = bord BAS) → ``(605, 6843)``."""
    m = _MORCEAU.search(str(nom))
    return (int(m.group(1)), int(m.group(2)) + 1) if m else None


def cle_carre(carre: Carre) -> str:
    """``"0605_6843"`` : la forme des noms de dalle et de l'index des voisines."""
    return f"{carre[0]:04d}_{carre[1]:04d}"


def carre_de_cle(cle: str) -> Optional[Carre]:
    try:
        x, y = str(cle).split("_")
        return int(x), int(y)
    except ValueError:
        return None


# -------------------------------------------------------------------------------------------------- plan
@dataclass(frozen=True)
class Plan:
    """Ce que la mise en dalles fera d'un dossier, d'après les seuls en-têtes."""
    conformes: Mapping[Carre, Tuple[InfoLaz, ...]]   # nuages qui tiennent dans un carré, triés par nom
    a_decouper: Tuple[InfoLaz, ...] = ()             # nuages hors d'un carré (plus grands, ou à cheval)
    recouvrements: Tuple[Tuple[str, str], ...] = ()  # paires de nuages dont les emprises se recouvrent
    sans_emprise: Tuple[str, ...] = ()               # nuages dont l'en-tête ne donne pas l'emprise
    dalles_max: int = 0                              # carrés touchés par au moins un nuage (« au plus N dalles »)

    @property
    def a_reunir(self) -> Dict[Carre, Tuple[InfoLaz, ...]]:
        """Carrés où au moins deux nuages conformes se partagent la place (sans compter les morceaux à venir)."""
        return {c: v for c, v in self.conformes.items() if len(v) > 1}

    @property
    def directes(self) -> Dict[Carre, InfoLaz]:
        """Nuages conformes, seuls dans leur carré et qu'aucun nuage à découper ne touche : utilisés à leur place."""
        return {c: v[0] for c, v in self.conformes.items()
                if len(v) == 1 and not any(couvre(g.bornes, c) for g in self.a_decouper)}

    @property
    def rien_a_faire(self) -> bool:
        """Dossier déjà conforme (une dalle par carré) : le chemin d'avant, sans rien écrire."""
        return not self.a_decouper and not self.a_reunir

    @property
    def nuages_a_reunir(self) -> int:
        return sum(len(v) for v in self.a_reunir.values())

    @property
    def octets_a_recopier(self) -> int:
        """Taille des nuages dont une copie sera écrite : ceux à découper, et les conformes d'un carré partagé
        (avec un autre conforme, ou touché par un nuage à découper)."""
        directes = self.directes
        return (sum(i.taille for i in self.a_decouper)
                + sum(i.taille for c, v in self.conformes.items() if c not in directes for i in v))

    def candidats(self, carre: Carre) -> Tuple[InfoLaz, ...]:
        """Nuages dont l'emprise touche ce carré, triés par nom : ce dont dépend la dalle du carré."""
        grands = [g for g in self.a_decouper if couvre(g.bornes, carre)]
        return tuple(sorted([*self.conformes.get(carre, ()), *grands], key=lambda i: i.nom))


def _recouvrements(infos: Sequence[InfoLaz], limite: int = 10_000) -> Tuple[Tuple[str, str], ...]:
    """Paires de nuages dont les emprises d'en-tête ont une surface commune (> 0 dans les deux sens). Balayage
    par xmin : deux dalles jointives (605999.99 puis 606000.00) ne se recouvrent pas."""
    tri = sorted(infos, key=lambda i: i.bornes[0])
    paires: List[Tuple[str, str]] = []
    for k, a in enumerate(tri):
        for b in tri[k + 1:]:
            if b.bornes[0] >= a.bornes[2]:
                break
            if min(a.bornes[3], b.bornes[3]) > max(a.bornes[1], b.bornes[1]):
                paires.append(tuple(sorted((a.nom, b.nom))))   # type: ignore[arg-type]
                if len(paires) >= limite:
                    return tuple(paires)
    return tuple(paires)


def planifier(infos: Iterable[Optional[InfoLaz]]) -> Plan:
    """Le plan d'un dossier depuis ses en-têtes (pur). Un nuage qui tient dans un carré (à 5 m près,
    ``laz_crs.dans_un_km``) reste entier dans ce carré ; tout autre sera découpé."""
    lus = [i for i in infos if i is not None]
    avec = sorted((i for i in lus if i.bornes is not None), key=lambda i: i.nom)
    conformes: Dict[Carre, List[InfoLaz]] = {}
    grands: List[InfoLaz] = []
    for i in avec:
        if dans_un_km(i.bornes):
            conformes.setdefault(carre_km(i.bornes), []).append(i)
        else:
            grands.append(i)
    total = sum(nombre_de_carres(g.bornes) for g in grands)
    if total <= _MAX_ENUMERES:
        touches: Set[Carre] = set(conformes)
        for g in grands:
            touches.update(carres_couverts(g.bornes))
        dalles_max = len(touches)
    else:
        dalles_max = total + len(conformes)
    return Plan(conformes={c: tuple(v) for c, v in conformes.items()}, a_decouper=tuple(grands),
                recouvrements=_recouvrements(avec), sans_emprise=tuple(sorted(i.nom for i in lus if i.bornes is None)),
                dalles_max=dalles_max)


def nuages_en_recouvrement(plan: Plan) -> int:
    return len({nom for paire in plan.recouvrements for nom in paire})


def regrouper(plan: Plan, morceaux: Mapping[str, Mapping[Carre, Path]]) -> Dict[Carre, List[Tuple[str, Path]]]:
    """Après découpe : les contributeurs réels de chaque carré, ``(nom de la source, fichier)`` triés par nom de
    source — l'ordre de la réunion, donc celui des points de la dalle. ``morceaux`` : par nom de nuage découpé,
    le morceau de chaque carré qu'il a rempli."""
    par_carre: Dict[Carre, List[Tuple[str, Path]]] = {}
    for carre, nuages in plan.conformes.items():
        for i in nuages:
            par_carre.setdefault(carre, []).append((i.nom, Path(i.chemin)))
    for nom, pieces in morceaux.items():
        for carre, chemin in pieces.items():
            par_carre.setdefault(carre, []).append((nom, Path(chemin)))
    return {c: sorted(v, key=lambda t: t[0]) for c, v in par_carre.items()}


# ---------------------------------------------------------------------------------------- commandes PDAL
def commande_decoupe(pdal: str, source: Path, gabarit: Path, longueur: int = COTE_M) -> List[str]:
    """``pdal tile`` : une lecture en flux, un écrivain par cellule. ``--driver readers.las`` : sans lui un
    ``.copc.laz`` serait lu par ``readers.copc`` (plusieurs fils, ordre des points variable d'une fois à l'autre).
    ``forward=all`` : format de point, échelle et décalage de la source (sans lui un nuage au millimètre serait
    arrondi au centimètre). ``gabarit`` porte le ``#`` que PDAL remplace par ``i_j``."""
    return [pdal, "tile", str(source), str(gabarit), "--driver", "readers.las", "--length", str(int(longueur)),
            "--origin_x", "0", "--origin_y", "0", "--writers.las.compression=laszip", "--writers.las.forward=all"]


def pipeline_reunion(contributeurs: Sequence[Path], sortie: Path, a_srs: Optional[str] = None) -> Dict[str, Any]:
    """Pipeline de la réunion : chaque contributeur lu par ``readers.las`` dans l'ordre donné, UN ``writers.las``
    (deux écrivains branchés sur les mêmes lecteurs = « multiple leaf nodes », un seul serait exécuté, code 0).
    ``a_srs`` : système posé sur la sortie quand les contributeurs n'en portent pas tous un."""
    etapes: List[Dict[str, Any]] = []
    entrees: List[str] = []
    for k, chemin in enumerate(contributeurs, start=1):
        etapes.append({"type": "readers.las", "filename": str(chemin), "tag": f"source{k}"})
        entrees.append(f"source{k}")
    ecrivain: Dict[str, Any] = {"type": "writers.las", "filename": str(sortie), "compression": "laszip",
                                "forward": "all", "inputs": entrees}
    if a_srs:
        ecrivain["a_srs"] = a_srs
    etapes.append(ecrivain)
    return {"pipeline": etapes}


# ------------------------------------------------------------------------------------- fraîcheur (sidecars)
def empreinte(info: InfoLaz) -> List[int]:
    """``[taille, mtime_ns]`` : dit qu'un nuage a changé sans le relire (comme ``preprocess._empreinte``)."""
    return [int(info.taille), int(info.mtime_ns)]


def contenu_sidecar(candidats: Iterable[InfoLaz]) -> Dict[str, Any]:
    """Contenu de ``<dalle>.sources.json`` : la méthode et les nuages dont dépend la dalle."""
    return {"decoupage": DECOUPAGE, "sources": {i.nom: empreinte(i) for i in candidats}}


def dalle_a_jour(sidecar: Optional[Mapping[str, Any]], candidats: Iterable[InfoLaz]) -> bool:
    """La dalle écrite vient-elle de ces nuages-là, par cette méthode ? (comparaison de ``stat``, rien n'est relu)"""
    return isinstance(sidecar, Mapping) and dict(sidecar) == contenu_sidecar(candidats)


def fusionnes_a_refaire(carres: Iterable[Carre]) -> Set[Carre]:
    """Les carrés réécrits et leurs 8 voisins : leurs LAZ fusionnés portent des points de ces dalles, et le
    sidecar de la fusion ne voit pas qu'une dalle a changé sous le même nom."""
    return {(x + dx, y + dy) for x, y in carres for dx in (-1, 0, 1) for dy in (-1, 0, 1)}


def dossier_de_travail(nom_source: str) -> str:
    """Nom du dossier des morceaux d'une source : stable d'un lancement à l'autre (reprise après annulation)."""
    return "s_" + hashlib.sha1(nom_source.encode("utf-8")).hexdigest()[:12]
