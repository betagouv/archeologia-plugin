#!/usr/bin/env python3
"""Contrôle hors écran de la coupe ouverte (2026-12-19) : le panneau « Coupe » sur un traitement synthétique.

À lancer avec le Python de QGIS, **sous les deux QGIS** (les largeurs de texte diffèrent) :

    C:/OSGeo4W/bin/python-qgis.bat dev/controle_coupe_ouverte.py --sortie <dossier>
    "C:/Program Files/QGIS 4.0.3/bin/python-qgis.bat" dev/controle_coupe_ouverte.py --sortie <dossier>

Le script fabrique dans ``--sortie`` un dossier de traitement (un versant portant six buttes et un talus, sa
densité, ses détections), des couches « de l'archéologue » (points en degrés, ligne, polygone hors traitement)
et une couche d'altitude sans traitement, puis joue chaque fonction du panneau : mesures automatiques, bande,
échelle, volume, carte sous la coupe, comparaison, profil type, coupe gardée, planches, exports, coupes
empilées et profil en long, parcours, couches de l'utilisateur, trait tracé, terrain choisi.

Sortie : ``verdicts.json`` (un verdict par contrôle), ``controles.txt`` (``RESULTAT : OK`` ou ``ECHEC``) et
des captures PNG à regarder. Rien n'est écrit hors de ``--sortie``.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rendu_hors_ecran as rhe  # noqa: E402

X0, Y1, RES, COTE = 600000.0, 6800200.0, 0.5, 200.0     # coin nord-ouest, pas, côté du terrain synthétique
BUTTES = [(100, 100, 1.0, 4.0), (40, 160, 0.6, 3.0), (160, 160, 0.5, 3.0), (40, 100, 0.7, 3.5), (160, 100, 0.4, 3.0),
          (100, 160, 0.8, 3.5)]                           # x, y (m depuis le coin sud-ouest), hauteur, écart-type


def _ecrire_tif(chemin: Path, z, x0: float, y1: float, res: float, epsg: int = 2154) -> None:
    from osgeo import gdal, osr

    chemin.parent.mkdir(parents=True, exist_ok=True)
    ds = gdal.GetDriverByName("GTiff").Create(str(chemin), z.shape[1], z.shape[0], 1, gdal.GDT_Float32)
    ds.SetGeoTransform((x0, res, 0, y1, 0, -res))
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(epsg)
    ds.SetProjection(srs.ExportToWkt())
    ds.GetRasterBand(1).WriteArray(z)
    ds.GetRasterBand(1).SetNoDataValue(-9999.0)
    ds = None


def _ecrire_gpkg(chemin: Path, table: str, objets: list) -> None:
    """``objets`` : (géométrie shapely, {champ: valeur})."""
    from osgeo import ogr, osr

    chemin.parent.mkdir(parents=True, exist_ok=True)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(2154)
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(str(chemin))
    couche = ds.CreateLayer(table, srs, ogr.wkbPolygon)
    for nom, sorte in (("fiabilite", ogr.OFTString), ("confidence", ogr.OFTReal), ("validation", ogr.OFTString)):
        couche.CreateField(ogr.FieldDefn(nom, sorte))
    for geometrie, valeurs in objets:
        f = ogr.Feature(couche.GetLayerDefn())
        f.SetGeometry(ogr.CreateGeometryFromWkb(geometrie.wkb))
        for nom, valeur in valeurs.items():
            if valeur is not None:
                f.SetField(nom, valeur)
        couche.CreateFeature(f)
    ds = None


def fabriquer(racine: Path) -> Path:
    """Le dossier de traitement synthétique ; rend son chemin."""
    import numpy as np
    from osgeo import gdal
    from shapely.geometry import LineString, Point

    sortie = racine / "traitement_synthetique"
    if sortie.exists():
        shutil.rmtree(sortie)
    n = int(COTE / RES)
    X, Y = np.meshgrid((np.arange(n) + 0.5) * RES, COTE - (np.arange(n) + 0.5) * RES)
    z = 50.0 + 0.05 * X
    for x, y, h, s in BUTTES:
        z += h * np.exp(-((X - x) ** 2 + (Y - y) ** 2) / (2 * s ** 2))
    z += 0.5 * np.exp(-((Y - 40.0) ** 2) / (2 * 1.5 ** 2)) * ((X > 20) & (X < 180))
    # Un talus variable, le long de y = 130 : de 20 cm à l'ouest à 80 cm à l'est, effacé entre x = 90 et 110.
    hauteur = (0.2 + 0.6 * (X - 20.0) / 160.0) * ((X > 20) & (X < 180)) * ~((X > 90) & (X < 110))
    z += hauteur * np.exp(-((Y - 130.0) ** 2) / (2 * 1.5 ** 2))
    mnt = sortie / "livrable" / "indices" / "MNT" / "tif"
    _ecrire_tif(mnt / "dalle_MNT.tif", z.astype("float32"), X0, Y1, RES)
    gdal.BuildVRT(str(mnt / "index_MNT.vrt"), [str(mnt / "dalle_MNT.tif")])
    alea = np.random.default_rng(3)
    densite = alea.integers(3, 12, (int(COTE), int(COTE))).astype("float32")
    densite[95:105, 108:114] = 0                          # un trou dans le sol, à l'est de la grande butte
    dens = sortie / "livrable" / "indices" / "DENSITE" / "tif"
    _ecrire_tif(dens / "dalle_densite.tif", densite, X0, Y1, 1.0)
    gdal.BuildVRT(str(dens / "index_DENSITE.vrt"), [str(dens / "dalle_densite.tif")])
    # Une image : sa valeur croît vers l'est (contrôle du sens de la carte sous la coupe).
    _ecrire_tif(sortie / "livrable" / "indices" / "SVF" / "tif" / "dalle_SVF.tif", (X / COTE * 255).astype("float32"), X0, Y1, RES)
    fiab = ("Probable", "Douteux", "Douteux", "Possible", "Douteux", "Probable")      # écrits comme par un vrai traitement
    conf = (0.8, 0.22, 0.12, 0.45, 0.18, 0.7)
    _ecrire_gpkg(sortie / "livrable" / "detections" / "tumulus" / "tumulus.gpkg", "tumulus",
                 [(Point(X0 + x, Y1 - COTE + y).buffer(2.5 * s), {"fiabilite": fiab[i], "confidence": conf[i],
                                                                "validation": "oui" if i != 2 else None})
                  for i, (x, y, _h, s) in enumerate(BUTTES)])
    talus = LineString([(X0 + 30, Y1 - COTE + 40), (X0 + 170, Y1 - COTE + 40)]).buffer(3.0, cap_style=2)
    variable = LineString([(X0 + 30, Y1 - COTE + 130), (X0 + 170, Y1 - COTE + 130)]).buffer(3.0, cap_style=2)
    _ecrire_gpkg(sortie / "livrable" / "detections" / "talus_fosses" / "talus.gpkg", "talus",
                 [(talus, {"fiabilite": "Probable", "confidence": 0.6, "validation": None}),
                  (variable, {"fiabilite": "Possible", "confidence": 0.4, "validation": None})])
    (sortie / "livrable" / "traitement.json").write_text(json.dumps({"crs": "EPSG:2154", "arborescence": 3}), encoding="utf-8")
    # Une couche d'altitude sans traitement, 100 km plus à l'est : un plan et une butte.
    Xa, Ya = np.meshgrid((np.arange(200) + 0.5) * 1.0, 200.0 - (np.arange(200) + 0.5) * 1.0)
    autre = 120.0 + 0.02 * Ya + 1.5 * np.exp(-((Xa - 100) ** 2 + (Ya - 100) ** 2) / (2 * 6.0 ** 2))
    _ecrire_tif(racine / "altitude_sans_traitement.tif", autre.astype("float32"), 700000.0, 6800200.0, 1.0)
    return sortie


def visite(racine: Path, log) -> Path:
    """Un projet QGIS de démonstration, prêt à ouvrir : le traitement synthétique, trois couches « de
    l'archéologue » (points en degrés, ligne, polygone hors traitement) et une couche d'altitude sans
    traitement. Rend le chemin du projet."""
    from qgis.core import (
        QgsCoordinateReferenceSystem,
        QgsCoordinateTransform,
        QgsFeature,
        QgsFillSymbol,
        QgsGeometry,
        QgsHillshadeRenderer,
        QgsPointXY,
        QgsProject,
        QgsRasterLayer,
        QgsRectangle,
        QgsReferencedRectangle,
        QgsSingleSymbolRenderer,
        QgsVectorFileWriter,
        QgsVectorLayer,
    )

    sortie = fabriquer(racine)
    projet = QgsProject.instance()
    projet.clear()
    l93 = QgsCoordinateReferenceSystem("EPSG:2154")
    projet.setCrs(l93)
    liv = sortie / "livrable"

    def fichier(memoire, nom: str):
        """Écrit une couche temporaire dans ``vos_couches.gpkg`` et rend la couche du fichier."""
        chemin = racine / "vos_couches.gpkg"
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName, options.layerName = "GPKG", nom
        if chemin.is_file():
            options.actionOnExistingFile = QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer
        QgsVectorFileWriter.writeAsVectorFormatV3(memoire, str(chemin), projet.transformContext(), options)
        return QgsVectorLayer(f"{chemin}|layername={nom}", memoire.name(), "ogr")

    if (racine / "vos_couches.gpkg").is_file():
        (racine / "vos_couches.gpkg").unlink()
    vers_degres = QgsCoordinateTransform(l93, QgsCoordinateReferenceSystem("EPSG:4326"), projet)
    points = QgsVectorLayer("Point?crs=EPSG:4326&field=nom:string", "Sites connus (points)", "memory")
    for nom, x, y in (("grand tertre", 100, 100), ("tertre nord-ouest", 40, 160), ("point sans relief", 150, 70)):
        f = QgsFeature(points.fields())
        f.setGeometry(QgsGeometry.fromPointXY(vers_degres.transform(QgsPointXY(X0 + x, Y1 - COTE + y))))
        f["nom"] = nom
        points.dataProvider().addFeatures([f])
    lignes = QgsVectorLayer("LineString?crs=EPSG:2154&field=nom:string", "Relevé de talus (ligne)", "memory")
    f = QgsFeature(lignes.fields())
    f.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(X0 + 30, Y1 - COTE + 40), QgsPointXY(X0 + 170, Y1 - COTE + 40)]))
    f["nom"] = "talus sud"
    lignes.dataProvider().addFeatures([f])
    zones = QgsVectorLayer("Polygon?crs=EPSG:2154&field=nom:string", "Mes polygones (hors traitement)", "memory")
    f = QgsFeature(zones.fields())
    f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(700100.0, 6800100.0)).buffer(12.0, 16))
    f["nom"] = "butte du département"
    zones.dataProvider().addFeatures([f])

    altitude = QgsRasterLayer(str(racine / "altitude_sans_traitement.tif"), "MNT du département (sans traitement)")
    mnt = QgsRasterLayer(str(liv / "indices" / "MNT" / "tif" / "index_MNT.vrt"), "index_MNT")
    for relief in (mnt, altitude):
        relief.setRenderer(QgsHillshadeRenderer(relief.dataProvider(), 1, 315, 35))
    tumulus = QgsVectorLayer(f"{liv / 'detections' / 'tumulus' / 'tumulus.gpkg'}|layername=tumulus", "Tumulus", "ogr")
    talus = QgsVectorLayer(f"{liv / 'detections' / 'talus_fosses' / 'talus.gpkg'}|layername=talus", "Talus et fossés", "ogr")
    for couche, couleur in ((tumulus, "#d32f2f"), (talus, "#ef6c00"), (zones, "#1565c0")):
        couche.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
            {"style": "no", "outline_color": couleur, "outline_width": "0.7"})))
    couches = [fichier(points, "sites_connus"), fichier(lignes, "releve_de_talus"), tumulus, talus,
               fichier(zones, "mes_polygones"), mnt, altitude]
    couches[4].setRenderer(zones.renderer().clone())
    for couche in couches:
        log("visite :", couche.name(), "valide" if couche.isValid() else "INVALIDE")
        projet.addMapLayer(couche, False)
        projet.layerTreeRoot().addLayer(couche)
    projet.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(
        QgsRectangle(X0 - 20, Y1 - COTE - 20, X0 + COTE + 20, Y1 + 20), l93))
    chemin = racine / "visite_coupe.qgs"
    projet.write(str(chemin))
    return chemin


def controler(racine: Path, log) -> list:
    from archeo.src.app.services import comparaison as cmp_ctl
    from archeo.src.app.services import coupe_mesures as cm
    from archeo.src.app.services import coupe_releve as cr
    from archeo.src.app.services import coupe_sources as cs
    from archeo.src.ui import coupe_dock as cd
    from qgis.core import (
        QgsCoordinateReferenceSystem,
        QgsCoordinateTransform,
        QgsFeature,
        QgsGeometry,
        QgsPointXY,
        QgsProject,
        QgsRasterLayer,
        QgsVectorLayer,
    )
    from qgis.PyQt.QtWidgets import QApplication

    sortie = fabriquer(racine)
    projet = QgsProject.instance()
    projet.clear()
    l93 = QgsCoordinateReferenceSystem("EPSG:2154")
    projet.setCrs(l93)
    verdicts: list = []

    def verdict(nom: str, ok: bool, detail: str = "") -> None:
        verdicts.append({"controle": nom, "ok": bool(ok), "detail": str(detail)[:300]})
        log(("ok   " if ok else "ECHEC"), nom, "|", detail)

    def charger(couche):
        projet.addMapLayer(couche)
        return couche

    liv = sortie / "livrable"
    image = charger(QgsRasterLayer(str(liv / "indices" / "SVF" / "tif" / "dalle_SVF.tif"), "index_SVF"))
    mnt = charger(QgsRasterLayer(str(liv / "indices" / "MNT" / "tif" / "index_MNT.vrt"), "index_MNT"))
    projet.layerTreeRoot().findLayer(mnt.id()).setItemVisibilityChecked(False)       # l'image seule sous la coupe
    tumulus = charger(QgsVectorLayer(f"{liv / 'detections' / 'tumulus' / 'tumulus.gpkg'}|layername=tumulus", "Tumulus", "ogr"))
    talus = charger(QgsVectorLayer(f"{liv / 'detections' / 'talus_fosses' / 'talus.gpkg'}|layername=talus", "Talus et fossés", "ogr"))
    verdict("données synthétiques chargées", all(c.isValid() for c in (image, mnt, tumulus, talus)))

    panneau = cd.CoupePanel(projet, None)
    panneau.resize(1280, 330)
    panneau.show()
    QApplication.processEvents()

    def capture(nom: str) -> None:
        QApplication.processEvents()
        panneau.grab().save(str(racine / f"{nom}.png"))

    def etat() -> str:
        return panneau._etat.texte()

    def trois_marques(p) -> None:
        """Trois marques sur la coupe : les deux mi-hauteurs et le sommet."""
        p._dessin._poser_les_marques(cm.mesures_auto(p._dessin.profil()).marques())

    fids = sorted(f.id() for f in tumulus.getFeatures())
    # ── rien de sélectionné : le bouton sous le message ─────────────────────────────────────────────
    panneau.montrer_entite(tumulus, fids[0])        # la couche des tumulus, puis plus rien de sélectionné
    tumulus.removeSelection()
    panneau._actualiser()
    premiere = panneau._dessin._bouton_premiere
    verdict("rien de sélectionné : « Montrer la première coupe » sous le message",
            premiere.isVisible() and panneau._dessin.rect().contains(premiere.geometry()))
    capture("00_rien_de_selectionne")
    panneau.resize(780, 330)
    capture("00_rien_de_selectionne_etroit")
    panneau.resize(1280, 330)
    premiere.click()
    verdict("un clic montre la première coupe, le bouton disparaît",
            panneau._dessin.profil() is not None and panneau._fid is not None and not premiere.isVisible(), f"objet {panneau._fid}")
    panneau._passer.setChecked(True)
    panneau._suivante.click()
    panneau._suivante.click()
    verdict("une seule détection sans verdict : « Suivante » y reste et le dit",
            panneau._fid == fids[2] and "seule détection sans verdict" in etat(), etat())
    panneau._passer.setChecked(False)
    panneau._suivante.click()
    verdict("« Passer… » décochée : « Suivante » avance, le message s'en va", panneau._fid == fids[3] and "seule" not in etat(), etat())
    tumulus.removeSelection()
    panneau._actualiser()
    donnes = panneau._fids_de(tumulus)
    idx = tumulus.fields().indexFromName("validation")
    avant = {f.id(): f[idx] for f in tumulus.getFeatures()}
    tumulus.startEditing()
    for fid in donnes:
        tumulus.changeAttributeValue(fid, idx, "oui")
    panneau._passer.setChecked(True)
    premiere.click()
    verdict("toutes validées et « Passer… » cochée : le bouton montre quand même la première",
            panneau._fid == donnes[0] and "Plus de détection" not in etat(), f"objet {panneau._fid} · {etat()}")
    tumulus.rollBack()
    verdict("les verdicts d'essai sont annulés", avant == {f.id(): f[idx] for f in tumulus.getFeatures()})
    # ── détection compacte ──────────────────────────────────────────────────────────────────────────
    panneau.montrer_entite(tumulus, fids[0])
    p = panneau._dessin.profil()
    verdict("détection : coupe et ligne de sol", p is not None and p.mesure and p.sol is not None, panneau._titre.texte())
    # ── mesures : bandeau, menu, pieds à tirer, terrain voisin ──────────────────────────────────────
    from qgis.PyQt.QtCore import QPoint, Qt
    from qgis.PyQt.QtTest import QTest

    bandeau, dessin = panneau._bandeau, panneau._dessin
    verdict("bandeau : hauteur avec sa marge, mi-hauteur, flancs, et d'où elles viennent",
            all(m in bandeau.texte() for m in ("Hauteur ou profondeur : +", " ± ", "Largeur à mi-hauteur", "Pente des flancs", cr.AU_CONTOUR)), bandeau.texte())
    QApplication.processEvents()
    place = (dessin.geometry(), bandeau.geometry())
    textes = {}
    for cle, nom, _court in cr.MESURES:
        panneau._actions_mesures[cle].trigger()
        textes[cle] = bandeau.texte()
        capture(f"01_mesure_{cle}")
    verdict("chaque mesure du menu : une valeur, ou la raison de son absence", all(nom in textes[c] for c, nom, _k in cr.MESURES),
            " / ".join(textes[c].split(" · ")[-2] for c in ("replat", "sillons")))
    verdict("le volume est dans « Mesurer », avec sa marge", "Volume : ≈" in textes["vol"] and "±" in textes["vol"], textes["vol"])
    verdict("aucune mesure ne fait bouger le panneau", place == (dessin.geometry(), bandeau.geometry()),
            f"{place[0].getRect()} {place[1].getRect()} → {dessin.geometry().getRect()} {bandeau.geometry().getRect()}")
    panneau._actions_mesures["haut"].trigger()
    verdict("la mesure demandée est dessinée, et cochée dans le menu", dessin._releve is not None and dessin._releve.cle == "haut"
            and [c for c, a in panneau._actions_mesures.items() if a.isChecked()] == ["haut"])

    def tirer(lequel: int, de_combien: float) -> None:
        zone, X = dessin._zone(), dessin._echelle()[4]
        x, y = X(dessin.profil().emprise()[lequel]), round(zone.bottom() - 8)
        px = X(de_combien) - X(0.0)
        QTest.mousePress(dessin, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(round(x), y))
        for part in (0.5, 1.0):
            evenement = QMouseEvent(QEvent.Type.MouseMove, QPointF(x + px * part, y), Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                                    Qt.KeyboardModifier.NoModifier)
            QApplication.sendEvent(dessin, evenement)
        QTest.mouseRelease(dessin, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(round(x + px), y))

    from qgis.PyQt.QtCore import QEvent, QPointF
    from qgis.PyQt.QtGui import QMouseEvent
    avant_pieds, avant_texte = dessin.profil().emprise(), bandeau.texte()
    capture("01_pieds_au_contour")
    tirer(0, 3.0)
    apres = dessin.profil().emprise()
    verdict("un pied se tire à la souris : la structure et les mesures suivent, sans poser de marque",
            abs(apres[0] - avant_pieds[0] - 3.0) < 1.0 and apres[1] == avant_pieds[1] and cr.AUX_PIEDS in bandeau.texte()
            and bandeau.texte() != avant_texte and not dessin.marques(), f"{avant_pieds} → {apres} | {bandeau.texte()}")
    capture("01_pied_tire")
    panneau._choisir_coupe(1)
    autre = bandeau.texte()
    panneau._choisir_coupe(0)
    verdict("les pieds tirés restent sur leur coupe, l'autre coupe garde le contour",
            cr.AU_CONTOUR in autre and dessin.profil().emprise() == apres, f"{autre[-24:]} | {dessin.profil().emprise()}")
    panneau._actions_mesures["vol"].trigger()
    verdict("le volume suit les pieds", "Volume : ≈" in bandeau.texte() and bandeau.texte().split("Volume")[1] != textes["vol"].split("Volume")[1], bandeau.texte())
    tirer(1, 500.0)
    verdict("un pied ne sort pas du trait : la ligne de sol reste mesurable", dessin.profil().sol is not None, str(dessin.profil().emprise()))
    panneau._action_contour.trigger()
    verdict("« Revenir au contour »", dessin.profil().emprise() == avant_pieds and not panneau._action_contour.isEnabled())
    panneau._actions_mesures["vol"].trigger()
    verdict("la même mesure choisie à nouveau s'en va", dessin._releve is None and "Volume" not in bandeau.texte())
    panneau._montrer_le_terrain_voisin()
    QApplication.processEvents()
    panneau._voisin.grab().save(str(racine / "01_terrain_voisin.png"))
    verdict("terrain voisin : la même mesure autour, et une conclusion", panneau._voisin.isVisible())
    verdict("le menu dit « Comparer au terrain voisin »", any("Comparer au terrain voisin" in a.text() for a in panneau._bouton_mesurer.menu().actions()))
    plan = getattr(panneau._voisin, "plan", None)
    verdict("un plan montre la structure et les huit emplacements, numérotés comme les barres", plan is not None and plan.image is not None
            and len(plan.places) == 8 and all(plan.rect().contains(plan.cadre_de(p.numero).toRect().center()) for p in plan.places))
    if plan is not None:
        ici = QPointF(40, panneau._voisin.barres[0].pas * 2.5)
        QApplication.sendEvent(panneau._voisin.barres[0], QMouseEvent(QEvent.Type.MouseMove, ici, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                                                                      Qt.KeyboardModifier.NoModifier))
        QApplication.processEvents()
        verdict("survoler une barre allume son emplacement sur le plan", plan.allume == panneau._voisin.barres[0].lignes[1][0] and plan.allume >= 1, str(plan.allume))
        panneau._voisin.grab().save(str(racine / "01_terrain_voisin_survol.png"))
    panneau._voisin.close()
    titres = [a.text() for a in dessin.menu_export().actions() if a.text()]
    verdict("« Garder ▾ » : projet, image, tableau, planche", titres == ["Dans le projet (couche « Coupes gardées »)", "En image", "En tableau ou en dessin", "En planche PDF"], str(titres))
    verdict("titre : « relief de la surface », distinct de la hauteur de la coupe", "elief de la surface" in panneau._titre.texte(), panneau._titre.texte())
    panneau.resize(760, panneau.height())
    capture("01_bandeau_etroit")
    panneau.resize(1280, panneau.height())
    QApplication.processEvents()
    capture("01_detection")
    trois_marques(panneau)
    verdict("trois marques posées", len(panneau._dessin.marques()) == 3, etat())
    capture("02_mesures_automatiques")
    bouton = panneau._dessin._bouton_effacer
    haut_du_trace = panneau._dessin._zone().top()
    verdict("bouton « Effacer les marques » montré avec des marques, dans leur rangée",
            bouton.isVisible() and bouton.geometry().bottom() <= haut_du_trace + 2, f"bas du bouton {bouton.geometry().bottom()} px, tracé à {haut_du_trace:.0f} px")
    export = panneau._dessin.image()
    verdict("le bouton n'est pas dans l'export, et revient ensuite", bouton.isVisible() and export.width() > 0)
    bouton.click()
    verdict("un clic efface toutes les marques, le bouton disparaît, le tracé ne bouge pas",
            not panneau._dessin.marques() and not bouton.isVisible() and panneau._dessin._zone().top() == haut_du_trace)
    trois_marques(panneau)
    panneau._bande_choisie(5)
    verdict("coupe en bande", panneau._dessin.profil().enveloppe is not None)
    capture("03_bande")
    panneau._bande_choisie(0)
    panneau._dessin.regler_hauteurs(5)
    verdict("hauteurs × 5", abs(panneau._dessin._echelle()[3] - 5.0) < 1e-6)
    capture("04_hauteurs_x5")
    panneau._dessin.regler_hauteurs(0)
    panneau._action_image.setChecked(True)
    bande = panneau._dessin._image
    if bande is not None:
        g, d = bande.pixelColor(3, bande.height() // 2).lightness(), bande.pixelColor(bande.width() - 4, bande.height() // 2).lightness()
        verdict("carte sous la coupe : A à gauche (ouest sombre, est clair)", g < d, f"gauche {g} droite {d}")
    else:
        verdict("carte sous la coupe : A à gauche (ouest sombre, est clair)", False, "pas d'image")
    capture("05_carte_sous_la_coupe")
    dessin = panneau._dessin
    zone, ecarts = dessin._zone(), {}
    panneau._choisir_coupe(-1)
    panneau._direction.setValue(0)                        # nord → sud : l'image, qui croît vers l'est, mesure la largeur montrée
    for largeur in (2, 5, 10, 0):
        panneau._bande_choisie(largeur)
        im = dessin._image
        ecarts[largeur] = im.pixelColor(im.width() // 2, 1).red() - im.pixelColor(im.width() // 2, im.height() - 2).red()
        ecarts[f"dit {largeur}"] = dessin.largeur_de_la_carte
        if largeur == 10:
            capture("05b_carte_et_bande_de_10_m")
        verdict(f"carte sous la coupe, bande {largeur} m : rien ne bouge", dessin._zone() == zone)
    verdict("la carte montre la largeur de la bande, et 5 m sans bande", 3 * ecarts[2] < ecarts[10] and 1.5 * ecarts[5] < ecarts[10] < 2.6 * ecarts[5]
            and ecarts[0] == ecarts[5] and [ecarts[f"dit {b}"] for b in (2, 5, 10, 0)] == [2, 5, 10, 5], str(ecarts))
    panneau.resize(780, 230)
    capture("05c_carte_panneau_bas")
    panneau.resize(1280, 330)
    panneau._choisir_coupe(-1)                            # coupe libre du nord au sud : l'est doit être en haut de la bande
    panneau._direction.setValue(0)
    bande = panneau._dessin._image
    if bande is not None:
        haut, bas = bande.pixelColor(bande.width() // 2, 1).lightness(), bande.pixelColor(bande.width() // 2, bande.height() - 2).lightness()
        verdict("carte sous la coupe : sans miroir (nord → sud, l'est en haut)", haut > bas, f"haut {haut} bas {bas}")
    else:
        verdict("carte sous la coupe : sans miroir (nord → sud, l'est en haut)", False, "pas d'image")
    panneau._action_image.setChecked(False)
    panneau._choisir_coupe(0)
    # ── comparer, profil type ───────────────────────────────────────────────────────────────────────
    largeur_avant = panneau.minimumSizeHint().width()
    panneau._ajouter_a_la_comparaison()
    QApplication.processEvents()
    verdict("comparer : la première coupe est ajoutée, la barre apparaît", len(panneau._comparees) == 1 and panneau._bande_comparaison.isVisible()
            and panneau._dessin._courante == 0, etat())
    panneau._ajouter_a_la_comparaison()
    verdict("comparer : pas deux fois la même", len(panneau._comparees) == 1 and "déjà" in etat())
    for fid in fids[1:4]:
        panneau.montrer_entite(tumulus, fid)
        panneau._ajouter_a_la_comparaison()
    panneau.montrer_entite(tumulus, fids[4])
    QApplication.processEvents()
    dessin = panneau._dessin
    z_, bas, haut, _e, X, _Y = dessin._echelle()
    series = [s for _k, s in dessin._series()]
    verdict("quatre coupes superposées à la coupe affichée, toutes dans le cadre", len(series) == 4 and dessin._courante is None
            and all(bas <= v <= haut and z_.left() - 1 <= X(d) <= z_.right() + 1 for s in series for d, v in s if v == v))
    centres = [max(s, key=lambda q: q[1])[0] for s in series]
    verdict("alignées sur la structure : les sommets se rejoignent", panneau._cale() == "structure" and max(centres) - min(centres) <= 1.0, str(centres))
    dessin._i_survol = len(dessin._profil.distances) // 2
    capture("06_comparaison")
    dessin._i_survol = None
    panneau._basculer_une_comparee(1)
    verdict("masquer une coupe", len(dessin._series()) == 3)
    panneau._basculer_une_comparee(1)
    panneau._retirer_une_comparee(1)
    panneau.montrer_trait([(X0 + 25, Y1 - COTE + 160), (X0 + 55, Y1 - COTE + 160)], l93)
    panneau._ajouter_a_la_comparaison()
    verdict("un trait tracé reprend le numéro libre ; sans structure, alignement sur A",
            [c.numero for c in panneau._comparees] == [1, 2, 3, 4] and panneau._comparees[1].nom.startswith("Trait ") and panneau._cale() == "a")
    panneau.montrer_entite(tumulus, fids[4])
    panneau._ajouter_a_la_comparaison()
    panneau.montrer_entite(tumulus, fids[5])
    panneau._ajouter_a_la_comparaison()
    panneau.montrer_entite(tumulus, fids[1])
    panneau._ajouter_a_la_comparaison()
    QApplication.processEvents()
    verdict("six coupes au plus, et c'est dit", len(panneau._comparees) == 6 and "retirez-en une" in etat(), etat())
    verdict("six coupes : la barre tient dans la largeur du panneau", panneau._bande_comparaison.minimumSizeHint().width() <= 760,
            f"barre {panneau._bande_comparaison.minimumSizeHint().width()} px, panneau {largeur_avant} → {panneau.minimumSizeHint().width()} px")
    capture("06b_six_coupes")
    panneau.resize(780, 350)
    capture("06b_six_coupes_etroit")
    panneau.resize(1280, 350)
    panneau._vue_de_la_comparaison("cote")
    capture("06c_cote_a_cote")
    verdict("côte à côte : pas de survol ni de marque sur la grille", dessin._en_grille() and dessin._indice_a(dessin._zone().center().x()) is None)
    verdict("export de la grille", dessin._ecrire(str(racine / "export_grille.png"), "png"))
    panneau._vue_de_la_comparaison("superposees")
    for ext in ("png", "svg", "pdf"):
        verdict(f"export {ext} de la figure comparée, avec sa légende", dessin._ecrire(str(racine / f"export_comparaison.{ext}"), ext))
    for ext in ("xlsx", "csv", "gpkg"):
        chemin = racine / f"comparaison.{ext}"
        chemin.unlink(missing_ok=True)
        verdict(f"comparaison exportée en {ext}", panneau.ecrire_la_comparaison(str(chemin), ext) and chemin.stat().st_size > 1000)
    from osgeo import ogr

    classeur = ogr.Open(str(racine / "comparaison.xlsx"))
    feuilles = {classeur.GetLayer(i).GetName(): classeur.GetLayer(i).GetFeatureCount() for i in range(classeur.GetLayerCount())} if classeur else {}
    verdict("classeur relu : une feuille de mesures (six lignes), une de valeurs", feuilles.get("Mesures") == 6 and feuilles.get("Valeurs", 0) > 40, str(feuilles))
    classeur = None
    traits = QgsVectorLayer(str(racine / "comparaison.gpkg"), "traits", "ogr")
    verdict("traits relus : six lignes", traits.isValid() and traits.featureCount() == 6)
    attendues = dict(zip(("longueur_m", "hauteur_m", "irregularite_m", "largeur_mi_hauteur_m", "largeur_au_pied_m", "flanc_a_pct"), cmp_ctl.mesures(panneau._comparees)[0][3:9]))
    lue = next(f for f in traits.getFeatures() if f["numero"] == 1)
    noms_lus = [c.name() for c in traits.fields()]
    verdict("traits exportés : chaque mesure dans sa colonne", all(n in noms_lus and v is not None and abs(float(lue[n]) - v) < 0.01 for n, v in attendues.items()),
            str({n: (lue[n] if n in noms_lus else "absente", v) for n, v in attendues.items()}))
    del traits
    # ── les mesures de plusieurs coupes, le tableau, la planche de la comparaison (2026-12-23) ───────
    from qgis.PyQt.QtWidgets import QDialog

    def fenetres() -> int:
        return sum(type(f).__name__ == "TableauCoupes" and f.isVisible() for f in panneau.findChildren(QDialog))

    for _ in range(3):
        panneau._montrer_le_tableau()
        QApplication.processEvents()
    verdict("« Tableau » cliqué trois fois : une seule fenêtre", fenetres() == 1, f"{fenetres()} fenêtres")
    tableau = panneau._tableau
    panneau._demander("marche")
    QApplication.processEvents()
    entetes = [tableau.table.horizontalHeaderItem(j).text() for j in range(tableau.table.columnCount())]
    verdict("tableau ouvert : la mesure demandée y a sa colonne, pour toutes les coupes", "Dénivelé de la marche" in entetes
            and sum("m" in tableau.table.item(i, 2).text() for i in range(tableau.table.rowCount())) >= 4, str(entetes[:4]))
    verdict("bandeau : le numéro de la coupe qu'il mesure", panneau._bandeau.coupe is not None
            and panneau._bandeau.coupe[0] == str(panneau._comparee_affichee() + 1 if panneau._comparee_affichee() is not None else "·"), str(panneau._bandeau.coupe))
    tableau.grab().save(str(racine / "06d_tableau.png"))
    capture("06d_bandeau_numerote")
    cible = panneau._comparees[2].style
    tableau.montree.emit(cible)
    QApplication.processEvents()
    verdict("double-clic sur une ligne : sa coupe est affichée, le bandeau la mesure", panneau._comparee_affichee() == cible
            and panneau._bandeau.coupe[0] == str(cible + 1), f"affichée {panneau._comparee_affichee()}, voulue {cible}")
    de, a = panneau._dessin.profil().emprise()
    avant_pied = [tableau.table.item(2, j).text() for j in range(tableau.table.columnCount())]
    panneau._pieds_poses(de + 2.0, a)
    QApplication.processEvents()
    verdict("pied tiré : la ligne du tableau suit", [tableau.table.item(2, j).text() for j in range(tableau.table.columnCount())] != avant_pied
            and tableau.table.item(2, tableau.table.columnCount() - 1).text() == "mesuré à vos pieds")
    panneau._revenir_au_contour()
    panneau._demander("marche")
    gardee = panneau._comparees[-1]
    panneau._choisir_coupe(-1)
    panneau._direction.setValue(35)
    panneau._longueur.setValue(60)
    panneau._comparees = panneau._comparees[:-1]
    panneau._ajouter_a_la_comparaison()
    libre = panneau._comparees[-1].style
    panneau.montrer_entite(tumulus, fids[0])
    panneau._montrer_la_comparee(libre)
    verdict("une coupe « Libre » comparée se réaffiche à son angle", panneau._comparee_affichee() == libre and panneau._direction.value() == 35)
    avant_planche = (panneau._comparee_affichee(), [c.style for c in panneau._comparees], panneau._dessin.profil().longueur, panneau._vue_comparee)
    page = panneau._page_de_la_comparaison()
    verdict("planche de la comparaison : toutes les coupes, la figure, le côte à côte et les mesures",
            len(page.tableau[1]) == len(panneau._comparees) and len(page.coupes) == 2 and page.carte is not None and len(page.legende) == len(panneau._comparees))
    page.carte.save(str(racine / "06e_planche_carte.png"))
    verdict("planche de la comparaison écrite, rien ne change à l'écran", panneau.ecrire_des_planches(str(racine / "planche_comparaison.pdf"), "comparaison") == 1
            and (panneau._comparee_affichee(), [c.style for c in panneau._comparees], panneau._dessin.profil().longueur, panneau._vue_comparee) == avant_planche)
    noms = [n for n, _i in panneau._page_de_planche().coupes]
    verdict("planche d'une structure : la coupe libre affichée y est aussi", any(n.startswith("Libre") for n in noms), str(noms))
    panneau._montrer_la_comparee(libre)
    panneau._comparees = [*panneau._comparees[:-1], gardee]
    panneau._poser_la_comparaison()
    panneau._planches_possibles()
    panneau._choisir_coupe(0)
    verdict("« Planche de la comparaison » offerte", panneau._actions_planches["comparaison"].isEnabled())
    panneau._vider_la_comparaison()
    QApplication.processEvents()
    verdict("tout retirer : la barre disparaît", not panneau._bande_comparaison.isVisible() and not dessin._series())
    verdict("tout retirer : le tableau se ferme, le bandeau perd son numéro", fenetres() == 0 and panneau._bandeau.coupe is None
            and not panneau._actions_planches["comparaison"].isEnabled())
    panneau._montrer_le_profil_type()
    verdict("profil type des « oui »", panneau._dessin.comparaison() is not None and "profil type" in panneau._dessin.comparaison()[2], etat())
    capture("07_profil_type")
    _zone, bas, haut, *_reste = panneau._dessin._echelle()
    dessine = [v for _d, v in panneau._dessin._fantome_dessine() if v == v]
    verdict("coupe de comparaison dans le cadre", bool(dessine) and bas <= min(dessine) and max(dessine) <= haut,
            f"comparaison de {min(dessine):.2f} à {max(dessine):.2f} m, cadre de {bas:.2f} à {haut:.2f} m" if dessine else "rien de dessiné")
    retiree = panneau._dessin.pente_retiree()
    panneau._dessin.retirer_la_pente(False)
    montre, (_d, ecarts_types, _l) = panneau._dessin.affiche(), panneau._dessin.comparaison()
    pose = [v - montre.sol_a(d) for d, v in panneau._dessin._fantome_dessine()]
    verdict("profil type, altitudes montrées : couché sur le versant d'un bout à l'autre", not panneau._dessin.en_ecarts() and pose
            and all(min(abs(v - e) for e in ecarts_types) < 1e-6 for v in pose),
            f"écarts lus {panneau._dessin.en_ecarts()}, de {min(pose):.2f} à {max(pose):.2f} m, profil type de {min(ecarts_types):.2f} à {max(ecarts_types):.2f} m")
    panneau._dessin.retirer_la_pente(retiree)
    panneau._comparer(None)
    panneau.montrer_entite(talus, 1)
    panneau._glissiere.setValue(0)
    au_bout = panneau._ou.text(), panneau._coupe_courante()[2]
    panneau._choisir_coupe(1)
    verdict("glissière au bout du tracé : la distance dite est celle de la coupe", au_bout == ("à 1 m", "En travers à 1 m"), str(au_bout))
    # ── garder, exporter, planches ──────────────────────────────────────────────────────────────────
    panneau.montrer_entite(tumulus, fids[0])
    trois_marques(panneau)
    panneau._garder_la_coupe()
    gardees = [c for c in projet.mapLayers().values() if c.name() == cs.NOM_COUCHE_MESURES]
    verdict("coupe gardée dans livrable/mesures", cs.chemin_des_mesures(sortie).is_file() and len(gardees) == 1
            and gardees[0].featureCount() == 1 and panneau._combo.findText(cs.NOM_COUCHE_MESURES) < 0, etat())
    for ext in ("png", "svg", "pdf"):
        chemin = racine / f"export_coupe.{ext}"
        verdict(f"export {ext} avec barres d'échelle", panneau._dessin._ecrire(str(chemin), ext) and chemin.stat().st_size > 500)
    lignes = cm.csv_du_profil(panneau._dessin.profil()).strip().split("\n")
    verdict("tableau CSV", len(lignes) == len(panneau._dessin.profil().distances) + 1 and lignes[0].startswith("distance_m;x;y"))
    verdict("dessin DXF", "TERRAIN" in cm.dxf_du_profil(panneau._dessin.affiche()))
    verdict("planche de la structure", panneau.ecrire_des_planches(str(racine / "planche.pdf")) == 1
            and (racine / "planche.pdf").stat().st_size > 2000)
    n = panneau.ecrire_des_planches(str(racine / "planches_oui.pdf"), "oui")
    verdict("planches des validées « oui »", n == 5, f"{n} planches")
    # ── parcours ────────────────────────────────────────────────────────────────────────────────────
    panneau._ordre_choisi("douteux")
    verdict("parcours du plus douteux au plus sûr", panneau._fids_de(tumulus)[0] == fids[2], str(panneau._fids_de(tumulus)))
    panneau._lot_choisi("douteux")
    verdict("lot « douteux »", len(panneau._fids_de(tumulus)) == 3, panneau._rang.text())
    choix = {a.data(): a for a in panneau._menu_lots.actions()}
    choix["sans-forme"].trigger()
    verdict("lots réunis dans une entrée de « Parcours », qui dit le lot en cours", panneau._lot == "sans-forme"
            and panneau._menu_lots.title() == "Ne parcourir que : celles sans relief net (ni bosse ni creux)"
            and not any("Seulement" in a.text() for a in panneau._bouton_parcours.menu().actions()), panneau._menu_lots.title())
    panneau._ordre_choisi("proche")
    panneau._lot_choisi("toutes")
    verdict("parcours de proche en proche", len(panneau._fids_de(tumulus)) == 6, str(panneau._fids_de(tumulus)))
    panneau._ordre_choisi("couche")
    # ── linéaire : coupes empilées, profil en long ──────────────────────────────────────────────────
    panneau.montrer_entite(talus, next(talus.getFeatures()).id())
    verdict("linéaire : trois coupes, Libre, Empilées, En long", len(panneau._groupe_coupes.buttons()) == 6,
            ", ".join(b.text() for b in panneau._groupe_coupes.buttons()))
    # La glissière : la coupe en travers se déplace le long du tracé ; les trois boutons en sont des positions.
    verdict("glissière montrée sur un tracé, rangée au milieu", panneau._glissiere.isVisible() and panneau._glissiere.value() == 500,
            panneau._ou.text())
    milieu = panneau._trait_montre[0][0]
    panneau._glissiere.setValue(900)
    QApplication.processEvents()
    coches = [b.text() for b in panneau._groupe_coupes.buttons() if b.isChecked()]
    verdict("glissière à 90 % : la coupe a glissé vers l'est, aucun bouton coché",
            panneau._trait_montre[0][0] - milieu > 50 and not coches and "En travers à" in panneau._dessin._export[2],
            f"{panneau._dessin._export[2]} | {panneau._ou.text()} | cochés {coches}")
    capture("08a_glissiere")
    panneau._glissiere.setValue(250)
    coches = [b.text() for b in panneau._groupe_coupes.buttons() if b.isChecked()]
    verdict("glissière sur une position rapide : son bouton se coche", coches == ["Au quart"], str(coches))
    panneau._choisir_coupe(1)
    verdict("bouton « Au milieu » : la glissière s'y range", panneau._glissiere.value() == 500)
    panneau._choisir_coupe(-1)                            # coupe libre : la glissière reste, et déplace son centre
    centre = sum(q[0] for q in panneau._trait_montre) / 2
    panneau._glissiere.setValue(100)
    glisse = sum(q[0] for q in panneau._trait_montre) / 2
    verdict("coupe libre d'un tracé : la glissière déplace son centre, la coupe reste libre",
            panneau._glissiere.isVisible() and panneau._titre_glissiere.isVisible() and panneau._libre and centre - glisse > 40,
            f"centre de {centre:.0f} à {glisse:.0f} | {panneau._ou.text()}")
    capture("08a2_glissiere_coupe_libre")
    panneau._choisir_coupe(1)
    panneau._choisir_speciale("empilees")
    p = panneau._dessin.profil()
    verdict("glissière cachée pour les coupes empilées", not panneau._glissiere.isVisible())
    verdict("coupes empilées", p is not None and p.empilees is not None and len(p.empilees) >= 20 and "coupes" in etat(), etat())
    capture("08_coupes_empilees")
    panneau.montrer_entite(talus, sorted(f.id() for f in talus.getFeatures())[1])    # le talus variable
    panneau._choisir_speciale("empilees")
    p = panneau._dessin.profil()
    sommets = [max(c) for c in p.empilees] if p is not None and p.empilees else []
    verdict("coupes empilées : « Retirer la pente » est grisée", not panneau._pente.isEnabled())
    verdict("coupes empilées d'un talus variable : le faisceau s'ouvre", bool(sommets) and max(sommets) - min(sommets) > 0.4,
            etat())
    capture("08b_coupes_empilees_talus_variable")
    panneau.montrer_entite(talus, sorted(f.id() for f in talus.getFeatures())[0])
    panneau._choisir_speciale("long")
    p = panneau._dessin.profil()
    verdict("profil en long : « Retirer la pente » est grisée", not panneau._pente.isEnabled())
    verdict("profil en long", p is not None and p.empilees is None and 100 < p.longueur < 150, f"{p.longueur:.0f} m")
    capture("09_profil_en_long")
    # ── couches de l'archéologue ────────────────────────────────────────────────────────────────────
    vers_degres = QgsCoordinateTransform(l93, QgsCoordinateReferenceSystem("EPSG:4326"), projet)
    points = QgsVectorLayer("Point?crs=EPSG:4326&field=nom:string", "Sites connus", "memory")
    f = QgsFeature(points.fields())
    f.setGeometry(QgsGeometry.fromPointXY(vers_degres.transform(QgsPointXY(X0 + 100, Y1 - COTE + 100))))
    f["nom"] = "tertre"
    points.dataProvider().addFeatures([f])
    charger(points)
    panneau.montrer_entite(points, next(points.getFeatures()).id())
    p = panneau._dessin.profil()
    verdict("couche de points en degrés : disque coupé sur le terrain du traitement",
            panneau._mode == "couche" and p is not None and p.sol is not None and "relief" in panneau._titre.texte().lower(), panneau._titre.texte())
    verdict("verdict caché hors des détections", not panneau._question.isVisible() and not panneau._verdicts["oui"].isVisible())
    capture("10_couche_de_points")
    verdict("objet d'une couche de l'utilisateur : son nom ouvre le titre", panneau._titre.texte().startswith("tertre · "), panneau._titre.texte())
    panneau._ajouter_a_la_comparaison()
    noms = [c.libelle_court for c in panneau._comparees]
    verdict("… et il est dans la comparaison", len(noms) == 1 and noms[0].startswith(f"1 · n° {panneau._fid} (tertre) · "), str(noms))
    panneau._vider_la_comparaison()
    chiffre = QgsVectorLayer("Point?crs=EPSG:2154&field=code:integer", "Sans nom", "memory")
    g = QgsFeature(chiffre.fields())
    g.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(X0 + 100, Y1 - COTE + 100)))
    chiffre.dataProvider().addFeatures([g])
    charger(chiffre)
    panneau.montrer_entite(chiffre, next(chiffre.getFeatures()).id())
    verdict("objet sans nom : le titre reste celui des mesures", panneau._titre.texte().startswith("Relief"), panneau._titre.texte())
    projet.removeMapLayer(chiffre.id())
    panneau.montrer_entite(points, next(points.getFeatures()).id())
    lignes_u = QgsVectorLayer("LineString?crs=EPSG:2154", "Relevé de talus", "memory")
    f = QgsFeature(lignes_u.fields())
    f.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(X0 + 30, Y1 - COTE + 40), QgsPointXY(X0 + 170, Y1 - COTE + 40)]))
    lignes_u.dataProvider().addFeatures([f])
    charger(lignes_u)
    panneau.montrer_entite(lignes_u, next(lignes_u.getFeatures()).id())
    panneau._choisir_speciale("empilees")
    p = panneau._dessin.profil()
    verdict("couche de lignes : coupée en travers et empilée", panneau._lineaire and p is not None and p.empilees is not None)
    # ── trait tracé ─────────────────────────────────────────────────────────────────────────────────
    panneau.montrer_trait([(X0 + 60, Y1 - COTE + 100), (X0 + 140, Y1 - COTE + 100)], l93)
    p = panneau._dessin.profil()
    verdict("trait tracé de deux points", panneau._mode == "trait" and p is not None and abs(p.longueur - 80) < 1
            and panneau._combo.currentText() == cs.NOM_TRAIT, panneau._titre.texte())
    capture("11_trait_trace")
    # Retirer la pente d'un trait tracé : pente d'ensemble, puis structure désignée par deux marques.
    verdict("trait tracé : pente d'ensemble, « Retirer la pente » active", p.sol is not None and p.sol_d_ensemble
            and panneau._pente.isEnabled())
    # « Mesures automatiques » sans marque : la consigne s'écrit dans le dessin, deux clics suffisent.
    dessin = panneau._dessin

    def cliquer(d: float) -> None:
        from qgis.PyQt.QtCore import QPoint, Qt
        from qgis.PyQt.QtTest import QTest
        X = dessin._echelle()[4]
        QTest.mouseClick(dessin, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(round(X(d)), 60))

    panneau._demander("haut")
    premiere = getattr(dessin, "_consigne", "")
    capture("11a_mesurer_premier_pied")
    cliquer(28.0)
    seconde = getattr(dessin, "_consigne", "")
    capture("11a_mesurer_second_pied")
    cliquer(52.0)
    verdict("trait tracé, mesures automatiques sans marque : deux clics guidés dans le dessin, puis les mesures",
            premiere == cm.MESURER_UN_PIED and seconde == cm.MESURER_L_AUTRE_PIED and not dessin._consigne
            and "Hauteur ou profondeur : +" in panneau._bandeau.texte() and cr.AUX_LIMITES in panneau._bandeau.texte() and not dessin.marques(),
            f"{premiere} | {seconde} | {panneau._bandeau.texte()[:80]}")
    capture("11a_mesurer_fait")
    panneau._revenir_au_contour()
    dessin._poser_les_marques([0, 3])
    panneau._demander("haut")
    verdict("limites trop près du bout du trait : dit dans le dessin, et on recommence",
            dessin._consigne == cm.MESURER_TROP_PRES_DU_BOUT and not dessin.marques()
            and not panneau._pieds, dessin._consigne)
    capture("11a_mesurer_trop_pres")
    panneau.montrer_trait([(X0 + 60, Y1 - COTE + 100), (X0 + 140, Y1 - COTE + 100)], l93)
    verdict("un autre trait : la consigne de mesure s'en va", not dessin._consigne)
    p = panneau._dessin.profil()
    sommet_ensemble = max(z - s for z, s in zip(p.altitudes, p.sol))
    indice = lambda d: min(range(len(p.distances)), key=lambda k: abs(p.distances[k] - d))    # noqa: E731
    panneau._dessin._poser_les_marques([indice(28.0), indice(52.0)])
    panneau._demander("haut")
    p = panneau._dessin.profil()
    verdict("trait tracé, deux marques posées : une mesure les prend pour limites, ligne de sol, mesures, relief mieux mesuré",
            p.sol is not None and not p.sol_d_ensemble and p.emprise() is not None and "Hauteur ou profondeur : +" in panneau._bandeau.texte()
            and max(z - s for z, s in zip(p.altitudes, p.sol)) > sommet_ensemble + 0.1,
            f"sommet {sommet_ensemble:.2f} m sur la pente d'ensemble | {etat()[:110]}")
    capture("11b_trait_structure_designee")
    panneau._revenir_au_contour()
    verdict("structure oubliée : retour à la pente d'ensemble", panneau._dessin.profil().sol_d_ensemble)
    panneau.montrer_trait([(X0 + 20, Y1 - COTE + 20), (X0 + 60, Y1 - COTE + 20), (X0 + 60, Y1 - COTE + 60)], l93)
    verdict("trait brisé", "tronçons" in panneau._titre.texte() and abs(panneau._dessin.profil().longueur - 80) < 1, panneau._titre.texte())
    panneau.montrer_trait([(900000.0, 6000000.0), (900100.0, 6000000.0)], l93)
    verdict("trait hors de tout terrain : dit, sans coupe", not panneau._dessin.a_une_coupe() and panneau._dessin._message == cs.AUCUN_TERRAIN)
    # ── terrain sans traitement ─────────────────────────────────────────────────────────────────────
    altitude = charger(QgsRasterLayer(str(racine / "altitude_sans_traitement.tif"), "MNT du département"))
    zone = QgsVectorLayer("Polygon?crs=EPSG:2154", "Mes polygones", "memory")
    f = QgsFeature(zone.fields())
    f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(700100.0, 6800100.0)).buffer(12.0, 16))
    zone.dataProvider().addFeatures([f])
    charger(zone)
    panneau.montrer_entite(zone, next(zone.getFeatures()).id())
    verdict("hors de tout traitement : terrain à choisir, c'est dit", not panneau._dessin.a_une_coupe()
            and panneau._dessin._message == cs.AUCUN_TERRAIN)
    panneau._terrain_choisi(cd.CLE_COUCHE + altitude.id())
    p = panneau._dessin.profil()
    verdict("couche d'altitude choisie comme terrain", p is not None and p.sol is not None and panneau._dossier is None
            and not panneau._nuage.isEnabled(), panneau._titre.texte())
    capture("13_terrain_sans_traitement")
    panneau._garder_la_coupe()
    temporaires = [c for c in projet.mapLayers().values() if c.name() == cs.NOM_COUCHE_MESURES and c.providerType() == "memory"]
    verdict("sans traitement : coupe gardée dans une couche temporaire", len(temporaires) == 1 and temporaires[0].featureCount() == 1, etat())
    panneau._terrain_choisi(None)
    # ── retour aux détections : rien n'a bougé ──────────────────────────────────────────────────────
    panneau.montrer_entite(tumulus, fids[0])
    verdict("retour aux détections : verdict et 3D rendus", panneau._mode == "detections" and panneau._question.isVisible()
            and panneau._dessin.a_une_coupe())
    verdict("largeur du panneau tenue", panneau.minimumSizeHint().width() <= 1280, f"{panneau.minimumSizeHint().width()} px")
    verdict("glissière cachée hors d'un tracé", not panneau._glissiere.isVisible())
    capture("14_retour_detections")
    panneau.ranger()
    # ── avec une carte, et une couche décochée dans l'arbre ─────────────────────────────────────────
    from qgis.gui import QgsMapCanvas

    carte = QgsMapCanvas()
    carte.setLayers([image, tumulus])                     # « Talus et fossés » n'est pas affichée
    carte.setDestinationCrs(l93)
    carte.show()
    avec_carte = cd.CoupePanel(projet, carte)
    avec_carte.resize(1280, 330)
    avec_carte.show()
    QApplication.processEvents()
    for couche in (tumulus, talus):
        couche.removeSelection()
        i = avec_carte._combo.findData(couche.id())
        avec_carte._combo.setCurrentIndex(i)
        avec_carte._combo.activated.emit(i)
        QApplication.processEvents()
        cachee = couche is talus
        verdict(f"choisir « {couche.name()} » dans la liste montre une coupe" + (", couche décochée comprise, et c'est dit" if cachee else ""),
                avec_carte._fid is not None and avec_carte._dessin.a_une_coupe() and ("décochée" in avec_carte._etat.texte()) == cachee,
                avec_carte._etat.texte())
    carte.setLayers([image, tumulus, talus])
    avec_carte._rafraichir_la_carte_sous_la_coupe()
    verdict("couche recochée : l'alerte s'en va", "décochée" not in avec_carte._etat.texte())
    from qgis.core import QgsFillSymbol

    # Choisir les objets sur la carte : de vrais clics, sans « Suivante ».
    from qgis.core import QgsRectangle
    from qgis.PyQt.QtGui import QColor

    carte.resize(600, 600)
    carte.setExtent(QgsRectangle(X0, Y1 - COTE, X0 + COTE, Y1))
    QApplication.processEvents()

    def cliquer(x: float, y: float, bouton=Qt.MouseButton.LeftButton) -> None:
        q = carte.getCoordinateTransform().transform(X0 + x, Y1 - COTE + y)
        for sorte in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
            QApplication.sendEvent(carte.viewport(), QMouseEvent(sorte, QPointF(q.x(), q.y()), QPointF(q.x(), q.y()), bouton, bouton, Qt.KeyboardModifier.NoModifier))
        QApplication.processEvents()

    # ── choisir sur la carte, comme quelqu'un qui découvre l'outil (retour de l'utilisateur, 2026-12-23) ──
    from qgis.gui import QgsMapToolPan

    def souris(sorte, x, y, bouton, tenus):
        QApplication.sendEvent(carte.viewport(), QMouseEvent(sorte, QPointF(x, y), QPointF(x, y), bouton, tenus, Qt.KeyboardModifier.NoModifier))

    def au_centre(fid):
        c = tumulus.getFeature(fid).geometry().centroid().asPoint()
        q = carte.getCoordinateTransform().transform(c)
        return q.x(), q.y()

    gauche, aucun, T = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, QEvent.Type
    avec_carte._vider_la_comparaison()
    avec_carte.montrer_entite(tumulus, fids[0])
    avec_carte._choisir_sur_la_carte()
    outil = avec_carte._outil
    dit = lambda: outil.bandeau.texte() if getattr(outil, "bandeau", None) is not None else ""  # noqa: E731
    verdict("choisir sur la carte : l'objet affiché est la première coupe, et la carte le dit",
            [c.objet for c in avec_carte._comparees] == [(tumulus.id(), fids[0])] and "1 coupe sur 6" in dit() and "Terminer" in dit(), dit())
    lire = lambda: outil.etiquette.text() if getattr(outil, "etiquette", None) is not None else ""  # noqa: E731
    souris(T.MouseMove, *au_centre(fids[1]), aucun, aucun)
    QTest.qWait(120)
    neuf_dit = lire()
    souris(T.MouseMove, *au_centre(fids[0]), aucun, aucun)
    QTest.qWait(120)
    verdict("survol : ajouter ou retirer, et quel objet", "Ajouter" in neuf_dit and f"n° {fids[1]}" in neuf_dit and "Retirer" in lire()
            and f"n° {fids[0]}" in lire(), f"{neuf_dit!r} {lire()!r}")
    la = au_centre(fids[1])
    for sorte, tenus in ((T.MouseButtonPress, gauche), (T.MouseButtonRelease, aucun), (T.MouseButtonDblClick, gauche), (T.MouseButtonRelease, aucun)):
        souris(sorte, *la, gauche, tenus)
    QApplication.processEvents()
    verdict("double-clic : l'objet est ajouté, pas ajouté puis retiré", [c.objet[1] for c in avec_carte._comparees] == [fids[0], fids[1]],
            str([c.nom for c in avec_carte._comparees]))
    souris(T.MouseMove, *au_centre(fids[2]), aucun, aucun)
    QTest.qWait(120)
    carte.grab().save(str(racine / "49_choisir_sur_la_carte.png"))
    avant, (x, y) = carte.extent(), au_centre(fids[2])
    souris(T.MouseButtonPress, x - 60, y - 40, gauche, gauche)
    for k in range(1, 7):
        souris(T.MouseMove, x - 60 + 10 * k, y - 40 + 40 * k / 6, aucun, gauche)
    souris(T.MouseButtonRelease, x, y, gauche, aucun)
    QApplication.processEvents()
    verdict("glisser déplace la carte et ne choisit rien", len(avec_carte._comparees) == 2 and abs(carte.extent().xMinimum() - avant.xMinimum()) > 1,
            f"{len(avec_carte._comparees)} {carte.extent().xMinimum() - avant.xMinimum():.1f}")
    carte.setExtent(avant)
    QApplication.processEvents()
    la = au_centre(fids[1])
    souris(T.MouseButtonPress, *la, gauche, gauche)
    souris(T.MouseButtonRelease, *la, gauche, aucun)
    QApplication.processEvents()
    verdict("retirer l'objet affiché : le panneau revient à un objet encore comparé", [c.objet[1] for c in avec_carte._comparees] == [fids[0]]
            and avec_carte._fid == fids[0] and avec_carte._comparee_affichee() == 0, f"{avec_carte._fid} {avec_carte._comparee_affichee()}")
    bouton_carte = getattr(avec_carte._bande_comparaison, "bouton_carte", None)
    enfonce = bouton_carte is not None and bouton_carte.isChecked()
    autre_outil = QgsMapToolPan(carte)
    carte.setMapTool(autre_outil)
    QApplication.processEvents()
    verdict("un autre outil de QGIS pris : le bouton « Sur la carte » se relève, le bandeau s'en va", enfonce and not bouton_carte.isChecked()
            and avec_carte._outil is None and getattr(outil, "bandeau", 1) is None, f"{enfonce} {avec_carte._outil}")
    if bouton_carte is not None:
        bouton_carte.click()
        repris = avec_carte._outil is not None and len(avec_carte._comparees) == 1
        bouton_carte.click()
        verdict("bouton « Sur la carte » de la barre : prend l'outil, puis le rend", repris and avec_carte._outil is None and carte.mapTool() is autre_outil)

    # Un trait proposé, cliqué loin du croisement : c'est lui qui est pris (question de l'utilisateur, 2026-12-23).
    avec_carte._vider_la_comparaison()
    avec_carte._choisir_sur_la_carte()
    avec_carte._vider_la_comparaison()
    outil = avec_carte._outil
    souris(T.MouseMove, *au_centre(fids[2]), aucun, aucun)
    QTest.qWait(120)
    verdict("comparaison vidée depuis le panneau : le compte de la carte suit", "0 coupe sur 6" in outil.bandeau.texte(), outil.bandeau.texte())
    proposition = avec_carte._proposition(tumulus, tumulus.getFeature(fids[2]))
    (xa, ya), (xb, yb) = proposition.coupes[1].points
    q = carte.getCoordinateTransform().transform(xa + 0.12 * (xb - xa), ya + 0.12 * (yb - ya))
    souris(T.MouseMove, q.x(), q.y(), aucun, aucun)
    QTest.qWait(120)
    carte.grab().save(str(racine / "50_choisir_le_petit_axe.png"))
    annonce = lire()
    souris(T.MouseButtonPress, q.x(), q.y(), gauche, gauche)
    souris(T.MouseButtonRelease, q.x(), q.y(), gauche, aucun)
    QApplication.processEvents()
    verdict("cliquer un autre trait de l'objet prend cette coupe-là", "Petit axe" in annonce and [c.nom.rpartition(" · ")[2] for c in avec_carte._comparees] == ["Petit axe"],
            f"{annonce!r} {[c.nom for c in avec_carte._comparees]}")
    # Objet pris sur la carte, puis « Libre », un angle, Entrée (retour de l'utilisateur, 2026-12-23).
    avec_carte._choisir_coupe(-1)
    avec_carte._direction.setFocus()
    avec_carte._direction.setValue(35)
    QApplication.processEvents()
    from qgis.PyQt.QtGui import QKeyEvent

    # Hors écran, Qt ne déclenche pas les raccourcis : on demande au champ s'il garde la touche pour lui.
    a_moi = QKeyEvent(T.ShortcutOverride, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier)
    a_moi.ignore()
    QApplication.sendEvent(avec_carte._direction, a_moi)
    QTest.keyClick(avec_carte._direction, Qt.Key.Key_Return)
    QApplication.processEvents()
    pris = [(c.numero, c.nom.rpartition(" · ")[2]) for c in avec_carte._comparees]
    verdict("pendant le choix, la coupe prise suit le réglage : « Libre » et son angle la remplacent", pris == [(1, "Libre 35°")]
            and avec_carte._comparee_affichee() == 0 and "Coupe 1" in outil.bandeau.texte(), f"{pris} {outil.bandeau.texte()}")
    verdict("Entrée dans le champ de l'angle valide l'angle, sans changer d'objet", a_moi.isAccepted() and avec_carte._fid == fids[2] and avec_carte._libre
            and avec_carte._outil is outil, f"{a_moi.isAccepted()} {avec_carte._fid}")
    avec_carte._choisir_coupe(0)
    avec_carte._ajouter_les_coupes([0, 1])
    verdict("les deux axes d'un même objet restent deux coupes", [c.nom.rpartition(" · ")[2] for c in avec_carte._comparees] == ["Grand axe", "Petit axe"],
            str([c.nom for c in avec_carte._comparees]))
    QTest.keyClick(carte, Qt.Key.Key_Return)
    QApplication.processEvents()
    fini = avec_carte._outil is None and avec_carte._fid == fids[2]
    avec_carte._choisir_coupe(-1)
    verdict("Entrée sur la carte termine le choix ; ensuite, régler la coupe affichée ne change plus la comparaison", fini
            and [c.nom.rpartition(" · ")[2] for c in avec_carte._comparees] == ["Grand axe", "Petit axe"],
            f"{fini} {avec_carte._fid} {[c.nom for c in avec_carte._comparees]}")
    avec_carte._choisir_coupe(0)
    avec_carte._vider_la_comparaison()
    avec_carte._ajouter_les_coupes([1])
    # Une coupe libre trop courte, sans ligne de sol, ne prive pas les autres (signalé par l'utilisateur, 2026-12-23).
    avec_carte._choisir_coupe(-1)
    avec_carte._longueur.setValue(avec_carte._longueur.minimum())
    courte = avec_carte._dessin.profil().sol is None
    dessin = avec_carte._dessin
    avec_carte._pente.setChecked(True)
    ecarts = [v for _k, serie in dessin._series() for _d, v in serie if v == v]
    siens = [z for z in dessin.affiche().altitudes if z == z]
    verdict("coupe affichée sans ligne de sol : « Retirer la pente » reste actif pour la comparaison", courte and avec_carte._pente.isEnabled()
            and dessin.en_ecarts() and max(map(abs, ecarts + siens)) < 5, f"{courte} {avec_carte._pente.isEnabled()} {siens[:2]} {ecarts[:2]}")
    verdict("… et la ligne d'état dit ce qui lui est retiré, et la longueur qu'il lui faut", "pente d'ensemble" in avec_carte._etat.texte()
            and "allongez-la à" in avec_carte._etat.texte(), avec_carte._etat.texte())
    avec_carte.grab().save(str(racine / "51_pente_sans_ligne_de_sol.png"))
    avec_carte._pente.setChecked(False)
    decochee = not dessin.en_ecarts()
    avec_carte._pente.setChecked(True)
    avec_carte.montrer_trait([(X0 + 25, Y1 - COTE + 160), (X0 + 55, Y1 - COTE + 160)], l93)
    avec_carte.supprimer_le_trait()
    libre_ici = avec_carte._pente.isEnabled()
    avec_carte._pente.setChecked(False)
    altitudes = not dessin.en_ecarts() and "Tracez" in dessin._message
    avec_carte._pente.setChecked(True)
    verdict("comparaison seule dans le dessin : la case marche aussi", decochee and libre_ici and altitudes and dessin.en_ecarts(), f"{decochee} {libre_ici} {altitudes}")
    avec_carte._longueur.setValue(80)
    avec_carte.montrer_entite(tumulus, fids[2])
    avec_carte._choisir_coupe(0)
    # La croix, ou un clic sur l'étiquette, de la coupe affichée (défaut signalé par l'utilisateur, 2026-12-23).
    for fid in (fids[0], fids[1]):
        avec_carte.montrer_entite(tumulus, fid)
        avec_carte._choisir_coupe(0)
        avec_carte._ajouter_a_la_comparaison()
    avec_carte._retirer_une_comparee(2)
    apres_croix = avec_carte._fid, avec_carte._comparee_affichee()
    avec_carte._basculer_une_comparee(1)
    apres_masque = avec_carte._fid, avec_carte._comparee_affichee()
    verdict("coupe affichée retirée par sa croix, ou masquée : elle quitte aussi le dessin", apres_croix == (fids[0], 1) and apres_masque == (fids[2], 0),
            f"{apres_croix} {apres_masque}")
    avec_carte._vider_la_comparaison()
    for x in (25, 35):
        avec_carte.montrer_trait([(X0 + x, Y1 - COTE + 160), (X0 + x + 30, Y1 - COTE + 160)], l93)
        avec_carte._ajouter_a_la_comparaison()
    avec_carte._retirer_une_comparee(1)
    verdict("trait affiché retiré par sa croix : seul l'autre trait comparé reste dessiné, et il se règle", avec_carte._comparee_affichee() == 0
            and avec_carte._dessin._courante == 0 and not avec_carte._dessin._series(), f"{avec_carte._trait} {avec_carte._dessin._courante}")
    avec_carte._lacher_l_outil()

    avec_carte._choisir_sur_la_carte()
    avec_carte._vider_la_comparaison()
    cliquer(100, 100)
    cliquer(160, 160)
    cliquer(100, 40)                                      # un talus, d'une autre couche
    noms = [c.nom for c in avec_carte._comparees]
    verdict("trois objets cliqués sur la carte, de deux couches : trois coupes", len(noms) == 3 and "Talus" in noms[2] and "Au milieu" in noms[2]
            and all("Grand axe" in n for n in noms[:2]), str(noms))
    cliquer(160, 160)
    verdict("un second clic retire l'objet", [c.numero for c in avec_carte._comparees] == [1, 3], avec_carte._etat.texte())
    cliquer(10, 10)
    verdict("un clic dans le vide est dit", "Aucun objet ici" in avec_carte._etat.texte())
    avec_carte._prise = "toutes"
    cliquer(40, 100)
    cliquer(160, 100)
    cliquer(100, 160)
    verdict("toutes les coupes de chaque objet, jusqu'à six", len(avec_carte._comparees) == 6 and "retirez-en une" in avec_carte._etat.texte(), str([c.nom for c in avec_carte._comparees]))
    cliquer(10, 10, Qt.MouseButton.RightButton)
    verdict("clic droit : l'outil est rendu", avec_carte._outil is None)
    avec_carte._vider_la_comparaison()
    avec_carte._prise = "petit"
    avec_carte.montrer_entite(tumulus, fids[0])
    tumulus.selectByIds(fids[:4])
    QApplication.processEvents()
    avec_carte._compter_la_selection()
    avec_carte._ajouter_la_selection()
    verdict("quatre objets sélectionnés : leur petit axe", [c.nom.split(" · ")[1] for c in avec_carte._comparees] == ["Petit axe"] * 4,
            avec_carte._action_selection.text())
    carte.grab().save(str(racine / "47_coupes_comparees_sur_la_carte.png"))
    # Mêmes pointillés que la coupe affichée, seule la couleur change (retour de l'utilisateur, 2026-12-23).
    def alternances(photo, coupe) -> int:
        """Combien de fois, le long du trait vu sur la carte, on passe de la couleur au liseré."""
        (xa, ya), (xb, yb) = coupe.points[0], coupe.points[-1]
        teinte, suite = QColor(coupe.couleur), []
        for i in range(400):
            q = carte.getCoordinateTransform().transform(xa + (xb - xa) * i / 399, ya + (yb - ya) * i / 399)
            vu = photo.pixelColor(round(q.x() * photo.devicePixelRatio()), round(q.y() * photo.devicePixelRatio()))
            suite.append(abs(vu.red() - teinte.red()) + abs(vu.green() - teinte.green()) + abs(vu.blue() - teinte.blue()) < 90)
        return sum(a != b for a, b in zip(suite, suite[1:]))

    photo = carte.grab().toImage()
    sauts = [alternances(photo, c) for c in avec_carte._comparees]
    verdict("sur la carte : les coupes comparées ont les pointillés de la coupe affichée, seule la couleur change",
            len(sauts) == 4 and min(sauts) >= 6 and all(b.width() == avec_carte._bande.width() and li.width() == avec_carte._lisere.width()
                                                        for _c, li, b, *_r in avec_carte._sur_la_carte), str(sauts))
    # « Supprimer » avec une comparaison en cours : elle reste dessinée (retour de l'utilisateur, 2026-12-23).
    dessin = avec_carte._dessin
    avec_carte.montrer_trait([(X0 + 25, Y1 - COTE + 160), (X0 + 55, Y1 - COTE + 160)], l93)
    avec_carte.supprimer_le_trait()
    QApplication.processEvents()
    avec_carte.grab().save(str(racine / "48_trait_supprime_comparaison_dessinee.png"))
    vue_du_dessin = dessin.grab().toImage()
    teintes = {vue_du_dessin.pixelColor(x, y).name() for x in range(60, dessin.width(), 2) for y in range(20, dessin.height() - 20)}
    verdict("trait supprimé : les coupes comparées restent dessinées, sans coupe affichée",
            all(c.couleur in teintes for c in avec_carte._comparees) and avec_carte._trait is None and not dessin.a_une_coupe()
            and dessin.profil() is None and avec_carte._bouton_export.isEnabled(), str([c.couleur in teintes for c in avec_carte._comparees]))
    milieu = QPointF(dessin.width() / 2, dessin.height() / 2)
    QApplication.sendEvent(dessin, QMouseEvent(QEvent.Type.MouseMove, milieu, milieu, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
    vus = sum(e[-1].isVisible() for e in avec_carte._sur_la_carte)
    QApplication.sendEvent(dessin, QMouseEvent(QEvent.Type.MouseButtonPress, milieu, milieu, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    verdict("comparaison seule : le survol montre le point sur chaque trait ; un clic ne pose pas de marque, et le dit",
            vus == 4 and not dessin.marques() and "marque" in avec_carte._etat.texte(), f"{vus} {dessin.marques()} {avec_carte._etat.texte()}")
    for c in avec_carte._comparees:
        avec_carte._basculer_une_comparee(c.style)
    verdict("comparaison seule, toutes masquées : le message revient", dessin._profil is None and "Tracez un trait" in dessin._message, dessin._message)
    for c in avec_carte._comparees:
        avec_carte._basculer_une_comparee(c.style)
    avec_carte.montrer_trait([(X0 + 25, Y1 - COTE + 160), (X0 + 55, Y1 - COTE + 160)], l93)
    avec_carte.montrer_entite(tumulus, fids[3])
    verdict("retour d'un trait au même objet : sa coupe se montre", avec_carte._mode == "detections" and avec_carte._dessin.a_une_coupe())
    # L'objet montré garde son vrai trait (pointillé d'un « douteux ») : QGIS trace un objet sélectionné en fin et plein.
    from qgis.core import QgsMapRendererSequentialJob, QgsMapSettings, QgsSingleSymbolRenderer

    def rendu():
        reglages = QgsMapSettings(carte.mapSettings())
        reglages.setLayers([tumulus])                     # l'image du projet les cacherait
        travail = QgsMapRendererSequentialJob(reglages)
        travail.start()
        travail.waitForFinished()
        return travail.renderedImage()

    d_origine = tumulus.renderer().clone()
    tumulus.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": "0,0,0,0", "outline_color": "251,178,93,255", "outline_width": "0.6", "outline_style": "dash"})))
    avec_carte.montrer_entite(tumulus, fids[0])
    montree = rendu()
    tumulus.selectByIds(fids[:2])
    QApplication.processEvents()
    plusieurs = rendu()
    tumulus.removeSelection()
    libre = rendu()
    verdict("l'objet montré garde le trait de son niveau (pointillé compris)", montree == libre)
    verdict("plusieurs objets sélectionnés se distinguent sur la carte", plusieurs != libre)
    avec_carte.montrer_entite(tumulus, fids[0])
    avec_carte.ranger()
    verdict("panneau fermé : QGIS dessine à nouveau la sélection", rendu() != libre)
    avec_carte.afficher()
    tumulus.setRenderer(d_origine)
    # Un niveau coché dans la légende pendant la revue : ses détections entrent dans le parcours.
    from qgis.core import QgsCategorizedSymbolRenderer, QgsLayerTreeModel, QgsRendererCategory

    ancien = tumulus.renderer().clone()
    tumulus.setRenderer(QgsCategorizedSymbolRenderer("fiabilite", [
        QgsRendererCategory(n, QgsFillSymbol.createSimple({}), n, n == "Probable") for n in ("Probable", "Possible", "Douteux")]))
    modele = QgsLayerTreeModel(projet.layerTreeRoot())
    legende = {str(n.data(Qt.ItemDataRole.DisplayRole)).split(" ")[0]: n
               for n in modele.layerLegendNodes(projet.layerTreeRoot().findLayer(tumulus.id()))}
    avec_carte._passer.setChecked(False)
    avec_carte.montrer_entite(tumulus, fids[0])
    au_depart = len(avec_carte._fids_de(tumulus))
    legende["Douteux"].setData(Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
    fin = time.monotonic() + 0.6
    while time.monotonic() < fin:
        QApplication.processEvents()
    compteur = avec_carte._rang.text()
    avec_carte._suivante.click()
    verdict("un niveau coché dans la légende entre aussitôt dans la revue, et le compteur suit",
            au_depart == 2 and "sur 5" in compteur and avec_carte._fid == fids[1], f"{au_depart} puis « {compteur} », objet {avec_carte._fid}")
    legende["Douteux"].setData(Qt.CheckState.Unchecked, Qt.ItemDataRole.CheckStateRole)
    avec_carte._suivante.click()
    verdict("décoché : la revue revient aux niveaux affichés", avec_carte._fid in (fids[0], fids[5]), f"objet {avec_carte._fid}")
    tumulus.setRenderer(ancien)
    avec_carte._passer.setChecked(True)
    avec_carte.montrer_entite(tumulus, fids[3])
    # ── les emplacements comparés, sur la carte tant que la fenêtre est ouverte ──────────────────────
    avec_carte.montrer_entite(tumulus, fids[0])
    avec_carte._montrer_le_terrain_voisin()
    dessines = len(getattr(avec_carte, "_voisins_sur_la_carte", []))
    carte.grab().save(str(racine / "42_terrain_voisin_sur_la_carte.png"))
    avec_carte._voisin.close()
    QApplication.processEvents()
    verdict("terrain voisin : les emplacements sont sur la carte, et la quittent avec la fenêtre",
            dessines >= 8 and not avec_carte._voisins_sur_la_carte, str(dessines))
    # ── les pieds tirés se suivent sur la carte et sur la vue 3D (demande de l'utilisateur, 2026-12-23) ─
    from types import SimpleNamespace

    from qgis.PyQt.QtCore import QTimer

    from archeo.src.ui import vue_3d

    recus: list = []
    avec_carte.montrer_entite(tumulus, fids[0])
    avec_carte.show()
    QApplication.processEvents()
    avec_carte._vue3d = SimpleNamespace(ouverte=lambda: True, montrer=lambda *_a, **_k: None,
                                        tracer=lambda _segment, _repere=None, pieds=(), marques=(): recus.append(len(pieds)))
    avec_carte._minuteur_3d = QTimer(avec_carte)
    avec_carte._minuteur_3d.setSingleShot(True)
    avec_carte._minuteur_3d.setInterval(60)
    avec_carte._minuteur_3d.timeout.connect(lambda: avec_carte._tracer_3d(None))
    trace = avec_carte._dessin
    zone, X = trace._zone(), trace._echelle()[4]
    x, y = X(trace.profil().emprise()[0]), zone.bottom() - 8

    def cote_sur_la_carte():
        bande = getattr(avec_carte, "_bande_des_pieds", None)
        return bande.asGeometry().asMultiPolyline() if bande is not None and bande.isVisible() and bande.asGeometry() is not None \
            and not bande.asGeometry().isEmpty() else []

    def glisser(sorte, x) -> None:
        QApplication.sendEvent(trace, QMouseEvent(sorte, QPointF(x, y), QPointF(trace.mapToGlobal(QPoint(round(x), round(y)))),
                                                  Qt.MouseButton.NoButton if sorte == QEvent.Type.MouseMove else Qt.MouseButton.LeftButton,
                                                  Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))

    au_repos, places, pendant = cote_sur_la_carte(), [], len(recus)
    glisser(QEvent.Type.MouseButtonPress, x)
    for pas in range(1, 13):                        # sans jamais s'arrêter : la vue 3D suit pendant le geste, pas après
        glisser(QEvent.Type.MouseMove, x + 6 * pas)
        places.append(cote_sur_la_carte()[0][0] if cote_sur_la_carte() else None)
        fin = time.monotonic() + 0.03
        while time.monotonic() < fin:
            QApplication.processEvents()
    pendant = [n for n in recus[pendant:]]
    glisser(QEvent.Type.MouseButtonRelease, x + 72)
    a, b = trace.profil().emprise()
    lignes = cote_sur_la_carte()
    longueur = lignes[0][0].distance(lignes[0][-1]) if lignes else 0
    verdict("pieds tirés : la ligne de cote circule sur la carte, à la même largeur que sur la coupe",
            not au_repos and None not in places and len(set((round(q.x(), 1), round(q.y(), 1)) for q in places if q)) > 5
            and len(lignes) == 3 and abs(longueur - (b - a)) < 0.6, f"{len(set(map(str, places)))} places, {longueur:.1f} m pour {b - a:.1f} m")
    verdict("… et sur la vue 3D, pendant le geste", len([n for n in pendant if n == 3]) >= 3, str(pendant))
    capture_carte = carte.grab().save(str(racine / "41_pieds_sur_la_carte.png"))
    recus.clear()
    avec_carte._revenir_au_contour()
    verdict("revenus au contour : la carte et la vue 3D n'en gardent rien", capture_carte and not cote_sur_la_carte() and recus and recus[-1] == 0, str(recus))
    avec_carte._vue3d = None
    vue = vue_3d.Vue3D(None)
    vue._mnt, vue.ouverte, vue._couches = mnt, lambda: True, lambda: None
    segment = ((X0 + 80, Y1 - 100), (X0 + 120, Y1 - 100))
    vue.tracer(segment, (X0 + 100, Y1 - 100), pieds=[list(segment)] * 3)
    roles = sorted(f["role"] for f in vue._trait.getFeatures()) if vue._trait.fields().count() else []
    verdict("vue 3D : le trait, le point survolé et les pieds, chacun dans son style", roles == ["pied"] * 3 + ["repere", "trait"], str(roles))
    # ── la vue 3D sur un trait tracé et sur un objet de l'utilisateur (demande du 2026-12-23) ─────────
    from qgis._3d import Qgs3DMapSettings
    from qgis.core import QgsVector3D

    class Camera:
        vise = None

        def setLookingAtMapPoint(self, point, distance, inclinaison, cap):  # noqa: N802 — QGIS
            self.vise, self._pose = (point.x(), point.y(), point.z()), (distance, inclinaison, cap)

        distance, pitch, yaw = (lambda self: self._pose[0]), (lambda self: self._pose[1]), (lambda self: self._pose[2])
        lookingAtPoint = lambda self: QgsVector3D(0, 0, 0)  # noqa: E731, N815

    fausse = SimpleNamespace(reglages=Qgs3DMapSettings(), camera=Camera())
    fausse.mapSettings, fausse.cameraController = (lambda: fausse.reglages), (lambda: fausse.camera)
    ouvertes: list = []

    def creer(_nom):
        ouvertes.append(fausse)
        return fausse

    vue = vue_3d.Vue3D(SimpleNamespace(createNewMapCanvas3D=creer, mapCanvases3D=lambda: list(ouvertes), mapCanvas=lambda: carte, mainWindow=lambda: None))
    avec_carte.brancher_3d(vue)
    avec_carte._souris_3d.setChecked(False)
    avec_carte._mode, avec_carte._trait = "trait", None
    avec_carte._actualiser()
    verdict("vue 3D, aucun trait : bouton grisé, et l'infobulle le dit", not avec_carte._bouton_3d.isEnabled() and "trait" in avec_carte._bouton_3d.toolTip(),
            avec_carte._bouton_3d.toolTip())
    coude = [(X0 + 60, Y1 - 100), (X0 + 100, Y1 - 100), (X0 + 100, Y1 - 60)]
    avec_carte.montrer_trait(coude, l93)
    actif = avec_carte._bouton_3d.isEnabled()
    avec_carte._voir_3d()

    def en_3d(role):
        return [[(round(q.x(), 1), round(q.y(), 1)) for q in (g.asMultiPolyline()[0] if g.isMultipart() else g.asPolyline())]
                for g in (f.geometry() for f in vue._trait.getFeatures() if f["role"] == role)] if vue._trait is not None else []

    verdict("vue 3D sur un trait tracé : elle s'ouvre, centrée sur lui, avec tous ses tronçons",
            actif and len(ouvertes) == 1 and fausse.camera.vise is not None and math.hypot(fausse.camera.vise[0] - X0 - 80, fausse.camera.vise[1] - Y1 + 80) < 1
            and en_3d("trait") == [[(round(x, 1), round(y, 1)) for x, y in coude]], f"{actif} {len(ouvertes)} {fausse.camera.vise} {en_3d('trait')}")
    vue.tracer(tuple(coude), (X0 + 100, Y1 - 80))
    tiret = en_3d("repere")
    verdict("vue 3D : sur un trait brisé, le point survolé est en travers de son tronçon", bool(tiret) and abs(tiret[0][0][1] - tiret[0][1][1]) < 0.2
            and abs(tiret[0][0][0] - tiret[0][1][0]) > 2, str(tiret))
    avec_carte.montrer_trait([(X0 + 20, Y1 - 40), (X0 + 60, Y1 - 40)], l93)
    verdict("vue 3D : un autre trait, elle le suit", fausse.camera.vise is not None and math.hypot(fausse.camera.vise[0] - X0 - 40, fausse.camera.vise[1] - Y1 + 40) < 1 and len(en_3d("trait")) == 1,
            str(fausse.camera.vise))
    avec_carte._pieds_poses(10.0, 25.0)
    mesuree = cote_sur_la_carte()
    avec_carte.supprimer_le_trait()
    verdict("trait mesuré puis supprimé : la ligne de cote quitte aussitôt la carte", len(mesuree) == 3 and not cote_sur_la_carte(),
            f"{len(mesuree)} lignes avant, {len(cote_sur_la_carte())} après")
    avec_carte.montrer_trait([(X0 + 20, Y1 - 40), (X0 + 60, Y1 - 40)], l93)
    avec_carte._pieds_poses(10.0, 25.0)
    mesuree = cote_sur_la_carte()
    tumulus.removeSelection()
    avec_carte._couche, avec_carte._mode = tumulus, "detections"
    avec_carte._actualiser()
    verdict("trait mesuré, puis plus rien à montrer : elle la quitte de même", len(mesuree) == 3 and not cote_sur_la_carte(), str(len(cote_sur_la_carte())))
    avec_carte.montrer_trait([(X0 + 20, Y1 - 40), (X0 + 60, Y1 - 40)], l93)
    avec_carte.supprimer_le_trait()
    verdict("vue 3D : le trait supprimé quitte aussi le relief", vue._trait is not None and not en_3d("trait"), str(en_3d("trait")))
    # ── les marques de la coupe, sur la carte et sur le relief (demande du 2026-12-23) ────────────────
    def attendre(ms=250):
        fin = time.monotonic() + ms / 1000
        while time.monotonic() < fin:
            QApplication.processEvents()

    def sur_la_carte():
        return [(m._lettre, round(m._bout.x(), 1), round(m._bout.y(), 1)) for m in getattr(avec_carte, "_marques_carte", []) if m.isVisible()]

    def sur_le_relief():
        couche = getattr(vue, "_marques", None)
        return [(str(f["numero"]), round(f.geometry().asPoint().x(), 1), round(f.geometry().asPoint().y(), 1)) for f in couche.getFeatures()] if couche is not None else []

    avec_carte.montrer_trait(coude, l93)
    carte.setExtent(QgsRectangle(X0 + 40, Y1 - 120, X0 + 120, Y1 - 40))
    xy = avec_carte._dessin.profil().xy
    choisies = [10, len(xy) // 2, len(xy) - 10]
    voulues = [(str(k + 1), round(xy[i][0], 1), round(xy[i][1], 1)) for k, i in enumerate(choisies)]
    avec_carte._dessin._poser_les_marques(choisies)
    attendre()
    verdict("marques de la coupe : ni sur la carte ni en 3D par défaut", not sur_la_carte() and not sur_le_relief(), f"{sur_la_carte()} {sur_le_relief()}")
    if hasattr(avec_carte, "_marques_case"):
        avec_carte._marques_case.setChecked(True)
    attendre()
    verdict("marques de la coupe : numérotées au même endroit sur la carte", sur_la_carte() == voulues, f"{sur_la_carte()} / {voulues}")
    verdict("… et sur la vue 3D, la case cochée", sur_le_relief() == voulues and getattr(vue, "_marques", None) in fausse.reglages.layers(), str(sur_le_relief()))
    carte.grab().save(str(racine / "45_marques_sur_la_carte.png"))
    if getattr(vue, "_marques", None) is not None:
        reglages = QgsMapSettings()
        reglages.setLayers([vue._marques, vue._trait, mnt])
        reglages.setDestinationCrs(l93)
        reglages.setExtent(QgsRectangle(X0 + 40, Y1 - 120, X0 + 120, Y1 - 40))
        reglages.setOutputSize(carte.size())
        travail = QgsMapRendererSequentialJob(reglages)
        travail.start()
        travail.waitForFinished()
        travail.renderedImage().save(str(racine / "46_marques_en_3d.png"))
    avec_carte._dessin._poser_les_marques(choisies[1:])
    attendre()
    verdict("une marque retirée : les autres sont renumérotées partout", [m[0] for m in sur_la_carte()] == ["1", "2"] == [m[0] for m in sur_le_relief()]
            and sur_la_carte()[0][1:] == voulues[1][1:], f"{sur_la_carte()} {sur_le_relief()}")
    avec_carte._trait_case.setChecked(False)
    cachees = sur_la_carte()
    avec_carte._trait_case.setChecked(True)
    verdict("« Trait de coupe » décoché : les marques partent avec lui, et reviennent", cachees == [] and len(sur_la_carte()) == 2, f"{cachees} {sur_la_carte()}")
    avec_carte.supprimer_le_trait()
    attendre()
    verdict("coupe supprimée : ses marques quittent la carte et le relief", not sur_la_carte() and not sur_le_relief(), f"{sur_la_carte()} {sur_le_relief()}")
    objet = next(points.getFeatures())
    avec_carte.montrer_entite(points, objet.id())
    centre = avec_carte._geometrie.centroid
    verdict("vue 3D sur un objet de l'utilisateur : elle le suit, sans le remplir de jaune",
            avec_carte._bouton_3d.isEnabled() and fausse.camera.vise is not None and math.hypot(fausse.camera.vise[0] - centre.x, fausse.camera.vise[1] - centre.y) < 1
            and not any(getattr(c, "selectedFeatureCount", lambda: 0)() for c in fausse.reglages.layers()), f"{fausse.camera.vise} {centre}")
    avec_carte.montrer_entite(tumulus, fids[1])
    centre = avec_carte._geometrie.centroid
    verdict("vue 3D : retour à une détection, elle la suit", fausse.camera.vise is not None and math.hypot(fausse.camera.vise[0] - centre.x, fausse.camera.vise[1] - centre.y) < 6
            and len(en_3d("trait")) == 1, f"{fausse.camera.vise} {centre}")
    avec_carte._habillage.setCurrentIndex(avec_carte._habillage.findData("ombre"))
    vue.habillage = "couches"                       # la vue y revient seule quand l'image choisie n'existe plus
    avec_carte.montrer_entite(tumulus, fids[2])
    verdict("vue 3D : la liste d'habillage dit celui de la vue", avec_carte._habillage.currentData() == vue.habillage, f"{avec_carte._habillage.currentData()} {vue.habillage}")
    ouvertes.clear()
    avec_carte._suivre_la_vue()
    vue._ecouter_la_carte(False)
    avec_carte._vue3d = None
    avec_carte.montrer_entite(tumulus, fids[3])
    # Fenêtre de QGIS réduite puis rouverte : le panneau est rangé, puis réaffiché.
    trois_marques(avec_carte)
    marques = avec_carte._dessin.marques()
    avec_carte.afficher()
    verdict("panneau ouvert : sélection en contour seul", carte.selectionColor().alpha() == 0)
    carte.setSelectionColor(QColor(255, 255, 0))          # ce que fait QGIS en ouvrant un projet, panneau déjà affiché
    avec_carte._suivante.click()
    verdict("projet ouvert avec le panneau affiché : la sélection repasse en contour seul", carte.selectionColor().alpha() == 0)
    avec_carte.ranger()
    verdict("panneau fermé : la couleur de sélection du projet est rendue", carte.selectionColor() == QColor(255, 255, 0), carte.selectionColor().name())
    avec_carte.afficher()
    avec_carte.montrer_entite(tumulus, fids[3])
    trois_marques(avec_carte)
    marques = avec_carte._dessin.marques()
    verdict("ouvrir le panneau ne vide pas la sélection", tumulus.selectedFeatureIds() == [fids[3]])
    avec_carte.ranger()
    avec_carte.afficher()
    QApplication.processEvents()
    verdict("QGIS réduit puis rouvert : la même coupe, avec ses marques",
            avec_carte._fid == fids[3] and avec_carte._dessin.a_une_coupe() and len(marques) == 3 and avec_carte._dessin.marques() == marques,
            f"objet {avec_carte._fid}, marques {avec_carte._dessin.marques()}")
    # « Seulement les « peut-être », à revoir », avec « Passer les détections déjà validées » cochée.
    tumulus.startEditing()
    for fid in (fids[1], fids[3], fids[4]):
        tumulus.changeAttributeValue(fid, idx, "peut-être")
    avec_carte._lot_choisi("toutes")
    avec_carte._passer.setChecked(True)
    avec_carte.montrer_entite(tumulus, fids[0])
    avec_carte._lot_choisi("peut-etre")
    vus = [avec_carte._fid]
    for _ in range(3):
        avec_carte._suivante.click()
        vus.append(avec_carte._fid)
    verdict("lot « peut-être » : la première se montre aussitôt, « Suivante » les passe toutes", vus == [fids[1], fids[3], fids[4], fids[1]],
            f"{vus} · {avec_carte._rang.text()} · {avec_carte._etat.texte()}")
    tumulus.changeAttributeValue(fids[1], idx, "oui")
    avec_carte._suivante.click()
    tumulus.changeAttributeValue(fids[3], idx, "non")
    avec_carte._suivante.click()
    avec_carte._suivante.click()
    verdict("lot « peut-être » : une détection tranchée sort de la revue, la dernière est dite",
            avec_carte._fid == fids[4] and "seul « peut-être »" in avec_carte._etat.texte(), avec_carte._etat.texte())
    tumulus.changeAttributeValue(fids[4], idx, "oui")
    avec_carte._suivante.click()
    verdict("lot « peut-être » : fini, et c'est dit", "Plus de « peut-être »" in avec_carte._etat.texte(), avec_carte._etat.texte())
    tumulus.rollBack()
    avec_carte._lot_choisi("toutes")
    # Les lots et leur nombre ; « visibles » garde la carte du moment du choix, que « Suivante » recadre.
    carte.setExtent(QgsRectangle(X0, Y1 - COTE + 80, X0 + 120, Y1 - COTE + 120))      # la bande des buttes de l'ouest
    QApplication.processEvents()
    avec_carte._compter_les_lots()
    lots = {a.data(): a for a in avec_carte._menu_lots.actions() if a.data()}
    textes = [a.text() for a in avec_carte._menu_lots.actions() if a.text()]
    verdict("chaque lot dit son nombre, un lot vide est grisé, trois titres", "Les « oui », à relire (5)" in textes and "Les « non », à relire (0)" in textes
            and not lots["non"].isEnabled() and lots["oui"].isEnabled() and all(t in textes for t in ("Votre verdict", "La détection", "La carte")), str(textes))
    avec_carte._menu_lots.popup(avec_carte.mapToGlobal(avec_carte.rect().topLeft()))
    QApplication.processEvents()
    avec_carte._menu_lots.grab().save(str(racine / "15_menu_des_lots.png"))
    avec_carte._menu_lots.close()
    avec_carte._passer.setChecked(False)
    visibles = int(lots["visibles"].text().split("(")[-1].rstrip(")"))
    lots["visibles"].trigger()
    vus = {avec_carte._fid}
    for _ in range(6):
        avec_carte._suivante.click()
        vus.add(avec_carte._fid)
    verdict("lot « visibles sur la carte » : la carte du choix, pas celle que « Suivante » recadre",
            0 < visibles < 6 and len(vus) == visibles == len(avec_carte._fids_de(tumulus)), f"{visibles} annoncées, vues {sorted(vus)}")
    avec_carte._passer.setChecked(True)
    lots["oui"].trigger()
    vus = {avec_carte._fid}
    for _ in range(5):
        avec_carte._suivante.click()
        vus.add(avec_carte._fid)
    verdict("lot des « oui » : tous relus, « Passer… » cochée", len(vus) == 5, str(sorted(vus)))
    lots["toutes"].trigger()
    # ── aucune étiquette sur la courbe (retour de l'utilisateur, 2026-12-23) ────────────────────────
    from qgis.PyQt.QtCore import QRectF

    couvertes, vues = [], 0
    for largeur, hauteur in ((1280, 330), (760, 330), (1280, 260)):
        panneau.resize(largeur, hauteur)
        for redresse in (True, False):
            panneau._pente.setChecked(redresse)
            for couche, fid in ((tumulus, fids[0]), (tumulus, fids[4]), (talus, 1), (talus, 2)):
                panneau.montrer_entite(couche, fid)
                n = len(dessin.profil().distances)
                dessin._poser_les_marques([n // 3, n // 2])
                for cle in ("haut", "mi", "flanc", "corde", "reliefs"):
                    if panneau._mesure != cle:
                        panneau._actions_mesures[cle].trigger()
                    dessin.grab()
                    X, Y = dessin._echelle()[4:]
                    courbe = [(X(d), Y(z)) for d, z in zip(dessin.affiche().distances, dessin.affiche().altitudes) if z == z]
                    for quoi, cadre in getattr(dessin, "etiquettes", [("aucune", dessin.rect())]):
                        vues += 1
                        if any(cadre.contains(QPointF(x, y)) if isinstance(cadre, QRectF) else True for x, y in courbe):
                            couvertes.append((quoi, cle, couche.name(), fid, largeur, hauteur, redresse))
    panneau.resize(1280, 330)
    dessin._effacer_les_marques()
    panneau._pente.setChecked(True)
    verdict("aucune étiquette ne cache la courbe : mesure, marques, ligne de sol", not couvertes and vues > 100, f"{len(couvertes)} sur {vues} : {couvertes[:4]}")
    # ── la ligne de cote : d'un pied à l'autre, sous la courbe (choix de l'utilisateur, 2026-12-23) ───
    from qgis.PyQt.QtGui import QPalette

    def sous_la_courbe() -> tuple:
        """(la cote est-elle dessinée, la place laissée sous le point le plus bas de la courbe)."""
        QApplication.processEvents()
        zone, _bas, _haut, _exag, X, Y = dessin._echelle()
        accent, image = dessin.palette().color(QPalette.ColorRole.Highlight).hslHue(), dessin.grab().toImage()
        a, b = dessin.profil().emprise()
        bleus = sum(abs(image.pixelColor(x, y).hslHue() - accent) < 12 and image.pixelColor(x, y).hslSaturation() > 90 for x in range(round(X(a)) + 16, round(X(b)) - 16) for y in range(round(zone.bottom()) - 14, round(zone.bottom())))
        return bleus > (X(b) - X(a)) / 3, zone.bottom() - max(Y(z) for z in dessin.affiche().altitudes if z == z)

    vues = []
    if panneau._mesure:
        panneau._actions_mesures[panneau._mesure].trigger()
    for k in range(3):
        panneau.montrer_entite(tumulus, fids[k])
        vues.append(sous_la_courbe())
    capture("39_ligne_de_cote")
    verdict("ligne de cote entre les pieds, sous la courbe, jamais dessus", all(vu and place >= 17 for vu, place in vues), str(vues))
    # ── la zone colorée reste sur la détection ; un bouton ramène les pieds (2026-12-23) ─────────────
    panneau._vider_la_comparaison()
    panneau.montrer_entite(tumulus, fids[0])
    panneau._choisir_coupe(0)
    panneau._revenir_au_contour()
    dessin._effacer_les_marques()
    QApplication.processEvents()
    retour, contour = getattr(dessin, "_bouton_revenir", None), dessin.profil().emprise()

    def teinte(d: float):
        """La couleur du fond de la coupe à la distance ``d``, juste sous le haut du tracé (hors du mot écrit)."""
        QApplication.processEvents()
        zone, X = dessin._zone(), dessin._echelle()[4]
        return dessin.grab().toImage().pixelColor(round(X(d)), round(zone.top()) + 22).lightness()

    dans, hors_zone = contour[0] + 1.25, contour[0] - 1.25
    couleurs, avant_geste = (teinte(dans), teinte(hors_zone)), (dessin.geometry(), bandeau.geometry())
    verdict("pieds au contour : pas de bouton", retour is not None and not retour.isVisible())
    tirer(0, 3.0)
    tirer(1, 2.0)
    bouge = dessin.profil().emprise()
    verdict("pieds déplacés : la zone colorée reste sur la détection", bouge != contour and couleurs[1] - couleurs[0] > 15
            and teinte(hors_zone) - teinte(dans) > 15, f"{contour} → {bouge} ; {couleurs} → {(teinte(dans), teinte(hors_zone))}")
    dessin._poser_les_marques([5, 20])
    capture("40_revenir_au_contour")
    verdict("le bouton paraît dans le dessin, à côté d'« Effacer les marques », sans rien déplacer",
            retour is not None and retour.isVisible() and dessin.rect().contains(retour.geometry()) and not retour.geometry().intersects(dessin._bouton_effacer.geometry())
            and avant_geste == (dessin.geometry(), bandeau.geometry()))
    if retour is not None:
        retour.click()
    verdict("un clic remet les pieds au contour, et le bouton s'en va", dessin.profil().emprise() == contour and retour is not None and not retour.isVisible()
            and cr.AU_CONTOUR in bandeau.texte(), bandeau.texte())
    dessin._effacer_les_marques()
    # ── ce que le banc de gestes au hasard a trouvé (2026-12-23) ────────────────────────────────────
    from qgis.PyQt.QtGui import QFont, QFontMetrics

    def vue(p) -> tuple:
        return (p._fid, p._dessin._export[2], p._dessin.marques(), p._position, p._speciale, p._libre, [tuple(q) for q in p._trait_montre],
                sorted(p._couche.selectedFeatureIds()))

    panneau.montrer_entite(talus, sorted(f.id() for f in talus.getFeatures())[1])
    panneau._glissiere.setValue(370)
    panneau._dessin._poser_les_marques([5, 20])
    avant = vue(panneau)
    panneau.ecrire_des_planches(str(racine / "planche_vue.pdf"))
    verdict("une planche rend la coupe, sa place sur le tracé et les marques telles quelles", vue(panneau) == avant, f"{avant} → {vue(panneau)}")
    panneau.montrer_entite(tumulus, fids[0])
    panneau._choisir_coupe(1)
    panneau._dessin._poser_les_marques([5, 20])
    tumulus.selectByIds(fids[:2])
    avant = vue(panneau)
    panneau.ecrire_des_planches(str(racine / "planches_vue.pdf"), quoi="oui")
    verdict("les planches des « oui » aussi, et la sélection", vue(panneau) == avant, f"{avant} → {vue(panneau)}")

    panneau._pieds[panneau._cle_de_la_coupe()] = (12.0, 30.0)
    panneau._tracer()
    tumulus.removeSelection()
    panneau._actualiser()
    verdict("sans coupe montrée, « Revenir au contour » est grisé", not panneau._action_contour.isEnabled())
    panneau.montrer_entite(tumulus, fids[1])
    calcul, panneau._coupe_courante = panneau._coupe_courante, lambda: 1 / 0
    panneau.montrer_entite(tumulus, fids[0])
    verdict("coupe impossible à calculer : le bandeau ne garde pas les mesures d'avant", panneau._bandeau.texte() == "", panneau._bandeau.texte())
    panneau._coupe_courante = calcul

    panneau.montrer_trait([(X0 + 50, Y1 - 50)] * 2, l93)
    verdict("un trait sans longueur : refusé, et dit", not panneau._dessin.a_une_coupe() and "trop court" in panneau._dessin._message, panneau._dessin._message)
    panneau.montrer_trait([(X0 + 60, Y1 - 100), (X0 + 140, Y1 - 100)], l93)
    if panneau._mesure:
        panneau._actions_mesures[panneau._mesure].trigger()
    panneau._mesure_guidee = False
    panneau._actions_mesures["haut"].trigger()
    demande = bool(panneau._dessin._consigne)
    panneau._actions_mesures["haut"].trigger()
    verdict("mesure en attente de ses pieds : la redemander l'abandonne", demande and not panneau._dessin._consigne and not panneau._mesure,
            f"{demande} {panneau._dessin._consigne!r} {panneau._mesure!r}")

    # ── la coche de « Mesurer ▾ » dit ce qui est dessiné ou attendu (retour de l'utilisateur, 2026-12-23) ──
    def cochees():
        return [c for c, a in panneau._actions_mesures.items() if a.isChecked()]

    panneau.montrer_trait([(X0 + 60, Y1 - 100), (X0 + 140, Y1 - 100)], l93)
    panneau._actions_mesures["haut"].trigger()
    attendue = cochees()
    n = len(panneau._dessin.profil().distances)
    panneau._poser_les_limites(panneau._dessin.profil().distances[n // 3], panneau._dessin.profil().distances[2 * n // 3])
    mesuree, texte = cochees(), panneau._bandeau.texte()
    panneau._revenir_au_contour()
    oubliee = cochees()
    panneau._actions_mesures["haut"].trigger()
    verdict("limites oubliées : la mesure n'est plus cochée, et un clic la relance", attendue == mesuree == ["haut"] and "Hauteur" in texte and oubliee == []
            and cochees() == ["haut"] and "pied" in panneau._dessin._consigne, f"{attendue} {mesuree} {oubliee} {cochees()} {panneau._dessin._consigne!r}")
    panneau._actions_mesures["haut"].trigger()
    panneau.montrer_entite(tumulus, fids[1])
    panneau._actions_mesures["haut"].trigger()
    sur_objet = cochees()
    panneau.montrer_trait([(X0 + 60, Y1 - 100), (X0 + 140, Y1 - 100)], l93)
    sur_trait = cochees()
    panneau.montrer_entite(tumulus, fids[1])
    verdict("un trait sans limites n'hérite d'aucune coche, l'objet retrouve la sienne", sur_objet == ["haut"] and sur_trait == [] and cochees() == ["haut"],
            f"{sur_objet} {sur_trait} {cochees()}")
    panneau._actions_mesures["haut"].trigger()

    # ── un réglage affiché comme actif fait quelque chose, ou le panneau dit pourquoi non (2026-12-23) ─────
    brise = [(X0 + 60, Y1 - 100), (X0 + 100, Y1 - 100), (X0 + 100, Y1 - 60)]
    etat_du_panneau = lambda: " ".join(panneau._alertes)      # noqa: E731
    panneau.montrer_trait(brise, l93)
    muet = etat_du_panneau()
    panneau._bande_choisie(5)
    dite = etat_du_panneau()
    panneau._action_image.setChecked(True)
    les_deux = etat_du_panneau()
    panneau.montrer_trait(brise[:2], l93)
    droite = etat_du_panneau()
    verdict("trait brisé : la bande et la carte cochées, sans effet, sont dites", "coupe droite" not in muet and "coupe droite" in dite and "bande" in dite
            and "bande" in les_deux and "carte" in les_deux and "coupe droite" not in droite, f"{muet!r} | {dite!r} | {les_deux!r} | {droite!r}")
    rendre, panneau._couches_de_la_carte = panneau._couches_de_la_carte, lambda **_k: []
    panneau._tracer()
    verdict("« Carte sous la coupe » cochée, aucune image affichée : c'est dit", "image" in etat_du_panneau(), etat_du_panneau())
    panneau._couches_de_la_carte = rendre
    panneau._action_image.setChecked(False)
    panneau._bande_choisie(0)

    def terrains_coches():
        panneau._remplir_le_menu_terrain()
        return [(a.text(), a.isEnabled()) for a in panneau._menu_terrain.actions() if a.isChecked()]

    panneau._terrain_choisi("couche:partie")
    coches = terrains_coches()
    verdict("terrain imposé puis retiré du projet : « automatique » est coché", len(coches) == 1 and coches[0][0] == cs.TERRAIN_AUTO, str(coches))
    panneau._terrain_choisi(None)
    panneau.montrer_entite(tumulus, fids[1])
    panneau._remplir_le_menu_terrain()
    verdict("sur une détection : le choix du terrain, sans effet, est grisé et dit pourquoi", panneau._menu_terrain.actions()
            and not any(a.isEnabled() for a in panneau._menu_terrain.actions()) and "traitement" in panneau._menu_terrain.actions()[0].text(),
            str([(a.text(), a.isEnabled()) for a in panneau._menu_terrain.actions()]))
    panneau.montrer_entite(talus, 1)
    panneau._choisir_speciale("long")
    axe, panneau._points_de_l_axe = panneau._points_de_l_axe, lambda: []
    panneau._tracer()
    cochee = [b.text() for b in panneau._groupe_coupes.buttons() if b.isChecked()]
    verdict("« En long » impossible : son bouton ne reste pas enfoncé", cochee and cm.NOM_EN_LONG not in cochee, str(cochee))
    panneau._points_de_l_axe = axe
    panneau._choisir_coupe(1)

    from archeo.src.ui.widgets.bande_comparaison import trait_de_coupe

    crayons = [trait_de_coupe(k) for k in range(6)]
    verdict("coupes comparées : toutes en trait plein, une couleur chacune", all(c.style() == Qt.PenStyle.SolidLine for c in crayons)
            and len({c.color().name() for c in crayons}) == 6, str([(c.color().name(), str(c.style())) for c in crayons]))

    # ── supprimer la coupe tracée (demande de l'utilisateur, 2026-12-23) ───────────────────────────
    bouton = getattr(panneau, "_bouton_supprimer", None)
    if bouton is None:
        verdict("supprimer la coupe tracée", False, "pas de bouton")
    else:
        panneau.montrer_entite(tumulus, fids[1])
        sur_objet, place = bouton.isEnabled(), panneau._combo.x()
        panneau.montrer_trait([(X0 + 60, Y1 - 100), (X0 + 140, Y1 - 100)], l93)
        panneau._dessin._poser_les_marques([5, 20])
        sur_trait = bouton.isEnabled()
        verdict("« Supprimer » : actif sur un trait seulement, et rien ne bouge", not sur_objet and sur_trait and panneau._combo.x() == place,
                f"{sur_objet} {sur_trait} {place} {panneau._combo.x()}")
        panneau.grab().save(str(sortie / "43_trait_a_supprimer.png"))
        bouton.click()
        panneau.grab().save(str(sortie / "44_trait_supprime.png"))
        verdict("trait supprimé : on reste sur « Trait tracé sur la carte », dessin vide",
                panneau._trait is None and panneau._mode == "trait" and panneau._combo.currentText() == "Trait tracé sur la carte"
                and not panneau._dessin.a_une_coupe() and "Tracez un trait" in panneau._dessin._message
                and not panneau._dessin.marques() and not bouton.isEnabled() and not any(k[0] == "trait" for k in panneau._pieds),
                f"{panneau._mode} {panneau._combo.currentText()} {panneau._dessin._message!r} {panneau._dessin.marques()}")
        verdict("trait supprimé : la ligne du bas ne parle plus de ses marques", panneau._message is None, str(panneau._message))
        panneau._lister_couches()
        reste = panneau._mode == "trait" and panneau._combo.currentText() == "Trait tracé sur la carte"
        panneau.montrer_entite(tumulus, fids[1])
        panneau._trait = None
        panneau._lister_couches()
        i = panneau._combo.findText("Trait tracé sur la carte")
        if i >= 0:
            panneau._combo.setCurrentIndex(i)
        verdict("sans trait, depuis une détection : l'entrée est là et mène au dessin vide", i >= 0 and panneau._mode == "trait"
                and "Tracez un trait" in panneau._dessin._message, f"{i} {panneau._mode}")
        panneau.montrer_entite(tumulus, fids[1])
        verdict("trait supprimé : une couche ajoutée n'y change rien, un objet choisi se montre", reste and panneau._fid == fids[1]
                and panneau._dessin.a_une_coupe(), f"{reste} {panneau._fid}")
        panneau.montrer_trait([(X0 + 60, Y1 - 100), (X0 + 140, Y1 - 100)], l93)

    peindre, panneau._dessin._echelle = panneau._dessin._echelle, lambda: 1 / 0
    crochet, sys.excepthook = sys.excepthook, lambda _t, e, _tb: erreurs_de_dessin.append(str(e))
    erreurs_de_dessin: list = []
    try:
        panneau._dessin.grab()
    finally:
        sys.excepthook = crochet
        panneau._dessin._echelle = peindre
    verdict("un dessin qui échoue ne laisse pas de peintre ouvert (QGIS plantait au suivant)", not erreurs_de_dessin, str(erreurs_de_dessin))

    panneau.montrer_entite(tumulus, fids[0])
    if panneau._mesure != "vol":
        panneau._actions_mesures["vol"].trigger()
    debords = []
    gras = QFont(panneau._bandeau.font())
    gras.setBold(True)
    for largeur in range(150, 1300, 50):
        mots, fin = panneau._bandeau.morceaux(largeur)
        place = (sum(QFontMetrics(panneau._bandeau.font()).horizontalAdvance(n + " ") + QFontMetrics(gras).horizontalAdvance(v) + 18 for n, v in mots)
                 + QFontMetrics(panneau._bandeau.font()).horizontalAdvance(fin))
        if (place > largeur and len(mots) > 1) or mots[-1][0] != "Volume":
            debords.append((largeur, len(mots)))
    verdict("bandeau à l'étroit : la mesure demandée reste entière, les autres cèdent la place", not debords, str(debords))

    panneau._vider_la_comparaison()
    hors = QgsVectorLayer("Polygon?crs=EPSG:2154", "Hors terrain", "memory")
    for x in (900000, 900100):
        f = QgsFeature()
        f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, 6500000)).buffer(5, 8))
        hors.dataProvider().addFeatures([f])
    charger(hors)
    QApplication.processEvents()
    panneau.montrer_entite(hors, 1)
    hors.selectAll()
    panneau._ajouter_la_selection()
    verdict("objets sans terrain : la comparaison ne prétend pas les avoir ajoutés", "2 objets ajoutés" not in etat() and not panneau._comparees, etat())

    autre = QgsProject()
    neuf = cd.CoupePanel(autre, None)
    autre.addMapLayer(mnt.clone())
    neuf.montrer_trait([(X0 + 60, Y1 - 100), (X0 + 140, Y1 - 100)], l93)
    neuf._comparer(([0.0, 1.0], [0.0, 0.0], "essai"))
    neuf._lot = "visibles"
    a_une_coupe = neuf._dessin.a_une_coupe()
    autre.clear()
    QApplication.processEvents()
    verdict("autre projet : le trait tracé et le profil type de l'ancien s'en vont",
            a_une_coupe and neuf._trait is None and neuf._dessin.comparaison() is None and neuf._combo.count() <= 1
            and neuf._lot == "toutes" and [a.data() for a in neuf._menu_lots.actions() if a.isChecked()] == ["toutes"], f"{neuf._lot} {a_une_coupe} {neuf._trait} {neuf._combo.count()}")
    from qgis.core import QgsVectorLayer

    provisoires = [QgsVectorLayer("Point?crs=EPSG:2154", nom, "memory") for nom in ("Une", "Deux")]
    autre.addMapLayers(provisoires)
    neuf._lister_couches()
    premiere = neuf._combo.currentText()
    montree = neuf._couche.name() if neuf._couche is not None else ""
    autre.removeMapLayer(neuf._couche.id() if neuf._couche is not None else provisoires[0].id())
    verdict("la couche montrée quitte le projet : une autre prend sa place, la liste la nomme", bool(premiere) and premiere == montree
            and neuf._couche is not None and neuf._combo.currentText() == neuf._couche.name() != premiere,
            f"{premiere!r} {montree!r} {neuf._combo.currentText()!r}")
    autre.clear()
    QApplication.processEvents()
    vide = neuf._combo.count() == 1 and neuf._combo.currentIndex() == -1 and "Aucune couche de détections" in neuf._dessin._message
    if neuf._combo.count():
        neuf._combo.setCurrentIndex(0)
    verdict("« Trait tracé sur la carte » : dans la liste même sans trait ni couche", vide and neuf._mode == "trait" and "Tracez un trait" in neuf._dessin._message,
            f"{vide} {neuf._combo.count()} {neuf._mode} {neuf._dessin._message!r}")
    neuf._mode = "detections"
    neuf._lister_couches()
    refus: list = []
    for geste in (neuf._revenir_au_contour, lambda: neuf._exporter_des_planches("oui"), neuf._montrer_le_terrain_voisin, neuf._garder_la_coupe,
                  neuf._actions_mesures["vol"].trigger):
        try:
            geste()
        except Exception as e:  # noqa: BLE001
            refus.append(str(e))
    verdict("projet vide : aucun geste ne lève d'erreur", not refus, str(refus))
    neuf.debrancher()
    # Extension rechargée : le panneau est détruit, les couches restent ; un verdict ne le rappelle plus.
    from qgis.PyQt import sip

    avec_carte.ranger()
    avec_carte._fids_de(tumulus)
    avec_carte.debrancher()
    panneau.ranger()
    panneau.debrancher()
    erreurs: list = []
    crochet, sys.excepthook = sys.excepthook, lambda _t, e, _tb: erreurs.append(str(e))
    try:
        sip.delete(avec_carte)
        tumulus.startEditing()
        tumulus.changeAttributeValue(fids[0], idx, "non")
        QApplication.processEvents()
        tumulus.rollBack()
    finally:
        sys.excepthook = crochet
    verdict("panneau détruit : un verdict dans la couche ne lève aucune erreur", not erreurs, str(erreurs))

    import controle_comparaison
    import controle_coupe_parcours

    controle_coupe_parcours.controler(racine, verdict, fabriquer, (X0, Y1, COTE))
    return verdicts + controle_comparaison.controler(racine / "comparaison", log)


def main() -> int:
    analyse = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    analyse.add_argument("--sortie", required=True, help="dossier où fabriquer les données et écrire verdicts et captures")
    analyse.add_argument("--visite", action="store_true",
                         help="ne rien contrôler : fabriquer les données et un projet QGIS de démonstration, visite_coupe.qgs")
    args = analyse.parse_args()
    racine = Path(args.sortie).resolve()
    racine.mkdir(parents=True, exist_ok=True)
    journal = (racine / "controles.txt").open("w", encoding="utf-8")

    def log(*morceaux) -> None:
        journal.write(" ".join(str(m) for m in morceaux) + "\n")
        journal.flush()

    app = rhe._app(1)
    try:
        from qgis.core import Qgis

        log("QGIS", Qgis.QGIS_VERSION)
        if args.visite:
            projet = visite(racine, log)
            verdicts = [{"controle": "projet de démonstration écrit", "ok": projet.is_file(), "detail": str(projet)}]
        else:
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
