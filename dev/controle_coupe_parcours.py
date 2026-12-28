"""Contrôle des parcours d'une coupe à la fois, joués comme l'utilisateur les joue (vrais boutons, vraies touches,
gestes enchaînés). Appelé par ``controle_coupe_ouverte.py``, qui en porte les verdicts et le mode d'emploi.

Chaque fonction ``_sujet`` monte son panneau sur des données fabriquées et ne dépend d'aucune autre."""
from __future__ import annotations

import math
import time
from dataclasses import replace
from pathlib import Path


class _Banc:
    """Un projet neuf, sa carte et son panneau."""

    def __init__(self, racine: Path, fabriquer, taille=(1280, 330)):
        from qgis.core import QgsCoordinateReferenceSystem, QgsProject, QgsRasterLayer, QgsRectangle, QgsVectorLayer
        from qgis.gui import QgsMapCanvas

        from archeo.src.ui import coupe_dock as cd

        self.cd, self.racine = cd, racine
        racine.mkdir(parents=True, exist_ok=True)
        sortie = fabriquer(racine) / "livrable"
        self.projet = QgsProject.instance()
        self.projet.clear()
        self.l93 = QgsCoordinateReferenceSystem("EPSG:2154")
        self.projet.setCrs(self.l93)

        def ajouter(couche):
            self.projet.addMapLayer(couche)
            return couche

        self.ajouter = ajouter
        self.mnt = ajouter(QgsRasterLayer(str(sortie / "indices/MNT/tif/index_MNT.vrt"), "index_MNT"))
        self.tumulus = ajouter(QgsVectorLayer(f"{sortie / 'detections/tumulus/tumulus.gpkg'}|layername=tumulus", "Tumulus", "ogr"))
        self.talus = ajouter(QgsVectorLayer(f"{sortie / 'detections/talus_fosses/talus.gpkg'}|layername=talus", "Talus et fossés", "ogr"))
        self.fids = sorted(f.id() for f in self.tumulus.getFeatures())
        self.carte = QgsMapCanvas()
        self.carte.resize(600, 600)
        self.carte.setDestinationCrs(self.l93)
        self.carte.setLayers([self.tumulus, self.talus])
        self.carte.setExtent(QgsRectangle(X0, Y1 - COTE, X0 + COTE, Y1))
        self.carte.show()
        self.p = cd.CoupePanel(self.projet, self.carte)
        self.p.resize(*taille)
        self.p.show()
        self.p.afficher()
        self.d = self.p._dessin
        self.souffler()

    def souffler(self, ms: int = 0) -> None:
        from qgis.PyQt.QtWidgets import QApplication

        fin = time.monotonic() + ms / 1000
        QApplication.processEvents()
        while time.monotonic() < fin:
            QApplication.processEvents()

    def verdict_ecrit(self, fid):
        valeur = self.tumulus.getFeature(fid)["validation"]
        return None if valeur is None or str(valeur) in ("", "NULL") else str(valeur)

    def coche(self):
        return [v for v, b in self.p._verdicts.items() if b.isChecked()]

    def bouton(self, texte: str):
        return next(b for b in self.p._groupe_coupes.buttons() if b.text() == texte)

    def cliquer(self, objet, double: bool = False, x=None, y=None) -> None:
        """Un clic de souris sur un contrôle ; ``double`` : tel que Qt le livre (appui, relâcher, double-clic, relâcher)."""
        from qgis.PyQt.QtCore import QEvent, QPoint, QPointF, Qt
        from qgis.PyQt.QtGui import QMouseEvent
        from qgis.PyQt.QtWidgets import QApplication

        point = objet.rect().center() if x is None else QPoint(int(x), int(y))
        gauche, rien = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
        suite = [QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease]
        for sorte in suite + ([QEvent.Type.MouseButtonDblClick, QEvent.Type.MouseButtonRelease] if double else []):
            QApplication.sendEvent(objet, QMouseEvent(sorte, QPointF(point), QPointF(objet.mapToGlobal(point)), gauche,
                                                      rien if sorte == QEvent.Type.MouseButtonRelease else gauche,
                                                      Qt.KeyboardModifier.NoModifier))
        self.souffler()

    def marquer(self, part: float) -> None:
        """Un clic dans le dessin, à ``part`` (0 à 1) de la largeur du tracé."""
        zone = self.d._zone()
        self.cliquer(self.d, x=zone.left() + part * zone.width(), y=zone.top() + zone.height() * 0.4)

    def fermer(self) -> None:
        self.p.ranger()
        self.p.debrancher()
        self.p.hide()
        self.carte.hide()
        self.souffler()


X0 = Y1 = COTE = None                               # les données fabriquées : posés par ``controler``


def _verdicts(b: _Banc, verdict) -> None:
    """Donner, effacer, annuler un verdict : le bouton coché, la table et la détection montrée disent la même chose."""
    p, fids = b.p, b.fids
    p._passer.setChecked(False)
    p._enchainer.setChecked(False)                  # un réglage gardé d'une séance à l'autre
    p.montrer_entite(b.tumulus, fids[1])
    p._donner_verdict("non", bascule=False)
    b.cliquer(p._verdicts["oui"], double=True)
    verdict("verdict : un double-clic le donne, il ne l'efface pas", (b.verdict_ecrit(fids[1]), b.coche()) == ("oui", ["oui"]),
            f"{b.verdict_ecrit(fids[1])} · {b.coche()}")
    b.souffler(500)
    b.cliquer(p._verdicts["oui"])
    verdict("verdict : un second clic posé l'efface toujours", (b.verdict_ecrit(fids[1]), b.coche()) == (None, []),
            f"{b.verdict_ecrit(fids[1])} · {b.coche()}")

    p._enchainer.setChecked(True)
    p._verdicts["oui"].click()
    p._verdicts["oui"].click()                      # effacé avant que la suivante ne s'affiche
    b.souffler(400)
    verdict("verdict effacé pendant l'attente de la suivante : le panneau reste sur la détection", p._fid == fids[1], str(p._fid))
    p._verdicts["oui"].click()
    p._precedente.click()
    b.souffler(400)
    verdict("« Précédente » cliquée juste après un verdict : on y reste", p._fid == fids[0], str(p._fid))
    p.montrer_entite(b.tumulus, fids[1])
    p._raison.setCurrentIndex(1)
    p._raison.activated.emit(1)
    p._precedente.click()
    b.souffler(400)
    verdict("« Précédente » juste après la raison d'un « non » : on y reste aussi", p._fid == fids[0], str(p._fid))
    p.montrer_entite(b.tumulus, fids[1])
    p._donner_verdict("oui", bascule=False)
    b.souffler(400)
    verdict("« Passer à la suivante après le verdict » passe toujours à la suivante", p._fid == fids[2], str(p._fid))
    p._enchainer.setChecked(False)

    # Ce qui change ailleurs que dans le panneau : annulation de QGIS, table, formulaire.
    p.montrer_entite(b.tumulus, fids[3])
    if b.verdict_ecrit(fids[3]) is not None:
        p._effacer_verdict()
    b.tumulus.startEditing()
    p._verdicts["oui"].click()
    b.tumulus.undoStack().undo()
    b.souffler(50)
    verdict("verdict annulé dans QGIS (Ctrl+Z) : le bouton du panneau se décoche", b.coche() == [] and not p._attributs.get("validation"),
            f"{b.coche()} · {p._attributs.get('validation')}")
    champs = b.tumulus.fields()
    b.tumulus.changeAttributeValue(fids[3], champs.indexFromName("validation"), "non")
    b.souffler(50)
    verdict("verdict donné dans la table ou le formulaire : le bouton du panneau se coche", b.coche() == ["non"], str(b.coche()))
    note = champs.indexFromName(b.cd.cp.CHAMP_NOTE)
    if note >= 0:
        b.tumulus.changeAttributeValue(fids[3], note, "note de la table")
        b.souffler(50)
        verdict("note écrite dans la table : la case du panneau la montre", p._note.text() == "note de la table", p._note.text())
    b.tumulus.rollBack()
    b.souffler(50)
    verdict("session d'édition abandonnée : le panneau revient au verdict de la table",
            b.coche() == ([b.verdict_ecrit(fids[3])] if b.verdict_ecrit(fids[3]) else []), f"{b.coche()} · {b.verdict_ecrit(fids[3])}")


def _geometries(b: _Banc, verdict) -> None:
    """L'objet montré est redessiné ou supprimé dans QGIS : la coupe suit."""
    from qgis.core import QgsGeometry

    p, fid = b.p, b.fids[0]
    p.montrer_entite(b.tumulus, fid)
    avant = p._dessin.profil().emprise()
    b.tumulus.startEditing()
    grand = QgsGeometry(b.tumulus.getFeature(fid).geometry()).buffer(6, 12)
    b.tumulus.changeGeometry(fid, grand)
    b.souffler(400)
    apres = p._dessin.profil().emprise()
    verdict("contour de la détection modifié : la coupe et ses mesures suivent", apres[1] - apres[0] > avant[1] - avant[0] + 8,
            f"{avant} → {apres}")
    p._fids_de(b.tumulus)
    b.tumulus.deleteFeature(fid)
    b.souffler(400)
    verdict("détection supprimée : sa coupe s'en va et le compteur baisse", p._fid is None and not p._dessin.a_une_coupe()
            and p._rang.text().startswith(str(len(b.fids) - 1)), f"{p._fid} · {p._rang.text()}")
    b.tumulus.rollBack()
    b.souffler(400)
    verdict("suppression abandonnée : le compteur remonte", p._rang.text().startswith(str(len(b.fids))), p._rang.text())


def _planche(b: _Banc, verdict) -> None:
    """La planche d'une structure montre ce que l'utilisateur a réglé : ses marques, la coupe glissée, ses pieds."""
    p, d = b.p, b.d
    p.montrer_entite(b.tumulus, b.fids[0])
    b.bouton("Petit axe").click()
    sans = dict(p._page_de_planche().coupes)
    b.bouton("Petit axe").click()
    b.marquer(0.3)
    b.marquer(0.6)
    page = p._page_de_planche()
    avec = dict(page.coupes)
    petit = next(n for n in avec if n.startswith("Petit axe"))
    verdict("planche : les marques posées sur « Petit axe » y sont", avec[petit].toImage() != sans.get(petit, avec[petit]).toImage(), petit)
    b.bouton("Petit axe").click()
    noms = [n for n, _i in page.coupes]
    verdict("planche : chaque coupe porte ses propres mesures", len(noms) == 2 and all("Hauteur" in n and "→" in n for n in noms), str(noms))
    p._actions_mesures["base"].trigger()
    noms = [n for n, _i in p._page_de_planche().coupes]
    verdict("planche : la mesure demandée y est", all("Au pied" in n for n in noms), str(noms))
    p._actions_mesures["base"].trigger()
    b.bouton("Petit axe").click()
    de, a = d.profil().emprise()
    d.pieds_poses.emit(de - 3.0, a + 3.0)
    b.souffler()
    page = p._page_de_planche()
    noms = [n for n, _i in page.coupes]
    verdict("planche : une coupe aux pieds déplacés le dit, l'autre reste au contour", b.cd.cr.AUX_PIEDS in noms[1] and b.cd.cr.AU_CONTOUR in noms[0], str(noms))
    verdict("planche : le volume dit alors qu'il est pris au contour", any("olume" in x and "contour" in x for x in page.lignes), str(page.lignes))

    # Un tracé : la coupe posée par la glissière est celle qu'on regarde.
    tal = sorted(f.id() for f in b.talus.getFeatures())[0]
    p.montrer_entite(b.talus, tal)
    carte = p._page_de_planche().carte
    p._glissiere.setValue(130)
    b.souffler()
    nom = d._export[2]
    page = p._page_de_planche()
    verdict("planche d'un tracé : la coupe glissée y est, en tête", len(page.coupes) == 4 and page.coupes[0][0].startswith(nom), str([n for n, _i in page.coupes]))
    verdict("planche d'un tracé : son trait est sur l'extrait de carte", page.carte != carte)
    p._glissiere.setValue(131)
    b.souffler()
    nom = d._export[2]
    verdict("planche : la coupe glissée reste affichée ensuite", p.ecrire_des_planches(str(b.racine / "planche_glissee.pdf")) == 1 and d._export[2] == nom, d._export[2])
    x0, y0, x1, y1 = p._geometrie.bounds
    cadre = p._cadre_de_planche()
    verdict("planche d'un tracé long : la carte le cadre sans le noyer", cadre.width() <= 2 * max(x1 - x0, y1 - y0, 60) and cadre.contains(b.talus.getFeature(tal).geometry().boundingBox()),
            f"{cadre.width():.0f} m pour {max(x1 - x0, y1 - y0):.0f} m")

    # Un trait tracé : ses mesures, sa longueur et ses bouts sont écrits.
    p.montrer_trait([(X0 + 70, Y1 - COTE + 100), (X0 + 130, Y1 - COTE + 100)], b.l93)
    page = p._page_de_planche()
    verdict("planche d'un trait : sa longueur et ses deux bouts", any("60 m" in x for x in page.lignes) and any("A :" in x and "B :" in x for x in page.lignes), str(page.lignes))
    p._poser_les_limites(22.0, 38.0)
    page = p._page_de_planche()
    verdict("planche d'un trait : les mesures entre ses pieds", "Hauteur" in page.coupes[0][0], str(page.coupes[0][0]))

    # La taille du panneau ni son thème ne font la planche.
    from qgis.PyQt.QtGui import QColor, QPalette

    large = page.coupes[0][1].size()
    sombre = QPalette(p.palette())
    sombre.setColor(QPalette.ColorRole.Base, QColor(30, 30, 30))
    sombre.setColor(QPalette.ColorRole.Text, QColor(230, 230, 230))
    d.setPalette(sombre)
    p.resize(820, 230)
    b.souffler()
    ecran = d.size()
    dessin = p._page_de_planche().coupes[0][1]
    verdict("planche : même dessin, panneau étroit ou large", dessin.size() == large and d.size() == ecran, f"{large} → {dessin.size()} · {ecran} → {d.size()}")
    verdict("planche : sur fond blanc, même avec un QGIS sombre", dessin.toImage().pixelColor(3, 3).lightness() > 240 and d.palette().color(QPalette.ColorRole.Base).lightness() < 60,
            str(dessin.toImage().pixelColor(3, 3).lightness()))
    p.montrer_entite(b.tumulus, b.fids[0])
    b.bouton("Libre").click()
    p._longueur.setValue(10)
    noms = [n for n, v in p._bandeau.morceaux(2000)[0]]
    verdict("coupe trop courte : sa raison ne se lit qu'une fois dans le bandeau", noms == ["Hauteur ou profondeur, largeur à mi-hauteur, pente des flancs"], str(noms))


def _exports(b: _Banc, verdict) -> None:
    """Ce qui sort du panneau dit ce que c'est, et rien n'y couvre la courbe."""
    from unittest import mock

    from qgis.PyQt.QtGui import QFontMetrics
    from qgis.PyQt.QtWidgets import QApplication, QFileDialog

    p, d = b.p, b.d
    p.montrer_entite(b.tumulus, b.fids[0])
    verdict("export : l'en-tête nomme la détection par son numéro", f"n° {b.fids[0]}" in d._entete() and "Grand axe" in d._entete(), d._entete())
    p.resize(900, 330)
    b.souffler()
    ligne = QFontMetrics(d.font()).height()
    verdict("export d'un panneau étroit : l'en-tête passe à la ligne, il n'est pas coupé", d._hauteur_entete() >= 2 * ligne, f"{d._hauteur_entete()} px, dessin {d.width()} px")
    p.resize(1280, 330)
    b.souffler()

    def heurts(quoi: str) -> list:
        """Les étiquettes de l'export qui se couvrent, ou qui couvrent la courbe."""
        d._en_export = True
        try:
            d.grab()
            zone, _bas, _haut, _exag, X, Y = d._echelle()
        finally:
            d._en_export = False
        cadres = [(n, c) for n, c in d.etiquettes if n.startswith("barre")]
        trop = [f"{n} sur {m}" for i, (n, c) in enumerate(d.etiquettes) for m, e in d.etiquettes[i + 1:] if c.intersects(e)]
        pr = d.affiche()
        trop += [f"{n} sur la courbe" for n, c in cadres if any(z == z and c.contains(X(x), Y(z)) for x, z in zip(pr.distances, pr.altitudes))]
        return trop if len(cadres) == 2 else [f"{quoi} : {len(cadres)} barres"]

    fautes = []
    tal = sorted(f.id() for f in b.talus.getFeatures())[0]
    for couche, fid in ((b.tumulus, b.fids[0]), (b.tumulus, b.fids[3]), (b.talus, tal)):
        p.montrer_entite(couche, fid)
        for pente in (True, False):
            p._pente.setChecked(pente)
            for haut in (330, 240):
                p.resize(1280, haut)
                b.souffler()
                fautes += [f"{couche.name()} {fid} pente {pente} {haut} px : {x}" for x in heurts(couche.name())]
    verdict("export : les barres d'échelle ne couvrent ni la courbe ni une étiquette", not fautes, " | ".join(fautes[:6]))
    p._pente.setChecked(True)
    p.montrer_entite(b.talus, tal)
    d.resize(820, 160)
    zone, _bas, _haut, _exag, _X, Y = d._echelle()
    sommet = Y(max(z for z in d.affiche().altitudes if z == z))
    verdict("dessin bas : la courbe passe sous le mot « détection »", sommet >= zone.top() + ligne, f"{sommet - zone.top():.0f} px pour {ligne}")
    p.montrer_entite(b.tumulus, b.fids[0])
    p.resize(1280, 330)
    b.souffler()

    images = next(a.menu() for a in d.menu_export().actions() if a.text() == "En image")
    p._message = None
    next(a for a in images.actions() if a.text() == b.cd.cp.COPIER_IMAGE).trigger()
    verdict("« Copier l'image » : la ligne d'état le confirme", "copiée" in p._etat.texte() and not QApplication.clipboard().pixmap().isNull(), p._etat.texte())

    chemin = b.racine / "coupe.dxf"
    d.regler_hauteurs(10)
    with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(chemin), "")):
        d.exporter_valeurs("dxf")
    texte = chemin.read_text(encoding="ascii")
    verdict("DXF : le message et le fichier disent l'exagération et la pente retirée", "× 10" in p._etat.texte() and "ligne de sol" in p._etat.texte()
            and "NOTE" in texte and "x 10" in texte and "ligne de sol" in texte, p._etat.texte())
    d.regler_hauteurs(0)
    p._pente.setChecked(False)
    with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(chemin), "")):
        d.exporter_valeurs("dxf")
    verdict("DXF sans exagération ni pente retirée : des altitudes vraies, et c'est dit", "altitudes" in p._etat.texte() and "×" not in p._etat.texte(), p._etat.texte())
    p._pente.setChecked(True)


def _retours(b: _Banc, verdict) -> None:
    """Ce que l'utilisateur a réglé est encore là quand il revient ; ce qui n'a plus de sens s'en va et le dit."""
    from qgis.PyQt.QtWidgets import QApplication, QPushButton

    p, d = b.p, b.d
    def coupe():
        return d._export[2]
    tal = sorted(f.id() for f in b.talus.getFeatures())[0]
    p.montrer_entite(b.tumulus, b.fids[0])
    b.bouton("Grand axe").click()
    p.montrer_entite(b.talus, tal)
    p.montrer_entite(b.tumulus, b.fids[1])
    verdict("« Grand axe », un talus, puis un tumulus : toujours « Grand axe »", coupe() == "Grand axe", coupe())
    b.bouton("Petit axe").click()
    p.montrer_entite(b.talus, tal)
    p.montrer_entite(b.tumulus, b.fids[2])
    verdict("« Petit axe » choisi est gardé de même", coupe() == "Petit axe", coupe())
    b.bouton("Grand axe").click()
    p.ecrire_des_planches(str(b.racine / "planche.pdf"))
    p.montrer_entite(b.tumulus, b.fids[3])
    verdict("une planche écrite ne change pas la coupe habituelle", coupe() == "Grand axe", coupe())

    p.montrer_entite(b.talus, tal)
    b.bouton("Aux trois quarts").click()
    p.ranger()
    p.afficher()
    verdict("panneau rangé puis rouvert : la même coupe du tracé", coupe() == "Aux trois quarts", coupe())

    # Les marques.
    p.montrer_trait([(X0 + 70, Y1 - COTE + 100), (X0 + 130, Y1 - COTE + 100)], b.l93)
    b.marquer(0.3)
    b.marquer(0.6)
    marques = d.marques()
    p.ranger()
    p.afficher()
    verdict("trait tracé : ses marques restent quand le panneau se range et se rouvre", len(marques) == 2 and d.marques() == marques, f"{marques} → {d.marques()}")
    p._bande_choisie(5)
    verdict("ses marques restent aussi en coupe en bande : ce sont les mêmes endroits", d.marques() == marques, f"{marques} → {d.marques()}")
    p._bande_choisie(0)
    p.montrer_trait([(X0 + 70, Y1 - COTE + 40), (X0 + 130, Y1 - COTE + 40)], b.l93)
    verdict("un autre trait : ni les marques du précédent, ni leur lecture", d.marques() == [] and "Marque" not in p._etat.texte(), f"{d.marques()} · {p._etat.texte()}")
    p.ranger()
    p._couche = None
    p.afficher()
    verdict("trait tracé, panneau rouvert : son trait est de nouveau sur la carte", p._bande is not None and p._bande.asGeometry() is not None
            and not p._bande.asGeometry().isEmpty())

    # Un lot sans objet dans la couche choisie.
    def lot(cle):
        return next(a for a in p._menu_lots.actions() if a.data() == cle)
    p.montrer_entite(b.tumulus, b.fids[0])
    b.talus.removeSelection()
    lot("douteux").trigger()
    p._combo.setCurrentIndex(p._combo.findData(b.talus.id()))
    p._combo.activated.emit(p._combo.currentIndex())
    b.souffler()
    verdict("lot vide dans la couche choisie : le dessin le dit", "douteux" in d._message and p._fid is None, d._message)
    bouton = next((x for x in d.findChildren(QPushButton) if x.isVisible()), None)
    if bouton is not None:
        bouton.click()
    QApplication.processEvents()
    verdict("lot vide : son bouton revient à toutes les détections et en montre une", p._fid is not None and p._lot == "toutes" and lot("toutes").isChecked()
            and "Ne parcourir que…" in p._menu_lots.title(), f"{p._fid} · {p._lot} · {p._menu_lots.title()}")

    # Le même projet rouvert : mêmes identifiants de couche, autres données.
    p.montrer_entite(b.tumulus, b.fids[0])
    chemin = str(b.racine / "projet.qgs")
    p._passer.setChecked(False)
    sans = [f for f in b.fids if b.verdict_ecrit(f) is None]
    for f in b.fids:
        if f not in sans:
            p.montrer_entite(b.tumulus, f)
            p._effacer_verdict()
    b.projet.write(chemin)
    avant = p._rang.text()
    from osgeo import ogr

    source = b.tumulus.source()
    b.projet.clear()
    b.souffler()
    base = ogr.Open(source.split("|")[0], 1)
    base.ExecuteSQL("UPDATE tumulus SET validation = 'oui'")
    base = None
    b.projet.read(chemin)
    b.souffler(50)
    b.tumulus = next(c for c in b.projet.mapLayers().values() if c.name() == "Tumulus")
    p.montrer_entite(b.tumulus, b.fids[0])
    verdict("même projet rouvert : le compteur relit la couche", f"{len(b.fids)} avec verdict" in p._rang.text(), f"{avant} → {p._rang.text()}")


def _reglages(b: _Banc, verdict) -> None:
    """Un réglage agit, ou le panneau dit pourquoi ; un raccourci marche où qu'on ait cliqué dans le panneau."""
    from unittest import mock

    from qgis.core import QgsFeature, QgsGeometry, QgsRasterLayer, QgsVectorLayer
    from qgis.PyQt.QtCore import QEvent, Qt
    from qgis.PyQt.QtGui import QKeyEvent
    from qgis.PyQt.QtTest import QTest
    from qgis.PyQt.QtWidgets import QApplication, QFileDialog

    p, d, cm = b.p, b.d, b.cd.cm
    # Trait à moitié hors du traitement : une seule alerte, et rien d'affirmé sur ce que personne n'a mesuré.
    p.montrer_trait([(X0 - 30, Y1 - COTE + 100), (X0 + 60, Y1 - COTE + 100)], b.l93)
    b.souffler()
    etat = p._etat.texte()
    verdict("trait en partie hors du terrain : dit une fois, sans « tout au long »",
            etat.count("⚠") == 1 and "tout au long" not in etat and "objet" not in etat, etat)

    # Ligne à moitié hors du traitement : sa coupe en travers, elle, est couverte ; l'alerte parle de l'objet.
    bord = QgsVectorLayer("LineString?crs=EPSG:2154&field=nom:string", "Au bord", "memory")
    f = QgsFeature(bord.fields())
    f.setGeometry(QgsGeometry.fromWkt(f"LINESTRING({X0 + 100} {Y1 - COTE - 40}, {X0 + 100} {Y1 - COTE + 160})"))
    bord.dataProvider().addFeatures([f])
    b.projet.addMapLayer(bord)
    p.montrer_entite(bord, next(bord.getFeatures()).id())
    b.souffler()
    etat = p._etat.texte()
    verdict("objet au bord du terrain, coupe couverte : l'alerte parle de l'objet, pas de la coupe",
            "partie de cet objet" in etat and "sans donnée" not in etat, etat)
    b.projet.removeMapLayer(bord.id())
    b.souffler()

    # « Libre » part exactement de la coupe affichée.
    tal = sorted(f.id() for f in b.talus.getFeatures())[0]
    for couche, fid, bouton in ((b.tumulus, b.fids[0], "Petit axe"), (b.tumulus, b.fids[2], "Grand axe"), (b.talus, tal, "Au quart")):
        p.montrer_entite(couche, fid)
        b.bouton(bouton).click()
        (xa, ya), (xb, yb) = p._trait_montre
        b.bouton("Libre").click()
        (ua, va), (ub, vb) = p._trait_montre
        la, lb = math.hypot(xb - xa, yb - ya), math.hypot(ub - ua, vb - va)
        angle = abs(math.degrees(math.atan2(xb - xa, yb - ya)) - math.degrees(math.atan2(ub - ua, vb - va))) % 180
        verdict(f"« Libre » depuis « {bouton} » ({couche.name()}) : même direction, même longueur", abs(la - lb) <= 1.1 and min(angle, 180 - angle) <= 1.0,
                f"{la:.1f} m → {lb:.1f} m, écart d'angle {min(angle, 180 - angle):.1f}°")
        b.bouton(bouton).click()
    verdict("direction libre : tous les degrés, de 0 à 179", (p._direction.minimum(), p._direction.maximum()) == (0, 179), str(p._direction.maximum()))

    # Un réglage sans effet sur ce qui est montré le dit.
    p.montrer_entite(b.tumulus, b.fids[0])
    for nom, geste, mots in (("rayon des points", lambda: p._rayon_choisi(20), ("rayon", "couches de points")),
                             ("largeur des lignes", lambda: p._largeur_choisie(10), ("largeur", "couches de lignes")),
                             ("distance des points du nuage", lambda: p._tolerance_choisie(2.0), ("distance", "nuage"))):
        p._message = None
        p._composer_etat()
        geste()
        texte = p._etat.texte().lower()
        verdict(f"{nom} sans effet ici : la ligne d'état le dit", all(m in texte for m in mots), p._etat.texte())
    points = QgsVectorLayer("Point?crs=EPSG:2154", "Sites", "memory")
    f = QgsFeature(points.fields())
    f.setGeometry(QgsGeometry.fromWkt(f"POINT({X0 + 100} {Y1 - COTE + 100})"))
    points.dataProvider().addFeatures([f])
    b.ajouter(points)
    b.souffler()
    p.montrer_entite(points, 1)
    p._message = None
    p._rayon_choisi(15)
    verdict("rayon des points devant un point : il agit, sans message", "rayon" not in p._etat.texte().lower(), p._etat.texte())
    verdict("devant une couche à vous, les infobulles parlent d'objet, pas de détection", not any("détection" in w.toolTip() for w in
            (p._suivante, p._precedente, p._longueur, b.bouton("Libre"))), " | ".join(w.toolTip() for w in (p._suivante, p._precedente, p._longueur, b.bouton("Libre"))))
    p.montrer_entite(b.tumulus, b.fids[0])
    verdict("devant une détection, elles parlent de détection", all("détection" in w.toolTip() for w in (p._suivante, p._precedente, p._longueur, b.bouton("Libre"))))

    # Un terrain imposé qui ne couvre pas l'objet : on lit l'autre, et c'est dit.
    from osgeo import gdal, osr

    chemin = str(b.racine / "ailleurs.tif")
    r = gdal.GetDriverByName("GTiff").Create(chemin, 40, 40, 1, gdal.GDT_Float32)
    r.SetGeoTransform((X0 + 5000, 0.5, 0, Y1 + 5000, 0, -0.5))
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(2154)
    r.SetProjection(srs.ExportToWkt())
    r.GetRasterBand(1).Fill(12.0)
    r = None
    ailleurs = b.ajouter(QgsRasterLayer(chemin, "terrain d'ailleurs"))
    b.souffler()
    p.montrer_entite(points, 1)
    p._remplir_le_menu_terrain()
    p._terrain_choisi(b.cd.CLE_COUCHE + ailleurs.id())
    verdict("terrain choisi qui ne couvre pas l'objet : la ligne d'état le dit", "terrain d'ailleurs" in p._etat.texte() and d.a_une_coupe(), p._etat.texte())
    p._terrain_choisi(None)

    # Les touches, quand un champ de nombre a la main.
    p.activateWindow()
    b.souffler(50)
    p.montrer_entite(b.tumulus, b.fids[0])
    if b.verdict_ecrit(b.fids[0]) is not None:
        p._effacer_verdict()
    p._enchainer.setChecked(False)
    b.bouton("Libre").click()
    p._direction.setFocus()

    def garde(touche, texte):
        e = QKeyEvent(QEvent.Type.ShortcutOverride, touche, Qt.KeyboardModifier.NoModifier, texte)
        e.ignore()
        QApplication.sendEvent(p._direction, e)
        return e.isAccepted()

    K = Qt.Key
    verdict("dans le champ « direction », les lettres et Espace restent aux raccourcis", not any(garde(t, x) for t, x in ((K.Key_O, "o"), (K.Key_N, "n"), (K.Key_L, "l"), (K.Key_Space, " "))))
    verdict("dans le champ « direction », les chiffres et Suppr restent au champ", all(garde(t, x) for t, x in ((K.Key_1, "1"), (K.Key_Delete, ""))))
    QTest.keyClick(p._direction, K.Key_O)
    b.souffler()
    verdict("« O » tapé dans le champ « direction » donne le verdict", b.verdict_ecrit(b.fids[0]) == "oui", str(b.verdict_ecrit(b.fids[0])))
    b.bouton("Grand axe").click()

    # Les planches en lot disent ce qui n'y est pas.
    p._passer.setChecked(False)
    for fid in b.fids[:4]:
        p.montrer_entite(b.tumulus, fid)
        p._donner_verdict("oui", bascule=False)
    with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(b.racine / "oui.pdf"), "")), mock.patch.object(cm, "PLANCHES_MAX", 2):
        p._exporter_des_planches("oui")
    verdict("planches des « oui » au-delà de la limite : le message dit combien manquent", "2 planches" in p._etat.texte()
            and f"sur {sum(b.verdict_ecrit(f) == 'oui' for f in b.fids)} " in p._etat.texte(), p._etat.texte())

    # Un traitement sans modèle de terrain : pas de coupe, mais on sait encore ce qu'on juge.
    p.montrer_entite(b.tumulus, b.fids[1])
    with mock.patch.object(p, "_ouvrir", return_value=(None, None)):
        p.montrer_entite(b.tumulus, b.fids[2])
        p._actualiser()
        titre, actif = p._titre.texte(), p._verdicts["oui"].isEnabled()
    verdict("sans modèle de terrain : le titre et les verdicts restent", titre != "" and actif, f"{titre!r} · {actif}")


def _lisibilite(b: _Banc, verdict) -> None:
    """Ce qui est écrit se lit, le bouton de la coupe affichée se voit, et le panneau tient dans un écran moyen."""
    from unittest import mock

    from qgis.PyQt.QtWidgets import QAbstractButton

    p, d, cp = b.p, b.d, b.cd.cp
    tal = sorted(f.id() for f in b.talus.getFeatures())[0]
    p.montrer_entite(b.tumulus, b.fids[0])
    b.bouton("Grand axe").click()
    b.souffler()
    largeurs = [x.width() for x in p._groupe_coupes.buttons()]
    gras = [x.text() for x in p._groupe_coupes.buttons() if x.font().bold()]
    b.bouton("Petit axe").click()
    b.souffler()
    apres = [x.text() for x in p._groupe_coupes.buttons() if x.font().bold()]
    verdict("la coupe affichée se voit sur son bouton, en gras, sans que les autres bougent", (gras, apres) == (["Grand axe"], ["Petit axe"])
            and largeurs == [x.width() for x in p._groupe_coupes.buttons()], f"{gras} puis {apres} · {largeurs}")

    p.montrer_entite(b.talus, tal)
    b.bouton("Libre").click()
    b.souffler()
    verdict("tracé, coupe libre : le panneau tient en 1080 px de large", p.minimumSizeHint().width() <= 1080, f"{p.minimumSizeHint().width()} px")
    p.resize(1280, 330)
    b.souffler()

    def places():
        return [(x.text(), x.x()) for x in (p._nuage, p._bouton_mesurer, p._bouton_affichage, p._bouton_parcours, p._combo) if isinstance(x, QAbstractButton)] + [
            (p._nuage.width(), p._combo.width())]
    libre = places()
    b.bouton("Au milieu").click()
    b.souffler()
    verdict("en 1280 px, aucun bouton ne bouge quand les réglages de « Libre » paraissent", places() == libre, f"{places()} → {libre}")

    # Toutes les classes du nuage : leur légende ne couvre pas le mot « détection ».
    p.montrer_entite(b.tumulus, b.fids[0])
    semis = [(x * 0.5, 53.0 + (x % 7) * 3.0, c) for x in range(60) for _k, _n, c in cp.CLASSES_NUAGE]
    p.resize(1000, 330)
    with mock.patch.object(p, "_etat_du_nuage", return_value=(True, "")), mock.patch.object(p, "_points_du_nuage", return_value=semis):
        p._activer_gestes()
        p._nuage.setCurrentIndex(p._nuage.count() - 1)
        b.souffler()
        d.grab()
        cadres = dict(d.etiquettes)
        legende, mot = cadres.get("classes du nuage"), cadres.get("emprise")
        zone, _bas, _haut, _exag, _X, Y = d._echelle()
        sommet = Y(max(z for _d, z, _c in d._points_affiches()))
        verdict("nuage : la légende des classes ne couvre ni le mot « détection », ni les points", legende is not None and mot is not None
                and not legende.intersects(mot) and sommet >= legende.bottom() - 1, f"légende {legende} · mot {mot} · points à partir de {sommet:.0f}")
        p._nuage.setCurrentIndex(0)
    p._activer_gestes()
    p.resize(1280, 330)

    # Coupes empilées : « tirets : ligne de sol » hors des courbes fines.
    p.montrer_entite(b.talus, tal)
    b.bouton("Empilées").click()
    b.souffler()
    trembles = [[0.25 * math.sin(k * 1.7 + x * (0.6 + 0.1 * k)) for x in d.profil().distances] for k in range(8)]
    d.profil().empilees = trembles
    d.grab()
    zone, _bas, _haut, _exag, X, Y = d._echelle()
    cadre = dict(d.etiquettes).get("ligne de sol")
    pr = d.profil()
    dessus = cadre is not None and any(z == z and cadre.contains(X(x), Y(z)) for coupe in trembles for x, z in zip(pr.distances, coupe))
    verdict("coupes empilées : « tirets : ligne de sol » ne couvre aucune des courbes", cadre is not None and not dessus, str(cadre))

    # Un terrain accidenté : les barres d'échelle rapetissent plutôt que de couvrir la courbe.
    p.montrer_trait([(X0 + 20, Y1 - COTE + 100), (X0 + 180, Y1 - COTE + 100)], b.l93)
    fautes = []
    for haut, pas in [(h, v) for h in (180, 230, 320) for v in (2.0, 6.0, 12.0, 25.0)]:
        d.resize(820, haut)
        profil = d.profil()
        bosses = [math.sin(x / pas) * 0.4 + 0.15 * math.sin(x / 0.9) for x in profil.distances]
        d.montrer(replace(profil, altitudes=[50.0 + v for v in bosses], sol=None, sol_d_ensemble=False), d._couleur)
        d._en_export = True
        try:
            d.grab()
            zone, _bas, _haut, _exag, X, Y = d._echelle()
        finally:
            d._en_export = False
        bouts = [(X(x), Y(z)) for x, z in zip(d.affiche().distances, d.affiche().altitudes)]
        points = [(xa + (xb - xa) * t / 10, ya + (yb - ya) * t / 10) for (xa, ya), (xb, yb) in zip(bouts, bouts[1:]) for t in range(10)]
        fautes += [f"{haut} px, pas {pas} : {n}" for n, c in d.etiquettes if n.startswith("barre") and any(c.contains(x, y) for x, y in points)]
    verdict("export d'un terrain accidenté : les barres d'échelle trouvent une place libre", not fautes, " | ".join(fautes))
    p.resize(1280, 330)

    # Une marque là où vont les barres d'échelle : son fil ne les traverse pas.
    p.montrer_entite(b.tumulus, b.fids[0])
    b.bouton("Grand axe").click()
    n = len(d.affiche().distances)
    d._poser_les_marques([n // 10, n // 5])
    d.image()
    barres = [c for quoi, c in d.etiquettes if quoi.startswith("barre")]
    X = d._echelle()[4]
    fils = [X(d.affiche().distances[i]) for i in d._marques]
    verdict("export avec des marques : leurs fils ne traversent pas les barres d'échelle",
            not any(min(c.left() for c in barres) < x < max(c.right() for c in barres) for x in fils) if barres else True,
            f"{len(barres)} barres · fils à {[round(x) for x in fils]} · {[(round(c.left()), round(c.right())) for c in barres]}")
    d._effacer_les_marques()

    # QGIS sombre : couleur de couche proche du fond, fenêtre du panneau inactive (vue 3D au premier plan).
    from qgis.PyQt.QtGui import QColor, QPalette
    from qgis.PyQt.QtWidgets import QWidget

    p.montrer_entite(b.tumulus, b.fids[0])
    b.bouton("Grand axe").click()
    sombre, couleur = QPalette(d.palette()), QColor(d._couleur)
    sombre.setColor(QPalette.ColorRole.Base, QColor(30, 30, 30))
    sombre.setColor(QPalette.ColorRole.Text, QColor(230, 230, 230))
    sombre.setColor(QPalette.ColorGroup.Inactive, QPalette.ColorRole.Highlight, QColor(30, 30, 30))
    sombre.setColor(QPalette.ColorGroup.Active, QPalette.ColorRole.Highlight, QColor(60, 150, 230))
    d.setPalette(sombre)
    autre = QWidget()
    autre.show()
    autre.activateWindow()
    b.souffler(50)
    d._couleur = QColor(20, 30, 90)
    image = d.grab().toImage()
    zone, _bas, _haut, _exag, X, Y = d._echelle()
    de, a = d.affiche().emprise()
    fleche = image.pixelColor(round(X(de + (a - de) * 0.25)), round(zone.bottom() - 9))
    verdict("QGIS sombre, panneau inactif : la flèche des pieds reste visible", cp.contraste(fleche.getRgb(), (30, 30, 30)) >= 3,
            f"{fleche.name()} · panneau actif : {p.isActiveWindow()}")
    i = min(range(len(d.affiche().distances)), key=lambda k: abs(d.affiche().distances[k] - (de + a) / 2))
    point = image.pixelColor(round(X(d.affiche().distances[i])), round(Y(d.affiche().altitudes[i])))
    verdict("couleur de couche trop sombre pour un fond sombre : la courbe est éclaircie", cp.contraste(point.getRgb(), (30, 30, 30)) >= 2.6, point.name())
    autre.close()
    d._couleur = couleur
    d.setPalette(QPalette())

    seul = next(f for f in b.fids)
    p._lot = "toutes"
    with mock.patch.object(p, "_fids_de", return_value=[seul]):
        p.montrer_entite(b.tumulus, seul)
        verdict("une seule détection : « 1 sur 1 affichée »", p._rang.text().startswith("1 sur 1 affichée") and "affichées" not in p._rang.text(), p._rang.text())


SUJETS = (_verdicts, _geometries, _planche, _exports, _retours, _reglages, _lisibilite)


def controler(racine: Path, verdict, fabriquer, reperes) -> None:
    """Joue tous les sujets ; ``reperes`` : le coin et le côté des données fabriquées."""
    import traceback

    global X0, Y1, COTE
    X0, Y1, COTE = reperes
    for sujet in SUJETS:
        nom, banc = sujet.__name__.strip("_"), None
        try:
            banc = _Banc(racine / f"parcours_{nom}", fabriquer)
            sujet(banc, verdict)
        except Exception:  # noqa: BLE001 — un sujet tombé n'empêche pas les autres
            verdict(f"parcours « {nom} » joué jusqu'au bout", False, traceback.format_exc()[-600:])
        finally:
            if banc is not None:
                banc.fermer()
