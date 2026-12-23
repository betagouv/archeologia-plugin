"""Contrôle des parcours d'une coupe à la fois, joués comme l'utilisateur les joue (vrais boutons, vraies touches,
gestes enchaînés). Appelé par ``controle_coupe_ouverte.py``, qui en porte les verdicts et le mode d'emploi.

Chaque fonction ``_sujet`` monte son panneau sur des données fabriquées et ne dépend d'aucune autre."""
from __future__ import annotations

import time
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


SUJETS = (_verdicts, _geometries)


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
