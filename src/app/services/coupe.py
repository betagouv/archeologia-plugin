"""La coupe d'une détection : ce que montre le panneau « Coupe » (2026-12-12).

Tout ce qui se calcule sans QGIS : le profil du terrain le long d'un trait (mêmes lectures que la mesure du
relief, :mod:`relief_detections`), la part du trait dans l'emprise, la ligne de sol (le terrain tel qu'il
serait sans la structure), la bande « points sol » de la Densité, les textes. Le panneau
(``ui/coupe_dock.py``) ne fait que dessiner et suivre la sélection.

Rien n'est inventé : sans Densité, pas de bande ; hors du MNT, la courbe s'interrompt et c'est dit.
"""
from __future__ import annotations

import math
from bisect import bisect_left
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Mapping, Optional, Sequence, Tuple

from . import relief_detections as rd

Segment = Tuple[Tuple[float, float], Tuple[float, float]]

#: Classes de la bande « points sol par m² » : borne basse incluse, libellé.
CLASSES_DENSITE = ((0.0, "aucun"), (1e-9, "moins de 2"), (2.0, "2 à 4"), (4.0, "4 à 8"), (8.0, "8 à 16"), (16.0, "16 et plus"))
VERDICTS = ("oui", "peut-être", "non")       # les trois verdicts du formulaire de validation, dans cet ordre

# Compléments du verdict, tous facultatifs (décision de l'utilisateur, 2026-12-16). Le vocabulaire des verdicts
# ne change pas : la raison précise un « non », la nature corrigée est le champ ``corr_pred`` du formulaire
# (lu par la fiabilité observée), la note est libre. Les deux colonnes nouvelles sont créées à la première
# écriture : un dossier déjà traité ne les a pas.
CHAMP_RAISON, CHAMP_NOTE, CHAMP_NATURE = "validation_raison", "validation_note", "corr_pred"
ALIAS_CHAMPS = {CHAMP_RAISON: "raison du « non »", CHAMP_NOTE: "note de validation"}
#: (touche, valeur écrite dans le champ, exemples montrés au survol). Les valeurs sont FIXES, comme les verdicts.
RAISONS = (
    ("M", "aménagement moderne", "chemin, fossé, talus, terrassement ou bâti récent"),
    ("V", "végétation", "chablis, souche, haie, lisière"),
    ("A", "artefact de l'image", "bord de dalle, sol interpolé, bruit du nuage"),
    ("R", "relief naturel", "ravine, affleurement, doline, berge"),
    ("X", "autre", "à préciser dans la note"),
)
SANS_RAISON = "Raison du « non » (facultatif)"
SANS_NATURE = "Autre nature (facultatif)"
NOTE_INDICATION = "Note (facultatif)"
NOTE_MAX = 250
AIDE_RAISON = ("Pourquoi ce n'est pas un vrai objet : écrit dans le champ « validation_raison ». Choisir une raison "
               "donne aussi le verdict « non » (touches M, V, A, R, X).")
AIDE_NATURE = ("Un vrai objet, mais d'une autre nature que celle détectée : écrit dans le champ « corr_pred », "
               "celui du formulaire. La détection compte alors comme fausse pour la structure détectée.")
AIDE_NOTE = "Une remarque libre sur cette détection : écrite dans le champ « validation_note » quand vous quittez la case."


def libelle_raison(touche: str, valeur: str) -> str:
    return f"{valeur} ({touche})"


def classes_de_la_liste(config) -> List[str]:
    """Les valeurs d'une liste de choix de QGIS (``ValueMap``), dans leur ordre : la configuration est une
    liste de ``{libellé: valeur}`` ou, pour un projet ancien, un seul dictionnaire."""
    carte = (config or {}).get("map") if isinstance(config, dict) else None
    paires = carte if isinstance(carte, (list, tuple)) else [carte] if isinstance(carte, dict) else []
    out: List[str] = []
    for paire in paires:
        for valeur in (paire or {}).values() if isinstance(paire, dict) else ():
            if valeur not in (None, "") and str(valeur) not in out:
                out.append(str(valeur))
    return out


def natures_proposees(liste: Sequence[str], vues: Sequence[str], actuelle=None) -> List[str]:
    """Ce que propose « Autre nature » : la liste du formulaire, sinon les classes vues dans les couches du
    projet (triées) ; la valeur déjà écrite y figure toujours, même hors liste."""
    out = [str(c) for c in liste if c] or sorted({str(c) for c in vues if c and str(c) != "NULL"})
    if actuelle and str(actuelle) not in out:
        out.append(str(actuelle))
    return out


def note_propre(texte) -> Optional[str]:
    """La note telle qu'elle s'écrit : sur une ligne, sans blanc autour, ``NOTE_MAX`` caractères au plus ;
    ``None`` quand il ne reste rien (le champ est vidé)."""
    propre = " ".join(str(texte or "").split())[:NOTE_MAX].strip()
    return propre or None

VIDE_SELECTION = "Sélectionnez une détection sur la carte, ou cliquez sur « Suivante » (touche Espace), pour voir sa coupe."
SEULE_SANS_VERDICT = ("C'est la seule détection sans verdict. Pour revoir les autres, décochez « Passer les détections "
                      "déjà validées ».")
MONTRER_LA_PREMIERE = "Montrer la première coupe"
VIDE_PLUSIEURS = "Plusieurs détections sont sélectionnées : la coupe montre la première."
VIDE_SANS_MNT = "Ce traitement n'a pas de modèle numérique de terrain : pas de coupe possible."
VIDE_DERIVEE = "Les axes et les centres n'ont pas de coupe : sélectionnez le contour de la détection."
VIDE_AUCUNE_COUCHE = ("Aucune couche de détections dans ce projet. Ajoutez un traitement depuis l'assistant "
                      "(« Ajouter au projet QGIS courant ») ou ouvrez son projet.qgs.")
VIDE_RIEN_D_AFFICHE = "Aucune détection affichée dans cette couche : cochez un niveau dans sa légende."
PARTIE_SANS_DONNEE = "Une partie du trait est sans donnée."
DENSITE_ABSENTE = "Densité de points sol : non calculée pour ce traitement."
NUAGE_ABSENT = ("Pas de nuage de points pour cette détection : il faut les dalles IGN du traitement, encore dans "
                "son dossier technique.")


@dataclass
class Profil:
    """Le terrain le long d'un trait, de A (distance 0) à B."""
    distances: List[float]
    altitudes: List[float]                      # ``nan`` = sans donnée
    dedans: List[bool]                          # l'échantillon est-il dans l'emprise de la détection ?
    sol: Optional[List[float]] = None           # ligne de sol (droite ajustée hors de l'emprise), ``None`` si impossible
    densite: List[Tuple[float, float, Optional[float]]] = field(default_factory=list)   # (de, à, points sol par m²)
    orientation: str = ""                       # « ouest → est »
    xy: Optional[List[Tuple[float, float]]] = None      # position de chaque échantillon (trait brisé, profil en long)
    enveloppe: Optional[Tuple[List[float], List[float]]] = None   # coupe en bande : mini et maxi de la bande
    empilees: Optional[List[List[float]]] = None        # coupes empilées d'un linéaire : chaque coupe, en écarts au sol
    traits: Optional[List[Segment]] = None              # … et le trait de chacune sur la carte
    sol_d_ensemble: bool = False                        # la « ligne de sol » est la pente d'ensemble d'un trait tracé
    sommets: Optional[List[float]] = None               # trait tracé en plusieurs clics : la distance de chaque point (A, B, C…)
    bords: Optional[Tuple[float, float]] = None         # où le trait entre dans l'emprise et en sort, entre deux points du terrain
    extremes: Optional[List[float]] = None              # coupes empilées : l'écart au sol le plus fort de chacune, dans l'emprise

    @property
    def en_ecarts(self) -> bool:
        """Les « altitudes » sont déjà des écarts au sol (coupes empilées) : jamais d'altitude à lire."""
        return self.empilees is not None

    def point(self, distance: float) -> Optional[Tuple[float, float]]:
        """La position, sur la carte, du point à ``distance`` de A ; ``None`` sans ``xy``."""
        if not self.xy or not self.distances:
            return None
        i = min(range(len(self.distances)), key=lambda k: abs(self.distances[k] - distance))
        return self.xy[i]

    @property
    def longueur(self) -> float:
        return self.distances[-1] if self.distances else 0.0

    @property
    def mesure(self) -> bool:
        return any(z == z for z in self.altitudes)

    @property
    def partie_sans_donnee(self) -> bool:
        return self.mesure and any(z != z for z in self.altitudes)

    def plage(self) -> Optional[Tuple[float, float]]:
        """Altitudes minimale et maximale à montrer : la courbe, la ligne de sol, et tout ce qui se dessine
        autour d'elle (le voile d'une coupe en bande, chacune des coupes empilées) — rien ne sort du cadre."""
        v = [z for z in self.altitudes if z == z] + [z for z in (self.sol or []) if z == z]
        for serie in (*(self.enveloppe or ()), *(self.empilees or ())):
            v.extend(z for z in serie if z == z)
        return (min(v), max(v)) if v else None

    def emprise(self) -> Optional[Tuple[float, float]]:
        """Distances d'entrée et de sortie de l'emprise le long du trait : ses bords exacts s'ils sont connus, sinon
        le premier et le dernier point du terrain qui sont dedans."""
        if self.bords is not None:
            return self.bords
        d = [x for x, dans in zip(self.distances, self.dedans) if dans]
        return (d[0], d[-1]) if d else None

    def ecart_au_sol(self, i: int) -> Optional[float]:
        if self.sol is None or self.altitudes[i] != self.altitudes[i]:
            return None
        return self.altitudes[i] - self.sol[i]

    def altitude_a(self, distance: float) -> float:
        """L'altitude à ``distance`` de A, entre les deux points du terrain qui l'encadrent ; ``nan`` sans donnée."""
        return _entre(self.distances, self.altitudes, distance)

    def sol_a(self, distance: float) -> float:
        return _entre(self.distances, self.sol, distance) if self.sol is not None else math.nan


def _entre(d: Sequence[float], v: Sequence[float], x: float) -> float:
    """``v`` à l'abscisse ``x``, entre les deux valeurs de ``d`` (croissantes) qui l'encadrent."""
    if not d or not d[0] - 1e-6 <= x <= d[-1] + 1e-6:
        return math.nan
    j = min(max(bisect_left(d, x), 1), len(d) - 1)
    if j == 0:
        return v[0]
    t = min(max((x - d[j - 1]) / (d[j] - d[j - 1]), 0.0), 1.0) if d[j] > d[j - 1] else 1.0
    return v[j - 1] if t == 0 else v[j] if t == 1 else v[j - 1] + t * (v[j] - v[j - 1])


def bords_de_l_emprise(points: Sequence[Tuple[float, float]], emprise, de: float, a: float) -> Optional[Tuple[float, float]]:
    """Où la ligne ``points`` entre dans ``emprise`` avant la distance ``de`` et en ressort après ``a`` (deux
    distances dedans) : ses vrais bords, entre deux points du terrain. ``None`` si l'intersection ne les donne pas."""
    from shapely.geometry import LineString

    troncons, cumul = [], 0.0
    for q0, q1 in zip(points, points[1:]):
        longueur = math.hypot(q1[0] - q0[0], q1[1] - q0[1])
        if longueur <= 0:
            continue
        commun = LineString([q0, q1]).intersection(emprise)
        for part in getattr(commun, "geoms", [commun]):
            if part.geom_type != "LineString" or part.length <= 0:        # un simple point de contact
                continue
            bouts = sorted(cumul + math.hypot(x - q0[0], y - q0[1]) for x, y in (part.coords[0], part.coords[-1]))
            troncons.append(bouts)
        cumul += longueur
    troncons.sort()
    suivis: List[List[float]] = []
    for u, v in troncons:                           # un coude du trait, dans l'emprise, ne la coupe pas en deux
        if suivis and u <= suivis[-1][1] + 1e-6:
            suivis[-1][1] = max(suivis[-1][1], v)
        else:
            suivis.append([u, v])
    entree = next((u for u, v in suivis if u - 1e-6 <= de <= v + 1e-6), None)
    sortie = next((v for u, v in suivis if u - 1e-6 <= a <= v + 1e-6), None)
    return None if entree is None or sortie is None else (min(entree, de), max(sortie, a))


_CARDINAUX = ("est", "nord-est", "nord", "nord-ouest", "ouest", "sud-ouest", "sud", "sud-est")


def orientation(segment: Segment) -> str:
    """« ouest → est » : d'où part le trait (A, à gauche de la coupe) et où il va (B)."""
    (x0, y0), (x1, y1) = segment
    if (x0, y0) == (x1, y1):
        return ""
    vers = _CARDINAUX[round(math.degrees(math.atan2(y1 - y0, x1 - x0)) / 45) % 8]
    depuis = _CARDINAUX[(_CARDINAUX.index(vers) + 4) % 8]
    return f"{depuis} → {vers}"


def de_gauche_a_droite(segment: Segment) -> Segment:
    """Le même trait, orienté pour que la coupe se lise comme la carte : de l'ouest vers l'est, et pour un
    trait nord-sud, du nord (à gauche) vers le sud."""
    (x0, y0), (x1, y1) = segment
    if x1 < x0 - 1e-9 or (abs(x1 - x0) <= 1e-9 and y1 > y0):
        return (x1, y1), (x0, y0)
    return segment


def profil(mnt: rd.Raster, segment: Segment, emprise, densite: Optional[rd.Raster] = None) -> Profil:
    """Le profil du MNT le long de ``segment`` (échantillonné au pas du MNT, interpolation bilinéaire), la part
    du trait dans ``emprise``, la ligne de sol et, avec la Densité, sa bande."""
    import numpy as np
    import shapely

    (x0, y0), (x1, y1) = segment
    longueur = math.hypot(x1 - x0, y1 - y0)
    n = max(2, int(round(longueur / mnt.resolution)) + 1)
    t = np.linspace(0.0, 1.0, n)
    xs, ys = x0 + t * (x1 - x0), y0 + t * (y1 - y0)
    r = mnt.resolution
    z, _X, _Y, (ox, oy) = mnt.fenetre(min(x0, x1) - 2 * r, min(y0, y1) - 2 * r, max(x0, x1) + 2 * r, max(y0, y1) + 2 * r)
    alt = rd._bilineaire(z, (oy - ys) / r - 0.5, (xs - ox) / r - 0.5) if z.shape[0] > 1 and z.shape[1] > 1 else np.full(n, np.nan)
    dedans = shapely.contains_xy(emprise, xs, ys) if emprise is not None and not emprise.is_empty else np.zeros(n, dtype=bool)
    d = t * longueur
    p = Profil(distances=[float(v) for v in d], altitudes=[float(v) for v in alt], dedans=[bool(v) for v in dedans],
               orientation=orientation(segment))
    p.xy = [(float(x), float(y)) for x, y in zip(xs, ys)]
    if dedans.any():
        p.bords = bords_de_l_emprise(segment, emprise, *p.emprise())
    p.sol = ligne_de_sol(d, alt, dedans, r)
    if densite is not None:
        p.densite = _bande_densite(densite, segment, longueur)
    return p


def ligne_de_sol(d, alt, dedans, resolution: float) -> Optional[List[float]]:
    """Ligne de sol : droite ajustée sur le terrain mesuré hors de l'emprise, de 1 m de son bord au bout du
    trait. ``None`` sans emprise, ou avec moins de quatre points mesurés d'un côté."""
    import numpy as np

    d, alt, dedans = np.asarray(d, dtype="float64"), np.asarray(alt, dtype="float64"), np.asarray(dedans, dtype=bool)
    n = len(d)
    if not dedans.any():
        return None
    i0, i1 = int(np.argmax(dedans)), int(n - 1 - np.argmax(dedans[::-1]))
    ecart = max(1, round(rd.BASE_DE_M / resolution))
    rang = np.arange(n)
    gauche, droite = (rang <= i0 - ecart) & np.isfinite(alt), (rang >= i1 + ecart) & np.isfinite(alt)
    if gauche.sum() < 4 or droite.sum() < 4:
        return None
    dehors = gauche | droite
    return [float(v) for v in np.polyval(np.polyfit(d[dehors], alt[dehors], 1), d)]


def redresse(p: Profil) -> Profil:
    """Le même profil, pente retirée : chaque altitude devient son écart à la ligne de sol (qui devient 0). Sur
    un versant, c'est ce qui rend lisible un relief de quelques décimètres. Sans ligne de sol, ``p`` tel quel."""
    if p.sol is None:
        return p
    enveloppe = None
    if p.enveloppe is not None:
        enveloppe = ([z - s for z, s in zip(p.enveloppe[0], p.sol)], [z - s for z, s in zip(p.enveloppe[1], p.sol)])
    return Profil(distances=p.distances, altitudes=[z - s for z, s in zip(p.altitudes, p.sol)], dedans=p.dedans,
                  sol=[0.0] * len(p.sol), densite=p.densite, orientation=p.orientation, xy=p.xy,
                  enveloppe=enveloppe, empilees=p.empilees, traits=p.traits, sol_d_ensemble=p.sol_d_ensemble,
                  sommets=p.sommets, bords=p.bords, extremes=p.extremes)


def _bande_densite(densite: rd.Raster, segment: Segment, longueur: float) -> list:
    """La Densité le long du trait, par tronçons d'un demi-pas de sa grille : ``(de, à, points sol par m²)``,
    ``None`` hors de la Densité. Les tronçons voisins de même valeur sont réunis."""
    import numpy as np

    (x0, y0), (x1, y1) = segment
    r = densite.resolution
    z, _X, _Y, (ox, oy) = densite.fenetre(min(x0, x1) - r, min(y0, y1) - r, max(x0, x1) + r, max(y0, y1) + r)
    pas = r / 2
    n = max(1, int(math.ceil(longueur / pas)))
    bande: list = []
    for i in range(n):
        de, a = i * pas, min((i + 1) * pas, longueur)
        m = (de + a) / 2 / longueur if longueur else 0.0
        col, lig = int(math.floor((x0 + m * (x1 - x0) - ox) / r)), int(math.floor((oy - (y0 + m * (y1 - y0))) / r))
        v = None
        if 0 <= lig < z.shape[0] and 0 <= col < z.shape[1] and np.isfinite(z[lig, col]):
            v = float(z[lig, col]) / (r * r)                     # points par cellule → points par m²
        if bande and bande[-1][2] == v:
            bande[-1] = (bande[-1][0], a, v)
        else:
            bande.append((de, a, v))
    return bande


def classe_densite(valeur: Optional[float]) -> Optional[int]:
    """Rang de la classe de :data:`CLASSES_DENSITE` (0 = aucun point sol) ; ``None`` hors de la Densité."""
    if valeur is None:
        return None
    rang = 0
    for i, (borne, _libelle) in enumerate(CLASSES_DENSITE):
        if valeur >= borne:
            rang = i
    return rang


def resume_densite(p: Profil) -> str:
    """« 3 m sur 58 sans point sol » ; « sol touché tout au long du trait », ou là où l'on
    a une donnée ; vide sans Densité."""
    connus = [(de, a, v) for de, a, v in p.densite if v is not None]
    if not connus:
        return ""
    total = sum(a - de for de, a, _v in connus)
    sans = sum(a - de for de, a, v in connus if v <= 0)
    if sans < 0.5:
        if sum(a - de for de, a, _v in p.densite) - total < 0.5:
            return "sol touché tout au long du trait"
        return f"sol touché sur les {_m(total)} m où il y a une donnée"
    return f"{_m(sans)} m sur {_m(total)} sans point sol"


def _m(v: float) -> str:
    return f"{v:.0f}" if v >= 10 else f"{v:.1f}".replace(".", ",").replace(",0", "")


def graduations(mini: float, maxi: float, visees: int = 4) -> List[float]:
    """Graduations « rondes » (1, 2 ou 5 × 10ⁿ) couvrant ``[mini, maxi]``."""
    if not (maxi > mini):
        return [mini]
    brut = (maxi - mini) / max(visees, 1)
    ordre = 10 ** math.floor(math.log10(brut))
    pas = next(m * ordre for m in (1, 2, 5, 10) if m * ordre >= brut)
    debut = math.ceil(mini / pas - 1e-9) * pas
    return [round(debut + i * pas, 10) for i in range(int((maxi - debut) / pas + 1e-9) + 1)]


def exageration(p: Profil, largeur_px: float, hauteur_px: float, marge: float = 0.15) -> Tuple[float, float, float]:
    """``(altitude basse, altitude haute, exagération verticale)`` du dessin : la plage des altitudes élargie
    de ``marge`` de chaque côté, jamais moins de 50 cm de haut (un terrain plat ne devient pas une montagne)."""
    plage = p.plage()
    if plage is None or p.longueur <= 0 or largeur_px <= 0 or hauteur_px <= 0:
        return 0.0, 1.0, 1.0
    bas, haut = plage
    etendue = max(haut - bas, 0.5)
    milieu = (haut + bas) / 2
    bas, haut = milieu - etendue * (0.5 + marge), milieu + etendue * (0.5 + marge)
    return bas, haut, (hauteur_px / (haut - bas)) / (largeur_px / p.longueur)


def titre(structure: str, attributs: Mapping[str, object], sol_d_abord: bool = False) -> str:
    """« Tumulus · possible · relief +0,71 m · bosse · diamètre 15 m · sol mesuré 100 % » : la structure, son
    niveau de fiabilité, puis ses mesures (rien pour un champ vide). ``structure`` vide : le titre commence
    par la fiabilité, en capitale. ``sol_d_abord`` : « sol mesuré » passe avant le diamètre ou la largeur,
    pour qu'un titre coupé perde d'abord la mesure la moins utile."""
    def texte(cle: str) -> str:
        v = attributs.get(cle)
        return "" if v is None or v != v or str(v) in ("", "NULL") else str(v)

    morceaux = [structure] if structure else []
    if texte("fiabilite"):
        morceaux.append(texte("fiabilite"))
    # « Relief de la surface » : la coupe, elle, donne une hauteur le long d'un trait ; les deux peuvent se contredire.
    mesures = [m.replace("relief ", "relief de la surface ", 1) if m.startswith("relief ") else m for m in rd.formate(attributs)]
    if sol_d_abord:
        mesures.sort(key=lambda m: m.startswith(("diamètre", "largeur")))      # tri stable : seuls eux reculent
    morceaux.extend(mesures)
    texte_final = " · ".join(morceaux)
    return texte_final if structure else texte_final[:1].upper() + texte_final[1:]


CONTRASTE_MINIMAL = 3.0          # en dessous, la courbe coloriée reçoit un liseré de la couleur du fond


def contraste(a: Sequence[int], b: Sequence[int]) -> float:
    """Le rapport de contraste (WCAG, de 1 à 21) entre deux couleurs ``(rouge, vert, bleu)`` de 0 à 255."""
    def luminance(c) -> float:
        canaux = [v / 255 for v in c[:3]]
        r, g, bl = (v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in canaux)
        return 0.2126 * r + 0.7152 * g + 0.0722 * bl

    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def teinte_lisible(couleur: Sequence[int], fond: Sequence[int]) -> tuple[int, int, int]:
    """La couleur, mêlée de blanc par dixièmes tant qu'elle se lit mal sur un fond sombre. Sur un fond clair elle ne
    change pas : c'est celle de la carte, et un liseré suffit."""
    base = tuple(int(v) for v in couleur[:3])
    if contraste(fond, (255, 255, 255)) < contraste(fond, (0, 0, 0)):
        return base
    for part in range(11):
        teinte = tuple(round(v + (255 - v) * part / 10) for v in base)
        if contraste(teinte, fond) >= CONTRASTE_MINIMAL:
            break
    return teinte


#: Les raccourcis du panneau, montrés par son « ⓘ » : (touches, geste). Les mêmes qu'au manuel.
RACCOURCIS = (
    ("O · P · N", "Oui, Peut-être, Non (une touche ne retire jamais un verdict)"),
    ("M · V · A · R · X", "Non, avec sa raison : moderne, végétation, artefact de l'image, relief naturel, autre"),
    ("Suppr", "Efface le verdict"),
    ("Espace · Entrée", "Détection suivante (Entrée, dans un champ de nombre : valide le nombre)"),
    ("Maj+Espace · Maj+Entrée", "Détection précédente"),
    ("1 · 2 · 3 · L", "Les coupes proposées, la coupe libre"),
    ("Clic sur la coupe", "Pose une marque (jusqu'à six) ; un clic sur une marque la retire ; clic droit › Effacer les marques"),
    ("← → ↑ ↓ · − + · 0", "Vue 3D ouverte : tourner, incliner, éloigner ou approcher, vue de dessus"),
)
RACCOURCIS_NOTE = ("O, P, N, les raisons et Entrée marchent aussi après un clic sur la carte ou dans la vue 3D ; "
                   "sur la carte, Espace reste le déplacement de QGIS.")


def raccourcis_html() -> str:
    """Le tableau des raccourcis, pour l'infobulle du « ⓘ » du panneau."""
    lignes = "".join(f"<tr><td><b>{touches}</b>&nbsp;&nbsp;</td><td>{geste}</td></tr>" for touches, geste in RACCOURCIS)
    return f"<p><b>Raccourcis du panneau</b></p><table>{lignes}</table><p>{RACCOURCIS_NOTE}</p>"


AIDE_PENTE_RETIREE = "Hauteurs par rapport à la ligne de sol (tirets), le terrain tel qu'il serait sans la structure."
AIDE_ALTITUDES = "Tirets : la ligne de sol, le terrain tel qu'il serait sans la structure."
AIDE_BANDE = (f"Bande « sol » : points sol par m², du plus clair ({CLASSES_DENSITE[1][1]}) au plus foncé "
              f"({CLASSES_DENSITE[-1][1]}) ; rouge surmonté d'un trait : {CLASSES_DENSITE[0][1]}.")
LEGENDE_SOL = "tirets : ligne de sol"            # écrit dans le dessin, au bout de la ligne de sol


def ligne_d_etat(message, alertes: Sequence[str], faits: Sequence[str]) -> Tuple[str, str]:
    """La ligne d'état du panneau : ``(niveau, texte)``. Dans l'ordre : le ``message`` du dernier geste
    (``(niveau, texte)`` ou ``None`` — une erreur d'écriture, un refus, « plus de détection à valider »), les
    alertes propres à la détection, puis ses faits. Une erreur et une alerte portent « ⚠ » ; le niveau rendu
    est le plus grave présent : ``erreur``, ``alerte`` ou ``info``. Le mode d'emploi n'y entre pas."""
    morceaux, niveau = [], "info"
    if message and message[1]:
        if message[0] in ("erreur", "alerte"):
            niveau = message[0]
            morceaux.append("⚠ " + message[1])
        else:
            morceaux.append(message[1])
    if alertes and niveau != "erreur":
        niveau = "alerte"
    morceaux.extend("⚠ " + a for a in alertes)
    morceaux.extend(faits)
    return niveau, "  ·  ".join(morceaux)


def sol_en_partie_interpole(attributs: Mapping[str, object]) -> bool:
    from .fiabilite import SOL_MESURE_FAIBLE

    v = attributs.get("sol_mesure_pct")
    try:
        return v is not None and float(v) < SOL_MESURE_FAIBLE
    except (TypeError, ValueError):
        return False


#: Classes du nuage LiDAR montrées sur la coupe : code, libellé, couleur.
CLASSES_NUAGE = ((2, "sol", "#2e7d32"), (3, "végétation basse", "#9ccc65"), (4, "végétation moyenne", "#fbc02d"),
                 (5, "végétation haute", "#ef6c00"), (1, "non classé", "#9e9e9e"))
NUAGES = (("", "Nuage : non"), ("sol", "Nuage : points sol"), ("tout", "Nuage : toutes les classes"))
LONGUEURS_LIBRES = (10, 1000)     # mètres


def classes_du_nuage(choix: str) -> tuple:
    return () if not choix else CLASSES_NUAGE[:1] if choix == "sol" else CLASSES_NUAGE


def coupe_libre(centre: Tuple[float, float], direction: float, longueur: float, resolution: float,
                origine: Tuple[float, float] = (0.0, 0.0)) -> Segment:
    """Un trait de ``longueur`` mètres centré sur ``centre``, dans la ``direction`` donnée en degrés depuis le
    nord (90 = d'ouest en est), orienté pour se lire comme la carte et écarté des limites de pixel."""
    a = math.radians(direction % 180.0)
    dx, dy = math.sin(a) * longueur / 2, math.cos(a) * longueur / 2
    segment = ((centre[0] - dx, centre[1] - dy), (centre[0] + dx, centre[1] + dy))
    return de_gauche_a_droite(rd.hors_limite_de_pixel(segment, resolution, origine))


MARGE_LIBRE_M = 10.0              # ce que la coupe libre dépasse de la détection, de chaque côté (comme les coupes proposées)


def longueur_libre_minimale(emprise, centre: Tuple[float, float], direction: float) -> int:
    """La longueur, en mètres ronds à la dizaine, qu'il faut à une coupe libre passant par ``centre`` dans
    ``direction`` (degrés depuis le nord) pour dépasser ``emprise`` de :data:`MARGE_LIBRE_M` de chaque côté :
    une coupe tout entière dans la détection n'a ni terrain autour ni ligne de sol. Bornée par
    :data:`LONGUEURS_LIBRES`."""
    from shapely.geometry import LineString

    a = math.radians(direction % 180.0)
    ux, uy = math.sin(a), math.cos(a)
    x0, y0, x1, y1 = emprise.bounds
    portee = math.hypot(x1 - x0, y1 - y0) + 1.0
    dedans = LineString([(centre[0] - ux * portee, centre[1] - uy * portee),
                         (centre[0] + ux * portee, centre[1] + uy * portee)]).intersection(emprise)
    demi = 0.0
    if not dedans.is_empty:
        bx0, by0, bx1, by1 = dedans.bounds
        demi = max(abs((x - centre[0]) * ux + (y - centre[1]) * uy) for x, y in ((bx0, by0), (bx0, by1), (bx1, by0), (bx1, by1)))
    besoin = math.ceil((2 * (demi + MARGE_LIBRE_M)) / 10.0 - 1e-9) * 10
    return int(min(max(besoin, LONGUEURS_LIBRES[0]), LONGUEURS_LIBRES[1]))


def nom_de_coupe(i: int, n: int, lineaire: bool) -> str:
    """Le libellé d'un bouton de coupe : « Grand axe », « Petit axe » pour une structure ponctuelle ; « Au
    quart », « Au milieu », « Aux trois quarts » pour un linéaire."""
    if lineaire:
        return ("Au quart", "Au milieu", "Aux trois quarts")[i] if n == 3 else f"Coupe {i + 1}"
    return ("Grand axe", "Petit axe")[i] if n == 2 else f"Coupe {i + 1}"


def dossier_du_traitement(source: str) -> Optional[Path]:
    """Le dossier de sortie d'une couche de détections (``…/livrable/detections/<structure>/x.gpkg|layername=…``) ;
    ``None`` pour toute autre couche."""
    chemin = Path(str(source).split("|")[0])
    parts = [p.lower() for p in chemin.parts]
    for i in range(len(parts) - 2, 0, -1):
        if parts[i] == "detections" and parts[i - 1] == "livrable":
            return Path(*chemin.parts[:i - 1])
    return None


def est_derivee(source: str) -> bool:
    """Couche d'axes ou de centres (``_axes_centres/``) : pas d'emprise à couper."""
    from .axes_centres import DOSSIER

    return DOSSIER in Path(str(source).split("|")[0]).parts


def dalle_du_nuage(output_dir, x: float, y: float) -> Optional[Path]:
    """La dalle ``.copc.laz`` du LiDAR HD de l'IGN qui contient le point, si elle est encore dans
    ``technique/sources/dalles`` (nom ``…_XXXX_YYYY_…`` : kilomètres du coin nord-ouest). ``None`` sinon."""
    try:
        from ...pipeline.output_paths import dalles_dir
    except ImportError:  # pragma: no cover — src/ sur le path (tests, outils)
        from pipeline.output_paths import dalles_dir
    dossier = dalles_dir(Path(output_dir))
    cle = f"_{math.floor(x / 1000):04d}_{math.floor(y / 1000) + 1:04d}_"
    try:
        return next((p for p in sorted(dossier.glob("*.copc.laz")) if cle in p.name), None)
    except OSError:
        return None


def dalles_du_trait(output_dir, a, b) -> list:
    """Les dalles du nuage que traverse le trait droit ``a`` → ``b``, dans l'ordre, sans celles qui manquent. Une seule
    dalle, celle du milieu, laissait sans points le reste d'un trait à cheval sur deux (2026-12-23)."""
    (x0, y0), (x1, y1) = a, b
    coupures = {0.0, 1.0}
    for de, vers in ((x0, x1), (y0, y1)):
        if de != vers:
            bas, haut = sorted((de / 1000, vers / 1000))
            coupures |= {(1000 * k - de) / (vers - de) for k in range(math.ceil(bas), math.floor(haut) + 1)}
    parts = sorted(coupures)
    trouvees = (dalle_du_nuage(output_dir, x0 + t * (x1 - x0), y0 + t * (y1 - y0)) for t in ((u + v) / 2 for u, v in zip(parts, parts[1:])))
    return list(dict.fromkeys(d for d in trouvees if d is not None))


def suivante(fids: Sequence[int], courant: Optional[int], sens: int = 1, boucle: bool = False) -> Optional[int]:
    """L'identifiant suivant (``sens`` = 1) ou précédent (−1) dans ``fids`` ; le premier (ou le dernier) quand
    rien n'est sélectionné ou que la sélection n'est pas dans la liste ; au bout de la liste, ``None``, ou
    avec ``boucle`` le premier (le dernier en reculant)."""
    if not fids:
        return None
    if courant not in fids:
        return fids[0] if sens > 0 else fids[-1]
    i = list(fids).index(courant) + sens
    if boucle:
        return fids[i % len(fids)]
    return fids[i] if 0 <= i < len(fids) else None


# ── Exporter la coupe (menu du clic droit sur le dessin, 2026-12-18) ────────────────────────────────────
#: (extension, entrée du menu, filtre de la fenêtre d'enregistrement) : une image, et deux formats vectoriels
#: qui se retouchent ou s'impriment sans perte.
FORMATS_EXPORT = (
    ("png", "Exporter la coupe en image PNG…", "Image PNG (*.png)"),
    ("svg", "Exporter la coupe en SVG…", "Image vectorielle SVG (*.svg)"),
    ("pdf", "Exporter la coupe en PDF…", "Document PDF (*.pdf)"),
)
COPIER_IMAGE = "Copier l'image de la coupe"
BOUTON_EXPORT = "Garder ▾"
AIDE_EXPORT = ("Garder la coupe : dans le projet, en image, en tableau ou en planche PDF (aussi par un clic droit "
               "sur la coupe).")
CLE_DOSSIER_EXPORT = "archeologia/coupe/dossier_export"   # QgsSettings : le dossier du dernier export


def _slug(texte: str) -> str:
    import unicodedata

    ascii_ = unicodedata.normalize("NFKD", str(texte)).encode("ascii", "ignore").decode("ascii").lower()
    mots = "".join(c if c.isalnum() else " " for c in ascii_).split()
    return "_".join(mots)


def nom_d_export(structure: str, fid, coupe: str, extension: str) -> str:
    """Le nom proposé à l'enregistrement : « coupe_crateres_12_grand_axe.svg ». Que des lettres sans accent,
    chiffres et soulignés : le fichier se transmet sans surprise d'un poste à l'autre."""
    morceaux = ["coupe"] + [m for m in (_slug(structure), "" if fid is None else str(fid), _slug(coupe)) if m]
    return "_".join(morceaux) + "." + extension.lstrip(".").lower()


def avec_extension(chemin: str, extension: str) -> str:
    """Le chemin choisi, avec l'extension du format choisi s'il ne la porte pas déjà."""
    ext = "." + extension.lstrip(".").lower()
    return chemin if chemin.lower().endswith(ext) else chemin + ext


def entete_d_export(titre: str, coupe: str, orientation: str) -> str:
    """La ligne écrite au-dessus de la coupe exportée : la détection, puis la coupe et son sens. Une coupe
    sortie du panneau doit dire d'elle-même ce qu'elle montre."""
    precision = " · ".join(m for m in (coupe, orientation) if m)
    return " — ".join(m for m in (titre.strip(), precision) if m)


# ── Marques sur la coupe (2026-12-18) ───────────────────────────────────────────────────────────────────
#: Un clic pose une marque sur l'échantillon le plus proche ; entre deux marques voisines, le dessin donne la
#: distance et la différence d'altitude. Au-delà de six, le dessin ne se lit plus.
MARQUES_MAX = 6
MARQUES_PLEINES = "Six marques au plus : cliquez sur une marque pour la retirer, ou clic droit › Effacer les marques."
EFFACER_MARQUES = "Effacer les marques"
AIDE_MARQUES = "Clic sur la coupe : une marque, pour lire une position et mesurer entre deux marques ; clic sur une marque : la retirer."


def _f(v: float, decimales: int) -> str:
    return f"{v:.{decimales}f}".replace(".", ",")


def _signe(v: float, decimales: int = 2) -> str:
    """« +0,41 », « −0,20 », « 0 »."""
    if abs(v) < 0.5 * 10 ** -decimales:
        return "0"
    return f"{'+' if v > 0 else '−'}{_f(abs(v), decimales)}"


def basculer_marque(marques: Sequence[int], i: int) -> Tuple[List[int], Optional[str]]:
    """Pose une marque sur l'échantillon ``i``, ou la retire si elle y est. Rend les marques triées de A à B
    et, si la marque n'a pas pu être posée, la phrase qui dit pourquoi."""
    actuelles = sorted(set(marques))
    if i in actuelles:
        return [m for m in actuelles if m != i], None
    if len(actuelles) >= MARQUES_MAX:
        return actuelles, MARQUES_PLEINES
    return sorted(actuelles + [i]), None


def marques_gardees(marques: Sequence[int], avant: Optional[Profil], apres: Profil) -> List[int]:
    """Les marques restent quand la coupe redessinée passe aux mêmes endroits (pente retirée ou non, nuage, bande) ;
    une autre coupe ou une autre détection les efface : leurs positions n'y voudraient plus rien dire."""
    if avant is None or not marques:
        return []
    meme = avant.distances == apres.distances and avant.orientation == apres.orientation
    if meme and avant.xy and apres.xy:
        meme = all(math.hypot(a[0] - b[0], a[1] - b[1]) < 0.01 for a, b in zip(avant.xy, apres.xy))
    elif meme:
        meme = [z for z in avant.altitudes if z == z] == [z for z in apres.altitudes if z == z]
    return [m for m in marques if m < len(apres.distances)] if meme else []


def ecart_entre(p: Profil, i: int, j: int) -> Tuple[float, Optional[float], Optional[float]]:
    """De la marque ``i`` à la marque ``j`` : distance (m), différence d'altitude (m) et pente (%) ; ``None``
    quand l'une des deux est sans donnée."""
    dd = p.distances[j] - p.distances[i]
    zi, zj = p.altitudes[i], p.altitudes[j]
    if zi != zi or zj != zj:
        return dd, None, None
    dz = zj - zi
    return dd, dz, (dz / dd * 100 if dd else None)


def lecture_marque(p: Profil, i: int) -> str:
    """« à 15,0 m de A · altitude 151,69 m · +0,41 m par rapport au sol ». Des coupes empilées n'ont pas d'altitude ;
    un trait sans limites n'a pas de ligne de sol, seulement sa pente d'ensemble."""
    texte = f"à {_f(p.distances[i], 1)} m de A"
    z = p.altitudes[i]
    if z != z:
        return texte + " · sans donnée"
    if not p.en_ecarts:
        texte += f" · altitude {_f(z, 2)} m"
    ecart = z if p.en_ecarts else p.ecart_au_sol(i)
    reference = "à la pente d'ensemble" if p.sol_d_ensemble else "au sol"
    return texte + (f" · {_signe(ecart)} m par rapport {reference}" if ecart is not None else "")


def cote_entre(p: Profil, i: int, j: int, ecarts: bool = False) -> str:
    """Ce que le dessin écrit entre deux marques voisines, d'après ce qu'il montre : « 12,5 m · Δz +0,42 m »
    sur les altitudes ; « Δh » sur les hauteurs au-dessus de la ligne de sol (``ecarts``, pente retirée,
    ``p`` = :func:`redresse`), pour que la cote se lise sur les valeurs dessinées."""
    dd, dz, _pente = ecart_entre(p, i, j)
    return f"{_f(dd, 1)} m" + (f" · {'Δh' if ecarts else 'Δz'} {_signe(dz)} m" if dz is not None else "")


def texte_des_marques(p: Profil, marques: Sequence[int]) -> str:
    """La ligne d'état : chaque marque, puis chaque écart entre deux marques voisines (avec la pente)."""
    if not marques:
        return ""
    parties = [f"Marque {k + 1} {lecture_marque(p, i)}" for k, i in enumerate(marques)]
    for k in range(len(marques) - 1):
        dd, dz, pente = ecart_entre(p, marques[k], marques[k + 1])
        ecart = f"{k + 1} → {k + 2} : {_f(dd, 1)} m"
        if dz is not None:
            ecart += f", {'Δh' if p.en_ecarts else 'Δz'} {_signe(dz)} m"
            if pente is not None and not p.en_ecarts:       # entre deux écarts au sol, ce ne serait pas la pente du terrain
                ecart += f", pente {_signe(pente, 1)} %"
        parties.append(ecart)
    return " ; ".join(parties)
