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
import json
import math
import os
import re
import shutil
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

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
    dalles_max_decoupe: int = 0                      # carrés touchés par les nuages à découper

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
        touches: Set[Carre] = set()
        for g in grands:
            touches.update(carres_couverts(g.bornes))
        dalles_max_decoupe = len(touches)
        dalles_max = len(touches | set(conformes))
    else:
        dalles_max_decoupe = total
        dalles_max = total + len(conformes)
    return Plan(conformes={c: tuple(v) for c, v in conformes.items()}, a_decouper=tuple(grands),
                recouvrements=_recouvrements(avec), sans_emprise=tuple(sorted(i.nom for i in lus if i.bornes is None)),
                dalles_max=dalles_max, dalles_max_decoupe=dalles_max_decoupe)


def nuages_en_recouvrement(plan: Plan) -> int:
    return len({nom for paire in plan.recouvrements for nom in paire})


# ------------------------------------------------------------------------- ce qu'on en dit à l'utilisateur
def _n(n: int, singulier: str, pluriel: Optional[str] = None) -> str:
    nombre = f"{n:,}".replace(",", "\u202f")
    return f"{nombre} {singulier if n == 1 else (pluriel or singulier + 's')}"


def taille_lisible(octets: int) -> str:
    """« 1,7 Go », « 835 Mo » : la taille des fichiers, telle que l'explorateur la montre (base 1024)."""
    if octets >= 1024 ** 3:
        return f"{octets / 1024 ** 3:.1f}".replace(".", ",") + " Go"
    return f"{max(1, round(octets / 1024 ** 2))} Mo"


def phrases_du_plan(plan: Plan) -> List[str]:
    """Ce que la mise en dalles fera, en une ou deux propositions courtes (étape 1, journal) ; vide si le
    dossier est déjà en dalles. « Au plus » : une emprise n'est pas forcément pleine."""
    phrases = []
    n = len(plan.a_decouper)
    if n:
        phrases.append(f"{_n(n, 'nuage')} ser{'a' if n == 1 else 'ont'} découpé{'' if n == 1 else 's'} en dalles "
                       f"de 1 km (au plus {_n(plan.dalles_max_decoupe, 'dalle')})")
    k = plan.nuages_a_reunir
    if k:
        phrases.append(f"{_n(k, 'nuage')} seront réunis en {_n(len(plan.a_reunir), 'dalle')} de 1 km")
    return phrases


def annonce(plan: Plan) -> str:
    """Le détail du contrôle « Mise en dalles » de l'étape 4 : ce qui sera fait, et la copie que cela écrit —
    un fait (la taille des fichiers concernés), jamais une durée."""
    phrases = phrases_du_plan(plan)
    if not phrases:
        return ""
    copie = (f" Une copie de ces nuages ({taille_lisible(plan.octets_a_recopier)}) sera écrite dans le dossier "
             "des résultats, vos fichiers ne sont pas modifiés.") if plan.octets_a_recopier else ""
    texte = " ; ".join(phrases)
    return texte[0].upper() + texte[1:] + "." + copie


def phrase_recouvrements(plan: Plan) -> str:
    n = nuages_en_recouvrement(plan)
    if not n:
        return ""
    return (f"Les emprises de {_n(n, 'nuage')} se recouvrent : là où leurs points se superposent, ils sont comptés "
            "deux fois (densité et couverture surévaluées à ces endroits).")


def phrase_espace(plan: Plan, octets_libres: Optional[int]) -> str:
    """⚠ quand le disque des résultats a moins de place libre que la taille des nuages à recopier. Deux faits,
    pas un calcul du besoin : la copie d'un ``.las`` est un ``.laz`` plus petit, et une relance reprend les
    dalles déjà écrites."""
    if octets_libres is None or not plan.octets_a_recopier or octets_libres >= plan.octets_a_recopier:
        return ""
    return (f"{taille_lisible(plan.octets_a_recopier)} de nuages à recopier en dalles de 1 km, "
            f"{taille_lisible(octets_libres)} libres sur le disque des résultats.")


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


# ================================================================================================== PDAL
#: Au plus deux découpes à plusieurs passes en parallèle : leurs pics de mémoire s'additionnent.
MAX_GRANDES_DECOUPES = 2
NOM_ETAT = "decoupage.json"
NOM_TRAVAIL = "_travail"


@dataclass
class Resultat:
    dalles: Dict[Carre, Path] = field(default_factory=dict)   # UNE dalle par carré (à sa place, ou découpée)
    ecrites: List[Carre] = field(default_factory=list)        # dalles écrites à ce lancement
    retirees: List[Carre] = field(default_factory=list)       # dalles d'un lancement précédent, supprimées
    echecs: List[str] = field(default_factory=list)           # « nom : raison », à montrer
    ecartes: List[Carre] = field(default_factory=list)        # carrés laissés de côté (un contributeur en échec)
    nuages_en_echec: List[str] = field(default_factory=list)  # nuages que PDAL n'a pas pu découper
    decoupes: int = 0                                         # nuages découpés à ce lancement
    reunies: int = 0                                          # dalles réunies à ce lancement
    reutilisees: int = 0                                      # dalles reprises du lancement précédent


def nom_dalle(carre: Carre, crs: str) -> str:
    """``LHD_FXX_0605_6843.laz`` (``EPSG_27572_…`` hors Lambert-93) : nom que la fusion garde tel quel."""
    from .ign.products.rvt_naming import prefixe_dalle   # différé : products/__init__ tire QGIS
    return prefixe_dalle(f"{carre[0]:04d}", f"{carre[1]:04d}", crs) + ".laz"


def sidecar_de(dalle: Path) -> Path:
    return dalle.with_suffix(".sources.json")


def _lire_json(chemin: Path) -> Any:
    try:
        return json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _ecrire_json(chemin: Path, contenu: Any) -> None:
    tmp = chemin.with_name(chemin.name + ".tmp")
    tmp.write_text(json.dumps(contenu), encoding="utf-8")
    os.replace(str(tmp), str(chemin))


def _supprimer(*chemins: Path) -> None:
    for c in chemins:
        try:
            c.unlink()
        except OSError:
            pass


def _premiere_ligne(texte: Optional[str], code: int) -> str:
    lignes = [ligne.strip() for ligne in (texte or "").splitlines() if ligne.strip()]
    return lignes[0] if lignes else f"PDAL a rendu le code {code}"


class _Echec(RuntimeError):
    """PDAL a échoué sur un nuage ou une dalle : rapporté, jamais levé hors de :func:`executer`."""


def _decouper(pdal: str, source: InfoLaz, cible: Path, cancel: Callable[[], bool]) -> Dict[Carre, Path]:
    """Découpe ``source`` en dalles de 1 km sous ``cible`` (``m_<i>_<j>.laz``). Tout s'écrit dans
    ``<cible>.en_cours`` — un ``pdal tile`` interrompu laisse des fichiers illisibles sous leur nom final —
    renommé d'un coup à la fin. À plusieurs passes, chaque bloc est redécoupé puis supprimé."""
    from .ign.pdal_validation import run_pdal_command_cancellable

    en_cours = cible.with_name(cible.name + ".en_cours")
    shutil.rmtree(cible, ignore_errors=True)
    shutil.rmtree(en_cours, ignore_errors=True)
    en_cours.mkdir(parents=True)
    longueurs = longueurs_de_passe(source.bornes)
    entrees = [Path(source.chemin)]
    for k, longueur in enumerate(longueurs):
        derniere = k == len(longueurs) - 1
        sorties = en_cours if derniere else en_cours / f"passe{k}"
        sorties.mkdir(exist_ok=True)
        for n, entree in enumerate(entrees):
            gabarit = sorties / ("m_#.laz" if derniere else f"b{n}_#.laz")
            r = run_pdal_command_cancellable(commande_decoupe(pdal, entree, gabarit, longueur), cancel=cancel)
            if r.returncode != 0:
                raise _Echec(_premiere_ligne(r.stderr, r.returncode))
            if k > 0:
                _supprimer(entree)                      # bloc redécoupé : sa place est rendue tout de suite
        if k > 0:
            shutil.rmtree(en_cours / f"passe{k - 1}", ignore_errors=True)
        entrees = sorted(sorties.glob("*.laz"))
    noms = [p.name for p in en_cours.glob("m_*.laz")]
    os.replace(str(en_cours), str(cible))
    return {c: cible / nom for nom in noms for c in [carre_du_morceau(nom)] if c is not None}


def _reunir(pdal: str, contributeurs: Sequence[Path], dalle: Path, a_srs: Optional[str],
            cancel: Callable[[], bool]) -> None:
    """Réunit les contributeurs d'un carré en une dalle : écriture à côté (``.partial``), validation, renommage."""
    from .ign.pdal_validation import run_pdal_command_cancellable, validate_las_or_laz_with_pdal
    from .ign.preprocess import _discard_partial, _partial_path

    partial = _partial_path(dalle)
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as tf:
        json.dump(pipeline_reunion(contributeurs, partial, a_srs), tf, indent=1)
        fichier = tf.name
    try:
        r = run_pdal_command_cancellable([pdal, "pipeline", "--stream", fichier], cancel=cancel)
        if r.returncode != 0:
            raise _Echec(_premiere_ligne(r.stderr, r.returncode))
        ok, msg = validate_las_or_laz_with_pdal(partial, use_cache=False)
        if not ok:
            raise _Echec(msg or "dalle réunie illisible")
        os.replace(str(partial), str(dalle))
    finally:
        _supprimer(Path(fichier))
        _discard_partial(partial)


def executer(plan: Plan, *, dossier: Path, crs: str, log: Callable[[str], None] = lambda _m: None,
             cancel: Callable[[], bool] = lambda: False, max_workers: int = 2,
             progression: Optional[Callable[[str, int, int, str], None]] = None) -> Resultat:
    """Écrit sous ``dossier`` (``technique/sources/dalles_decoupees/``) les dalles que le plan demande et rend
    UNE dalle par carré. Ne lève jamais pour un nuage en échec (il est rapporté dans ``echecs``, et les carrés
    qu'il touche sont écartés : une dalle à moitié vide sans le savoir est pire qu'une dalle absente annoncée) ;
    lève ``PipelineCancelled`` à l'annulation, en ne laissant rien de partiel sous un nom final.

    Reprise : ``<dalle>.sources.json`` dit de quels nuages (taille, date) vient une dalle ; ``decoupage.json``
    dit quels carrés chaque nuage découpé a remplis. Une relance à l'identique ne lance aucune commande ; un
    nuage ajouté, retiré ou modifié ne refait que les carrés qu'il touche (et redécoupe en entier les grands
    nuages de ces carrés : on ne sait pas extraire un carré sans tout lire). Les morceaux d'un nuage déjà
    découpé avant une annulation sont repris.

    ``progression(etape, i, n, nom)`` : ``etape`` vaut ``"decoupe"`` (un nuage découpé) ou ``"reunion"``.
    """
    from .cancellation import PipelineCancelled
    from .executables import trouver_executable

    res = Resultat()
    if cancel():
        raise PipelineCancelled("Annulation demandée")
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    travail = dossier / NOM_TRAVAIL
    pdal = trouver_executable("pdal") or "pdal"
    verrou = threading.Lock()
    max_workers = max(1, int(max_workers or 1))

    def dire(message: str) -> None:
        with verrou:
            log(message)

    def avancer(etape: str, i: int, n: int, nom: str) -> None:
        if progression is not None:
            try:
                progression(etape, i, n, nom)
            except Exception:  # noqa: BLE001 — un affichage ne fait pas échouer la mise en dalles
                pass

    grands = {g.nom: g for g in plan.a_decouper}
    etat = _lire_json(dossier / NOM_ETAT)
    sources_etat: Dict[str, Any] = {}
    if isinstance(etat, dict) and etat.get("decoupage") == DECOUPAGE and isinstance(etat.get("sources"), dict):
        sources_etat = {n: e for n, e in etat["sources"].items() if n in grands}
    produits: Dict[str, List[Carre]] = {}        # carrés remplis par chaque nuage découpé (connus ou à venir)
    for nom, g in grands.items():
        e = sources_etat.get(nom)
        if isinstance(e, dict) and e.get("empreinte") == empreinte(g) and isinstance(e.get("carres"), list):
            produits[nom] = [c for c in map(carre_de_cle, e["carres"]) if c is not None]
        else:
            sources_etat.pop(nom, None)

    def chemin(carre: Carre) -> Path:
        return dossier / nom_dalle(carre, crs)

    frais: Dict[Carre, bool] = {}

    def a_jour(carre: Carre) -> bool:
        if carre not in frais:
            d = chemin(carre)
            frais[carre] = d.is_file() and dalle_a_jour(_lire_json(sidecar_de(d)), plan.candidats(carre))
        return frais[carre]

    # ---- 1. quels nuages (re)découper
    morceaux: Dict[str, Dict[Carre, Path]] = {}
    a_couper: List[InfoLaz] = []
    for nom, g in grands.items():
        cible = travail / dossier_de_travail(nom)
        if nom in produits:
            besoin = [c for c in produits[nom] if not a_jour(c)]
            if not besoin:
                continue
            pieces = {c: cible / f"m_{c[0]}_{c[1] - 1}.laz" for c in besoin}
            if all(p.is_file() for p in pieces.values()):       # découpé avant une annulation : repris
                morceaux[nom] = pieces
                continue
        a_couper.append(g)

    def sauver_etat() -> None:
        _ecrire_json(dossier / NOM_ETAT, {"decoupage": DECOUPAGE, "sources": sources_etat})

    # ---- 2. découpe, nuage par nuage
    en_echec: Dict[str, str] = {}
    if a_couper:
        plusieurs_passes = any(len(longueurs_de_passe(g.bornes)) > 1 for g in a_couper)
        fils = min(max_workers, len(a_couper), MAX_GRANDES_DECOUPES if plusieurs_passes else max_workers)
        faits = [0]

        def couper(g: InfoLaz) -> None:
            cible = travail / dossier_de_travail(g.nom)
            try:
                pieces = _decouper(pdal, g, cible, cancel)
            except PipelineCancelled:
                raise
            except Exception as e:  # noqa: BLE001 — nuage tronqué, disque plein… : rapporté, les autres continuent
                shutil.rmtree(cible.with_name(cible.name + ".en_cours"), ignore_errors=True)
                with verrou:
                    en_echec[g.nom] = str(e)
                    sources_etat.pop(g.nom, None)
                    produits.pop(g.nom, None)
                    faits[0] += 1
                    i = faits[0]
                avancer("decoupe", i, len(a_couper), g.nom)
                return
            with verrou:
                morceaux[g.nom] = pieces
                produits[g.nom] = sorted(pieces)
                sources_etat[g.nom] = {"empreinte": empreinte(g), "carres": [cle_carre(c) for c in sorted(pieces)]}
                sauver_etat()
                faits[0] += 1
                i = faits[0]
            dire(f"Nuage découpé en {len(pieces)} dalle(s) de 1 km : {g.nom}")
            avancer("decoupe", i, len(a_couper), g.nom)

        try:
            with ThreadPoolExecutor(max_workers=fils) as ex:
                for f in as_completed([ex.submit(couper, g) for g in a_couper]):
                    f.result()
        finally:
            for g in a_couper:      # rien d'à moitié écrit ne survit, annulation comprise
                cible = travail / dossier_de_travail(g.nom)
                shutil.rmtree(cible.with_name(cible.name + ".en_cours"), ignore_errors=True)
        res.decoupes = len(a_couper) - len(en_echec)
        res.nuages_en_echec = sorted(en_echec)
        for nom, raison in en_echec.items():
            res.echecs.append(f"{nom} : découpage impossible, nuage ignoré — {raison}")

    # ---- 3. une dalle par carré
    tous: Set[Carre] = set(plan.conformes)
    for nom, carres in produits.items():
        tous.update(carres)
    ecartes = {c for c in tous if not a_jour(c) and any(couvre(grands[nom].bornes, c) for nom in en_echec)}
    res.ecartes = sorted(ecartes)
    if ecartes:
        res.echecs.append(f"{len(ecartes)} dalle(s) de 1 km laissée(s) de côté : un nuage qui les touche n'a pas pu "
                          "être découpé")
    a_reunir: List[Tuple[Carre, List[Tuple[str, Path]], Optional[str]]] = []
    groupes = regrouper(plan, morceaux)
    for carre in sorted(tous - ecartes):
        conformes = plan.conformes.get(carre, ())
        producteurs = sorted(nom for nom, carres in produits.items() if carre in carres)
        if not producteurs and len(conformes) == 1:
            res.dalles[carre] = Path(conformes[0].chemin)          # à sa place : rien n'est écrit
            continue
        dalle = chemin(carre)
        if a_jour(carre):
            res.dalles[carre] = dalle
            res.reutilisees += 1
            continue
        contributeurs = groupes.get(carre, [])
        if {nom for nom, _ in contributeurs} != {*producteurs, *(i.nom for i in conformes)}:
            res.echecs.append(f"dalle {cle_carre(carre)} : un morceau découpé manque, dalle laissée de côté")
            continue
        _supprimer(sidecar_de(dalle))
        if len(contributeurs) == 1:
            os.replace(str(contributeurs[0][1]), str(dalle))        # le morceau EST la dalle
            _ecrire_json(sidecar_de(dalle), contenu_sidecar(plan.candidats(carre)))
            res.dalles[carre] = dalle
            res.ecrites.append(carre)
            continue
        avec_crs = [bool(i.crs) for i in plan.candidats(carre) if i.nom in {n for n, _ in contributeurs}]
        a_srs = crs if (any(avec_crs) and not all(avec_crs)) else None
        a_reunir.append((carre, contributeurs, a_srs))

    if a_reunir:
        faits = [0]

        def reunir(tache: Tuple[Carre, List[Tuple[str, Path]], Optional[str]]) -> None:
            carre, contributeurs, a_srs = tache
            dalle = chemin(carre)
            try:
                _reunir(pdal, [p for _, p in contributeurs], dalle, a_srs, cancel)
            except PipelineCancelled:
                raise
            except Exception as e:  # noqa: BLE001 — la dalle manque, ses morceaux restent pour la relance
                with verrou:
                    res.echecs.append(f"dalle {cle_carre(carre)} : réunion impossible — {e}")
                    faits[0] += 1
                    i = faits[0]
                avancer("reunion", i, len(a_reunir), cle_carre(carre))
                return
            _ecrire_json(sidecar_de(dalle), contenu_sidecar(plan.candidats(carre)))
            with verrou:
                res.dalles[carre] = dalle
                res.ecrites.append(carre)
                res.reunies += 1
                faits[0] += 1
                i = faits[0]
            for _, p in contributeurs:
                if travail in p.parents:
                    _supprimer(p)                                   # morceau consommé
            avancer("reunion", i, len(a_reunir), cle_carre(carre))

        with ThreadPoolExecutor(max_workers=min(max_workers, len(a_reunir))) as ex:
            for f in as_completed([ex.submit(reunir, t) for t in a_reunir]):
                f.result()

    # ---- 4. ménage : morceaux sans emploi, dalles d'un lancement précédent qui ne servent plus
    a_garder = {p for carre, contributeurs, _ in a_reunir if carre not in res.dalles for _, p in contributeurs}
    if travail.is_dir():
        for p in list(travail.rglob("*.laz")):
            if p not in a_garder:
                _supprimer(p)
        for d in sorted((x for x in travail.rglob("*") if x.is_dir()), reverse=True):
            try:
                d.rmdir()
            except OSError:
                pass
        try:
            travail.rmdir()
        except OSError:
            pass
    attendues = {p.name for p in res.dalles.values() if p.parent == dossier}
    for p in list(dossier.glob("*.laz")):
        if p.name not in attendues:
            carre = carre_de_cle("_".join(p.name[:-4].split("_")[-2:]))
            if carre is not None and ".partial" not in p.name:
                res.retirees.append(carre)
            _supprimer(p, sidecar_de(p))
    for p in dossier.glob("*.sources.json"):
        if p.with_suffix("").with_suffix(".laz").name not in attendues:
            _supprimer(p)
    sauver_etat()
    res.ecrites.sort()
    return res


def purger_fusionnes(intermediaires: Path, noms_de_dalles: Iterable[str]) -> int:
    """Supprime ``<dalle>_merged.laz`` et son sidecar pour ces dalles : le MNT et la suite se refont par les
    dates. Rend le nombre de fusionnés supprimés."""
    n = 0
    for nom in noms_de_dalles:
        fusionne = Path(intermediaires) / f"{nom}_merged.laz"
        if fusionne.is_file():
            n += 1
        _supprimer(fusionne, fusionne.with_suffix(".inputs.json"))
    return n
