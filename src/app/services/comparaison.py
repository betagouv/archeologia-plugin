"""Comparer plusieurs coupes dans le panneau « Coupe » (2026-12-22) : jusqu'à six, chacune son style.

Ce qui se calcule : le style et le numéro de chaque coupe (les mêmes sur la courbe, la carte et les fichiers),
leur alignement, leurs séries dans un repère commun, le tableau des valeurs, celui des mesures et leur écriture
(CSV, classeur). Module pur : numpy et GDAL dans les fonctions qui s'en servent, jamais QGIS ni Qt.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from . import coupe as cp
from . import coupe_mesures as cm
from . import coupe_releve as cr

MAX_COUPES = 6                  # décision de l'utilisateur (2026-12-22)

#: Lisibles sur fond clair comme sombre. Toutes les coupes sont en trait plein : seule la couleur change (décision de
#: l'utilisateur, 2026-12-23) ; le numéro, partout à côté, distingue aussi en noir et blanc.
COULEURS = ("#0072b2", "#d55e00", "#009e73", "#cc4c9b", "#7a5cc7", "#8a6d00")

CALES = (("structure", "Alignées : structure"), ("a", "Alignées : point A"), ("extreme", "Alignées : sommet ou fond"))
VUES = (("superposees", "Superposées"), ("cote", "Côte à côte"))

#: Ce qu'un objet choisi sur la carte apporte à la comparaison. Un tracé n'a pas d'axes : sa coupe du milieu.
COUPES_PRISES = (("grand", "De chaque objet : son grand axe (un tracé : au milieu)"),
                 ("petit", "De chaque objet : son petit axe (un tracé : au milieu)"),
                 ("toutes", "De chaque objet : toutes ses coupes proposées"))


def _liste(mots: Sequence[object]) -> str:
    mots = [str(m) for m in mots]
    return ", ".join(mots[:-1]) + " et " + mots[-1] if len(mots) > 1 else "".join(mots)


def bilan_des_coupes(entrees: Sequence[str], demandees: int, objet: str) -> str:
    """Ce qui est entré des coupes demandées d'un objet : toutes, une partie faute de place, ou aucune."""
    if len(entrees) == demandees:
        return f"Ajouté : {_liste(entrees)} de {objet}."
    if entrees:
        return f"Ajouté : {_liste(entrees)} de {objet}, sans la suite : la comparaison est pleine ({MAX_COUPES} coupes)."
    return f"Rien d'ajouté de {objet} : ses coupes y sont déjà."


def bilan_de_la_selection(entres: int, demandes: int, pleine: bool = False) -> str:
    """« 3 objets ajoutés… », et ceux qui ne le sont pas : sans terrain, déjà là, ou plus de place (``pleine``)."""
    if pleine:
        return (f"{entres} objet{'s' if entres > 1 else ''} sur {demandes} dans la comparaison, en tout ou en partie : elle est pleine "
                f"({MAX_COUPES} coupes).") if entres else PLEINE
    debut = f"{entres} objet{'s' if entres > 1 else ''} ajouté{'s' if entres > 1 else ''} à la comparaison." if entres else "Aucun objet ajouté."
    reste = demandes - entres
    return debut + (f" {reste} autre{'s' if reste > 1 else ''} : pas de modèle de terrain, ou déjà dans la comparaison." if entres and reste else
                    " Pas de modèle de terrain sous ces objets, ou ils sont déjà dans la comparaison." if reste else "")


def rangs_pris(prise: str, nombre: int, lineaire: bool) -> List[int]:
    """Les rangs, parmi les coupes proposées d'un objet, qui rejoignent la comparaison."""
    if prise == "toutes" or nombre <= 1:
        return list(range(nombre))
    if lineaire:
        return [nombre // 2]
    return [1 if prise == "petit" else 0]


# ── Choisir sur la carte ─────────────────────────────────────────────────────────────────────────────

TOLERANCE_TRAIT_PX = 8


@dataclass(frozen=True)
class CoupeProposee:
    """Une coupe d'un objet survolé. ``rang`` : parmi ses coupes proposées, ``None`` pour une coupe libre déjà
    comparée ; ``style`` : le sien dans la comparaison, ``None`` si elle n'y est pas ; ``points`` : sur la carte."""
    rang: Optional[int]
    nom: str
    points: Tuple[Tuple[float, float], ...]
    style: Optional[int] = None


@dataclass(frozen=True)
class Visee:
    """Ce que fera le clic : les coupes ``rangs`` (dans ``Proposition.coupes``) entrent, ou sortent si ``retire``."""
    rangs: Tuple[int, ...] = ()
    coupes: Tuple[CoupeProposee, ...] = ()
    retire: bool = False
    refus: str = ""
    texte: str = ""


@dataclass(frozen=True)
class Proposition:
    """Les coupes d'un objet survolé, et celles que prend un clic dans l'objet (``habituelles`` ; vide pour un
    tracé, où l'endroit du clic désigne la plus proche)."""
    objet: str
    coupes: Tuple[CoupeProposee, ...] = ()
    habituelles: Tuple[int, ...] = ()
    pleine: bool = False

    def viser(self, distances: Sequence[float]) -> Visee:
        """``distances`` : du curseur à chaque coupe, en pixels. Sur un trait, ce trait. Ailleurs dans l'objet, ou au
        croisement : les coupes déjà prises de l'objet sortent, sinon l'habituelle entre — des clics au hasard ne
        mêlent pas grands et petits axes."""
        if not self.coupes:
            return Visee(refus=SANS_TERRAIN, texte=f"{self.objet}\n{SANS_TERRAIN}")
        deja = tuple(i for i, c in enumerate(self.coupes) if c.style is not None)
        dessus = [i for i in range(len(self.coupes)) if distances[i] <= TOLERANCE_TRAIT_PX]
        if len(dessus) == 1:
            rangs = (dessus[0],)
        elif self.habituelles:
            rangs = deja or self.habituelles
        else:                                       # un tracé : la coupe la plus proche de l'endroit visé
            rangs = (min(range(len(self.coupes)), key=lambda i: distances[i]),)
        prises = tuple(i for i in rangs if i in deja)
        rangs = prises or rangs
        coupes = tuple(self.coupes[i] for i in rangs)
        noms = " et ".join(c.nom for c in coupes)
        if prises:
            numeros = " et ".join(str(c.style + 1) for c in coupes)
            return Visee(rangs, coupes, True, "", f"Retirer : {noms} (coupe{'s' if len(coupes) > 1 else ''} {numeros})\n{self.objet}")
        if self.pleine:
            return Visee(rangs, coupes, False, PLEINE_ICI, f"{PLEINE_ICI}\n{self.objet} · {noms}")
        return Visee(rangs, coupes, False, "", f"Ajouter : {noms}\n{self.objet}")


SANS_TERRAIN = "Pas de coupe possible : aucun modèle de terrain ici"
PLEINE_ICI = f"Comparaison pleine ({MAX_COUPES} coupes) : retirez-en une d'abord"
CONSIGNE = "Cliquez un objet, ou l'une de ses coupes ; recliquez pour retirer. Glisser déplace la carte."


def reglee(numero: int, nom: str) -> str:
    return f"Coupe {numero} : {nom}. Un autre angle ? Réglez-la dans le panneau (« Libre »), elle suit. "


def compte(n: int) -> str:
    return f"{n} coupe{'s' if n > 1 else ''} sur {MAX_COUPES}"


SANS_LIMITES = "cette coupe n'a pas de limites de structure : affichez-la, puis « Mesurer ▾ » demande ses deux pieds"
TOUTES_LES_COUPES = "Toutes les coupes comparées (tableau)…"
AIDE_TOUTES = "La mesure cochée, et les autres, pour chaque coupe comparée"
VOIR_LE_TABLEAU = "Aucune coupe affichée. Les mesures des coupes comparées sont dans « Tableau »."
OBJET_PARTI = "l'objet n'est plus dans sa couche, ou la couche a quitté le projet. Sa courbe et ses mesures restent."
OBJET_CHANGE = "l'objet ou son terrain a changé depuis. Sa courbe et ses mesures sont celles du moment où vous l'avez ajoutée."
TOUTES_MASQUEES = "Les coupes comparées sont toutes masquées : cliquez une étiquette pour la remontrer."
BOUTON = "+ Comparer"
BOUTON_CARTE = "Sur la carte"
AIDE_BOUTON_CARTE = ("Choisir sur la carte les objets à comparer, et la coupe voulue de chacun. Cliquez à nouveau ce bouton, "
                     "ou « Terminer » sur la carte, pour finir")
SUR_LA_CARTE = "Choisir les objets sur la carte…"
CET_OBJET = "Ajouter toutes les coupes de l'objet affiché"
ABSENTE_DE_LA_VUE = "la coupe affichée n'y est pas : « + Comparer » l'ajoute"


def hors_de_la_vue(quoi: Sequence[str]) -> str:
    return f"{_liste(quoi)[:1].upper()}{_liste(quoi)[1:]} : à voir en « Superposées », pas côte à côte."


def sans_altitude(coupes: Sequence["Coupe"]) -> str:
    """Les coupes empilées n'ont que des écarts au sol : absentes d'un dessin d'altitudes, il faut le dire."""
    n = [c.numero for c in coupes if c.profil.en_ecarts]
    return "" if not n else (f"Pas dessinée{'s' if len(n) > 1 else ''} : coupe{'s' if len(n) > 1 else ''} {_liste(n)}, empilée"
                             f"{'s' if len(n) > 1 else ''}, donc sans altitude. « Retirer la pente » {'les' if len(n) > 1 else 'la'} montre.")


AUCUN_OBJET = "Aucun objet ici. Cliquez une détection ou un objet d'une couche affichée ; clic droit pour finir."
AIDE_BOUTON = ("Ajoute la coupe affichée à la comparaison (six au plus). Montrez ensuite une autre détection, un objet de "
               "vos couches ou un autre trait, et ajoutez-le de la même façon. La flèche : choisir les objets sur la carte")
PLEINE = f"La comparaison a déjà {MAX_COUPES} coupes : retirez-en une (✕) pour en ajouter une autre."


def deja(numero: int) -> str:
    return f"Cette coupe est déjà dans la comparaison : c'est la {numero}."


PENTE_D_ENSEMBLE = (" Ce trait n'a pas de limites de structure : sa pente retirée est celle de tout le trait, son relief est "
                    "sous-estimé. Donnez ses limites avec « Mesurer ▾ » : la comparaison suit.")
RIEN_A_AJOUTER = "Aucune coupe à comparer : montrez d'abord une coupe."
AIDE_CALE = ("Ce qui est mis en face d'une coupe à l'autre : le milieu de la structure (du trait entier, s'il n'a pas de "
             "limites), le point A, ou le sommet (le fond, pour un creux)")
AIDE_VUE = "Superposées sur la coupe affichée, ou chacune dans son cadre, toutes aux mêmes échelles"

NOM_DE_FICHIER = "comparaison_de_coupes"


def sans_les_masquees(coupes: Sequence["Coupe"]) -> str:
    """Un fichier n'a que les coupes visibles : c'est dit quand il en manque."""
    n = sum(not c.visible for c in coupes)
    return f" (sans {'les' if n > 1 else 'la'} {f'{n} coupes masquées' if n > 1 else 'coupe masquée'})" if n else ""


FORMATS = (("xlsx", "Exporter la comparaison en classeur Excel…", "Classeur Excel (*.xlsx)"),
           ("csv", "Exporter la comparaison en tableau CSV…", "Tableau CSV (*.csv)"),
           ("gpkg", "Exporter les traits comparés en couche…", "GeoPackage (*.gpkg)"))


def ne_se_montre_plus(numero: int, raison: str) -> str:
    return f"La coupe {numero} ne se règle plus : {raison}"


@dataclass(frozen=True)
class Reglage:
    """Ce qu'il faut remettre au panneau pour remontrer une coupe comparée telle qu'elle a été ajoutée : laquelle
    des coupes de l'objet, sa bande, son terrain ; pour un trait tracé, le trait lui-même et son numéro."""
    rang: int = 0
    libre: bool = False
    speciale: str = ""                              # « empilees », « long »
    position: Optional[float] = None                # part du tracé où elle passe, si la glissière l'a posée
    direction: int = 0
    longueur: int = 0
    bande: int = 0
    terrain: Optional[str] = None                   # imposé par l'utilisateur ; ``None`` : automatique
    rayon: float = 0.0
    largeur: float = 0.0
    trait: Optional[tuple] = None                   # (points, système de coordonnées)
    no_trait: int = 0


@dataclass
class Coupe:
    """Une coupe gardée dans la comparaison. ``points`` : son trait, dans le système de coordonnées ``crs``."""
    nom: str
    profil: cp.Profil
    points: List[Tuple[float, float]]
    crs: object = None
    style: int = 0
    visible: bool = True
    objet: Optional[tuple] = None                   # (couche, identifiant) ; ``None`` pour un trait tracé
    dossier: object = None                          # du traitement dont vient son terrain, donc son nuage
    nuage: List[Tuple[float, float]] = field(default_factory=list)      # (distance depuis A, altitude)
    volume: Optional[cm.Volume] = None
    origine: str = ""                               # « mesuré au contour », « mesuré à vos pieds »
    resolution: float = 0.5                         # du terrain, en mètres
    reglage: Reglage = Reglage()
    identite: Optional[tuple] = None                # objet, sorte de coupe, trait et terrain ; ``None`` : nom et trait

    @property
    def numero(self) -> int:
        return self.style + 1

    @property
    def libelle(self) -> str:
        return f"{self.numero} · {self.nom}"

    @property
    def libelle_court(self) -> str:
        """Sans le nom de la couche : « 5 · n° 3 · Grand axe », ce qui distingue deux coupes d'une même structure."""
        _couche, trouve, reste = self.nom.rpartition(" n° ")
        return f"{self.numero} · n° {reste}" if trouve else self.libelle

    @property
    def couleur(self) -> str:
        return COULEURS[self.style]

    def cle(self) -> tuple:
        return self.identite if self.identite is not None else cle(self.nom, self.points)

    def reprendre(self, autre: "Coupe") -> None:
        """Devient ``autre`` (pieds déplacés, coupe réglée) ; garde son numéro, sa couleur et sa visibilité."""
        for nom in ("nom", "profil", "points", "crs", "objet", "dossier", "volume", "origine", "resolution", "reglage", "identite"):
            setattr(self, nom, getattr(autre, nom))


def noms_a_l_etroit(coupes: Sequence[Coupe]) -> List[str]:
    """Le nom de chaque coupe quand la place manque : ce qui la distingue des autres, le plus tôt possible, car la
    fin est coupée. D'une seule couche, son nom tombe : « 5 · n° 3 · Grand axe ». De plusieurs, son premier vrai mot
    suit le numéro : « 1 · n° 1 Tumulus · Grand axe » (trois étiquettes « n° 1 » désignaient trois structures),
    sauf si une autre coupe est du même objet : « 2 · n° 1 · Au milieu · Talus »."""
    parties = [c.nom.rpartition(" n° ") for c in coupes]
    couches = {p[0] for p in parties if p[1]}
    mots = {couche: next((mot for mot in re.split(r"[ _]", couche) if len(mot) > 3), couche) for couche in couches}
    if len(set(mots.values())) < len(couches):      # « Talus nord » et « Talus sud » : le premier mot ne suffit pas
        mots = {couche: couche for couche in couches}
    objets = [(couche, reste.partition(" · ")[0]) for couche, _n, reste in parties]
    sortie = []
    for c, (couche, trouve, reste), cible in zip(coupes, parties, objets):
        objet, point, coupe = reste.partition(" · ")
        if not trouve or len(couches) < 2:
            sortie.append(c.libelle_court)
        elif objets.count(cible) > 1:
            sortie.append(f"{c.numero} · n° {reste} · {mots[couche]}")
        else:
            sortie.append(f"{c.numero} · n° {objet} {mots[couche]}{point}{coupe}")
    return sortie


def cle(nom: str, points: Sequence[Tuple[float, float]]) -> tuple:
    """Ce qui fait qu'une coupe est la même : son nom et son trait, au décimètre."""
    return nom, tuple((round(x, 1), round(y, 1)) for x, y in points)


def style_libre(coupes: Sequence[Coupe]) -> Optional[int]:
    """Le premier style que personne ne porte : retirer une coupe ne recolore jamais les autres."""
    pris = {c.style for c in coupes}
    return next((i for i in range(MAX_COUPES) if i not in pris), None)


# ── Alignement ───────────────────────────────────────────────────────────────────────────────────────

def cale_par_defaut(profils: Sequence[cp.Profil]) -> str:
    """La structure si toutes les coupes en ont une ; sinon le point A."""
    return "structure" if profils and all(p.emprise() is not None for p in profils) else "a"


def calage(p: cp.Profil, cale: str) -> float:
    """La distance depuis A du point mis en face des autres coupes."""
    if cale == "structure":
        return cm.centre(p)
    if cale == "extreme":
        mesures = cm.mesures_auto(p)
        if mesures is not None:
            return p.distances[mesures.i_extreme]
        valeurs = cm.valeurs_comparables(p)
        finis = [i for i, v in enumerate(valeurs) if v == v]
        return p.distances[max(finis, key=lambda i: abs(valeurs[i]))] if finis else 0.0
    return 0.0


def serie(p: cp.Profil, cale: str, ecarts: bool) -> List[Tuple[float, float]]:
    """``(distance au point de calage, valeur)`` : écarts au sol, ou altitudes. Des coupes empilées n'ont pas
    d'altitude : série vide."""
    if not ecarts and p.en_ecarts:
        return []
    c = calage(p, cale)
    return list(zip((d - c for d in p.distances), cm.valeurs_comparables(p) if ecarts else p.altitudes))


def nuage_aligne(p: cp.Profil, nuage: Sequence[Tuple[float, float]], cale: str, ecarts: bool) -> List[Tuple[float, float]]:
    """Les points du nuage d'une coupe dans le même repère que sa :func:`serie`."""
    if not nuage or not p.longueur or p.en_ecarts:
        return []
    c = calage(p, cale)
    if not ecarts:
        return [(d - c, z) for d, z in nuage]
    p = cm.pour_comparer(p)
    if p.sol is not None:
        s0, pente = p.sol[0], (p.sol[-1] - p.sol[0]) / p.longueur
        return [(d - c, z - s0 - pente * d) for d, z in nuage]
    i = next((i for i, z in enumerate(p.altitudes) if z == z), None)
    base = 0.0 if i is None else p.altitudes[i] - cm.valeurs_comparables(p)[i]
    return [(d - c, z - base) for d, z in nuage]


def valeur_a(p: cp.Profil, distance: float, ecarts: bool) -> Optional[float]:
    """La valeur à ``distance`` de A, entre les deux échantillons qui l'encadrent ; ``None`` hors du trait."""
    if not p.distances or not p.distances[0] - 1e-6 <= distance <= p.distances[-1] + 1e-6 or (not ecarts and p.en_ecarts):
        return None
    valeurs = cm.valeurs_comparables(p) if ecarts else p.altitudes
    j = next((i for i, d in enumerate(p.distances) if d >= distance - 1e-9), len(p.distances) - 1)
    if j == 0:
        v = valeurs[0]
    else:
        d0, d1 = p.distances[j - 1], p.distances[j]
        t = (distance - d0) / (d1 - d0) if d1 > d0 else 1.0
        v = valeurs[j] if t >= 1.0 - 1e-9 else valeurs[j - 1] + t * (valeurs[j] - valeurs[j - 1])
    return v if v == v else None


# ── Tableaux ─────────────────────────────────────────────────────────────────────────────────────────

COLONNES_MESURES = ("N°", "Coupe", "Sens", "Longueur (m)", "Hauteur max (m)", "Irrégularité du sol (± m)",
                    "Largeur à mi-hauteur (m)", "Largeur au pied (m)", "Flanc côté A (%)", "Flanc côté B (%)",
                    "Section au-dessus (m²)", "Section au-dessous (m²)", "Volume (m³)", "Marge du volume (± m³)",
                    "Altitude min (m)", "Altitude max (m)", "Pris où")
#: Celles d'une planche A4 : ce qu'un rapport cite, sans les altitudes ni ce que la légende dit déjà.
COLONNES_DE_LA_PLANCHE = COLONNES_MESURES[3:12]
HAUTEUR_DANS_LE_BRUIT = "hauteur dans le bruit"
COLONNES_DE_TEXTE = (1, 2, 16)
DECIMALES = (0, 0, 0, 1, 2, 2, 1, 1, 0, 0, 1, 1, 0, 0, 2, 2, 0)      # de chaque colonne, à l'écran et dans la copie


def mesures_en_texte(coupes: Sequence[Coupe]) -> List[List[str]]:
    """Les mesures telles qu'on les lit : virgule décimale, même précision d'une ligne à l'autre."""
    return [["" if v is None else v if isinstance(v, str) else f"{v:.{n}f}".replace(".", ",") for v, n in zip(ligne, _decimales(ligne))]
            for ligne in mesures(coupes)]


def _decimales(ligne: Sequence) -> List[int]:
    """:data:`DECIMALES`, avec un chiffre de plus pour un petit volume et une petite marge, comme dans le bandeau."""
    volume, marge = ligne[12], ligne[13]
    petit = volume is not None and abs(volume) < 10
    return [*DECIMALES[:12], int(petit), int(petit or (marge is not None and marge < 1)), *DECIMALES[14:]]


#: Où se lit dans le tableau chaque mesure de « Mesurer ▾ » ; les autres y prennent une colonne quand on les demande.
COLONNES_DE_LA_MESURE = {"haut": (4, 5), "mi": (6,), "base": (7,), "flanc": (8, 9), "section": (10, 11), "vol": (12, 13)}


@dataclass
class Tableau:
    """Le tableau des mesures tel qu'il s'affiche. ``fortes`` : les colonnes de la mesure demandée ; ``raisons`` :
    pourquoi une case est vide ; ``bruit`` : les lignes dont la hauteur ne sort pas de l'irrégularité du terrain."""
    entetes: List[str]
    lignes: List[List[str]]
    fortes: Tuple[int, ...] = ()
    raisons: dict = field(default_factory=dict)
    bruit: Tuple[int, ...] = ()

    def a_copier(self) -> str:
        return "\n".join("\t".join(ligne) for ligne in (self.entetes, *self.lignes))


def tableau(coupes: Sequence[Coupe], mesure: str = "") -> Tableau:
    """Une ligne par coupe comparée, masquées comprises ; ``mesure`` : celle demandée dans « Mesurer ▾ », prise
    sur **chaque** coupe et non sur la seule coupe affichée."""
    entetes, lignes = list(COLONNES_MESURES), mesures_en_texte(coupes)
    ou = COLONNES_MESURES.index("Pris où")              # une seule source : l'écran en gris, la copie en mots
    t = Tableau(entetes, lignes, COLONNES_DE_LA_MESURE.get(mesure, ()),
                bruit=tuple(i for i, ligne in enumerate(lignes) if HAUTEUR_DANS_LE_BRUIT in ligne[ou]))
    if mesure and not t.fortes:
        releves = [cr.relever(mesure, c.profil, c.resolution) if c.profil.emprise() is not None
                   else cr.Releve(mesure, raison=SANS_LIMITES) for c in coupes]
        entetes.insert(2, next(nom for cle_, nom, _court in cr.MESURES if cle_ == mesure))
        for i, (ligne, r) in enumerate(zip(lignes, releves)):
            ligne.insert(2, r.valeur)
            if not r.valeur:
                t.raisons[(i, 2)] = r.raison
        t.fortes = (2,)
    return t


def largeurs(voulues: Sequence[int], place: int, minimum: int) -> List[int]:
    """Partage ``place`` pixels : les petites puces gardent la largeur voulue, les longues se partagent le reste."""
    reste, sortie = place, [0] * len(voulues)
    for rang, i in enumerate(sorted(range(len(voulues)), key=lambda k: voulues[k])):
        sortie[i] = max(min(voulues[i], reste // (len(voulues) - rang)), minimum)
        reste -= sortie[i]
    return sortie


def mesures(coupes: Sequence[Coupe]) -> List[list]:
    """Une ligne par coupe, dans l'ordre de :data:`COLONNES_MESURES` ; ``None`` pour ce qui ne se mesure pas."""
    lignes = []
    for c in coupes:
        m = cm.mesures_auto(c.profil)
        alt = [] if c.profil.en_ecarts else [z for z in c.profil.altitudes if z == z]
        bruit, aire = cr.irregularite(c.profil), cr.section(c.profil)
        pied = cr.largeur_au_pied(c.profil, m) if m else None
        # Positif au-dessus du sol, négatif au-dessous, comme la hauteur ; vide quand il ne sort pas de sa marge.
        v = c.volume
        fort = 0.0 if v is None else v.remblai_m3 if v.remblai_m3 >= v.deblai_m3 else -v.deblai_m3
        volume = (round(fort, 1), max(v.incertitude_m3, 0.1)) if v is not None and not v.partiel and abs(fort) > v.incertitude_m3 else (None, None)
        origine = c.origine
        if v is not None and (v.partiel or volume[0] is not None):      # ce que le volume ne dit pas à lui seul
            autre = "" if v.partiel else v.l_autre_cote()
            origine = " ; ".join(filter(None, (origine, f"volume : aussi {autre} du sol" if autre else "", v.manque())))
        if m is not None and m.hauteur is not None and cr.dans_le_bruit(m.hauteur, bruit):     # l'écran le dit en gris : la copie et les fichiers en mots
            origine = " ; ".join(filter(None, (origine, HAUTEUR_DANS_LE_BRUIT)))
        lignes.append([c.numero, c.nom, c.profil.orientation, round(c.profil.longueur, 1),
                       m.hauteur if m else None, None if bruit is None else max(round(bruit, 2), 0.01), m.largeur_mi_hauteur if m else None,
                       round(pied[1] - pied[0], 1) if pied else None,
                       *((m.pente_gauche_pct, m.pente_droite_pct) if m else (None, None)),
                       *((round(aire[0], 1), round(aire[1], 1)) if aire else (None, None)), *volume,
                       round(min(alt), 2) if alt else None, round(max(alt), 2) if alt else None, origine or None])
    return lignes


def valeurs(coupes: Sequence[Coupe], cale: str) -> Tuple[List[str], List[list]]:
    """``(en-têtes, lignes)`` : une ligne par pas le long du repère commun, deux colonnes par coupe (écart au
    sol, altitude). Le pas est le plus fin des coupes."""
    if not coupes:
        return [], []
    pas = min(c.profil.longueur / max(len(c.profil.distances) - 1, 1) for c in coupes)
    pas = max(round(pas, 2), 0.05)
    cales = [calage(c.profil, cale) for c in coupes]
    debut = math.ceil(min(-k for k in cales) / pas - 1e-6)
    fin = math.floor(max(c.profil.longueur - k for c, k in zip(coupes, cales)) / pas + 1e-6)
    entetes = [{"a": "Distance depuis A (m)", "structure": "Distance au milieu de la structure (m)"}.get(
        cale, "Distance au sommet ou au fond (m)")]
    for c in coupes:
        reference = "à sa pente d'ensemble" if cm.pour_comparer(c.profil).sol_d_ensemble else "au sol"
        entetes += [f"{c.libelle} - écart {reference} (m)", f"{c.libelle} - altitude (m)"]
    lignes = []
    for i in range(debut, fin + 1):
        x = i * pas
        ligne: list = [round(x, 2)]
        for c, k in zip(coupes, cales):
            for ecarts in (True, False):
                v = valeur_a(c.profil, x + k, ecarts)
                ligne.append(None if v is None else round(v, 3))
        lignes.append(ligne)
    return entetes, lignes


def _texte(v) -> str:
    return "" if v is None else str(v).replace(".", ",") if isinstance(v, float) else str(v).replace(";", ",")


def csv(coupes: Sequence[Coupe], cale: str) -> str:
    """Le tableau des valeurs : « ; » et virgule décimale, comme l'export d'une coupe seule."""
    entetes, lignes = valeurs(coupes, cale)
    return "\n".join(";".join(_texte(v) for v in ligne) for ligne in [entetes, *lignes]) + "\n"


def mesure_en_plus(coupes: Sequence[Coupe], mesure: str) -> Tuple[str, List[str]]:
    """``(nom, valeur de chaque coupe)`` de la mesure demandée quand aucune colonne des fichiers ne la porte."""
    t = tableau(coupes, mesure)
    if len(t.entetes) == len(COLONNES_MESURES):
        return "", []
    return t.entetes[2], [ligne[2] for ligne in t.lignes]


def ecrire_classeur(chemin: str, coupes: Sequence[Coupe], cale: str, mesure: str = "") -> bool:
    """Un classeur Excel de deux feuilles, « Mesures » et « Valeurs » (pilote XLSX de GDAL). ``mesure`` : celle
    demandée dans « Mesurer ▾ », en dernière colonne si aucune ne la porte déjà."""
    from osgeo import ogr

    pilote = ogr.GetDriverByName("XLSX")
    if pilote is None:
        return False
    if Path(chemin).exists():
        Path(chemin).unlink()
    source = pilote.CreateDataSource(str(chemin))
    if source is None:
        return False
    nom_en_plus, en_plus = mesure_en_plus(coupes, mesure)
    table = [*COLONNES_MESURES, *([nom_en_plus] if en_plus else [])], [[*ligne, *en_plus[i:i + 1]] for i, ligne in enumerate(mesures(coupes))]
    de_texte = (*COLONNES_DE_TEXTE, len(COLONNES_MESURES))
    for feuille, (entetes, lignes) in (("Mesures", table), ("Valeurs", valeurs(coupes, cale))):
        couche = source.CreateLayer(feuille, geom_type=ogr.wkbNone)
        for i, nom in enumerate(entetes):
            sorte = (ogr.OFTString if feuille == "Mesures" and i in de_texte else ogr.OFTInteger if feuille == "Mesures" and i == 0
                     else ogr.OFTReal)
            couche.CreateField(ogr.FieldDefn(nom, sorte))
        for ligne in lignes:
            objet = ogr.Feature(couche.GetLayerDefn())
            for i, v in enumerate(ligne):
                if v is not None:
                    objet.SetField(i, v)
            couche.CreateFeature(objet)
        couche = None
    source = None                                   # fermer : c'est là que le classeur s'écrit
    return Path(chemin).is_file()
