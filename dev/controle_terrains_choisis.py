#!/usr/bin/env python3
"""Contrôle hors écran des terrains choisis dans le panneau « Coupe » (2026-12-23) : la même butte, rangée de huit façons.

À lancer avec le Python de QGIS, **sous les deux QGIS** :

    C:/OSGeo4W/bin/python-qgis.bat dev/controle_terrains_choisis.py --sortie <dossier>
    "C:/Program Files/QGIS 4.0.3/bin/python-qgis.bat" dev/controle_terrains_choisis.py --sortie <dossier>

Un cône de 2 m de haut et 20 m de large sur un versant de 10 % est écrit en pixels carrés, en pixels rectangulaires,
en image tournée, rangé du sud au nord, en centimètres, en pieds d'altitude : les mesures doivent être les mêmes.
Écrit dans un système dont l'unité n'est pas un vrai mètre (Web Mercator, pieds), il doit être refusé, avec sa raison.

Sortie : ``controles.txt`` (``RESULTAT : OK`` ou ``ECHEC``) et ``verdicts.json``. Rien n'est écrit hors de ``--sortie``.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rendu_hors_ecran as rhe  # noqa: E402

X0, Y1, COTE = 600000.0, 6800200.0, 100.0
CX, CY, HAUT, RAYON = X0 + 50, Y1 - 50, 2.0, 10.0


def _butte(x, y):
    import numpy as np

    return 80 + 0.1 * (x - X0) + np.clip(HAUT * (1 - np.hypot(x - CX, y - CY) / RAYON), 0, None)


def _ecrire(chemin: Path, gt, colonnes: int, lignes: int, epsg: int = 2154, valeur=_butte, echelle=None, decalage=None,
            unite: str = "", entier: bool = False) -> str:
    import numpy as np
    from osgeo import gdal, osr

    c, lig = np.meshgrid(np.arange(colonnes) + 0.5, np.arange(lignes) + 0.5)
    z = valeur(gt[0] + c * gt[1] + lig * gt[2], gt[3] + c * gt[4] + lig * gt[5])
    z = (z - (decalage or 0)) / (echelle or 1)
    ds = gdal.GetDriverByName("GTiff").Create(str(chemin), colonnes, lignes, 1, gdal.GDT_Int32 if entier else gdal.GDT_Float64)
    ds.SetGeoTransform(gt)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(epsg)
    ds.SetProjection(srs.ExportToWkt())
    bande = ds.GetRasterBand(1)
    bande.WriteArray(np.round(z).astype("int32") if entier else z)
    bande.SetNoDataValue(-9999)
    if echelle is not None:
        bande.SetScale(echelle)
        bande.SetOffset(decalage)
    if unite:
        bande.SetUnitType(unite)
    ds = None
    return str(chemin)


def fabriquer(racine: Path) -> dict:
    """``{nom: chemin}`` des terrains qui doivent donner les mêmes mesures."""
    a = math.radians(30)
    tourne = (X0 + 10, 0.5 * math.cos(a), 0.5 * math.sin(a), Y1 - 45, 0.5 * math.sin(a), -0.5 * math.cos(a))
    return {
        "pixels carrés": _ecrire(racine / "carre.tif", (X0, 0.5, 0, Y1, 0, -0.5), 200, 200),
        "pixels rectangulaires": _ecrire(racine / "rectangle.tif", (X0, 0.5, 0, Y1, 0, -1.0), 200, 100),
        "image tournée": _ecrire(racine / "tourne.tif", tourne, 200, 200),
        "rangé du sud au nord": _ecrire(racine / "sud.tif", (X0, 0.5, 0, Y1 - COTE, 0, 0.5), 200, 200),
        "en centimètres, avec un décalage": _ecrire(racine / "cm.tif", (X0, 0.5, 0, Y1, 0, -0.5), 200, 200, echelle=0.01, decalage=50.0, entier=True),
        "rectangulaires, en centimètres": _ecrire(racine / "rect_cm.tif", (X0, 0.5, 0, Y1, 0, -1.0), 200, 100, echelle=0.01, decalage=50.0, entier=True),
        "altitudes en pieds": _ecrire(racine / "pieds.tif", (X0, 0.5, 0, Y1, 0, -0.5), 200, 200, valeur=lambda x, y: _butte(x, y) / 0.3048, unite="ft"),
    }


def controler(racine: Path, log) -> list:
    from archeo.src.ui import coupe_dock as cd
    from qgis.core import QgsCoordinateReferenceSystem, QgsProject, QgsRasterLayer
    from qgis.PyQt.QtWidgets import QApplication

    projet = QgsProject.instance()
    projet.clear()
    l93 = QgsCoordinateReferenceSystem("EPSG:2154")
    projet.setCrs(l93)
    verdicts: list = []

    def verdict(nom: str, ok: bool, detail: str = "") -> None:
        verdicts.append({"controle": nom, "ok": bool(ok), "detail": str(detail)[:300]})
        log(("ok   " if ok else "ECHEC"), nom, "|", detail)

    couches = {nom: QgsRasterLayer(chemin, nom) for nom, chemin in fabriquer(racine).items()}
    projet.addMapLayers(list(couches.values()))
    panneau = cd.CoupePanel(projet, None)
    panneau.resize(1280, 330)
    panneau.show()
    QApplication.processEvents()
    from archeo.src.app.services import coupe_mesures as cm
    from archeo.src.app.services import coupe_releve as cr

    for nom, couche in couches.items():
        panneau._terrain_choisi(cd.CLE_COUCHE + couche.id())
        panneau.montrer_trait([(CX - 25, CY), (CX + 25, CY)], l93)
        p = panneau._dessin.profil()
        if p is None or not p.mesure:
            verdict(f"{nom} : le terrain se lit", False, panneau._etat.texte())
            continue
        p = cr.avec_pieds(p, 15.0, 35.0, 0.5)
        m, sommet = cm.mesures_auto(p), p.altitude_a(25.0)
        ok = (m is not None and abs(m.hauteur - HAUT) < 0.12 and abs(p.longueur - 50) < 1e-6 and abs(m.pente_gauche_pct - 20) < 1.5
              and abs(m.largeur_mi_hauteur - RAYON) < 0.6 and abs(sommet - (80 + 5 + HAUT)) < 0.15)
        verdict(f"{nom} : 2 m de haut, 10 m à mi-hauteur, flancs à 20 %, sommet à 87 m", ok,
                f"{m.hauteur} m, {m.largeur_mi_hauteur} m, {m.pente_gauche_pct} %, sommet {sommet:.2f} m" if m else "pas de mesure")

    # Les systèmes où « un mètre » n'en est pas un.
    def ailleurs(nom: str, epsg: int, x: float, y: float):
        chemin = _ecrire(racine / f"epsg{epsg}.tif", (x, 1, 0, y, 0, -1), 100, 100, epsg, valeur=lambda a, b: 80 + 0 * a)
        couche = QgsRasterLayer(chemin, nom)
        projet.addMapLayer(couche)
        return couche

    refus = {ailleurs("terrain Web Mercator", 3857, 260000, 6250000), ailleurs("terrain en pieds", 2263, 980000, 200000),
             ailleurs("terrain en degrés", 4326, 2, 48)}
    acceptes = {ailleurs("terrain UTM", 32631, 450000, 5400000), ailleurs("terrain CC49", 3949, 1650000, 8190000)}
    panneau._remplir_le_menu_terrain()
    actions = {a.text(): a.isEnabled() for a in panneau._menu_terrain.actions()}
    for couche in sorted(refus, key=lambda c: c.name()):
        vues = [(t, e) for t, e in actions.items() if couche.name() in t]
        verdict(f"{couche.name()} : grisé dans le menu, avec sa raison", len(vues) == 1 and not vues[0][1] and "mètre" in vues[0][0], str(vues))
        panneau._terrain_choisi(cd.CLE_COUCHE + couche.id())
        verdict(f"{couche.name()} : jamais lu", all(t.cle != cd.CLE_COUCHE + couche.id() for t in panneau._terrains()))
    for couche in sorted(acceptes, key=lambda c: c.name()):
        verdict(f"{couche.name()} : proposé", any(couche.name() in t and e for t, e in actions.items()), "")
    panneau.close()
    return verdicts


def main() -> int:
    analyse = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    analyse.add_argument("--sortie", required=True, help="dossier où fabriquer les terrains et écrire les verdicts")
    racine = Path(analyse.parse_args().sortie).resolve()
    racine.mkdir(parents=True, exist_ok=True)
    journal = (racine / "controles.txt").open("w", encoding="utf-8")

    def log(*morceaux) -> None:
        journal.write(" ".join(str(m) for m in morceaux) + "\n")
        journal.flush()

    app = rhe._app(1)
    try:
        from qgis.core import Qgis

        log("QGIS", Qgis.QGIS_VERSION)
        verdicts = controler(racine, log)
    except Exception:  # noqa: BLE001 — le contrôle rend toujours un verdict
        import traceback

        log(traceback.format_exc())
        verdicts = [{"controle": "le script va au bout", "ok": False, "detail": "exception, voir controles.txt"}]
    (racine / "verdicts.json").write_text(json.dumps(verdicts, ensure_ascii=False, indent=1), encoding="utf-8")
    ko = [v for v in verdicts if not v["ok"]]
    log(f"{len(verdicts) - len(ko)} contrôles sur {len(verdicts)} réussis")
    log("RESULTAT :", "OK" if not ko else "ECHEC")
    journal.close()
    del app
    return 1 if ko else 0


if __name__ == "__main__":
    sys.exit(main())
