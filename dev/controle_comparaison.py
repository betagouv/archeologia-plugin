#!/usr/bin/env python3
"""Contrôle hors écran de la comparaison de coupes : de vrais clics sur le panneau, la carte et les étiquettes.

Joué à la suite de ``controle_coupe_ouverte.py`` (mêmes données synthétiques, même sortie), ou seul :

    C:/OSGeo4W/bin/python-qgis.bat dev/controle_comparaison.py --sortie <dossier>

Chaque contrôle part d'un geste d'utilisateur (:class:`Banc`) et regarde tout ce qui doit suivre : le dessin, les
étiquettes, le bandeau, le tableau, la carte, la ligne d'état, les fichiers écrits.
"""
from __future__ import annotations

import re
import sys
import time
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import controle_coupe_ouverte as cco  # noqa: E402


def attendre(ms: int = 0) -> None:
    from qgis.PyQt.QtWidgets import QApplication

    fin = time.monotonic() + ms / 1000
    QApplication.processEvents()
    while time.monotonic() < fin:
        QApplication.processEvents()


class Banc:
    """Un panneau, une vraie carte et des gestes ; ``fichier`` : où le faux dialogue d'enregistrement écrit."""

    def __init__(self, racine: Path):
        from archeo.src.ui import coupe_dock as cd
        from qgis.core import QgsCoordinateReferenceSystem, QgsProject, QgsRasterLayer, QgsRectangle, QgsVectorLayer
        from qgis.gui import QgsMapCanvas

        self.racine, self.dialogues = racine, []
        livrable = cco.fabriquer(racine) / "livrable"
        self.projet = QgsProject.instance()
        self.projet.clear()
        lambert = QgsCoordinateReferenceSystem("EPSG:2154")
        self.projet.setCrs(lambert)
        self.fond = self._charger(QgsRasterLayer(str(livrable / "indices/SVF/tif/dalle_SVF.tif"), "index_SVF"))
        self.tumulus = self._charger(QgsVectorLayer(f"{livrable / 'detections/tumulus/tumulus.gpkg'}|layername=tumulus", "Tumulus", "ogr"))
        self.talus = self._charger(QgsVectorLayer(f"{livrable / 'detections/talus_fosses/talus.gpkg'}|layername=talus", "Talus et fossés", "ogr"))
        self.f, self.t = (sorted(e.id() for e in c.getFeatures()) for c in (self.tumulus, self.talus))
        self.carte = QgsMapCanvas()
        self.carte.setDestinationCrs(lambert)
        self.carte.setLayers([self.tumulus, self.talus, self.fond])
        self.carte.resize(700, 700)
        self.carte.setExtent(QgsRectangle(cco.X0, cco.Y1 - cco.COTE, cco.X0 + cco.COTE, cco.Y1))
        self.carte.show()
        self.p = cd.CoupePanel(self.projet, self.carte)
        self.p.resize(1280, 360)
        self.p.show()
        self.p.afficher()

        def enregistrer(_parent, titre, propose, filtre):
            self.dialogues.append((titre, Path(propose).name))
            return str(racine / Path(propose).name), filtre

        self._dialogue, cd.QFileDialog.getSaveFileName = cd.QFileDialog.getSaveFileName, staticmethod(enregistrer)
        attendre()

    def _charger(self, couche):
        assert couche.isValid(), couche.name()
        self.projet.addMapLayer(couche)
        return couche

    def fermer(self) -> None:
        from archeo.src.ui import coupe_dock as cd

        cd.QFileDialog.getSaveFileName = self._dialogue
        self.p.ranger()
        self.p.debrancher()
        self.p.close()
        self.carte.close()
        self.projet.clear()
        attendre()

    # -- gestes
    def clic(self, texte: str) -> bool:
        """Le bouton visible qui porte ``texte`` ; ``False`` s'il est grisé."""
        from qgis.PyQt.QtCore import Qt
        from qgis.PyQt.QtTest import QTest
        from qgis.PyQt.QtWidgets import QPushButton, QToolButton

        bouton = next(b for k in (QToolButton, QPushButton) for b in self.p.findChildren(k) if b.text() == texte and b.isVisible())
        if not bouton.isEnabled():
            return False
        QTest.mouseClick(bouton, Qt.MouseButton.LeftButton)
        attendre()
        return True

    def comparer(self) -> None:
        self.p._bouton_comparer.click()             # la partie gauche du bouton : sa flèche ouvre le menu
        attendre()

    def entree(self, bouton, *chemin: str):
        """L'entrée de menu dont chaque étage commence par un mot de ``chemin``."""
        menu = bouton.menu()
        for mot in chemin:
            menu.aboutToShow.emit()                 # les libellés comptés à l'ouverture se refont
            action = next(a for a in menu.actions() if a.text().startswith(mot))
            menu = action.menu()
        return action

    def choisir(self, bouton, *chemin: str) -> bool:
        action = self.entree(bouton, *chemin)
        if action.isEnabled():
            action.trigger()
            attendre()
        return action.isEnabled()

    def _puce(self, numero: int):
        return next(q for q in self.p._bande_comparaison._puces.puces if q._coupe.numero == numero)

    def masquer(self, numero: int) -> None:
        self._cliquer_la_puce(numero, 20)

    def retirer(self, numero: int) -> None:
        self._cliquer_la_puce(numero, self._puce(numero).width() - 6)

    def _cliquer_la_puce(self, numero: int, x: int) -> None:
        from qgis.PyQt.QtCore import QPoint, Qt
        from qgis.PyQt.QtTest import QTest

        puce = self._puce(numero)
        QTest.mouseClick(puce, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(x, puce.height() // 2))
        attendre()

    def liste(self, combo, i: int) -> None:
        combo.setCurrentIndex(i)
        combo.activated.emit(i)
        attendre()

    def _souris(self, sorte, x: float, y: float, bouton, tenus) -> None:
        from qgis.PyQt.QtCore import QPointF, Qt
        from qgis.PyQt.QtGui import QMouseEvent
        from qgis.PyQt.QtWidgets import QApplication

        QApplication.sendEvent(self.carte.viewport(), QMouseEvent(sorte, QPointF(x, y), QPointF(x, y), bouton, tenus, Qt.KeyboardModifier.NoModifier))

    def clic_sur_la_carte(self, x: float, y: float, droit: bool = False) -> None:
        """Clic en ``(x, y)`` mètres depuis le coin sud-ouest, le curseur d'abord posé là."""
        from qgis.PyQt.QtCore import QEvent, Qt

        q = self.carte.getCoordinateTransform().transform(cco.X0 + x, cco.Y1 - cco.COTE + y)
        bouton, aucun = Qt.MouseButton.RightButton if droit else Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
        self._souris(QEvent.Type.MouseMove, q.x(), q.y(), aucun, aucun)
        attendre(80)                                # l'outil lit l'objet survolé un instant après
        self._souris(QEvent.Type.MouseButtonPress, q.x(), q.y(), bouton, bouton)
        self._souris(QEvent.Type.MouseButtonRelease, q.x(), q.y(), bouton, aucun)
        attendre()

    def tracer(self, *points) -> None:
        self.clic("Tracer une coupe")
        for x, y in points:
            self.clic_sur_la_carte(x, y)
        self.clic_sur_la_carte(*points[-1], droit=True)

    def montrer(self, couche, fid: int) -> None:
        couche.selectByIds([fid])
        attendre()

    def clic_dans_le_dessin(self, distance: float) -> None:
        from qgis.PyQt.QtCore import QPoint, Qt
        from qgis.PyQt.QtTest import QTest

        dessin = self.p._dessin
        QTest.mouseClick(dessin, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(round(dessin._echelle()[4](distance)), 60))
        attendre()

    def double_clic(self, numero: int) -> None:
        """Dans le tableau, sur la ligne de la coupe ``numero``."""
        tableau = self.p._tableau
        tableau.table.cellDoubleClicked.emit(tableau._styles.index(numero - 1), 1)
        attendre()

    # -- constats
    def affichee(self):
        """Le numéro de la coupe affichée si elle est comparée."""
        style = self.p._comparee_affichee()
        return None if style is None else style + 1

    def etat(self) -> str:
        return self.p._etat.texte()

    def coupe(self) -> str:
        return self.p._nom_de_la_coupe() if self.p._dessin.a_une_coupe() else ""

    def photo(self, nom: str, quoi=None) -> None:
        attendre(60)
        (quoi or self.p).grab().save(str(self.racine / f"{nom}.png"))


def controler(racine: Path, log) -> list:
    racine.mkdir(parents=True, exist_ok=True)
    verdicts: list = []

    def verdict(nom: str, ok, detail="") -> None:
        verdicts.append({"controle": f"comparaison : {nom}", "ok": bool(ok), "detail": str(detail)})
        log(f"{'ok ' if ok else 'KO '} comparaison : {nom}" + (f" | {detail}" if detail != "" else ""))

    banc = Banc(racine)
    try:
        for partie in PARTIES:
            try:
                partie(banc, verdict)
            except Exception as e:  # noqa: BLE001 — une partie qui casse n'empêche pas les autres
                import traceback

                verdict(f"« {partie.__name__} » va au bout", False, f"{type(e).__name__} : {e}")
                log(traceback.format_exc())
            if banc.p._comparees:
                banc.p._vider_la_comparaison()
            attendre()
    finally:
        banc.fermer()
    return verdicts


def remontrer(b: Banc, verdict) -> None:
    """Une coupe comparée se remontre telle qu'elle a été ajoutée, quelle que soit sa sorte."""
    p, affichage = b.p, b.p._bouton_affichage
    b.montrer(b.talus, b.t[0])
    p._glissiere.setValue(300)
    attendre()
    b.comparer()
    b.clic("Empilées")
    b.comparer()
    b.clic("En long")
    b.comparer()
    b.clic("Libre")
    p._direction.setValue(35)
    attendre()
    b.comparer()
    b.clic("Au milieu")
    b.choisir(affichage, "Largeur", "Une bande de 5")
    b.comparer()
    b.choisir(affichage, "Largeur", "La ligne")
    b.tracer((25, 160), (55, 160))
    b.comparer()
    b.clic("Tableau")
    noms = {c.numero: c.nom for c in p._comparees}
    b.tracer((85, 100), (115, 100))
    vues = {}
    for n in (1, 2, 3, 4, 5, 6):
        b.double_clic(n)
        vues[n] = b.affichee() == n and b.coupe() == noms[n]
    verdict("double-clic du tableau : glissée, empilées, en long, libre, en bande et trait remplacé se remontrent", len(vues) == 6 and all(vues.values()), vues)
    b.double_clic(5)
    verdict("la coche de « Largeur moyennée » suit la coupe remontrée", b.entree(affichage, "Largeur", "Une bande de 5").isChecked())
    b.double_clic(6)
    suite = []
    for n in (6, 5, 4, 3, 2):
        b.retirer(n)
        suite.append(b.affichee() == n - 1 and b.coupe() == noms[n - 1])
    verdict("✕ sur la coupe affichée : la précédente prend sa place, telle quelle", all(suite), suite)


def limites_d_un_trait(b: Banc, verdict) -> None:
    p = b.p
    b.tracer((25, 160), (55, 160))
    b.comparer()
    b.clic("Tableau")
    b.choisir(p._bouton_mesurer, "Hauteur")
    b.clic_dans_le_dessin(6)
    b.clic_dans_le_dessin(24)
    verdict("limites données par « Mesurer ▾ » : le tableau et les fichiers suivent", p._tableau.table.item(0, 4).text() not in ("", "—")
            and p._comparees[0].profil.emprise() is not None, p._tableau.table.item(0, 4).text())
    verdict("limites données : la ligne d'état ne les réclame plus", "limites" not in b.etat() and "Marque" not in b.etat(), b.etat())
    b.masquer(1)
    verdict("tout est masqué : c'est dit", "toutes masquées" in b.etat(), b.etat())
    b.masquer(1)
    verdict("un trait masqué puis remontré se règle toujours", b.affichee() == 1 and p._dessin.profil().emprise() is not None)
    b.montrer(b.tumulus, b.f[0])
    b.comparer()
    b.masquer(2)
    verdict("la coupe affichée est masquée : le trait comparé prend sa place, avec ses limites",
            b.affichee() == 1 and p._dessin.profil().emprise() is not None, b.coupe())
    b.clic("Supprimer")
    b.choisir(p._bouton_affichage, "Largeur", "Une bande de 5")
    b.choisir(p._bouton_affichage, "Carte sous")
    verdict("sans coupe affichée, un réglage du dessin ne vide pas la comparaison", p._dessin._appui and "n'a pas pu" not in b.etat() + p._dessin._message)
    b.choisir(p._bouton_affichage, "Carte sous")
    b.choisir(p._bouton_affichage, "Largeur", "La ligne")


def objets_disparus(b: Banc, verdict) -> None:
    for couche, fid in ((b.tumulus, b.f[0]), (b.tumulus, b.f[1]), (b.talus, b.t[0])):
        b.montrer(couche, fid)
        b.comparer()
    verdict("message d'ajout", "Coupe 3 ajoutée" in b.etat(), b.etat())
    b.masquer(1)
    verdict("le message d'un ajout s'en va au geste suivant", "ajoutée" not in b.etat(), b.etat())
    b.masquer(1)
    b.clic("Tableau")
    b.tumulus.startEditing()
    b.tumulus.deleteFeature(b.f[1])
    attendre()
    b.double_clic(2)
    verdict("double-clic sur un objet supprimé : dit pourquoi, la coupe affichée reste", b.affichee() == 3 and "n'est plus dans sa couche" in b.etat(), b.etat())
    b.retirer(3)
    verdict("✕ quand la coupe suivante n'a plus d'objet : on passe à celle d'avant", b.affichee() == 1, b.coupe())
    b.tumulus.rollBack()
    b.tumulus.setName("Tertres")
    attendre()
    b.double_clic(2)
    verdict("couche renommée : la coupe comparée reste la même", b.affichee() == 2, b.coupe())
    b.tumulus.setName("Tumulus")


def bandeau_sans_donnee(b: Banc, verdict) -> None:
    """Un trait hors de toute donnée, à côté d'une comparaison : le bandeau dit la même chose quel que soit le geste."""
    b.montrer(b.tumulus, b.f[0])
    b.comparer()
    dessin, profil = b.p._dessin, b.p._dessin._profil
    dessin._profil = replace(profil, altitudes=[float("nan")] * len(profil.altitudes))
    b.p._poser_la_comparaison()
    premier = b.p._bandeau.texte()
    b.p._mesurer_la_coupe()
    verdict("trait sans donnée, une comparaison en cours : un seul message au bandeau", premier == b.p._bandeau.texte() != "", f"« {premier} » puis « {b.p._bandeau.texte()} »")
    dessin._profil = profil
    b.p._poser_la_comparaison()


def cote_sous_toutes_les_courbes(b: Banc, verdict) -> None:
    """La place de la ligne de cote ne se réservait que pour la coupe affichée : son cartouche couvrait une coupe
    comparée plus creuse (vu dans QGIS, 2026-12-23)."""
    p = b.p
    b.montrer(b.tumulus, b.f[0])
    b.comparer()
    creuse = p._comparees[0]
    creuse.profil = replace(creuse.profil, altitudes=[2 * s - z for z, s in zip(creuse.profil.altitudes, creuse.profil.sol)])
    b.montrer(b.tumulus, b.f[1])
    d = p._dessin
    d.grab()
    Y = d._echelle()[5]
    bas = max(Y(v) for _k, serie in d._series() for _d, v in serie if v == v)
    verdict("la ligne de cote passe sous toutes les courbes comparées", bas <= d._cadre_de_la_cote.top(), f"courbe jusqu'à {bas:.0f} px, cartouche dès {d._cadre_de_la_cote.top():.0f} px")


def fils_des_marques(b: Banc, verdict) -> None:
    """Le fil d'une marque au milieu de la structure rayait « détection » et la largeur (vu sur la capture du manuel)."""
    from qgis.PyQt.QtCore import QRectF

    b.montrer(b.tumulus, b.f[0])
    d = b.p._dessin
    d._poser_les_marques([len(d.profil().distances) // 2])
    d.grab()
    x = d._echelle()[4](d.profil().distances[d.marques()[0]])
    mots = [c for n, c in d.etiquettes if n == "emprise"] + [d._cadre_de_la_cote]
    fils = [QRectF(x - 0.5, y0, 1, y1 - y0) for y0, y1 in d._sans_les_mots(x, d._zone().top(), d._zone().bottom())]
    verdict("le fil d'une marque s'interrompt devant les mots", all(c.left() < x < c.right() for c in mots) and len(fils) >= 2
            and not any(f.adjusted(0, 1, 0, -1).intersects(c) for f in fils for c in mots), f"{len(mots)} mots, {len(fils)} morceaux")
    d._poser_les_marques([])


def _feuille(chemin: Path, nom: str) -> list:
    """``[en-têtes, ligne, ligne…]`` d'une feuille d'un classeur ou d'une couche."""
    from osgeo import ogr

    source = ogr.Open(str(chemin))
    couche = source.GetLayerByName(nom)
    defn = couche.GetLayerDefn()
    return [[defn.GetFieldDefn(j).GetName() for j in range(defn.GetFieldCount())],
            *[[e.GetField(j) for j in range(defn.GetFieldCount())] for e in couche]]


def exports(b: Banc, verdict) -> None:
    """Un fichier dit la même chose que l'écran, et porte le nom de ce qu'il contient."""
    p, garder = b.p, b.p._bouton_export
    b.montrer(b.tumulus, b.f[0])
    b.comparer()
    b.choisir(garder, "En image", "Exporter la coupe en image PNG")
    verdict("image d'une seule coupe : elle porte son nom", b.dialogues[-1][1].startswith("coupe_tumulus_1"), b.dialogues[-1])
    b.montrer(b.talus, b.t[0])
    b.comparer()
    b.tracer((25, 160), (55, 160))
    b.comparer()
    b.choisir(garder, "En image", "Exporter la coupe en image PNG")
    dessin = p._dessin
    verdict("image à plusieurs coupes : « comparaison », et la légende dit à qui sont les mesures",
            b.dialogues[-1][1] == "comparaison_de_coupes.png" and "Comparaison de 3 coupes" in dessin._entete()
            and [n for _t, n in dessin._legende()][2] == f"3 · {b.coupe()} (coupe affichée)", f"{b.dialogues[-1]} {dessin._entete()}")
    b.montrer(b.tumulus, b.f[1])
    crayon, nom = dessin._legende()[0]
    verdict("coupe affichée sans être comparée : la légende la nomme, dans la couleur de sa courbe",
            "n° 2" in nom and crayon.color().name() == dessin._couleur.name() and "Comparaison de 4 coupes" in dessin._entete(), f"{nom} {crayon.color().name()}")
    b.choisir(p._bouton_mesurer, "Dénivelé")
    b.masquer(1)
    b.clic("Tableau")
    for sorte in ("Exporter la comparaison en classeur", "Exporter la comparaison en tableau CSV", "Exporter les traits"):
        b.choisir(garder, "En tableau", sorte)
        verdict(f"« {sorte}… » : dit qu'une coupe masquée n'y est pas", "sans la coupe masquée" in b.etat(), b.etat())
    table = p._tableau.table
    ecran = {table.item(i, 0).text(): table.item(i, 2).text() for i in range(table.rowCount())}
    entetes, *lignes = _feuille(b.racine / "comparaison_de_coupes.xlsx", "Mesures")
    verdict("classeur : la mesure demandée y est, comme au tableau", entetes[-1] == "Dénivelé de la marche" and len(lignes) == 2
            and all((ligne[-1] or "—") == ecran[str(ligne[0])] for ligne in lignes), f"{entetes[-1]} {[ligne[-1] for ligne in lignes]}")
    entetes, *lignes = _feuille(b.racine / "comparaison_de_coupes.gpkg", "traits_de_coupe")
    verdict("couche des traits : la mesure demandée y est aussi", entetes[-1] == "mesure_demandee" and str(lignes[0][-1]).startswith("Dénivelé de la marche : "), lignes[0][-1])
    entetes = (b.racine / "comparaison_de_coupes.csv").read_text(encoding="utf-8-sig").splitlines()[0]
    verdict("valeurs : un trait sans limites donne l'écart à sa pente, pas « au sol »",
            "2 · Talus et fossés n° 1 · Au milieu - écart au sol (m)" in entetes and " - écart à sa pente d'ensemble (m);3 · " in entetes, entetes)
    b.masquer(1)
    b.liste(p._bande_comparaison._vue, 1)
    b.choisir(garder, "En image", "Exporter la coupe en PDF")
    verdict("côte à côte : l'image est celle de la comparaison", b.dialogues[-1][1] == "comparaison_de_coupes.pdf", b.dialogues[-1])
    b.liste(p._bande_comparaison._vue, 0)
    b.tracer((85, 100), (115, 100))
    b.clic("Supprimer")
    b.choisir(garder, "En image", "Exporter la coupe en SVG")
    svg = (b.racine / "comparaison_de_coupes.svg").read_text(encoding="utf-8")
    verdict("sans coupe affichée : l'image porte le nom et le titre de la comparaison",
            b.dialogues[-1][1] == "comparaison_de_coupes.svg" and "Comparaison de 3 coupes" in svg, b.dialogues[-1])
    grises = [b.entree(garder, "En tableau", mot).isEnabled() for mot in ("Exporter les valeurs de la coupe affichée", "Exporter le dessin")]
    verdict("sans coupe affichée : ce qui ne vaut que pour elle est grisé", not any(grises) and not b.entree(garder, "Dans le projet").isEnabled())
    couche, p._couche, p._mode = p._couche, None, "detections"
    b.choisir(garder, "En planche", "Planche de la comparaison")
    p._couche, p._mode = couche, "trait"
    verdict("planche de la comparaison sans aucune couche affichée", b.dialogues[-1][1] == "planche_comparaison.pdf" and "1 planche écrite" in b.etat(), b.etat())


def ce_que_la_vue_ne_montre_pas(b: Banc, verdict) -> None:
    """Un réglage demandé qui ne se voit pas dans la vue en cours : le panneau dit pourquoi."""
    from qgis.PyQt.QtTest import QTest

    p, vue, mesurer = b.p, b.p._bande_comparaison._vue, b.p._bouton_mesurer
    b.montrer(b.talus, b.t[0])
    b.clic("Empilées")
    b.comparer()
    b.clic("Au milieu")
    b.comparer()
    p._pente.setChecked(False)
    attendre()
    verdict("altitudes : les coupes empilées, qui n'en ont pas, sont dites absentes", "Pas dessinée : coupe 1, empilée" in b.etat(), b.etat())
    verdict("… sur la planche aussi", "Pas dessinée : coupe 1" in " ".join(p._page_de_la_comparaison().lignes))
    p._pente.setChecked(True)
    attendre()
    verdict("pente retirée : le message s'en va", "Pas dessinée" not in b.etat(), b.etat())
    b.montrer(b.tumulus, b.f[0])
    b.comparer()
    b.liste(vue, 1)
    b.choisir(mesurer, "Largeur au pied")
    verdict("côte à côte : une mesure demandée ne s'y dessine pas, c'est dit", "à voir en « Superposées »" in b.etat(), b.etat())
    b.photo("cote_a_cote")
    b.choisir(mesurer, "Largeur au pied")
    verdict("mesure retirée : le message s'en va", "Superposées" not in b.etat(), b.etat())
    b.tracer((25, 160), (55, 160))
    b.photo("cote_a_cote_absente")
    b.choisir(mesurer, "Largeur au pied")
    verdict("côte à côte, une mesure qui attend ses deux pieds : la vue revient à la coupe à cliquer",
            not p._dessin._en_grille() and p._dessin._consigne and vue.currentData() == "superposees", p._dessin._consigne)
    b.clic("Supprimer")
    b.choisir(mesurer, "Largeur au pied")            # abandonne celle en cours
    if p._tableau is not None:
        p._tableau.close()
    b.choisir(mesurer, "Pente générale" if any(a.text().startswith("Pente générale") for a in mesurer.menu().actions()) else "Dénivelé")
    verdict("sans coupe affichée, « Mesurer ▾ » agit : le tableau s'ouvre sur la mesure de toutes", p._tableau is not None and p._tableau.isVisible()
            and bool(p._tableau._contenu.fortes))
    b.clic("Tout retirer")
    b.montrer(b.tumulus, b.f[0])
    for n in range(2):
        p.resize(780 + 500 * n, 330 + 30 * n)
        attendre(30)
        if not p._comparees:
            for k in range(6):
                b.montrer(b.tumulus, b.f[k % 6])
                b.comparer()
        dessin = p._dessin
        QTest.mouseMove(dessin, dessin.rect().center())
        dessin._i_survol = 30
        b.photo(f"survol_{p.width()}")
        verdict(f"survol de six coupes, panneau de {p.width()} px : la lecture tient entre A et B", dessin.lecture_large < dessin._zone().width() - 30,
                f"{dessin.lecture_large} px sur {dessin._zone().width():.0f}")
        dessin._i_survol = None
    b.clic("Sur la carte")
    p._echap()                                      # hors écran, Qt ne déclenche pas les raccourcis
    verdict("Échap dans le panneau termine aussi le choix sur la carte", p._outil is None and not p._bande_comparaison.bouton_carte.isChecked())


def plusieurs_a_la_fois(b: Banc, verdict) -> None:
    """« Toutes ses coupes » et la sélection, quand la place manque : la ligne d'état dit ce qui est entré."""
    p, plus = b.p, b.p._bouton_comparer
    b.montrer(b.tumulus, b.f[0])
    b.choisir(plus, "Ajouter toutes")
    verdict("toutes les coupes d'un objet : le message les nomme", "Ajouté : Grand axe et Petit axe de Tumulus n° 1" in b.etat(), b.etat())
    b.montrer(b.talus, b.t[0])
    b.choisir(plus, "Ajouter toutes")
    b.montrer(b.tumulus, b.f[1])
    b.choisir(plus, "Ajouter toutes")
    verdict("plus de place : seule celle qui est entrée est annoncée", "Ajouté : Grand axe de Tumulus n° 2, sans la suite" in b.etat() and len(p._comparees) == 6, b.etat())
    b.comparer()
    b.clic("Tout retirer")
    b.choisir(plus, "De chaque objet : toutes")
    b.tumulus.selectByIds(b.f[:4])
    attendre()
    b.choisir(plus, "Ajouter les 4")
    verdict("sélection trop grande : combien d'objets y sont", "3 objets sur 4" in b.etat() and "pleine" in b.etat(), b.etat())
    b.retirer(6)
    b.choisir(plus, "Choisir les objets")
    b.clic_sur_la_carte(40, 100)
    dit = p._outil.bandeau.texte()
    verdict("sur la carte, une place pour deux coupes : le bandeau dit laquelle est entrée", "Ajouté : Grand axe de Tumulus n° 4, sans la suite" in dit, dit)
    p._echap()
    b.choisir(plus, "De chaque objet : son grand")
    b.tracer((25, 160), (55, 160))
    verdict("devant un trait, « Ajouter toutes les coupes de l'objet » est grisé, et dit pourquoi",
            not b.entree(plus, "Ajouter toutes").isEnabled() and "trait" in p._action_cet_objet.toolTip(), p._action_cet_objet.toolTip())


def panneau_range(b: Banc, verdict) -> None:
    """Le panneau fermé n'abandonne rien derrière lui, et rouvert retrouve tout."""
    from qgis.core import QgsRectangle
    from qgis.gui import QgsMapToolPan

    p = b.p
    b.tracer((25, 160), (55, 160))
    b.comparer()
    b.montrer(b.tumulus, b.f[4])
    b.comparer()
    b.clic("Tableau")
    cadre = b.carte.extent()
    b.double_clic(1)
    verdict("double-clic du tableau, coupe déjà sur la carte : la carte ne bouge pas", b.carte.extent() == cadre and b.affichee() == 1)
    b.carte.setExtent(QgsRectangle(cco.X0 + 150, cco.Y1 - 200, cco.X0 + 200, cco.Y1 - 150))
    b.double_clic(2)
    ici = b.carte.extent().contains(p._point_de_carte(*p._comparees[1].points[0], p._comparees[1].crs))
    b.double_clic(1)
    verdict("double-clic du tableau, coupe hors de la carte : la carte y va", ici, b.carte.extent().toString(0))
    b.carte.setExtent(cadre)
    b.clic("Sur la carte")
    b.carte.setMapTool(QgsMapToolPan(b.carte))
    attendre()
    verdict("un autre outil de QGIS pris pendant le choix : la consigne s'en va", "Cliquez un objet" not in b.etat() and p._outil is None, b.etat())
    b.clic("Sur la carte")
    couches = [b.tumulus.clone(), b.talus.clone()]
    for couche in (b.tumulus, b.talus):
        b.projet.removeMapLayer(couche.id())
    attendre()
    b.double_clic(1)
    p.hide()
    p.ranger()
    attendre()
    verdict("panneau fermé : ni tableau, ni trait, ni numéro, ni choix en cours", not p._tableau.isVisible() and p._bande is None and not p._sur_la_carte and p._outil is None)
    p.show()
    p.afficher()
    attendre()
    verdict("panneau rouvert, sans aucune couche : le trait, les numéros et le tableau reviennent", p._tableau.isVisible() and len(p._sur_la_carte) == 2
            and p._bande is not None and p._bande.numberOfVertices() == 2 and b.affichee() == 1, f"{len(p._sur_la_carte)} {b.coupe()}")
    p._tableau.close()
    p.hide()
    p.ranger()
    p.show()
    p.afficher()
    verdict("tableau fermé par l'utilisateur : il ne revient pas", not p._tableau.isVisible())
    b.clic("Sur la carte")
    b.projet.clear()
    attendre()
    verdict("un autre projet : plus de comparaison, plus de choix en cours", not p._comparees and p._outil is None and not p._bande_comparaison.isVisible(), b.etat())
    b.tumulus, b.talus = (b._charger(c) for c in couches)


def ce_qui_distingue(b: Banc, verdict) -> None:
    """Des noms longs, des objets de même numéro, une hauteur dans le bruit : chaque coupe se reconnaît partout."""
    from dataclasses import replace

    from archeo.src.app.services import comparaison as cmp_
    from qgis.PyQt.QtGui import QColor, QPalette
    from qgis.PyQt.QtWidgets import QApplication

    p, garder, noms = b.p, b.p._bouton_export, (b.tumulus.name(), b.talus.name())
    b.tumulus.setName("Tumulus et autres éminences circulaires")
    b.talus.setName("Talus et fossés de parcellaire ancien")
    for couche, fid, coupe in ((b.tumulus, b.f[0], "Grand axe"), (b.talus, b.t[0], "Au milieu"), (b.talus, b.t[0], "En long")):
        b.montrer(couche, fid)
        b.clic(coupe)
        b.comparer()
    etroits = [q.a_l_etroit for q in p._bande_comparaison._puces.puces]
    verdict("étiquettes à l'étroit : deux « n° 1 » de couches différentes se distinguent dès le début",
            etroits[0].startswith("1 · n° 1 Tumulus") and etroits[1:] == ["2 · n° 1 · Au milieu · Talus", "3 · n° 1 · En long · Talus"], str(etroits))
    b.liste(p._bande_comparaison._vue, 1)
    b.choisir(garder, "En image", "Exporter la coupe en SVG")
    svg = (b.racine / "comparaison_de_coupes.svg").read_text(encoding="utf-8")
    titres = [t for t in re.findall(r">([^<>]+)</text>", svg) if "·" in t]
    verdict("côte à côte, noms longs : le titre de chaque cadre garde le numéro de l'objet",
            all(any(t.startswith(f"{n} · n° 1 ") for t in titres) for n in (1, 2, 3)), str(titres))
    b.liste(p._bande_comparaison._vue, 0)
    c = p._comparees[1]
    c.profil = faible = replace(c.profil, altitudes=[s + 0.05 * (z - s) for s, z in zip(c.profil.sol, c.profil.altitudes)])
    p._poser_la_comparaison()
    page = p._page_de_la_comparaison()
    verdict("planche : une hauteur dans le bruit y est en gris, comme à l'écran, et la note le dit",
            [page.tableau[0][j] for _i, j in page.grisees] == ["Hauteur max (m)"] and page.grisees[0][0] == 1 and "En gris" in page.note, f"{page.grisees} {page.note}")
    copie = cmp_.tableau(p._comparees).a_copier().splitlines()
    verdict("… et la copie du tableau le dit en mots", copie[2].endswith("hauteur dans le bruit") and not copie[1].endswith("bruit"), copie[2])
    b.masquer(1)
    b.masquer(3)
    verdict("planche d'une seule coupe : elle ne se dit pas « superposée »", [n for n, _i in p._page_de_la_comparaison().coupes] == ["La coupe"])
    claire, c.profil = QApplication.palette(), faible               # masquer la coupe affichée l'a remontrée, donc relue
    verdict("tableau, QGIS clair : la couleur de chaque coupe et le gris du bruit se voient", *_couleurs_du_tableau(b, claire))
    p.resize(900, 300)
    petite = p._page_de_la_comparaison().coupes[0][1].size()
    p.resize(1280, 360)
    verdict("planche de la comparaison : la même quelle que soit la taille du panneau", p._page_de_la_comparaison().coupes[0][1].size() == petite)
    sombre = QPalette(claire)
    for role, teinte in ((QPalette.ColorRole.Window, "#2b2b2b"), (QPalette.ColorRole.Base, "#1e1e1e"), (QPalette.ColorRole.Text, "#eeeeee"), (QPalette.ColorRole.WindowText, "#eeeeee")):
        sombre.setColor(role, QColor(teinte))
    QApplication.setPalette(sombre)
    try:
        verdict("tableau, QGIS sombre : elles se voient aussi", *_couleurs_du_tableau(b, sombre))
        fond = p._page_de_la_comparaison().coupes[0][1].toImage().pixelColor(4, 4).lightness()
        verdict("planche de la comparaison, QGIS sombre : fond blanc", fond > 240, f"clarté {fond}")
    finally:
        QApplication.setPalette(claire)
    for couche, nom in zip((b.tumulus, b.talus), noms):
        couche.setName(nom)


def _couleurs_du_tableau(b: Banc, palette) -> tuple:
    """``(tout y est, ce qui manque)`` : les pixels du numéro de chaque coupe, puis la hauteur dans le bruit."""
    from archeo.src.ui.dialogs.tableau_coupes import TableauCoupes
    from qgis.PyQt.QtGui import QColor

    fenetre = TableauCoupes()
    fenetre.montrer(b.p._comparees, "", None)
    fenetre.show()
    attendre(150)
    table, manque = fenetre.table, []
    image = table.viewport().grab().toImage()
    fenetre.grab().save(str(b.racine / f"tableau_{palette.color(palette.ColorRole.Window).name()[1:]}.png"))

    def ecart(case, voulue) -> int:
        r = table.visualItemRect(case)
        pixels = (image.pixelColor(x, y) for x in range(r.left() + 3, r.right() - 2) for y in range(r.top() + 3, r.bottom() - 2))
        return min(abs(c.red() - voulue.red()) + abs(c.green() - voulue.green()) + abs(c.blue() - voulue.blue()) for c in pixels)

    for i, c in enumerate(b.p._comparees):
        if ecart(table.item(i, 0), QColor(c.couleur)) > 60:
            manque.append(f"couleur de la coupe {c.numero}")
    if ecart(table.item(1, 4), QColor("#000000")) < 200:
        manque.append("hauteur dans le bruit écrite en noir")
    fenetre.close()
    return not manque, ", ".join(manque)


def barre_de_titre(b: Banc, verdict) -> None:
    """Le haut du panneau ancré (retour de l'utilisateur, 2026-12-23 : « trop simple ») : l'objet montré, et trois boutons."""
    from types import SimpleNamespace

    from archeo.src.ui import coupe_dock as cd
    from qgis.PyQt.QtCore import QPoint, Qt
    from qgis.PyQt.QtTest import QTest
    from qgis.PyQt.QtWidgets import QMainWindow

    p = b.p
    p.montrer_entite(b.tumulus, 2)
    barre = p.barre_titre
    verdict("barre de titre : l'objet montré, sa couleur et ses mesures en entier", "n° 2" in barre.objet.text() and barre._pastille.couleur is not None
            and "relief de la surface" in barre.mesures.text() and "…" not in barre.mesures.text(), f"{barre.objet.text()} | {barre.mesures.text()}")
    fenetre = QMainWindow()
    fenetre.resize(1300, 700)
    dock = cd.CoupeDock(SimpleNamespace(mainWindow=lambda: fenetre, mapCanvas=lambda: p._canevas), fenetre)
    fenetre.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
    fenetre.show()
    attendre(150)
    barre = dock.panneau.barre_titre
    verdict("panneau ancré : c'est elle qui sert de titre, une seule fois", dock.titleBarWidget() is barre and barre.isVisible()
            and barre.mapTo(dock, QPoint(0, 0)).y() < dock.panneau.mapTo(dock, QPoint(0, 0)).y())
    fenetre.grab().save(str(b.racine / "barre_de_titre.png"))
    barre._boutons["detacher"].click()
    detache = dock.isFloating()
    barre._boutons["detacher"].click()
    verdict("détacher, puis rattacher", detache and not dock.isFloating())
    QTest.mouseDClick(barre.mesures, Qt.MouseButton.LeftButton)
    attendre(50)
    verdict("double-clic sur le titre : le panneau se détache, comme les autres de QGIS", dock.isFloating())
    dock.setFloating(False)
    barre._boutons["fermer"].click()
    verdict("la croix ferme le panneau", dock.isHidden())
    dock.panneau.debrancher()
    fenetre.close()


PARTIES = (cote_sous_toutes_les_courbes, fils_des_marques, barre_de_titre, bandeau_sans_donnee, remontrer, limites_d_un_trait, objets_disparus, exports, ce_que_la_vue_ne_montre_pas, plusieurs_a_la_fois, ce_qui_distingue, panneau_range)


if __name__ == "__main__":
    import rendu_hors_ecran as rhe

    dossier = Path(sys.argv[sys.argv.index("--sortie") + 1]).resolve()
    dossier.mkdir(parents=True, exist_ok=True)
    application = rhe._app(1)
    with (dossier / "controles.txt").open("w", encoding="utf-8") as journal:
        rates = [v for v in controler(dossier, lambda *m: print(*m, file=journal, flush=True)) if not v["ok"]]
        print("RESULTAT :", "ECHEC" if rates else "OK", file=journal)
    sys.exit(1 if rates else 0)
