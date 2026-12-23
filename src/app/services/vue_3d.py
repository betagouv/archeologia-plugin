"""« Voir le relief en 3D » : ce qui se décide sans QGIS (2026-12-12).

La vue 3D est celle de QGIS ; l'extension ne fait que l'ouvrir autour d'une détection, avec le modèle de
terrain du traitement comme relief. Elle ne s'offre que là où QGIS sait régler le terrain d'une vue sans
toucher à celui du projet (3.42 et suivantes) ; avant, la vue s'ouvre à la main (menu Vue).
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Optional, Tuple

VERSION_MINIMALE = 34200          # Qgs3DMapSettings.setTerrainSettings
EXAGERATION = 2.0                 # hauteurs doublées : un relief de quelques décimètres se voit, sans caricature
COTE_MINIMAL_M = 400.0            # la scène : un carré autour de la détection, léger à charger
COULEUR_DES_PIEDS = "#1e88d2"       # la ligne de cote, sur la carte et sur le relief
MAILLAGE_TERRAIN = 256            # points par tuile du terrain : à 16 (défaut de QGIS), une structure de 30 m disparaît
JUPE_M = 0.5                      # jupes des tuiles : assez pour fermer les joints, sans mur autour de la scène
PRODUITS_QUALITE = ("DENSITE", "COUVERTURE")

SANS_MNT = ("Ajoutez d'abord les couches de ce traitement au projet, modèle de terrain compris : "
            "la vue 3D prend sa forme.")
SANS_DETECTION = "Sélectionnez d'abord une détection : la vue 3D s'ouvre autour d'elle."
SANS_TRAIT = "Tracez d'abord un trait : la vue 3D s'ouvre autour de lui."
SANS_OBJET = "Sélectionnez d'abord un objet : la vue 3D s'ouvre autour de lui."
SANS_QUALITE = "Ni Densité ni Couverture de ce traitement dans le projet : rien à draper sur le relief."
ECHEC = ("La vue 3D n'a pas pu s'ouvrir. Essayez par le menu Vue ▸ Vues cartographiques 3D : si elle reste "
         "noire, la carte graphique de ce poste ne la permet pas.")


def disponible(version_qgis: int) -> bool:
    return version_qgis >= VERSION_MINIMALE


def produit_de(source: str, dossier) -> Optional[str]:
    """Le produit (« MNT », « DENSITE », « SVF »…) d'une couche raster du traitement ``dossier``, d'après son
    chemin ``<dossier>/livrable/indices/<PRODUIT><réglages>/tif/…`` ; ``None`` pour toute autre couche."""
    try:
        rel = Path(str(source).split("|")[0]).resolve().relative_to(Path(dossier).resolve() / "livrable" / "indices")
    except (ValueError, OSError):
        return None
    return rel.parts[0].split("_")[0].upper() if len(rel.parts) > 1 else None


def est_zones_mal_couvertes(source: str, dossier) -> bool:
    """La couche « Zones mal couvertes » du traitement ``dossier`` (``livrable/indices/COUVERTURE/``)."""
    from .resultats_connus import QA_COUVERTURE

    try:
        return Path(str(source).split("|")[0]).resolve() == (Path(dossier) / "livrable" / QA_COUVERTURE).resolve()
    except OSError:
        return False


def cote_de_scene(largeur: float, hauteur: float) -> float:
    """Côté du carré montré : quatre fois la détection, 400 m au moins."""
    return max(4 * max(largeur, hauteur), COTE_MINIMAL_M)


NOM_DE_VUE = "Relief 3D — ArcheologIA"     # une seule vue, qui suit la détection montrée par le panneau Coupe
TAILLE_FENETRE = (1000, 760)               # la fenêtre à l'ouverture (demande de l'utilisateur, 2026-12-16)
PART_ECRAN = 0.9                           # jamais plus que cette part de l'écran


def taille_de_fenetre(largeur: int, hauteur: int, ecran_l: int, ecran_h: int):
    """Taille à donner à la fenêtre de la vue qui vient de s'ouvrir, ou ``None`` si elle est déjà assez
    grande. On n'agrandit que ce qui est trop petit, sans dépasser l'écran : une fenêtre que QGIS a
    rouverte plus grande reste comme elle est."""
    cible_l = min(TAILLE_FENETRE[0], int(ecran_l * PART_ECRAN))
    cible_h = min(TAILLE_FENETRE[1], int(ecran_h * PART_ECRAN))
    if largeur >= cible_l and hauteur >= cible_h:
        return None
    return max(largeur, cible_l), max(hauteur, cible_h)

#: Ce qui est posé sur le relief : clé, libellé du panneau.
HABILLAGES = (("couches", "Couches affichées"), ("ombre", "Relief ombré"), ("qualite", "Qualité du sol"))
EXAGERATIONS = (1, 10)            # bornes du curseur « Hauteurs × »
AZIMUT = 315                      # soleil au nord-ouest, la convention des cartes
HAUTEUR_SOLEIL = 35.0


_SEIZE_DIRECTIONS = ("nord", "nord-nord-est", "nord-est", "est-nord-est", "est", "est-sud-est", "sud-est",
                     "sud-sud-est", "sud", "sud-sud-ouest", "sud-ouest", "ouest-sud-ouest", "ouest",
                     "ouest-nord-ouest", "nord-ouest", "nord-nord-ouest")
OUVRIR = "Voir le relief en 3D"
RECADRER = "Recadrer la vue 3D"            # le même bouton, vue ouverte
AIDE_OUVRIR = ("Ouvre une vue 3D de QGIS autour de ce que montre la coupe, sur le même modèle de terrain ; "
               "elle suit ensuite le panneau. Le terrain de votre projet n'est pas modifié.")
AIDE_RECADRER = "Remet au centre ce que montre la coupe, vue de trois quarts, nord en haut."
INCLINAISON, CAP = 40.0, 0.0               # le point de vue de départ, et celui de « Recadrer »


INCLINAISONS = (0.0, 80.0)                 # de la verticale (0) à presque rasant
PAS_DE_CAP, PAS_D_INCLINAISON = 30.0, 10.0  # un clic, une touche
APPROCHER, DISTANCE_MINIMALE_M = 0.8, 5.0


def pose(distance: float, inclinaison: float, cap: float, geste: str) -> tuple:
    """Le point de vue ``(distance, inclinaison, cap)`` après un geste du panneau, la caméra visant toujours
    la détection : ``gauche`` / ``droite`` (cap ± 30°), ``haut`` / ``bas`` (inclinaison ∓ 10°, bornée),
    ``pres`` / ``loin`` (distance × 0,8 ou ÷ 0,8, 5 m au moins), ``dessus`` (à la verticale, nord en haut)."""
    if geste in ("gauche", "droite"):
        cap = (cap + (PAS_DE_CAP if geste == "gauche" else -PAS_DE_CAP)) % 360
    elif geste in ("haut", "bas"):
        inclinaison = borne(inclinaison + (-PAS_D_INCLINAISON if geste == "haut" else PAS_D_INCLINAISON), INCLINAISONS)
    elif geste in ("pres", "loin"):
        distance = max(distance * (APPROCHER if geste == "pres" else 1 / APPROCHER), DISTANCE_MINIMALE_M)
    elif geste == "dessus":
        inclinaison, cap = 0.0, 0.0
    return distance, inclinaison, cap


# -- La souris dans la vue 3D : la navigation de la démonstration de l'étude (D:/brouillons/etude_3d/page), que
#    l'utilisateur a demandé de reprendre le 2026-12-16 — glisser : tourner autour du point visé ; molette :
#    approcher ; clic droit glissé : déplacer.
DEGRES_PAR_PIXEL = 0.3
INCLINAISON_SOURIS = (0.0, 88.0)           # jamais sous l'horizon (la démonstration : π/2 − 0,03)
PAS_DE_MOLETTE = 0.9                       # un cran de molette : distance × 0,9
CHAMP_DE_VUE = 45.0                        # degrés, celui de la caméra de QGIS
AIDE_SOURIS = ("Dans la vue 3D : glisser tourne autour de la détection, la molette approche, le clic droit glissé "
               "déplace la vue. Décochée : les commandes de souris de QGIS.")


def orbite(inclinaison: float, cap: float, dx: float, dy: float) -> Tuple[float, float]:
    """``(inclinaison, cap)`` après un glisser de ``(dx, dy)`` pixels : la vue tourne autour du point visé."""
    return borne(inclinaison - dy * DEGRES_PAR_PIXEL, INCLINAISON_SOURIS), (cap - dx * DEGRES_PAR_PIXEL) % 360


def glisse(x: float, y: float, distance: float, cap: float, dx: float, dy: float, hauteur_px: float) -> Tuple[float, float]:
    """Le point visé ``(x, y)`` après un clic droit glissé : le relief suit la souris (un pixel d'écran vaut
    la même longueur au sol quelle que soit la distance)."""
    pas = 2 * distance * math.tan(math.radians(CHAMP_DE_VUE) / 2) / max(hauteur_px, 1.0)
    h = math.radians(cap)
    devant, droite = (-math.sin(h), math.cos(h)), (math.cos(h), math.sin(h))
    return (x - droite[0] * dx * pas + devant[0] * dy * pas, y - droite[1] * dx * pas + devant[1] * dy * pas)


def molette(distance: float, crans: float) -> float:
    return max(distance * PAS_DE_MOLETTE ** crans, DISTANCE_MINIMALE_M)


#: Les commandes de caméra de la barre : geste, libellé du bouton, touche (panneau ayant la main), infobulle.
COMMANDES_CAMERA = (
    ("gauche", "↺", "Left", "Tourne autour de la détection, vers la gauche (touche ←)"),
    ("droite", "↻", "Right", "Tourne autour de la détection, vers la droite (touche →)"),
    ("haut", "▲", "Up", "Redresse la vue vers la verticale (touche ↑)"),
    ("bas", "▼", "Down", "Couche la vue vers l'horizon (touche ↓)"),
    ("loin", "−", "-", "Éloigne la vue de la détection (touche −)"),
    ("pres", "+", "+", "Approche la vue de la détection (touche +)"),
    ("dessus", "Dessus", "0", "Vue à la verticale, nord en haut (touche 0)"),
)


def direction(azimut: float) -> str:
    """« sud-est » : la direction d'un azimut en degrés depuis le nord, parmi seize (comme la coupe écrit
    « nord », « sud-ouest » en toutes lettres plutôt qu'un angle)."""
    return _SEIZE_DIRECTIONS[int(round((float(azimut) % 360) / 22.5)) % 16]


def borne(valeur: float, bornes=EXAGERATIONS) -> float:
    return float(min(max(valeur, bornes[0]), bornes[1]))


CLE_COUCHE = "couche:"            # habillage « une image calculée du traitement » : préfixe + identifiant de couche


def habillages(couches) -> list:
    """Ce que la liste du panneau propose : les trois habillages fixes, puis chaque image calculée du
    traitement présente dans le projet — ``couches`` : (identifiant de couche, nom), dans l'ordre de l'arbre."""
    return list(HABILLAGES) + [(CLE_COUCHE + str(ident), nom) for ident, nom in couches]


def couche_de(cle: str) -> Optional[str]:
    """L'identifiant de couche d'un habillage « image calculée » ; ``None`` pour un habillage fixe."""
    return cle[len(CLE_COUCHE):] if str(cle).startswith(CLE_COUCHE) else None


def habillage_possible(cle: str, produits, couches=()) -> bool:
    """« Qualité du sol » demande la Densité ou la Couverture du traitement dans le projet ; une image
    calculée doit encore s'y trouver (``couches`` : les identifiants proposés)."""
    ident = couche_de(cle)
    if ident is not None:
        return ident in couches
    return cle != "qualite" or any(p in produits for p in PRODUITS_QUALITE)
