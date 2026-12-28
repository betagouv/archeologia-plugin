"""Étape 1, bloc « Votre zone d'étude » : ce qui est désigné, dit et dessiné (refonte du 2026-12-04).

L'utilisateur désigne une zone (dalles de l'IGN) ou un dossier (nuages, MNT, indices) ; l'écran répond par un
**aperçu** : ce qui est retenu, en une phrase et en carrés dessinés, et pour un dossier la liste « Ce que le
plugin attend », cochée à la lecture des fichiers. Rien n'est réinventé ici :

- les dalles d'une zone viennent de ``pipeline.ign.tile_resolver.resolve_tiles_from_polygon`` (le croisement
  avec la grille que fera le traitement) ;
- le système de coordonnées et la résolution des rasters, de ``pipeline.ingest_plan`` (``plan_from_specs``) ;
- ceux des nuages, de ``pipeline.laz_crs`` (``lire_laz`` + ``analyser``).

Ce sont les contrôles de l'étape 4, qui reste l'autorité : ici on les montre plus tôt, sans rien bloquer.
Les fonctions ``apercu_*`` sont pures (testables sans QGIS) ; ``lire`` touche le disque et tourne dans un fil
d'arrière-plan (imports GDAL/PDAL différés). Jamais de durée : des faits (nombre, surface, volume).
"""
from __future__ import annotations

import re
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Callable, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import urlparse

from .source_modes import mode_info, normalize_vector_input
from .tile_selection import estimate_download_size, urls_de_la_liste
from .vocabulaire import pluriel

Bornes = Tuple[float, float, float, float]   # xmin, ymin, xmax, ymax

DOSSIER_TRAVAIL = "temp_zones"               # data/temp_zones du plugin : ce que l'écran ne montre jamais
NOM_LISTE_CARTE = "dalles_selection.txt"        # avant le 2026-12-05 : une seule liste, réécrite à chaque sélection


def nom_liste_carte(contenu: str) -> str:
    """Le fichier d'une sélection sur la carte, nommé par son contenu : une configuration enregistrée ou une trace
    qui le désigne garde SES dalles (recette 100.9 : l'unique ``dalles_selection.txt`` réécrit faisait relire les
    dalles d'une sélection ultérieure). La même sélection retombe sur le même fichier."""
    import hashlib

    return f"dalles_selection_{hashlib.sha1(contenu.encode('utf-8')).hexdigest()[:10]}.txt"
PRET_A_LANCER = "vérifié à l'étape « Prêt à lancer »"


@dataclass(frozen=True)
class Ligne:
    """Une ligne de « Ce que le plugin attend » : ``attente`` (pas encore lu), ``ok``, ``warn`` ou ``ko``."""
    etat: str
    texte: str
    detail: str = ""     # le message complet des vérifications, en infobulle


@dataclass(frozen=True)
class Apercu:
    etat: str                        # vide | lecture | ok | erreur
    titre: str
    message: str = ""                # ce que dit le cadre quand il n'y a rien à dessiner
    fait: str = ""                   # « 12 dalles · 12 km² · ≈ 0,6–4,8 Go à télécharger »
    detail: str = ""                 # « choisies sur la carte »
    infobulle: str = ""              # le chemin, seulement s'il vient de l'utilisateur
    carres: Tuple[Bornes, ...] = ()
    lignes: Tuple[Ligne, ...] = ()


# --------------------------------------------------------------------------------------------- mots
#: Ce que le plugin attend d'un dossier, par point de départ : (nom des fichiers, les trois exigences).
_ATTENDU = {
    "local_laz": ("LAZ ou LAS", ("Fichiers LAZ ou LAS", "Dans un système en mètres (Lambert-93, UTM…)",
                                 "En dalles de 1 km, ou découpés par le plugin")),
    "existing_mnt": ("TIF ou ASC", ("Fichiers TIF ou ASC", "Dans un système en mètres (Lambert-93, UTM…)",
                                    "Tous à la même résolution")),
    "existing_rvt": ("TIF", ("Fichiers TIF (SVF, LD…)", "Dans un système en mètres (Lambert-93, UTM…)",
                             "Tous à la même résolution")),
}
#: Extensions lues, celles des vérifications de l'étape 4 (``preflight.collect_preflight_results``).
EXTENSIONS = {"local_laz": ("laz", "las"), "existing_mnt": ("tif", "tiff", "asc", "vrt"), "existing_rvt": ("tif", "tiff", "vrt")}


def intro(mode: str, phrase_grille: str = "") -> str:
    """La phrase en tête du bloc 2 (celle de l'ancien bandeau bleu) ; pour l'IGN, la date de la grille livrée."""
    texte = mode_info(mode).description
    if mode == "ign_laz" and phrase_grille:
        texte += f" {phrase_grille} Les dalles publiées depuis n'y sont pas encore."
    return texte


def lignes_attendues(mode: str) -> Tuple[Ligne, ...]:
    return tuple(Ligne("attente", t) for t in _ATTENDU[mode][1])


def _milliers(n: int) -> str:
    return f"{n:,}".replace(",", "\u202f")


def _compte(n: int, mot: str) -> str:
    """« 1 fichier », « 1 575 fichiers » : comme ``pluriel``, milliers séparés."""
    return pluriel(n, mot).replace(str(n), _milliers(n), 1)


def _titre(mode: str) -> str:
    return "Votre zone" if mode == "ign_laz" else "Emprise de vos fichiers"


def _km2(carres: Sequence[Bornes]) -> str:
    aire = sum(abs(b[2] - b[0]) * abs(b[3] - b[1]) for b in carres) / 1e6
    if aire < 10:
        return f"{aire:.1f}".replace(".", ",").replace(",0", "") + " km²"
    return _milliers(round(aire)) + " km²"


def nom_du_systeme(crs: str) -> str:
    """« Lambert-93 (EPSG:2154) », sinon le code ou le nom tel que les vérifications le donnent."""
    return "Lambert-93 (EPSG:2154)" if crs.strip().upper() == "EPSG:2154" else crs.strip()


def refus_en_clair(message: str) -> str:
    """Un refus des vérifications (``ingest_plan.plan_from_specs``, ``laz_crs.analyser``), en une ligne sans
    sigle. Classé par ses mots : ``tests/unit/test_zone_etude.py`` le tient sur les vrais messages."""
    m = message.lower()
    if "géographique" in m:
        return "Système en degrés : le plugin attend un système en mètres (Lambert-93, UTM…)"
    if "pas en mètres" in m:
        return "Système qui n'est pas en mètres : le plugin attend un système en mètres (Lambert-93, UTM…)"
    if "mélange" in m or "plusieurs systèmes" in m:
        codes = re.search(r"\(([^()]*)\)", message)
        return ("Plusieurs systèmes de coordonnées" + (f" ({codes.group(1)})" if codes else "")
                + " : un seul par dossier")
    return message


# ------------------------------------------------------------------------------------- états simples
def apercu_vide(mode: str) -> Apercu:
    if mode == "ign_laz":
        return Apercu("vide", _titre(mode), message="Votre zone apparaîtra ici une fois choisie.")
    return Apercu("vide", _titre(mode), message="L'emprise de vos fichiers apparaîtra ici.",
                  lignes=lignes_attendues(mode))


def apercu_lecture(mode: str, fait: int = 0, total: int = 0) -> Apercu:
    """Lecture en cours ; ``fait`` / ``total`` : fichiers déjà lus (un compte, pas une durée)."""
    if mode == "ign_laz":
        return Apercu("lecture", _titre(mode), message="Lecture de votre zone en cours…")
    suite = f"\n{fait} sur {pluriel(total, 'fichier')}" if total else ""
    return Apercu("lecture", _titre(mode), message=f"Lecture de vos fichiers en cours…{suite}",
                  lignes=lignes_attendues(mode))


# ------------------------------------------------------------------------------------------- IGN
_NOM_DALLE = re.compile(r"LHD_[A-Z0-9]+_(\d{4})_(\d{4})_")


def carre_du_nom(nom: str) -> Optional[Bornes]:
    """Le carré de 1 km d'une dalle LiDAR HD, lu dans son nom (coin haut-gauche en km : ``LHD_FXX_0371_6389_…``)."""
    m = _NOM_DALLE.search(nom or "")
    if not m:
        return None
    x, y = int(m.group(1)) * 1000.0, int(m.group(2)) * 1000.0
    return (x, y - 1000.0, x + 1000.0, y)


def voie_de(chemin: str) -> str:
    """Par quel geste la source IGN a été désignée, d'après son chemin : ``carte``, ``couche`` (export d'une
    couche ou d'un groupe du projet), ``liste`` (un ``.txt`` fourni) ou ``fichier`` ; ``""`` sans chemin."""
    if not (chemin or "").strip():
        return ""
    p = Path(chemin.strip())
    travail = p.parent.name == DOSSIER_TRAVAIL
    if travail and p.suffix.lower() == ".txt" and p.name.startswith("dalles_selection"):
        return "carte"
    if travail and p.suffix.lower() == ".gpkg" and p.name.startswith("zone_"):
        return "couche"
    return "liste" if p.suffix.lower() == ".txt" else "fichier"


def _quoi(voie: str, chemin: str, couche: str = "") -> Tuple[str, str]:
    """``(détail, infobulle)`` : d'où viennent les dalles. Le chemin n'est donné que s'il vient de l'utilisateur
    (jamais le fichier de travail du plugin)."""
    nom = Path(chemin).name
    if voie == "carte":
        return "choisies sur la carte", ""
    if voie == "couche":
        return (f"couvrent la couche « {couche} »" if couche else "couvrent la couche du projet"), ""
    if voie == "liste":
        return f"de la liste {nom}", chemin
    return f"couvrent {nom}", chemin


def apercu_dalles(noms: Iterable[str], voie: str, chemin: str, couche: str = "") -> Apercu:
    """Les dalles retenues : leur nombre, la surface (1 km² par dalle), le volume que le plugin annonce déjà au
    choix sur la carte (``estimate_download_size``), et un carré par dalle dont le nom porte les coordonnées."""
    noms = list(noms)
    if not noms:
        return erreur_zone("aucune", voie, chemin)
    n = len(noms)
    detail, bulle = _quoi(voie, chemin, couche)
    return Apercu("ok", _titre("ign_laz"), detail=detail, infobulle=bulle,
                  fait=f"{_compte(n, 'dalle')} · {_milliers(n)} km² · {estimate_download_size(n)} à télécharger",
                  carres=tuple(c for c in map(carre_du_nom, noms) if c))


def erreur_zone(raison: str, voie: str, chemin: str) -> Apercu:
    """Ce qui empêche de lire la zone, en mots simples. ``raison`` : introuvable | type | aucune | illisible |
    grille."""
    nom = Path(chemin).name
    interne = voie in ("carte", "couche")
    if raison == "introuvable":
        message = ("Votre choix précédent n'est plus enregistré : choisissez votre zone à nouveau." if interne else
                   f"Le fichier {nom} est introuvable : choisissez-le à nouveau, ou choisissez les dalles sur la carte.")
    elif raison == "type":
        message = (f"Le fichier {nom} n'est pas d'un type reconnu : donnez un fichier de zone (.shp, .gpkg, "
                   ".geojson) ou une liste de dalles (.txt).")
    elif raison == "aucune":
        message = ("Cette liste ne contient aucune dalle." if voie == "liste" else
                   "Aucune dalle LiDAR HD de l'IGN ne couvre cette zone.")
    elif raison == "grille":
        message = "La grille des dalles de l'IGN est introuvable dans le plugin : réinstallez-le."
    else:
        message = ("Cette zone n'a pas pu être lue : choisissez-la à nouveau." if interne else
                   f"Le fichier {nom} n'a pas pu être lu comme une zone : il doit contenir des polygones, des "
                   "lignes ou des points.")
    return Apercu("erreur", _titre("ign_laz"), message=message, infobulle="" if interne else chemin)


# --------------------------------------------------------------------------------------- dossiers
def erreur_dossier(mode: str, raison: str) -> Apercu:
    """``introuvable`` ou ``aucun`` fichier du type attendu : la première ligne de la liste le dit."""
    quoi = _ATTENDU[mode][0]
    if raison == "introuvable":
        ligne = "Ce dossier est introuvable : vérifiez le chemin, ou choisissez-le avec « Parcourir… »."
        message = "Rien à montrer : ce dossier est introuvable."
    else:
        ligne = f"Aucun fichier {quoi} dans ce dossier : vérifiez que c'est le bon dossier."
        message = f"Rien à montrer : ce dossier ne contient aucun fichier {quoi}."
    return Apercu("erreur", _titre(mode), message=message,
                  lignes=(Ligne("ko", ligne),) + lignes_attendues(mode)[1:])


def _fin_du_chemin(dossier: str) -> str:
    """« foret_de_chaux/mnt » : les deux derniers dossiers suffisent à le reconnaître (chemin complet en infobulle)."""
    p = Path(dossier)
    return f"{p.parent.name}/{p.name}" if p.parent.name else p.name


def _ligne_fichiers(mode: str, n: int, lus: int) -> Ligne:
    texte = f"{_compte(n, 'fichier')} {_ATTENDU[mode][0]}"
    if lus < n:
        return Ligne("warn", f"{texte}, dont {n - lus} illisible{'s' if n - lus > 1 else ''}")
    return Ligne("ok", texte)


def _ligne_systeme(crs: str, refus: str, avertissement: str, verifie: bool) -> Ligne:
    if refus:
        return Ligne("ko", refus_en_clair(refus), refus)
    if not verifie:
        return Ligne("attente", f"Système de coordonnées : {PRET_A_LANCER}")
    if avertissement:
        return Ligne("warn", "Système de coordonnées absent de certains fichiers : Lambert-93 supposé", avertissement)
    return Ligne("ok", f"Système de coordonnées : {nom_du_systeme(crs)}, en mètres")


def _dossier(mode: str, lignes: Sequence[Ligne], n: int, bornes: Sequence[Bornes], dossier: str,
             suite: str = "") -> Apercu:
    if any(ligne.etat == "ko" for ligne in lignes):
        return Apercu("erreur", _titre(mode), lignes=tuple(lignes), infobulle=dossier,
                      message="Ces fichiers ne peuvent pas être traités tels quels : voyez la liste ci-contre.")
    quoi = "nuage" if mode == "local_laz" else "fichier"
    return Apercu("ok", _titre(mode), lignes=tuple(lignes), carres=tuple(bornes), infobulle=dossier,
                  fait=_compte(n, quoi) + (f" · environ {_km2(bornes)}" if bornes else "")
                  + (f" · {suite}" if suite else ""),
                  detail=_fin_du_chemin(dossier))


def apercu_rasters(mode: str, dossier: str, n: int, lus: int, crs: str = "", *, refus: str = "",
                   sans_crs: int = 0, verifie: bool = True, resolutions: Sequence[Tuple[float, int]] = (),
                   bornes: Sequence[Bornes] = (), en_dalles: str = "") -> Apercu:
    """La liste cochée d'un dossier de MNT ou d'indices, depuis ce que ``plan_from_specs`` a rendu : ``crs``
    (libellé court), ``refus`` (le message de son ``IngestValidationError``), ``resolutions`` (pas, effectif).
    ``en_dalles`` : la fin de la ligne de résumé quand un grand fichier ou des fichiers jointifs seront traités
    en dalles (:func:`mention_dalles`)."""
    if lus == 0:
        return _dossier(mode, (Ligne("ko", f"{pluriel(n, 'fichier')} {_ATTENDU[mode][0]}, dont aucun n'a pu être lu"),)
                        + lignes_attendues(mode)[1:], 0, (), dossier)
    avert = f"{pluriel(sans_crs, 'fichier')} sans système de coordonnées dans ses métadonnées" if sans_crs else ""
    systeme = _ligne_systeme(crs, refus, avert, verifie)
    if systeme.etat == "ko" or not resolutions:
        resolution = lignes_attendues(mode)[2]          # non jugée : un pas en degrés ne se lit pas en mètres
    elif len(resolutions) == 1:
        resolution = Ligne("ok", f"Une seule résolution : {_metres(resolutions[0][0])} m")
    else:
        tri = sorted(resolutions, key=lambda r: (-r[1], -r[0]))
        comptes = ", ".join(f"{pluriel(k, 'fichier')} à {_metres(pas)} m" for pas, k in tri[:3])
        resolution = Ligne("ko", f"Plusieurs résolutions ({comptes}{', …' if len(tri) > 3 else ''}) : "
                                 "un dossier par résolution")
    return _dossier(mode, (_ligne_fichiers(mode, n, lus), systeme, resolution), lus, bornes, dossier,
                    suite=en_dalles)


def mention_dalles(mode: str, tuiles: Sequence) -> str:
    """« traité en dalles de 1 km » (MNT) ou « analysé par dalle de 1 km » (indices) quand le découpage
    s'appliquera aux fichiers lus (``decoupe.plan``, le même qu'au lancement) ; vide sinon. ``tuiles`` : des
    objets portant ``source_path``, ``bounds``, ``pixel_size_x``/``_y``, ``width_px``, ``height_px``."""
    from . import decoupe

    try:
        sources = [decoupe.Source(Path(t.source_path), tuple(t.bounds),
                                  max(abs(float(t.pixel_size_x)), abs(float(t.pixel_size_y))),
                                  int(t.width_px), int(t.height_px)) for t in tuiles]
        plan = decoupe.plan(sources) if mode == "existing_mnt" else decoupe.plan(sources, cote=decoupe.KM)
    except Exception:  # noqa: BLE001 — l'aperçu n'affirme rien qu'il n'a pas lu
        return ""
    if not plan.decoupe:
        return ""
    cote = "1 km" if plan.cote_m >= decoupe.KM else f"{plan.cote_m:g} m"
    s = "s" if len(sources) > 1 else ""          # s'accorde avec « N fichiers » qui précède dans le résumé
    return f"traité{s} en dalles de {cote}" if mode == "existing_mnt" else f"analysé{s} par dalle de {cote}"


def apercu_nuages(dossier: str, n: int, lus: int, crs: str = "", *, refus: Sequence[str] = (),
                  avertissements: Sequence[str] = (), hors_km: int = 0, bornes: Sequence[Bornes] = (),
                  a_reunir: int = 0, dalles_max: int = 0, recouvrements: int = 0, annonce: str = "") -> Apercu:
    """La liste cochée d'un dossier de nuages, depuis l'``Analyse`` de ``laz_crs.analyser`` et le plan de
    ``mise_en_dalles.planifier``. ``lus == 0`` (PDAL absent, nuages illisibles) : rien n'est affirmé, l'étape 4
    le dira. ``hors_km`` nuages plus grands que 1 km ou à cheval seront découpés, ``a_reunir`` nuages d'un même
    carré réunis : annoncé, jamais refusé (2026-12-17) ; ``dalles_max`` = carrés touchés (« au plus N dalles ») ;
    ``recouvrements`` nuages dont les emprises se recouvrent (⚠) ; ``annonce`` = le détail de l'étape 4, en
    infobulle."""
    mode = "local_laz"
    fichiers = _ligne_fichiers(mode, n, n)
    if lus == 0:
        attente = lignes_attendues(mode)
        return Apercu("ok", _titre(mode), infobulle=dossier, fait=_compte(n, "nuage"), detail=_fin_du_chemin(dossier),
                      lignes=(fichiers, Ligne("attente", f"{attente[1].texte} : {PRET_A_LANCER}"),
                              Ligne("attente", f"{attente[2].texte} : {PRET_A_LANCER}")))
    systeme = _ligne_systeme(crs, refus[0] if refus else "", "; ".join(avertissements), True)
    if hors_km and a_reunir:
        texte = f"{_compte(hors_km, 'nuage')} à découper et {_milliers(a_reunir)} à réunir en dalles de 1 km"
    elif hors_km:
        texte = (f"{_compte(hors_km, 'nuage')} ser{'ont' if hors_km > 1 else 'a'} découpé{'s' if hors_km > 1 else ''} "
                 "en dalles de 1 km")
    elif a_reunir:
        texte = f"{_compte(a_reunir, 'nuage')} seront réunis en dalles de 1 km"
    else:
        texte = "Chaque nuage tient dans un carré de 1 km"
    if recouvrements:
        decoupage = Ligne("warn", f"{texte} · {_milliers(recouvrements)} se recouvrent", annonce)
    else:
        decoupage = Ligne("ok", texte, annonce)
    apercu = _dossier(mode, (_ligne_fichiers(mode, n, lus), systeme, decoupage), lus, bornes, dossier)
    if apercu.etat == "ok" and (hors_km or a_reunir) and dalles_max:
        apercu = replace(apercu, fait=f"{apercu.fait} · au plus {_compte(dalles_max, 'dalle')}")
    return apercu


def _metres(pas: float) -> str:
    return f"{round(pas, 3):g}".replace(".", ",")


# ------------------------------------------------------------------------------- lecture (disque)
def _non() -> bool:
    return False


def _pipeline(nom: str):
    """Un module de ``pipeline`` en import différé (GDAL, PDAL), dans QGIS comme sous pytest."""
    import importlib
    try:
        return importlib.import_module(f"...pipeline.{nom}", __package__)
    except (ImportError, ValueError):
        return importlib.import_module(f"pipeline.{nom}")


def lire(mode: str, texte: str, plugin_root: Path, *, couche: str = "", cancel: Callable[[], bool] = _non,
         progression: Optional[Callable[[int, int], None]] = None) -> Apercu:
    """L'aperçu de la source ``texte`` du point de départ ``mode``. Touche le disque (et la grille, GDAL, PDAL) :
    à appeler hors du fil de l'interface. Ne lève jamais."""
    texte = (texte or "").strip()
    if not texte:
        return apercu_vide(mode)
    try:
        if mode == "ign_laz":
            return _lire_zone(texte, plugin_root, couche, cancel)
        return _lire_dossier(mode, texte, cancel, progression or (lambda _i, _n: None))
    except Exception:  # noqa: BLE001 — un aperçu ne doit jamais faire tomber l'écran
        import logging
        logging.getLogger(__name__).exception("Aperçu de la source impossible (%s)", mode)
        if mode == "ign_laz":
            return erreur_zone("illisible", voie_de(texte), texte)
        return erreur_dossier(mode, "aucun")


def _lire_zone(texte: str, plugin_root: Path, couche: str, cancel: Callable[[], bool]) -> Apercu:
    chemin = normalize_vector_input(Path(texte))
    voie = voie_de(texte)
    if not chemin.is_file():
        return erreur_zone("introuvable", voie, texte)
    if chemin.suffix.lower() not in mode_info("ign_laz").valid_exts:
        return erreur_zone("type", voie, texte)
    if chemin.suffix.lower() == ".txt":
        urls = urls_de_la_liste(chemin.read_text(encoding="utf-8", errors="replace"))
        return apercu_dalles([PurePosixPath(urlparse(u).path).name for u in urls], voie, texte, couche)
    # Le croisement zone ↔ grille du traitement lui-même (index .qix), écrit dans un fichier jetable.
    grille = _pipeline("ign.quadrillage_paths").assurer_quadrillage(Path(plugin_root))
    if not grille.exists():
        return erreur_zone("grille", voie, texte)
    with tempfile.TemporaryDirectory() as tmp:
        sortie = Path(tmp) / "dalles.txt"
        try:
            n = _pipeline("ign.tile_resolver").resolve_tiles_from_polygon(chemin, sortie, quadrillage_path=grille,
                                                                         cancel=cancel)
        except Exception:  # noqa: BLE001 — fichier sans géométrie, illisible par GDAL…
            return erreur_zone("illisible", voie, texte)
        lignes = sortie.read_text(encoding="utf-8").splitlines() if n and sortie.is_file() else []
    return apercu_dalles([ligne.split(",", 1)[0] for ligne in lignes if ligne.strip()], voie, texte, couche)


def _lire_dossier(mode: str, texte: str, cancel: Callable[[], bool], progression: Callable[[int, int], None]) -> Apercu:
    dossier = Path(texte)
    if not dossier.is_dir():
        return erreur_dossier(mode, "introuvable")
    exts = EXTENSIONS[mode]
    if mode == "local_laz":
        chemins: List[Path] = sorted(p for p in dossier.iterdir()
                                     if p.is_file() and p.suffix.lower().lstrip(".") in exts)
    else:                                     # le même listage que le traitement (.vrt de ses dalles ignoré)
        chemins = _pipeline("ingest_plan").fichiers_raster(dossier, exts)
    if not chemins:
        return erreur_dossier(mode, "aucun")
    n = len(chemins)
    progression(0, n)

    def lus_un_a_un(lire_un):
        out = []
        for i, p in enumerate(chemins):
            if cancel():
                break
            out.append(lire_un(p))
            progression(i + 1, n)
        return [x for x in out if x is not None]

    if mode == "local_laz":
        laz_crs = _pipeline("laz_crs")
        infos = lus_un_a_un(lambda p: laz_crs.lire_laz(p, cancel=cancel))
        a = laz_crs.analyser(infos)
        md = _pipeline("mise_en_dalles")
        plan = md.planifier(infos)
        return apercu_nuages(texte, n, a.lus, laz_crs.crs_court(a.crs), refus=a.refus,
                             avertissements=a.avertissements, hors_km=len(plan.a_decouper),
                             bornes=[i.bornes for i in infos if i.bornes], a_reunir=plan.nuages_a_reunir,
                             dalles_max=plan.dalles_max, recouvrements=md.nuages_en_recouvrement(plan),
                             annonce=" ".join(t for t in (md.annonce(plan), md.phrase_recouvrements(plan)) if t))

    ip, TileSpec = _pipeline("ingest_plan"), _pipeline("tilespec").TileSpec
    # Comme à l'étape 4 : un raster sans système dans ses métadonnées est lu en Lambert-93, et on le dit.
    specs = lus_un_a_un(lambda p: TileSpec.from_raster(p, declared_crs=ip.CRS_PAR_DEFAUT))
    if not specs:
        return apercu_rasters(mode, texte, n, 0)
    try:
        plan = ip.plan_from_specs(specs)
    except ip.IngestValidationError as e:
        return apercu_rasters(mode, texte, n, len(specs), refus=str(e))
    return apercu_rasters(mode, texte, n, len(specs), ip._short_crs(plan.crs), verifie=plan.crs_verified,
                          sans_crs=sum(1 for t in plan.tiles if t.crs is None), resolutions=plan.resolutions,
                          bornes=[t.bounds for t in plan.tiles], en_dalles=mention_dalles(mode, plan.tiles))
