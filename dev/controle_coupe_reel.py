#!/usr/bin/env python3
"""Contrôle hors écran du panneau « Coupe » sur de **vrais** traitements (recette § 113), sous les deux QGIS :

    C:/OSGeo4W/bin/python-qgis.bat dev/controle_coupe_reel.py --sortie <dossier> <traitement> [<second traitement>]

Il joue ce que les données fabriquées de ``controle_coupe_ouverte.py`` ne peuvent pas dire : vraies détections, vrai
nuage, vraie grille IGN, deux traitements qui se recouvrent. Les livrables sont **copiés** dans ``--sortie`` avant
d'être ouverts, le dossier ``technique/`` (nuages) n'est que lu : rien n'est écrit dans les traitements.

Sortie : ``verdicts.json``, ``controles.txt`` et des captures.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import controle_comparaison as cc  # noqa: E402
import rendu_hors_ecran as rhe  # noqa: E402

GRILLE = Path(__file__).resolve().parent.parent / "data/quadrillage_france/TA_diff_pkk_lidarhd_classe.shp"


def copier(traitement: Path, racine: Path) -> Path:
    """Le livrable copié (les images une seule fois, les détections à chaque fois) ; les nuages, lourds, restent où
    ils sont (:class:`Banc`)."""
    import shutil

    copie = racine / traitement.name
    for fichier in (traitement / "livrable").rglob("*"):
        vers = copie / fichier.relative_to(traitement)
        if fichier.is_file() and not (vers.exists() and vers.suffix == ".tif" and vers.stat().st_size == fichier.stat().st_size):
            vers.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(fichier, vers)
    return copie


class Banc(cc.Banc):
    """Le banc de la comparaison, ouvert sur un vrai traitement."""

    def __init__(self, racine: Path, traitements: list):
        from archeo.src.ui import coupe_dock as cd
        from qgis.core import QgsCoordinateReferenceSystem, QgsProject, QgsRasterLayer, QgsVectorLayer
        from qgis.gui import QgsMapCanvas

        dossiers = [copier(t, racine) for t in traitements]
        self.racine, self.dialogues, self.cd, self.dossiers = racine, [], cd, dossiers
        # Les nuages se lisent dans le traitement d'origine : la copie n'a que le livrable.
        origine, self._dalle = {str(c): t for c, t in zip(dossiers, traitements)}, cd.cp.dalle_du_nuage
        cd.cp.dalle_du_nuage = lambda dossier, x, y: self._dalle(origine.get(str(dossier), dossier), x, y)
        self.projet = QgsProject.instance()
        self.projet.clear()
        self.l93 = QgsCoordinateReferenceSystem("EPSG:2154")
        self.projet.setCrs(self.l93)
        self.couches = {}
        for fichier in sorted((dossiers[0] / "livrable/detections").glob("*/*.gpkg")):
            ouvert = QgsVectorLayer(str(fichier), "x", "ogr")       # gardé : son fournisseur meurt avec lui
            for sous in ouvert.dataProvider().subLayers():
                nom = sous.split("!!::!!")[1]
                self.couches[fichier.parent.name] = self._charger(QgsVectorLayer(f"{fichier}|layername={nom}", nom, "ogr"))
        self.fond = self._charger(QgsRasterLayer(str(next((dossiers[0] / "livrable/indices").glob("LD*/tif/*.vrt"))), "index_LD"))
        self.carte = QgsMapCanvas()
        self.carte.setDestinationCrs(self.l93)
        self.carte.setLayers([*self.couches.values(), self.fond])
        self.carte.resize(700, 700)
        self.carte.setExtent(self.fond.extent())
        self.carte.show()
        self.p = cd.CoupePanel(self.projet, self.carte)
        self.p.resize(1280, 360)
        self.p.show()
        self.p.afficher()

        def enregistrer(_parent, titre, propose, filtre):
            self.dialogues.append((titre, Path(propose).name))
            return str(racine / Path(propose).name), filtre

        self._dialogue, cd.QFileDialog.getSaveFileName = cd.QFileDialog.getSaveFileName, staticmethod(enregistrer)
        cc.attendre()

    def fermer(self) -> None:
        self.cd.cp.dalle_du_nuage = self._dalle
        super().fermer()

    def objet(self, nom: str, fid: int) -> None:
        self.p.montrer_entite(self.couches[nom], fid)
        cc.attendre()                               # les boutons de coupe de l'objet se posent à la boucle suivante

    def fids(self, nom: str) -> list:
        return sorted(f.id() for f in self.couches[nom].getFeatures())

    def bouton(self, texte: str):
        return next(b for b in self.p._groupe_coupes.buttons() if b.text() == texte)

    def lettres(self) -> dict:
        return {x._lettre: x._bout for x in self.p._lettres if x._bout is not None and x.isVisible()}

    def tracer_ici(self, points) -> None:
        self.p.montrer_trait(points, self.l93)
        cc.attendre()


def rien_a_montrer(b, verdict) -> None:
    """113.25, 111.3."""
    p = b.p
    for c in b.couches.values():
        c.removeSelection()
    p._fid = None
    p._actualiser()
    cc.attendre()
    verdict("111.3 sans coupe : « Garder ▾ » grisé", not p._bouton_export.isEnabled() and not p._dessin.a_une_coupe())


def cadrage(b, verdict) -> None:
    """113.18 : la carte se centre sur l'objet, à quatre fois sa taille, 120 m au moins."""
    p, fautes = b.p, []
    for nom, couche in b.couches.items():
        for fid in b.fids(nom)[:12]:
            p.montrer_entite(couche, fid)
            p._cadrer(couche, fid)
            e, boite = b.carte.extent(), couche.getFeature(fid).geometry().boundingBox()
            cote = max(boite.width(), boite.height(), 30)
            if abs(e.center().x() - boite.center().x()) > 1 or abs(e.center().y() - boite.center().y()) > 1 or not 3.9 * cote <= max(e.width(), e.height()) <= 4.3 * cote:
                fautes.append(f"{nom} {fid} : {e.width():.0f} m pour {cote:.0f} m")
    verdict("113.18 carte centrée sur l'objet, large de quatre fois sa taille", not fautes, " | ".join(fautes[:4]))


def bouts_du_trait(b, verdict) -> None:
    """113.19, 113.22 : A et B sont les bouts du trait coupé, et A reste du même côté d'un tracé."""
    p, n, fautes = b.p, 0, []
    for nom, couche in b.couches.items():
        for fid in b.fids(nom)[:10]:
            b.objet(nom, fid)
            for bouton in [x for x in p._groupe_coupes.buttons() if x.isVisible() and x.isEnabled() and x.text() not in ("Empilées", "En long")]:
                bouton.click()
                cc.attendre()
                if not p._dessin.a_une_coupe():
                    continue
                n += 1
                (x0, y0), (x1, y1) = p._coupe_courante()[1][:2] if isinstance(p._coupe_courante(), tuple) and len(p._coupe_courante()) == 2 else p._segment()
                bouts = b.lettres()
                a, z = bouts.get("A"), bouts.get("B")
                if a is None or z is None or math.hypot(a.x() - x0, a.y() - y0) > 0.01 or math.hypot(z.x() - x1, z.y() - y1) > 0.01:
                    fautes.append(f"{nom} {fid} {bouton.text()}")
    verdict("113.19 A et B aux deux bouts du trait coupé", n > 50 and not fautes, f"{n} coupes {fautes[:4]}")

    couche, fautes, essais = b.couches["parcellaire_ancien"], [], 0
    for fid in b.fids("parcellaire_ancien")[:25]:
        p.montrer_entite(couche, fid)
        if not p._glissiere.isVisible():
            continue
        cotes = []
        for v in range(50, 951, 50):
            p._glissiere.setValue(v)
            cc.attendre()
            bouts = b.lettres()
            if "A" not in bouts:
                continue
            # le côté de A par rapport au tracé orienté, lu à l'endroit de la coupe
            from shapely.geometry import LineString
            axe = LineString(p._points_de_l_axe())
            milieu = ((bouts["A"].x() + bouts["B"].x()) / 2, (bouts["A"].y() + bouts["B"].y()) / 2)
            from shapely.geometry import Point
            s = axe.project(Point(milieu))
            q, r = axe.interpolate(max(0, s - 1)), axe.interpolate(min(axe.length, s + 1))
            cotes.append((r.x - q.x) * (bouts["A"].y() - milieu[1]) - (r.y - q.y) * (bouts["A"].x() - milieu[0]) > 0)
        essais += 1
        if len(set(cotes)) != 1:
            fautes.append(f"{fid} : {cotes}")
    verdict("113.22 A du même côté d'un bout à l'autre du tracé", essais > 10 and not fautes, f"{essais} tracés {fautes[:2]}")

    p._trait_case.setChecked(False)
    cc.attendre()
    verdict("113.19 « Trait de coupe » décoché : plus de lettres", not b.lettres(), str(b.lettres()))
    p._trait_case.setChecked(True)
    e = b.fond.extent().center()
    b.tracer_ici([(e.x() - 40, e.y()), (e.x() - 10, e.y() + 10), (e.x() + 10, e.y() - 5), (e.x() + 40, e.y())])
    verdict("113.19 trait de quatre clics : A, B, C, D", sorted(b.lettres()) == list("ABCD"), str(sorted(b.lettres())))
    b.photo("trait_brise")


def nuage(b, verdict) -> None:
    """113.10, 113.23 : les vrais points sont sur la courbe du sol, et chaque coupe comparée a les siens."""
    p = b.p
    couche = b.couches["tumulus"]
    p.montrer_entite(couche, b.fids("tumulus")[0])
    b.bouton("Grand axe").click()
    b.liste(p._nuage, 1)
    nombres = []
    for tol in (0.5, 1.0, 2.0, 5.0):
        if tol not in b.cd.cm.TOLERANCES_M:
            continue
        p._tolerance_choisie(tol)
        cc.attendre()
        nombres.append(len(p._dessin._points))
    verdict("113.10 deux fois plus loin du trait : deux fois plus de points, aucun perdu", len(nombres) > 1 and all(b_ > 1.6 * a for a, b_ in zip(nombres, nombres[1:])), str(nombres))
    p._tolerance_choisie(1.0)
    cc.attendre()
    pr = p._dessin.profil()
    ecarts = []
    for d, z, _c in p._dessin._points:
        i = min(range(len(pr.distances)), key=lambda k: abs(pr.distances[k] - d))
        if abs(pr.distances[i] - d) < 0.5 and pr.altitudes[i] == pr.altitudes[i]:
            ecarts.append(z - pr.altitudes[i])
    ecarts.sort()
    verdict("113.23 les points « sol » sont sur le terrain coupé (écart médian < 5 cm, 95 % à moins de 50 cm)",
            len(ecarts) > 30 and abs(ecarts[len(ecarts) // 2]) < 0.05 and sum(abs(e) < 0.5 for e in ecarts) > 0.95 * len(ecarts),
            f"{len(ecarts)} points, médiane {ecarts[len(ecarts) // 2]:+.3f} m" if ecarts else "aucun point")
    b.comparer()
    b.bouton("Petit axe").click()
    b.comparer()
    p.montrer_entite(b.couches["charbonnieres"], b.fids("charbonnieres")[0])
    b.comparer()
    points = [len(c.nuage) if hasattr(c, "nuage") else None for c in p._comparees]
    vus = len(p._dessin._nuages_compares())
    p._comparees and b.masquer(1)
    verdict("113.23 trois coupes, trois nuages ; une coupe masquée perd le sien", vus >= 2 and len(p._dessin._nuages_compares()) == vus - 1, f"{vus} → {len(p._dessin._nuages_compares())} {points}")
    b.photo("nuages_compares")
    b.masquer(1)                                    # de nouveau montrée
    ici = couche.getFeature(b.fids("tumulus")[1]).geometry().centroid().asPoint()
    lire = b.cd.cp.dalle_du_nuage                   # la suivante, et elle seule, n'a pas de dalle
    b.cd.cp.dalle_du_nuage = lambda d, x, y: None if abs(x - ici.x()) < 60 and abs(y - ici.y()) < 60 else lire(d, x, y)
    p.montrer_entite(b.couches["tumulus"], b.fids("tumulus")[1])
    cc.attendre()
    verdict("113.85 coupe affichée sans dalles : le nuage des coupes comparées reste, la liste aussi", p._nuage.isEnabled()
            and len(p._dessin._nuages_compares()) == len(p._comparees) == 3 and not p._dessin._points, f"{len(p._dessin._nuages_compares())} nuages, {len(p._dessin._points)} points à elle")
    b.cd.cp.dalle_du_nuage = lire
    p._vider_la_comparaison()
    b.liste(p._nuage, 0)


def nuage_a_cheval(b, verdict) -> None:
    """Un trait à cheval sur deux dalles du nuage a des points d'un bout à l'autre."""
    p, e = b.p, b.fond.extent()
    x, y = round(e.center().x() / 1000) * 1000, e.center().y() + 137
    b.liste(p._nuage, 1)
    b.tracer_ici([(x - 30, y), (x + 20, y)])
    points = p._dessin._points
    tiers = [sum(1 for d, _z, _c in points if a <= d < a + 10) for a in range(0, 50, 10)]
    verdict("113.23 trait à cheval sur deux dalles : des points d'un bout à l'autre", min(tiers) > 0.2 * max(tiers), f"par 10 m : {tiers}")
    b.photo("nuage_a_cheval")
    b.liste(p._nuage, 0)


def vos_couches(b, verdict) -> None:
    """113.3, 113.4, 113.5 : couches de l'utilisateur, en degrés, jamais écrites ; la grille IGN n'est pas parcourue."""
    from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFeature, QgsGeometry, QgsVectorLayer
    from qgis.PyQt.QtCore import Qt
    from qgis.PyQt.QtTest import QTest

    p, wgs = b.p, QgsCoordinateReferenceSystem("EPSG:4326")
    vers = QgsCoordinateTransform(b.l93, wgs, b.projet)
    source = b.couches["tumulus"].getFeature(b.fids("tumulus")[0]).geometry()
    centre, boite = source.centroid().asPoint(), source.boundingBox()
    formes = {"Polygon": QgsGeometry(source), "Point": QgsGeometry.fromPointXY(centre),
              "LineString": QgsGeometry.fromWkt(f"LINESTRING({boite.xMinimum() - 20} {centre.y()}, {boite.xMaximum() + 20} {centre.y()})")}
    ouvertes = {}
    for sorte, g in formes.items():
        c = QgsVectorLayer(f"{sorte}?crs=EPSG:4326&field=nom:string&field=validation:string", f"À moi ({sorte})", "memory")
        g.transform(vers)
        f = QgsFeature(c.fields())
        f.setGeometry(g)
        f["nom"] = "site témoin"
        c.dataProvider().addFeatures([f])
        ouvertes[sorte] = b._charger(c)
    cc.attendre(50)
    p.montrer_entite(b.couches["tumulus"], b.fids("tumulus")[0])
    reference = p._dessin.profil()
    ref = [z for z in reference.altitudes if z == z]
    for sorte, c in ouvertes.items():
        fid = next(c.getFeatures()).id()
        p.montrer_entite(c, fid)
        cc.attendre()
        ok = p._dessin.a_une_coupe() and not any(x.isVisible() for x in p._bloc_verdict)
        if sorte == "Polygon":
            z = [v for v in p._dessin.profil().altitudes if v == v]
            ok = ok and abs(max(z) - max(ref)) < 0.05 and abs(min(z) - min(ref)) < 0.05
        for touche in (Qt.Key.Key_O, Qt.Key.Key_P, Qt.Key.Key_N):
            QTest.keyClick(p, touche)
        cc.attendre()
        f = next(c.getFeatures())
        verdict(f"113.3 votre couche ({sorte}, en degrés) : une coupe, aucun verdict proposé, O P N n'écrivent rien",
                ok and str(f["validation"]) in ("", "NULL", "None") and not c.isEditable(), f"{f['validation']} {b.coupe()}")
        p._cadrer(c, fid)
        verdict(f"113.18 votre couche ({sorte}, en degrés) : la carte reste à l'échelle de l'objet", 100 < b.carte.extent().width() < 400, f"{b.carte.extent().width():.0f} m")
    longueurs = {}
    for sorte, poser, valeurs in (("Point", p._rayon_choisi, b.cd.cs.RAYONS_M), ("LineString", p._largeur_choisie, b.cd.cs.LARGEURS_M)):
        p.montrer_entite(ouvertes[sorte], next(ouvertes[sorte].getFeatures()).id())
        for v in (valeurs[0], valeurs[-1]):
            poser(v)
            cc.attendre()
            longueurs.setdefault(sorte, []).append(round(p._dessin.profil().emprise()[1] - p._dessin.profil().emprise()[0], 1))
    verdict("113.4 rayon des points et largeur des lignes : la structure coupée les suit", all(x[1] > 1.5 * x[0] for x in longueurs.values()), str(longueurs))
    for c in ouvertes.values():
        b.projet.removeMapLayer(c)
    if not GRILLE.exists():
        verdict("113.5 grille IGN", True, "grille absente : non joué")
        return
    grille = b._charger(QgsVectorLayer(str(GRILLE), "Grille IGN", "ogr"))
    b.carte.setLayers([grille, *b.couches.values(), b.fond])    # visible, comme dans QGIS : sa sélection est écoutée
    cc.attendre()
    debut = time.monotonic()
    b.liste(p._combo, p._combo.findData(grille.id()))
    duree = time.monotonic() - debut
    verdict("113.5 grille IGN choisie : dite trop grande, sans attente", grille.id() in p._trop_grande and "trop grande" in p._rang.text() and duree < 3 and not p._suivante.isEnabled(),
            f"{p._rang.text()} · {duree:.1f} s")
    from qgis.core import QgsFeatureRequest

    zone = QgsCoordinateTransform(b.l93, grille.crs(), b.projet).transformBoundingBox(b.fond.extent().buffered(-300))
    dalle = next(grille.getFeatures(QgsFeatureRequest().setFilterRect(zone)))
    grille.selectByIds([dalle.id()])
    cc.attendre()
    verdict("113.5 une dalle sélectionnée à la main se coupe", p._dessin.a_une_coupe() and p._fid == dalle.id(), f"{b.coupe()} · fid {p._fid} pour {dalle.id()} · {p._dessin._message} · {b.etat()}")
    b.carte.setLayers([*b.couches.values(), b.fond])
    b.projet.removeMapLayer(grille)
    cc.attendre()


def terrains(b, verdict) -> None:
    """113.6 : deux traitements qui se recouvrent, le plus récent est pris, l'autre se choisit."""
    if len(b.dossiers) < 2:
        return
    from qgis.core import QgsRasterLayer

    p = b.p
    autre = b._charger(QgsRasterLayer(str(next((b.dossiers[1] / "livrable/indices").glob("LD*/tif/*.vrt"))), "index_LD second"))
    e = b.fond.extent().center()
    b.tracer_ici([(e.x() - 30, e.y()), (e.x() + 30, e.y())])
    tous = [t for t in p._terrains() if t.dossier]
    recent = max(tous, key=lambda t: t.date)
    verdict("113.6 le traitement le plus récent est pris", len(tous) == 2 and p._terrain.cle == recent.cle, f"{[(t.libelle, t.date) for t in tous]} → {p._terrain.libelle}")
    p._remplir_le_menu_terrain()
    noms = [a.text() for a in p._menu_terrain.actions()]
    ancien = next(t for t in tous if t.cle != recent.cle)
    next(a for a in p._menu_terrain.actions() if a.text().endswith(ancien.libelle)).trigger()
    cc.attendre()
    verdict("113.6 le menu liste les deux, et l'autre se choisit", p._terrain.cle == ancien.cle and len(noms) >= 3, str(noms))
    p._terrain_choisi(None)
    b.projet.removeMapLayer(autre)
    cc.attendre()


def gestes(b, verdict) -> None:
    """113.1, 113.15, 113.22 (libre, empilées), 113.21 (copie), 113.47, 113.54, 113.89 : les gestes restants."""
    from qgis.core import QgsFeature, QgsGeometry, QgsVectorLayer
    from qgis.gui import QgsMapToolPan
    from qgis.PyQt.QtCore import Qt
    from qgis.PyQt.QtTest import QTest
    from qgis.PyQt.QtWidgets import QApplication, QPushButton, QToolButton
    from shapely.geometry import LineString

    p = b.p
    main = QgsMapToolPan(b.carte)
    b.carte.setMapTool(main)
    b.objet("tumulus", b.fids("tumulus")[0])
    b.clic("Tracer une coupe")
    pris = b.carte.mapTool() is not main
    QTest.keyClick(b.carte, Qt.Key.Key_Escape)
    cc.attendre()
    verdict("113.1 Échap pendant le tracé rend l'outil précédent", pris and b.carte.mapTool() is main)
    b.clic("Tracer une coupe")
    p.hide()
    p.ranger()
    verdict("113.1 fermer le panneau pendant le tracé aussi", b.carte.mapTool() is main)
    p.show()
    p.afficher()
    cc.attendre()

    textes = [x.text() for k in (QToolButton, QPushButton) for x in p.findChildren(k)]
    verdict("113.15 aucun geste n'ajoute de structure", not [t for t in textes if "jouter une structure" in t or "Ajouts" in t])

    fautes, vus = [], 0
    for fid in b.fids("parcellaire_ancien")[:8]:
        b.objet("parcellaire_ancien", fid)
        axe = LineString(p._points_de_l_axe())
        milieu = axe.interpolate(0.5, normalized=True)
        q, r = axe.interpolate(axe.length / 2 - 5), axe.interpolate(axe.length / 2 + 5)
        b.bouton("Libre").click()
        cotes = []
        for degres in range(0, 176, 5):
            p._direction.setValue(degres)
            cc.attendre()
            bouts = b.lettres()
            if "A" in bouts:                        # le tracé là où la coupe le traverse, sur dix mètres
                cote = (r.x - q.x) * (bouts["A"].y() - milieu.y) - (r.y - q.y) * (bouts["A"].x() - milieu.x)
                if abs(cote) > 0.2 * math.hypot(r.x - q.x, r.y - q.y) * math.hypot(bouts["A"].x() - milieu.x, bouts["A"].y() - milieu.y):
                    cotes.append(cote > 0)          # presque le long du tracé, « de quel côté » n'a pas de sens
        vus += len(cotes) > 0
        if len(set(cotes)) > 1:
            fautes.append(f"{fid} : {cotes}")
    verdict("113.22 coupe libre de 0° à 175° : A reste du même côté du tracé", vus > 0 and not fautes, f"{vus} tracés {fautes[:2]}")

    b.objet("tumulus", b.fids("tumulus")[0])
    verdict("113.54 sans comparaison, sa planche est grisée", not b.entree(p._bouton_export, "En planche", "Planche de la comp").isEnabled())
    b.comparer()
    b.bouton("Petit axe").click()
    b.comparer()
    b.clic("Tableau")
    p._tableau._copier()
    lignes = QApplication.clipboard().text().splitlines()
    verdict("113.21 tableau copié : des colonnes qui se collent dans un tableur", sum("\t" in x for x in lignes) == 3, str(lignes[:3]))
    p._vider_la_comparaison()

    sites = QgsVectorLayer("Point?crs=EPSG:2154&field=nom:string&field=code:string", "Sites", "memory")
    f = QgsFeature(sites.fields())
    f.setGeometry(QgsGeometry.fromPointXY(b.fond.extent().center()))
    f.setAttributes(["grand tertre", "GT-7"])
    sites.dataProvider().addFeatures([f])
    b._charger(sites)
    fid = next(sites.getFeatures()).id()
    noms = []
    for champ in ("nom", "code"):
        sites.setDisplayExpression(f'"{champ}"')
        p.montrer_entite(sites, fid)
        p._actualiser()
        cc.attendre()
        noms.append(f"{p.barre_titre.objet.text()} | {p.barre_titre.mesures.text()}")
    verdict("113.47 le titre suit le nom d'affichage de la couche", "grand tertre" in noms[0] and "GT-7" in noms[1], str(noms))
    b.projet.removeMapLayer(sites)

    from archeo.src.ui.dialogs import aide_dialog

    demandes, ouvrir = [], aide_dialog.ouvrir_aide
    aide_dialog.ouvrir_aide = lambda _d, parent=None, cle="", ancre="": demandes.append((cle, ancre))
    try:
        b.clic("Aide")
    finally:
        aide_dialog.ouvrir_aide = ouvrir
    verdict("113.89 « Aide » ouvre le manuel au chapitre de la coupe", demandes == [("coupe", "")], str(demandes))


def toutes_les_coupes(b, verdict) -> None:
    """113.8, 113.38, 113.41, 113.14 : chaque détection, chaque coupe, chaque mesure ; rien ne casse ni ne déborde."""
    p, fautes, n = b.p, [], 0
    largeurs = set()
    for nom, couche in b.couches.items():
        fids = b.fids(nom)
        for fid in fids[:: max(1, len(fids) // 12)]:
            b.objet(nom, fid)
            for bouton in [x for x in p._groupe_coupes.buttons() if x.isVisible() and x.isEnabled()]:
                bouton.click()
                for cle, action in p._actions_mesures.items():
                    if not action.isEnabled():
                        continue
                    action.trigger()
                    cc.attendre()
                    n += 1
                    texte = p._bandeau.texte()
                    if p._dessin.a_une_coupe() and not texte:
                        fautes.append(f"{nom} {fid} {bouton.text()} {cle} : bandeau vide")
                    p._dessin.grab()
                    action.trigger()
                largeurs.add(p.minimumSizeHint().width())
    verdict("113.8 toutes les mesures, sur toutes les coupes de vraies détections : une valeur ou une raison", n > 500 and not fautes, f"{n} mesures {fautes[:4]}")
    verdict("113.14 la largeur minimale du panneau ne dépend pas de ce qu'il montre (à 1 400 px près)", max(largeurs) <= 1400, f"{min(largeurs)} à {max(largeurs)} px")


def fichiers(b, verdict) -> None:
    """113.13, 113.61, 113.62 : tous les fichiers sortent, non vides, sur une vraie détection."""
    p = b.p
    p.montrer_entite(b.couches["tumulus"], b.fids("tumulus")[0])
    b.bouton("Grand axe").click()
    cc.attendre()
    avant = b.coupe()
    for ext in ("png", "svg", "pdf"):
        p._dessin.exporter(ext)
    for ext in ("csv", "dxf"):
        p._dessin.exporter_valeurs(ext)
    p._exporter_des_planches("une")
    b.comparer()
    b.bouton("Petit axe").click()
    b.comparer()
    p._exporter_des_planches("comparaison")
    for ext in ("xlsx", "csv", "gpkg"):
        p._exporter_la_comparaison(ext)
    ecrits = [n for _t, n in b.dialogues]
    vides = [n for n in ecrits if not (b.racine / n).is_file() or (b.racine / n).stat().st_size < 200]
    verdict("113.13 image, dessin, tableau, planches et comparaison : dix fichiers écrits", len(ecrits) == 10 and not vides, f"{ecrits} vides : {vides}")
    with (b.racine / next(n for n in ecrits if n.endswith(".csv") and "comparaison" not in n)).open(encoding="utf-8-sig") as f:
        lignes = f.read().splitlines()
    verdict("113.13 CSV : une ligne par point, virgule décimale", len(lignes) >= len(p._dessin.profil().distances) // 2 and "," in lignes[-1] and ";" in lignes[-1], f"{len(lignes)} lignes · {lignes[-1]}")
    b.photo("comparaison_reelle")
    p._vider_la_comparaison()
    verdict("113.38 les exports ne changent pas l'objet affiché", bool(avant) and p._fid == b.fids("tumulus")[0])


def terrain_voisin(b, verdict) -> None:
    """113.36, 113.9."""
    p = b.p
    p.montrer_entite(b.couches["parcellaire_ancien"], b.fids("parcellaire_ancien")[0])
    p._message = None
    p._montrer_le_terrain_voisin()
    cc.attendre()
    verdict("113.36 terrain voisin sur un tracé : le panneau dit que cela vaut pour une structure compacte", "compact" in b.etat(), b.etat())
    p.montrer_entite(b.couches["tumulus"], b.fids("tumulus")[0])
    p._profil_type_choisi(True)
    cc.attendre()
    verdict("113.9 profil type avec moins de cinq « oui » : refusé, avec le nombre", "oui" in b.etat() and any(c.isdigit() for c in b.etat()), b.etat())


PARTIES = (rien_a_montrer, cadrage, bouts_du_trait, nuage, nuage_a_cheval, vos_couches, terrains, toutes_les_coupes, fichiers, terrain_voisin, gestes)


def controler(racine: Path, traitements: list, log, seulement=()) -> list:
    import traceback

    verdicts: list = []

    def verdict(nom: str, ok, detail="") -> None:
        verdicts.append({"controle": nom, "ok": bool(ok), "detail": str(detail)})
        log(f"{'ok ' if ok else 'KO '} {nom}" + (f" | {detail}" if detail != "" else ""))

    banc = Banc(racine, traitements)
    try:
        for partie in [x for x in PARTIES if not seulement or x.__name__ in seulement]:
            debut = time.monotonic()
            try:
                partie(banc, verdict)
                log(f"   {partie.__name__} : {time.monotonic() - debut:.0f} s")
            except Exception as e:  # noqa: BLE001 — une partie qui casse n'empêche pas les autres
                verdict(f"« {partie.__name__} » va au bout", False, f"{type(e).__name__} : {e}")
                log(traceback.format_exc())
    finally:
        banc.fermer()
    return verdicts


def main() -> int:
    analyse = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    analyse.add_argument("--sortie", required=True, help="dossier des copies, verdicts et captures")
    analyse.add_argument("traitements", nargs="+", help="un dossier de sortie du plugin, ou deux qui se recouvrent")
    analyse.add_argument("--partie", action="append", default=[], choices=[x.__name__ for x in PARTIES],
                         help="ne jouer que cette partie (répétable) : les parties se lancent en parallèle, chacune dans sa sortie")
    args = analyse.parse_args()
    racine = Path(args.sortie).resolve()
    racine.mkdir(parents=True, exist_ok=True)
    with (racine / "controles.txt").open("w", encoding="utf-8") as journal:
        def log(*morceaux) -> None:
            journal.write(" ".join(str(m) for m in morceaux) + "\n")
            journal.flush()

        app = rhe._app(1)
        from qgis.core import Qgis

        log("QGIS", Qgis.QGIS_VERSION)
        verdicts = controler(racine, [Path(t).resolve() for t in args.traitements], log, args.partie)
        (racine / "verdicts.json").write_text(json.dumps(verdicts, ensure_ascii=False, indent=1), encoding="utf-8")
        ko = sum(not v["ok"] for v in verdicts)
        log(f"{len(verdicts) - ko} contrôles sur {len(verdicts)} réussis")
        log("RESULTAT :", "ECHEC" if ko else "OK")
        del app
    return 1 if ko else 0


if __name__ == "__main__":
    sys.exit(main())
