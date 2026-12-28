"""La vue 3D de QGIS pilotée depuis le panneau « Coupe » (2026-12-12).

Une seule vue, créée par QGIS (``iface.createNewMapCanvas3D``) : elle suit la détection montrée par le
panneau, sur le modèle de terrain de son traitement. Le panneau en règle l'exagération des hauteurs,
l'habillage (couches affichées, relief ombré, qualité du sol), l'azimut du soleil du relief ombré, la
présence des détections, et y reporte le trait de coupe.

Règles : la vue n'est jamais créée ni détruite par l'extension (en détruire une depuis Python fait tomber
QGIS 4) ; le terrain est celui **de la vue**, celui du projet n'est pas touché ; rien n'est ajouté au projet
— le relief ombré et le trait de coupe sont des couches gardées ici, hors de l'arbre. Qt5/Qt6 : énumérés scopés.
"""
from __future__ import annotations

import logging
import math
from typing import Optional

from qgis.PyQt.QtCore import QEvent, QObject, Qt

from ..app.services import coupe as cp
from ..app.services import vue_3d as v3

logger = logging.getLogger("archeologia_pipeline")


class _Souris(QObject):
    """La souris de la vue 3D, à la manière de la démonstration de l'étude : glisser tourne autour du point
    visé, la molette approche, le clic droit (ou du milieu) glissé déplace. Un filtre d'événements posé sur
    la vue de QGIS, dont les commandes sont coupées tant qu'il est là (``setInputHandlersEnabled``) ; les
    touches tapées dans la vue sont montrées au panneau (verdicts, suivante).

    Rien ne doit remonter d'ici : une exception dans un filtre d'événements peut faire tomber QGIS."""

    def __init__(self, vue3d):
        super().__init__()
        self._vue3d = vue3d
        self._bouton = None
        self._x = self._y = 0.0
        self._plainte = False

    def eventFilter(self, _objet, evenement):  # noqa: N802 — Qt
        try:
            return bool(self._traiter(evenement))
        except Exception as e:  # noqa: BLE001
            if not self._plainte:
                self._plainte = True
                logger.warning(f"Vue 3D : souris ignorée ({e})")
            return False

    @staticmethod
    def _position(evenement):
        p = evenement.position() if hasattr(evenement, "position") else evenement.pos()    # Qt6 / Qt5
        return float(p.x()), float(p.y())

    def _traiter(self, evenement) -> bool:
        genre = evenement.type()
        if genre == QEvent.Type.KeyPress:
            if self._vue3d.sur_touche is not None:
                self._vue3d.sur_touche(evenement)
            return False
        if genre == QEvent.Type.Wheel:
            self._vue3d.deplacer(crans=evenement.angleDelta().y() / 120.0)
            return True
        if genre == QEvent.Type.MouseButtonPress:
            self._bouton = evenement.button()
            self._x, self._y = self._position(evenement)
            return True
        if genre == QEvent.Type.MouseButtonRelease:
            self._bouton = None
            return True
        if genre == QEvent.Type.MouseMove:
            if self._bouton is None:
                return False
            x, y = self._position(evenement)
            dx, dy, self._x, self._y = x - self._x, y - self._y, x, y
            if self._bouton == Qt.MouseButton.LeftButton:
                self._vue3d.deplacer(tourner=(dx, dy))
            else:
                self._vue3d.deplacer(glisser=(dx, dy))
            return True
        return genre == QEvent.Type.MouseButtonDblClick


def disponible() -> bool:
    from qgis.core import Qgis

    return v3.disponible(Qgis.versionInt())


def _rasters_du_traitement(projet, dossier) -> dict:
    """Produit → couche raster du traitement présente dans le projet (les courbes de niveau exclues)."""
    from qgis.core import QgsRasterLayer

    trouves: dict = {}
    for couche in projet.mapLayers().values():
        if not isinstance(couche, QgsRasterLayer) or not couche.isValid():
            continue
        produit = v3.produit_de(couche.source(), dossier)
        if produit and couche.renderer() is not None and couche.renderer().type() != "contour":
            trouves.setdefault(produit, couche)
    return trouves


def _origine(projet, couche, terrain) -> tuple:
    """``(dossier, rasters)`` de ce que montre le panneau : le traitement d'une couche de détections, sinon le
    terrain que la coupe lit (celui d'un traitement, ou une couche d'altitude du projet)."""
    if terrain is not None and terrain.dossier is None:
        mnt = projet.mapLayer(v3.couche_de(terrain.cle) or "")
        return None, {"MNT": mnt} if mnt is not None and mnt.isValid() else {}
    dossier = terrain.dossier if terrain is not None else cp.dossier_du_traitement(couche.source()) if couche is not None else None
    return dossier, _rasters_du_traitement(projet, dossier) if dossier is not None else {}


def _images_du_traitement(projet, dossier) -> list:
    """Les images calculées du traitement présentes dans le projet (courbes de niveau exclues), dans
    l'ordre de l'arbre des couches."""
    from qgis.core import QgsRasterLayer

    if dossier is None:
        return []
    return [c for c in projet.layerTreeRoot().layerOrder()
            if isinstance(c, QgsRasterLayer) and c.isValid() and v3.produit_de(c.source(), dossier)
            and c.renderer() is not None and c.renderer().type() != "contour"]


def _est_detection(couche) -> bool:
    return cp.dossier_du_traitement(couche.source()) is not None


def _a_copier(couche) -> bool:
    """Une détection, ou une couche dont un objet est sélectionné (``_sans_selection``)."""
    return _est_detection(couche) or getattr(couche, "selectedFeatureCount", lambda: 0)() > 0


class Vue3D:
    """Le lien entre le panneau et la vue 3D. Les réglages (``exageration``, ``habillage``, ``azimut``,
    ``detections``) se gardent d'une détection à l'autre."""

    def __init__(self, iface):
        self._iface = iface
        self._vue = None
        self._mnt = None
        self._rasters: dict = {}
        self._centre = None
        self._ombre = None            # relief ombré du MNT, hors projet
        self._trait = None            # trait de coupe et repère, hors projet
        self._zones = None            # « Zones mal couvertes » du traitement, si elle est dans le projet
        self._copies: dict = {}       # détections sans sélection, hors projet (id de la couche → copie)
        # Couches hors projet remplacées, gardées en vie jusqu'au prochain ``setLayers`` : la scène 3D tient
        # leurs adresses et s'en débranche à ce moment-là ; détruites avant, QGIS tombe (2026-12-18, QGIS 3.44).
        self._a_lacher: list = []
        self._segment = None
        self._repere = None
        self._pieds: list = []        # la ligne de cote des pieds déplacés
        self._marques = None          # les marques de la coupe, numérotées, hors projet
        self._marquees: list = []
        self.exageration = v3.EXAGERATION
        self.habillage = "couches"
        self.azimut = v3.AZIMUT
        self.detections = True
        self.trait = True             # le trait de coupe reporté sur le relief
        self.souris = False           # la souris de la démonstration (``_Souris``) plutôt que celle de QGIS
        self.sur_touche = None        # le panneau y branche ses touches : O, P, N, Entrée tapés dans la vue
        self._filtre = None           # le filtre posé sur la vue ouverte, s'il y en a un
        self._ecoute = False          # branchée sur les changements de couches de la carte

    # -- état
    def ouverte(self) -> bool:
        if self._vue is None:
            return False
        import qgis._3d  # noqa: F401 — avant de recevoir une vue 3D : sans lui, sip fait tomber QGIS 3.44
        try:
            if any(v is self._vue for v in self._iface.mapCanvases3D()):
                return True
        except Exception:  # noqa: BLE001 — vue détruite côté C++
            pass
        self._vue = self._filtre = None             # fermée à la main : Qt a retiré le filtre avec elle
        self._copies, self._zones = {}, None        # et plus rien ne tient les fichiers du traitement ouverts
        self._a_lacher = []                         # la scène est partie avec la vue
        self._ombre = None
        return False

    def liberer(self) -> None:
        """Un traitement va réécrire son dossier : la vue lâche ce qu'elle tient hors du projet (copies sans
        sélection des détections, relief ombré), sinon Windows refuse la réécriture des GeoPackages. Vue
        ouverte, le relief reste, nu ; les couches reviennent à la prochaine détection montrée."""
        garde = [c for c in (self._marques, self._trait) if c is not None] if self.trait else []
        try:
            if self.ouverte():
                self._vue.mapSettings().setLayers(garde)
        except Exception as e:  # noqa: BLE001 — jamais d'erreur au lancement d'un traitement
            logger.warning(f"Vue 3D : couches non retirées avant le traitement ({e})")
            self._lacher_les_copies()               # la scène les montre peut-être encore : pas de destruction
            self._lacher_l_ombre()
            self._zones = None
            return
        self._copies, self._a_lacher = {}, []
        self._ombre = None
        self._zones = None

    def produits(self) -> set:
        return set(self._rasters)

    def habillages(self, couche, terrain=None) -> list:
        """Ce que le panneau propose pour le traitement de ``couche``, ou de ``terrain`` : (clé, libellé)."""
        from qgis.core import QgsProject

        images = _images_du_traitement(QgsProject.instance(), _origine(QgsProject.instance(), couche, terrain)[0])
        return v3.habillages([(c.id(), c.name()) for c in images])

    def possible(self, couche, terrain=None) -> Optional[str]:
        """``None`` si la vue peut s'ouvrir sur le traitement de ``couche``, ou sur ``terrain`` ; sinon la phrase
        qui dit pourquoi (son modèle de terrain n'est pas dans le projet)."""
        from qgis.core import QgsProject

        return None if "MNT" in _origine(QgsProject.instance(), couche, terrain)[1] else v3.SANS_MNT

    def _ecouter_la_carte(self, oui: bool) -> None:
        """QGIS redonne à la vue 3D les couches du projet à chaque changement des couches de la carte (vu
        sous QGIS 4) : la détection sélectionnée reviendrait remplie de jaune, le trait de coupe partirait."""
        if oui == self._ecoute:
            return
        try:
            signal = self._iface.mapCanvas().layersChanged
            (signal.connect if oui else signal.disconnect)(self._carte_changee)
        except (TypeError, RuntimeError):           # déjà débranché, ou carte détruite
            pass
        self._ecoute = oui

    def _carte_changee(self) -> None:
        from qgis.PyQt.QtCore import QTimer

        QTimer.singleShot(0, self._reposer_les_couches)     # après la remise de QGIS, quel que soit l'ordre

    def _reposer_les_couches(self) -> None:
        try:
            if self.ouverte():
                self._couches()
            else:
                self._ecouter_la_carte(False)
        except Exception:  # noqa: BLE001 — appelé par un signal de QGIS : rien ne doit en sortir
            pass

    def _agrandir(self) -> None:
        """Donne à la fenêtre de la vue qui vient de s'ouvrir une taille lisible. Seulement si QGIS l'a
        ouverte en fenêtre à part (ancrée dans QGIS, elle a la place qu'on lui a faite) ; jamais d'erreur."""
        try:
            from qgis.PyQt.QtWidgets import QApplication

            principale = self._iface.mainWindow()
            for fenetre in QApplication.topLevelWidgets():
                if fenetre is principale or not fenetre.windowTitle().startswith(v3.NOM_DE_VUE):
                    continue
                ecran = fenetre.screen().availableGeometry()
                taille = v3.taille_de_fenetre(fenetre.width(), fenetre.height(), ecran.width(), ecran.height())
                if taille is not None:
                    fenetre.resize(*taille)
        except Exception:  # noqa: BLE001 — une fenêtre restée petite ne doit jamais empêcher la vue
            pass

    # -- ouvrir, suivre
    def montrer(self, couche, entite=None, recadrer: bool = False, terrain=None, emprise=None) -> Optional[str]:
        """Ouvre la vue, ou la déplace si elle l'est déjà, sur ``entite`` (sans elle : sur l'étendue de la
        carte). ``recadrer`` : vue ouverte, revenir au point de vue de départ (trois quarts, nord en haut)
        au lieu de garder celui de l'utilisateur. Un trait tracé, un objet de l'utilisateur : ``terrain`` (celui
        de la coupe) et ``emprise`` (xmin, ymin, xmax, ymax, dans son système), sans couche ni entité. Rend ``None``, ou la phrase qui dit pourquoi rien ne
        s'est ouvert."""
        import qgis._3d  # noqa: F401 — avant createNewMapCanvas3D : sans lui, sip fait tomber QGIS 3.44 (2026-12-12)
        from qgis.core import QgsProject, QgsRectangle

        dossier, rasters = _origine(QgsProject.instance(), couche, terrain)
        if "MNT" not in rasters:
            return v3.SANS_MNT
        nouvelle = not self.ouverte()
        if nouvelle:
            for essai in range(1, 6):               # QGIS veut des noms uniques : un nom déjà pris rend ``None``
                self._vue = self._iface.createNewMapCanvas3D(v3.NOM_DE_VUE if essai == 1 else f"{v3.NOM_DE_VUE} ({essai})")
                if self._vue is not None:
                    break
            if self._vue is None:
                return v3.ECHEC
            self._filtre = None
            self._agrandir()
            self._ecouter_la_carte(True)
        if rasters["MNT"] is not self._mnt:
            self._lacher_l_ombre()                  # autre traitement : autre relief ombré
        self._mnt, self._rasters = rasters["MNT"], rasters
        self._lacher_les_copies()               # autre détection : style, filtre et verdicts relus
        self._zones = next((c for c in QgsProject.instance().mapLayers().values()
                            if dossier is not None and c.isValid() and v3.est_zones_mal_couvertes(c.source(), dossier)), None)
        if not v3.habillage_possible(self.habillage, rasters,
                                     [c.id() for c in _images_du_traitement(QgsProject.instance(), dossier)]):
            self.habillage = "couches"
        sujet = (QgsRectangle(*emprise) if emprise is not None
                 else entite.geometry().boundingBox() if entite is not None and entite.hasGeometry() else None)
        try:
            reglages = self._vue.mapSettings()
            if not reglages.crs().isValid():       # projet sans système de coordonnées : la scène resterait blanche
                reglages.setCrs(self._mnt.crs())
            boite = self._vers_la_scene().transformBoundingBox(sujet) if sujet is not None else self._iface.mapCanvas().extent()
            self._centre = boite.center()           # dans le système de la scène, celui du projet
            cote = v3.cote_de_scene(boite.width(), boite.height()) if sujet is not None else max(boite.width(), boite.height())
            reglages.setExtent(QgsRectangle(self._centre.x() - cote / 2, self._centre.y() - cote / 2,
                                            self._centre.x() + cote / 2, self._centre.y() + cote / 2))
            self._terrain()
            self._couches()
            camera = self._vue.cameraController()
            # Vue déjà ouverte : on garde le point de vue choisi par l'utilisateur, recentré sur la détection.
            depart = nouvelle or recadrer
            self._viser(cote * 0.6 if depart else camera.distance(), v3.INCLINAISON if depart else camera.pitch(),
                        v3.CAP if depart else camera.yaw())
            self._poser_la_souris()
        except Exception as e:  # noqa: BLE001 — la vue reste ouverte, réglable à la main
            logger.warning(f"Vue 3D ouverte sans ses réglages ({e})")
            return v3.ECHEC
        return None

    def _vers_la_scene(self):
        """Du système du terrain à celui de la scène."""
        from qgis.core import QgsCoordinateTransform, QgsProject

        return QgsCoordinateTransform(self._mnt.crs(), self._vue.mapSettings().crs(), QgsProject.instance())

    def _viser(self, distance: float, inclinaison: float, cap: float) -> None:
        from qgis.core import Qgis, QgsVector3D

        camera = self._vue.cameraController()
        if self._centre is None or not hasattr(camera, "setLookingAtMapPoint"):
            return
        ici = self._vers_la_scene().transform(self._centre, Qgis.TransformDirection.Reverse)
        z, ok = self._mnt.dataProvider().sample(ici, 1)
        z = z if ok and z == z else 0.0
        camera.setLookingAtMapPoint(QgsVector3D(self._centre.x(), self._centre.y(), z * self.exageration),
                                    distance, inclinaison, cap)

    def bouger(self, geste: str) -> None:
        """Un geste de caméra du panneau (``v3.pose``) : la vue tourne, s'incline ou s'approche, en visant
        toujours la détection. Rien n'est intercepté : la souris de QGIS garde ses commandes."""
        if not self.ouverte():
            return
        try:
            camera = self._vue.cameraController()
            self._viser(*v3.pose(camera.distance(), camera.pitch(), camera.yaw(), geste))
        except Exception as e:  # noqa: BLE001 — la vue reste réglable à la souris
            logger.warning(f"Vue 3D : geste « {geste} » ignoré ({e})")

    # -- la souris de la démonstration
    def regler_souris(self, oui: bool) -> None:
        self.souris = bool(oui)
        self._poser_la_souris()

    def _poser_la_souris(self) -> None:
        """Pose ou retire le filtre de souris sur la vue ouverte, selon ``souris``."""
        if not self.ouverte():
            return
        if not self.souris:
            self._retirer_la_souris()
            return
        camera = self._vue.cameraController()
        if self._filtre is None and hasattr(camera, "setInputHandlersEnabled") and hasattr(camera, "setLookingAtPoint"):
            self._filtre = _Souris(self)
            self._vue.installEventFilter(self._filtre)
            camera.setInputHandlersEnabled(False)

    def _retirer_la_souris(self) -> None:
        """Rend la souris à QGIS. Toujours avant que l'extension lâche la vue (déchargement)."""
        filtre, self._filtre = self._filtre, None
        if filtre is None:
            return
        try:
            if self.ouverte():
                self._vue.removeEventFilter(filtre)
                self._vue.cameraController().setInputHandlersEnabled(True)
        except Exception as e:  # noqa: BLE001 — vue détruite entre-temps : plus rien à rendre
            logger.warning(f"Vue 3D : souris non rendue à QGIS ({e})")

    def deplacer(self, tourner=None, glisser=None, crans=None) -> None:
        """Un geste de souris dans la vue : tourner autour du point visé, le déplacer, ou approcher."""
        from qgis.core import QgsVector3D

        camera = self._vue.cameraController()
        centre, distance, inclinaison, cap = camera.lookingAtPoint(), camera.distance(), camera.pitch(), camera.yaw()
        if tourner is not None:
            inclinaison, cap = v3.orbite(inclinaison, cap, *tourner)
        if glisser is not None:
            x, y = v3.glisse(centre.x(), centre.y(), distance, cap, glisser[0], glisser[1], self._vue.height())
            centre = QgsVector3D(x, y, centre.z())
        if crans is not None:
            distance = v3.molette(distance, crans)
        camera.setLookingAtPoint(centre, distance, inclinaison, cap)

    # -- réglages
    def _terrain(self) -> None:
        from qgis._3d import QgsDemTerrainSettings

        terrain = QgsDemTerrainSettings()
        terrain.setLayer(self._mnt)
        terrain.setVerticalScale(self.exageration)
        terrain.setResolution(v3.MAILLAGE_TERRAIN)   # sans lui le relief fin tombe entre les mailles
        terrain.setSkirtHeight(v3.JUPE_M)
        self._vue.mapSettings().setTerrainSettings(terrain)

    def regler_exageration(self, valeur: float) -> None:
        self.exageration = v3.borne(valeur)
        if self.ouverte():
            camera = self._vue.cameraController()
            self._terrain()
            self._viser(camera.distance(), camera.pitch(), camera.yaw())

    def regler_habillage(self, cle: str) -> None:
        self.habillage = cle
        if self.ouverte():
            self._couches()

    def regler_azimut(self, degres: float) -> None:
        self.azimut = float(degres) % 360
        if self._ombre is not None:
            self._ombre.renderer().setAzimuth(self.azimut)
            self._ombre.triggerRepaint()
        if self.ouverte() and self.habillage == "ombre":
            self._couches()

    def montrer_detections(self, oui: bool) -> None:
        self.detections = bool(oui)
        if self.ouverte():
            self._couches()

    def montrer_trait(self, oui: bool) -> None:
        self.trait = bool(oui)
        if self.ouverte():
            self._couches()

    def _relief_ombre(self):
        """Le MNT du traitement rendu en relief ombré, soleil à ``azimut`` : une couche hors du projet."""
        from qgis.core import QgsHillshadeRenderer, QgsRasterLayer

        if self._ombre is None:
            self._ombre = QgsRasterLayer(self._mnt.source(), "Relief ombré", "gdal")
            rendu = QgsHillshadeRenderer(self._ombre.dataProvider(), 1, self.azimut, v3.HAUTEUR_SOLEIL)
            rendu.setZFactor(2.0)                   # un micro-relief de quelques décimètres doit accrocher la lumière
            self._ombre.setRenderer(rendu)
        return self._ombre

    def _sans_selection(self, couche):
        """Une copie de la couche de détections, sans sélection, gardée hors du projet : drapée, la sélection
        de QGIS remplirait la détection montrée d'un jaune plein, par-dessus le relief qu'on veut voir."""
        copie = self._copies.get(couche.id())
        if copie is None:
            copie = couche.clone()
            copie.removeSelection()                 # ``clone`` reprend la sélection
            self._copies[couche.id()] = copie
        return copie

    def _couches(self) -> None:
        """Ce qui est posé sur le relief, du dessus au dessous : trait de coupe, détections, habillage."""
        from qgis.core import QgsProject

        affichees = list(self._iface.mapCanvas().layers())
        image = QgsProject.instance().mapLayer(v3.couche_de(self.habillage) or "")
        if v3.couche_de(self.habillage) is not None and image is None:
            self.habillage = "couches"              # image retirée du projet entre-temps
        if self.habillage == "couches":
            couches = [self._sans_selection(c) if _a_copier(c) else c
                       for c in affichees if self.detections or not _est_detection(c)]
        else:
            fond = (image if image is not None else self._relief_ombre() if self.habillage == "ombre"
                    else next(self._rasters[p] for p in v3.PRODUITS_QUALITE if p in self._rasters))
            couches = [self._sans_selection(c) for c in affichees if _est_detection(c)] if self.detections else []
            if self.habillage == "qualite" and self._zones is not None:
                couches.append(self._zones)        # les zones mal couvertes, par-dessus la densité
            couches.append(fond)
        if self.trait:
            couches[:0] = [c for c in (self._marques, self._trait) if c is not None]
        self._vue.mapSettings().setLayers(couches)
        self._a_lacher = []                         # la scène s'en est débranchée : elles peuvent partir

    def _lacher_les_copies(self) -> None:
        """Oublie les copies sans sélection, sans les détruire tant que la scène les montre."""
        self._a_lacher.extend(self._copies.values())
        self._copies = {}

    def _lacher_l_ombre(self) -> None:
        if self._ombre is not None:
            self._a_lacher.append(self._ombre)
        self._ombre = None

    # -- trait de coupe et repère sur le relief
    def tracer(self, segment, repere=None, pieds=(), marques=()) -> None:
        """Reporte sur le relief le trait de coupe (ses points ; ``None`` l'efface), le point survolé sur la coupe, et les
        lignes ``pieds`` de la cote (``coupe_releve.cote_sur_la_carte``). ``marques`` : les points marqués sur la
        coupe, dans l'ordre de leurs numéros."""
        self._marquer(list(marques) if segment is not None else [])
        if (segment, repere, list(pieds)) == (self._segment, self._repere, self._pieds):
            return
        self._segment, self._repere, self._pieds = segment, repere, list(pieds)
        if not self.ouverte():
            return
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer

        nouveau = self._trait is None
        if nouveau:
            self._trait = QgsVectorLayer(f"LineString?crs={self._mnt.crs().authid()}&field=role:string", "Trait de coupe", "memory")
            self._styler_le_trait()
        fournisseur = self._trait.dataProvider()
        fournisseur.truncate()
        entites = []
        if segment is not None:
            trait = QgsFeature(self._trait.fields())
            trait["role"] = "trait"
            trait.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in segment]))
            entites.append(trait)
            if repere is not None:                  # un tiret en travers du trait : le point survolé
                x, y = repere
                r = max(sum(math.dist(a, b) for a, b in zip(segment, segment[1:])) / 14, 1.5)
                # Trait brisé : en travers du tronçon qui porte le point (le détour par lui y est nul).
                (x0, y0), (x1, y1) = min(zip(segment, segment[1:]),
                                         key=lambda ab: math.dist(ab[0], repere) + math.dist(repere, ab[1]) - math.dist(*ab))
                n = math.hypot(x1 - x0, y1 - y0) or 1.0
                ux, uy = (x1 - x0) / n, (y1 - y0) / n
                croix = QgsFeature(self._trait.fields())
                croix["role"] = "repere"
                croix.setGeometry(QgsGeometry.fromPolylineXY(
                    [QgsPointXY(x + uy * r, y - ux * r), QgsPointXY(x - uy * r, y + ux * r)]))
                entites.append(croix)
            for ligne in self._pieds:
                pied = QgsFeature(self._trait.fields())
                pied["role"] = "pied"
                pied.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in ligne]))
                entites.append(pied)
        fournisseur.addFeatures(entites)
        self._trait.updateExtents()
        if nouveau:
            self._couches()
        else:
            self._trait.triggerRepaint()

    def _marquer(self, points: list) -> None:
        if points == self._marquees or not self.ouverte():
            return
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer

        self._marquees = points
        nouvelle = self._marques is None
        if nouvelle:
            self._marques = QgsVectorLayer(f"Point?crs={self._mnt.crs().authid()}&field=numero:integer", "Marques", "memory")
            self._styler_les_marques()
        fournisseur = self._marques.dataProvider()
        fournisseur.truncate()
        entites = []
        for k, (x, y) in enumerate(points):
            marque = QgsFeature(self._marques.fields())
            marque["numero"] = k + 1
            marque.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
            entites.append(marque)
        fournisseur.addFeatures(entites)
        self._marques.updateExtents()
        if nouvelle:
            self._couches()
        else:
            self._marques.triggerRepaint()

    def _styler_les_marques(self) -> None:
        """Un disque noir et son numéro en blanc, comme sur la carte. Le numéro est un symbole, pas une étiquette :
        la vue 3D ne drape pas les étiquettes d'elle-même."""
        from qgis.core import (QgsCategorizedSymbolRenderer, QgsFontMarkerSymbolLayer, QgsMarkerSymbol, QgsRendererCategory,
                               QgsSimpleMarkerSymbolLayer)
        from qgis.PyQt.QtGui import QColor, QFont

        categories = []
        for numero in range(1, cp.MARQUES_MAX + 1):
            disque = QgsSimpleMarkerSymbolLayer()
            disque.setSize(5.2)
            disque.setColor(QColor(20, 20, 20))
            disque.setStrokeColor(QColor(255, 255, 255))
            disque.setStrokeWidth(0.5)
            chiffre = QgsFontMarkerSymbolLayer(QFont().family(), str(numero), 4.6, QColor(255, 255, 255))
            chiffre.setFontStyle("Bold")
            symbole = QgsMarkerSymbol()
            symbole.deleteSymbolLayer(0)
            for couche in (disque, chiffre):
                symbole.appendSymbolLayer(couche)
            categories.append(QgsRendererCategory(numero, symbole, ""))
        self._marques.setRenderer(QgsCategorizedSymbolRenderer("numero", categories))

    def _styler_le_trait(self) -> None:
        from qgis.core import QgsCategorizedSymbolRenderer, QgsRendererCategory, QgsSimpleLineSymbolLayer, QgsSymbol, QgsWkbTypes
        from qgis.PyQt.QtGui import QColor

        def symbole(couleur, largeur):              # sur un liseré blanc : lisible sur tout habillage
            s = QgsSymbol.defaultSymbol(QgsWkbTypes.GeometryType.LineGeometry)
            s.deleteSymbolLayer(0)
            for teinte, epaisseur in ((QColor(255, 255, 255), largeur + 0.8), (couleur, largeur)):
                s.appendSymbolLayer(QgsSimpleLineSymbolLayer(teinte, epaisseur))
            return s

        noir = QColor(20, 20, 20)
        rendu = QgsCategorizedSymbolRenderer("role", [
            QgsRendererCategory("trait", symbole(noir, 0.6), ""), QgsRendererCategory("repere", symbole(noir, 0.6), ""),
            QgsRendererCategory("pied", symbole(QColor(v3.COULEUR_DES_PIEDS), 1.0), "")])
        rendu.setUsingSymbolLevels(False)
        self._trait.setRenderer(rendu)

    def oublier(self) -> None:
        """Déchargement de l'extension : la vue reste à QGIS (sa souris lui est rendue), les couches gardées
        ici sont lâchées."""
        self._retirer_la_souris()
        self._ecouter_la_carte(False)
        self.sur_touche = None
        try:
            if self.ouverte():                      # la vue reste à QGIS : elle ne doit plus montrer nos couches
                self._vue.mapSettings().setLayers([])
        except Exception as e:  # noqa: BLE001 — déchargement : rien ne doit en sortir
            logger.warning(f"Vue 3D : couches non retirées au déchargement ({e})")
        self._vue = self._mnt = self._ombre = self._trait = self._marques = self._zones = None
        self._rasters, self._copies, self._a_lacher = {}, {}, []
