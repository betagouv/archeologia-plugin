"""Étape 1 — Vos données. Trois blocs : le point de départ, la zone d'étude, les résultats.

1. **Point de départ** : la frise cliquable EST le sélecteur ; chaque stade fixe le ``data_mode``. Les stades
   avant le point d'entrée sont « sautés », celui d'entrée porte le badge, ceux d'après sont « exécutés ».
2. **Votre zone d'étude** (refonte du 2026-12-04) : on désigne à gauche — trois cartes de choix pour les
   dalles de l'IGN, un dossier pour les autres points de départ — et on voit à droite ce qui est désigné :
   les dalles ou les fichiers dessinés, leur nombre, la surface. La lecture se fait dans un fil
   d'arrière-plan (:mod:`app.services.zone_etude`), jamais dans celui de l'interface.
3. **Vos résultats** : le dossier des résultats et le nom de l'analyse.

La logique métier (modes, stades, phrases, lecture des emprises) vient des modules purs
:mod:`app.services.source_modes` et :mod:`app.services.zone_etude`.
"""
from __future__ import annotations

import logging
import re
import threading
from pathlib import Path

from qgis.PyQt.QtCore import QPoint, Qt, QTimer, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ...app.services import zone_etude
from ...app.services.nom_analyse import est_automatique, nom_par_defaut
from ...app.services.source_modes import (
    aide_stade,
    message_sortie,
    mode_info,
    normalize_vector_input,
    ordered_modes,
    path_state,
    pipeline_stages,
)
from ..widgets.card import build_card
from ..widgets.entity_row import _Elide
from ..widgets.stage_button import ArrowConnector, StageButton
from ..widgets.zone_etude import ApercuZone, CarteChoix, ListeAttendu

logger = logging.getLogger(__name__)

# Au-delà de ce nombre de dalles, on demande confirmation (téléchargement lourd).
_LARGE_SELECTION_THRESHOLD = 50
# Hauteur du corps du bloc « Votre zone d'étude » : la même dans les quatre points de départ et tous les états
# (rien choisi, lecture, rempli, erreur) — pas de défilement à 1120 × 700 (décision du 2026-12-03).
_HAUTEUR_ZONE = 174
# Délai avant de lire ce qui est tapé au clavier dans le champ du dossier (une lecture par pause, pas par touche).
_DELAI_SAISIE_MS = 400

#: Les trois façons de désigner la zone (point de départ IGN) : (clé, titre, explication, étiquette).
_VOIES = (
    ("carte", "Choisir sur la carte", "je clique les dalles dans QGIS", "LE PLUS SIMPLE"),
    ("fichier", "Fichier de zone…", "un fichier qui dessine ma zone, ou une liste de dalles", ""),
    ("couche", "Couche du projet QGIS…", "une couche ou un groupe déjà ouvert", ""),
)


class SourcePage(QWidget):
    """Page « Vos données » : frise de stades, zone d'étude avec son aperçu, résultats."""

    mode_changed = pyqtSignal(str)
    changed = pyqtSignal()
    # Fil de lecture → fil de l'interface : (jeton de la lecture, …). Un jeton périmé est ignoré.
    _lecture_avance = pyqtSignal(int, int, int)
    _lecture_finie = pyqtSignal(int, object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode = "ign_laz"
        self._source_values: dict = {}  # config_key -> texte (par mode)
        self._loading = False
        # Lecture de la source en arrière-plan : jeton de la demande courante, drapeau d'abandon de la
        # lecture en cours, aperçus déjà lus (revenir à un point de départ ne relit pas le dossier).
        self._jeton = 0
        self._abandon = threading.Event()
        self._lecture = False
        self._apercus: dict = {}
        self._couche = ("", "")            # (chemin, nom) de la couche du projet choisie pendant la séance
        self._lecture_seule = False
        # État de la sélection des dalles sur le canevas (mode ign_laz).
        self._tile_tool = None
        self._grid_layer = None
        self._prev_map_tool = None
        self._masquee_pour_la_carte = False   # l'assistant est masqué le temps du choix sur la carte
        self._msg_item = None
        self._validate_btn = None
        # Bandeau persistant « zoomez pour voir les dalles » + canevas connecté à
        # ``scaleChanged`` (déconnecté au teardown pour ne pas fuiter le signal).
        self._scale_msg_item = None
        self._scale_canvas = None
        self._minuteur = QTimer(self)
        self._minuteur.setSingleShot(True)
        self._minuteur.timeout.connect(self._lire_la_source)
        self._lecture_avance.connect(self._sur_lecture_avance)
        self._lecture_finie.connect(self._sur_lecture_finie)
        self._build()
        self._apply_mode_ui()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        root = QVBoxLayout(self)
        # Sans barre de défilement à la taille d'ouverture (demande de l'utilisateur, 2026-12-03) : ni titre ni
        # phrase d'aide en tête de page (« Cliquez sur ce que vous possédez… » est le sous-titre de l'en-tête de
        # l'assistant), marges resserrées.
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(10)

        # ── 1 · Point de départ : la frise, sans bandeau (sa phrase est en tête du bloc 2) ──
        self._frise_card, fv = build_card("Point de départ", "1")
        frise_row = QHBoxLayout()
        frise_row.setContentsMargins(0, 12, 0, 0)  # place en haut pour le badge ENTRÉE
        frise_row.setSpacing(0)
        self._stage_buttons: dict = {}
        self._connectors: list = []  # (ArrowConnector, right_stage_id)
        for i, st in enumerate(pipeline_stages()):
            if i > 0:
                conn = ArrowConnector()
                frise_row.addWidget(conn)
                self._connectors.append((conn, st.id))
            btn = StageButton(
                st.icon, st.label, st.sub, clickable=(st.mode is not None), optional=st.optional,
                aide=aide_stade(st.id),
            )
            if st.mode is not None:
                btn.clicked.connect(lambda m=st.mode: self._on_mode_clicked(m))
            self._stage_buttons[st.id] = btn
            frise_row.addWidget(btn, 1)
        fv.addLayout(frise_row)
        root.addWidget(self._frise_card)

        # Badge « POINT DE DÉPART » flottant — overlay sur la bordure haute du stade d'entrée.
        self._entry_badge = QLabel("POINT DE DÉPART", self._frise_card)
        self._entry_badge.setObjectName("StageBadge")
        self._entry_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._entry_badge.hide()

        # ── 2 · Votre zone d'étude : ce titre dans les quatre points de départ (décision du 2026-12-04) ──
        self._zone_card, zv = build_card("Votre zone d'étude", "2")
        self._intro = QLabel("")
        self._intro.setObjectName("ZoneIntro")
        self._intro.setWordWrap(True)
        self._intro.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        zv.addWidget(self._intro)
        self._zone_corps = QWidget()
        self._zone_corps.setFixedHeight(_HAUTEUR_ZONE)
        corps = QHBoxLayout(self._zone_corps)
        corps.setContentsMargins(0, 0, 0, 0)
        corps.setSpacing(12)
        self._zone_pile = QStackedWidget()
        self._zone_pile.addWidget(self._build_voies())      # 0 : dalles de l'IGN
        self._zone_pile.addWidget(self._build_dossier())    # 1 : nuages, MNT, indices
        self._apercu = ApercuZone()
        self._apercu.modifier.connect(self._modifier_la_zone)
        self._apercu.effacer.connect(lambda: self._source_edit.setText(""))
        corps.addWidget(self._zone_pile, 5)
        corps.addWidget(self._apercu, 4)
        zv.addWidget(self._zone_corps)
        root.addWidget(self._zone_card)

        # ── 3 · Vos résultats : ce qui ne dépend pas du point de départ ──
        self._resultats_card, rv = build_card("Vos résultats", "3")
        colonnes = QHBoxLayout()
        colonnes.setSpacing(12)
        gauche = QVBoxLayout()
        gauche.setSpacing(3)
        row2 = QHBoxLayout()
        row2.setSpacing(8)
        self._output_edit = QLineEdit()
        self._output_edit.setPlaceholderText("Dossier des résultats : vide ou nouveau, en dehors de vos données")
        self._output_edit.setToolTip("Dossier des résultats")
        self._output_edit.textChanged.connect(self._on_output_changed)
        self._out_browse_btn = QPushButton("Parcourir…")
        self._out_browse_btn.clicked.connect(self._browse_output)
        row2.addWidget(self._output_edit, 1)
        row2.addWidget(self._out_browse_btn)
        gauche.addLayout(row2)
        # Messages élidés (texte complet en infobulle) : un QLabel ordinaire ferait de la largeur de sa phrase
        # la largeur minimale de la fenêtre.
        self._output_msg = _Elide("")
        self._output_msg.setObjectName("FieldMessage")
        gauche.addWidget(self._output_msg)

        # Nom de l'analyse (0.19.0) : proposé d'après le dossier des résultats et suivi tant que
        # l'utilisateur ne l'a pas écrit lui-même (textEdited = saisie seule, pas setText).
        droite = QVBoxLayout()
        droite.setSpacing(3)
        self._nom_edit = QLineEdit()
        self._nom_edit.setPlaceholderText("Nom de l'analyse (proposé d'après le dossier)")
        self._nom_edit.setToolTip(
            "Nom du groupe de couches dans QGIS (suivi de la date du traitement) et titre du rapport"
        )
        self._nom_edit.textEdited.connect(self._on_nom_edited)
        self._nom_auto = True
        self._nom_msg = _Elide("Nom de l'analyse : nomme vos couches et titre le rapport.")
        self._nom_msg.setObjectName("FieldMessage")
        droite.addWidget(self._nom_edit)
        droite.addWidget(self._nom_msg)
        colonnes.addLayout(gauche, 3)
        colonnes.addLayout(droite, 2)
        rv.addLayout(colonnes)
        root.addWidget(self._resultats_card)
        root.addStretch(1)

    def _build_voies(self) -> QWidget:
        """Point de départ IGN : trois cartes de choix exclusives. Plus de champ de chemin : la réponse est
        l'aperçu, et le fichier de travail du plugin (``data/temp_zones``) ne s'affiche jamais."""
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        self._voies: dict = {}
        gestes = {"carte": self._pick_dalles_on_canvas, "fichier": self._browse_source,
                  "couche": self._pick_qgis_layer}
        for cle, titre, sous, etiquette in _VOIES:
            carte = CarteChoix(titre, sous, etiquette)
            carte.clicked.connect(gestes[cle])
            self._voies[cle] = carte
            v.addWidget(carte, 1)
        return page

    def _build_dossier(self) -> QWidget:
        """Nuages, MNT, indices : le dossier, puis « Ce que le plugin attend », coché à la lecture."""
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        self._source_label = QLabel("")
        self._source_label.setObjectName("FieldLabel")
        row1 = QHBoxLayout()
        row1.setSpacing(8)
        # Le champ porte la source des QUATRE points de départ (pour l'IGN il n'est pas montré).
        self._source_edit = QLineEdit()
        self._source_edit.textChanged.connect(self._on_source_text_changed)
        self._browse_btn = QPushButton("Parcourir…")
        self._browse_btn.clicked.connect(self._browse_source)
        row1.addWidget(self._source_edit, 1)
        row1.addWidget(self._browse_btn)
        self._attendu = ListeAttendu()
        v.addWidget(self._source_label)
        v.addLayout(row1)
        v.addSpacing(8)
        v.addWidget(self._attendu)
        v.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # Mode
    # ------------------------------------------------------------------
    def _on_mode_clicked(self, mode: str) -> None:
        if mode == self._mode:
            return
        self._stash_current_source()
        self._mode = mode
        self._apply_mode_ui()
        if not self._loading:
            self.mode_changed.emit(mode)
            self.changed.emit()

    def _stash_current_source(self) -> None:
        self._source_values[mode_info(self._mode).config_key] = self._source_edit.text().strip()

    def _apply_mode_ui(self) -> None:
        info = mode_info(self._mode)
        entry = info.entry_stage
        for st in pipeline_stages():
            if st.id == entry:
                role = "entry"
            elif st.id > entry:
                role = "executed"
            else:
                role = "skipped"
            self._stage_buttons[st.id].set_role(role)
        for conn, right_id in self._connectors:
            conn.set_active(right_id >= entry)

        # La phrase de l'ancien bandeau, en tête du bloc 2. Pour l'IGN, la fraîcheur de la grille livrée (A8,
        # 2026-10-08), lue dans le fichier.
        phrase = ""
        if self._mode == "ign_laz":
            from ...pipeline.ign.quadrillage_paths import (
                phrase_quadrillage, quadrillage_info, resolve_quadrillage_path,
            )
            phrase = phrase_quadrillage(quadrillage_info(resolve_quadrillage_path(self._plugin_root())))
        # Deux lignes réservées : la phrase d'un point de départ en tient une ou deux, et le bloc ne doit pas
        # changer de hauteur quand on en change (2026-12-03). Mesurées sur le libellé lui-même.
        self._intro.ensurePolished()
        self._intro.setText("A\nA")
        self._intro.setFixedHeight(self._intro.sizeHint().height())
        self._intro.setText(zone_etude.intro(self._mode, phrase))
        self._source_label.setText(info.source_label)
        self._source_edit.setPlaceholderText(info.placeholder)
        self._zone_pile.setCurrentIndex(0 if self._mode == "ign_laz" else 1)
        if self._mode != "ign_laz":
            # Changer de mode pendant une sélection en cours : on ferme proprement.
            self.cancel_dalles_selection_if_active()

        prev = self._loading
        self._loading = True
        try:
            self._source_edit.setText(self._source_values.get(info.config_key, ""))
        finally:
            self._loading = prev
        self._refresh_source_validation(deja_lu=True)
        self._refresh_output_validation()
        QTimer.singleShot(0, self._reposition_entry_badge)

    def _reposition_entry_badge(self) -> None:
        """Place le badge « POINT DE DÉPART » à cheval sur la bordure haute du stade d'entrée."""
        badge = getattr(self, "_entry_badge", None)
        if badge is None:
            return
        btn = self._stage_buttons.get(mode_info(self._mode).entry_stage)
        if btn is None:
            badge.hide()
            return
        badge.adjustSize()
        top_left = btn.mapTo(self._frise_card, QPoint(0, 0))
        x = top_left.x() + (btn.width() - badge.width()) // 2
        y = top_left.y() - badge.height() // 2
        badge.move(x, max(0, y))
        badge.raise_()
        badge.show()

    def resizeEvent(self, event):  # noqa: N802 (signature Qt)
        super().resizeEvent(event)
        # Appel synchrone : pendant un drag continu, le badge doit suivre la
        # bulle dans la même frame (le timer seul le faisait « traîner »).
        self._reposition_entry_badge()
        QTimer.singleShot(0, self._reposition_entry_badge)

    def showEvent(self, event):  # noqa: N802 (signature Qt)
        super().showEvent(event)
        QTimer.singleShot(0, self._reposition_entry_badge)

    # ------------------------------------------------------------------
    # Browse
    # ------------------------------------------------------------------
    def _browse_source(self) -> None:
        info = mode_info(self._mode)
        if info.is_file:
            path, _ = QFileDialog.getOpenFileName(
                self,
                "Choisir le fichier qui dessine votre zone (polygones, lignes ou points), ou une liste de dalles",
                "",
                "Zone ou liste de dalles (*.shp *.dbf *.geojson *.json *.gpkg *.txt);;Tous (*.*)",
            )
        else:
            path = QFileDialog.getExistingDirectory(self, "Choisir le dossier de vos fichiers")
        if path:
            self._poser_la_source(path)

    def _poser_la_source(self, chemin: str, couche: str = "") -> None:
        """Un geste a désigné la source : on la pose et on la relit, même si le chemin n'a pas changé (un
        ``setText`` identique n'émet pas ``textChanged`` : nouvelle sélection sur la carte, dossier complété)."""
        self._couche = (chemin, couche) if couche else ("", "")
        self._minuteur.stop()
        if self._source_edit.text() == chemin:
            self._refresh_source_validation()
        else:
            self._source_edit.setText(chemin)

    def _modifier_la_zone(self) -> None:
        """« Modifier » de l'aperçu : refaire le geste qui a désigné la zone."""
        voie = self._voie()
        if voie == "carte":
            self._pick_dalles_on_canvas()
        elif voie == "couche":
            self._pick_qgis_layer()
        else:
            self._browse_source()

    def _voie(self) -> str:
        """La carte de choix qui correspond à la source IGN courante (``""`` si rien n'est choisi)."""
        texte = self._source_edit.text().strip()
        if texte and texte == self._couche[0]:
            return "couche"
        voie = zone_etude.voie_de(texte)
        return "fichier" if voie == "liste" else voie

    def _browse_output(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "Sélectionner le dossier de sortie")
        if directory:
            self._output_edit.setText(directory)

    def _pick_qgis_layer(self) -> None:
        try:
            from qgis.core import QgsProject, QgsVectorFileWriter, QgsWkbTypes
            from qgis.PyQt.QtWidgets import QInputDialog
        except ImportError:
            QMessageBox.warning(self, "Erreur", "API QGIS non disponible.")
            return

        project = QgsProject.instance()
        # La résolution des dalles (union + filtre spatial) accepte toute
        # géométrie : points/lignes/polygones. Seules les tables sans
        # géométrie (ex. .dbf chargé seul) sont exclues.
        geom_types = (
            QgsWkbTypes.GeometryType.PointGeometry,
            QgsWkbTypes.GeometryType.LineGeometry,
            QgsWkbTypes.GeometryType.PolygonGeometry,
        )

        def _usable(lyr) -> bool:
            return lyr is not None and hasattr(lyr, "geometryType") and lyr.geometryType() in geom_types

        # Entrées proposées : (libellé, nom de base, couches). Les groupes du
        # panneau Couches d'abord (leurs couches seront unionnées), puis les
        # couches individuelles.
        entries = []
        for grp in project.layerTreeRoot().findGroups(True):
            grp_layers = [tl.layer() for tl in grp.findLayers() if _usable(tl.layer())]
            if grp_layers:
                entries.append(
                    (f"📁 {grp.name()}  ({len(grp_layers)} couches)", grp.name(), grp_layers)
                )
        for lyr in project.mapLayers().values():
            if _usable(lyr):
                entries.append((f"{lyr.name()}  ({lyr.featureCount()} entités)", lyr.name(), [lyr]))

        if not entries:
            QMessageBox.information(
                self,
                "Aucune couche vecteur",
                "Aucune couche vecteur avec géométrie n'est chargée dans le projet QGIS.",
            )
            return
        names = [label for label, _, _ in entries]
        chosen, ok = QInputDialog.getItem(
            self, "Couche ou groupe", "Zone d'étude :", names, 0, False
        )
        if not ok:
            return
        _, base_name, layers = entries[names.index(chosen)]

        # Couche unique déjà sur disque : on la pointe directement, pas de copie.
        if len(layers) == 1:
            p = normalize_vector_input(Path(layers[0].source().split("|")[0].strip()))
            if p.exists() and p.suffix.lower() in (".shp", ".geojson", ".json", ".gpkg"):
                self._poser_la_source(str(p), couche=base_name)
                return

        # Sinon (groupe, couche mémoire, couche distante) : export dans un seul
        # GeoPackage multi-couches — resolve_tiles_from_polygon unionne toutes
        # les couches du fichier, chacune avec son propre CRS.
        export_dir = self._plugin_root() / "data" / "temp_zones"
        export_dir.mkdir(parents=True, exist_ok=True)
        out = export_dir / f"zone_{re.sub(r'[^A-Za-z0-9_-]', '_', base_name)}.gpkg"
        try:
            out.unlink(missing_ok=True)  # sinon les anciennes couches s'empilent
        except OSError as e:
            QMessageBox.warning(
                self,
                "Couche déjà ouverte",
                "La copie précédente de cette zone est encore ouverte dans QGIS : retirez-la du projet, "
                f"puis réessayez.\n({e})",
            )
            return

        used_names = set()
        for i, lyr in enumerate(layers):
            # Deux couches homonymes dans le groupe s'écraseraient dans le GPKG.
            layer_name = lyr.name()
            while layer_name in used_names:
                layer_name = f"{lyr.name()}_{len(used_names)}"
            used_names.add(layer_name)

            save_options = QgsVectorFileWriter.SaveVectorOptions()
            save_options.driverName = "GPKG"
            save_options.layerName = layer_name
            if i:
                save_options.actionOnExistingFile = (
                    QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer
                )
            error = QgsVectorFileWriter.writeAsVectorFormatV3(
                lyr, str(out), project.transformContext(), save_options
            )
            if error[0] != QgsVectorFileWriter.WriterError.NoError:
                QMessageBox.warning(
                    self,
                    "Erreur d'export",
                    f"Impossible d'exporter la couche « {lyr.name()} ».\n{error[1]}",
                )
                return
        self._poser_la_source(str(out), couche=base_name)

    # ------------------------------------------------------------------
    # Sélection des dalles IGN directement sur le canevas (mode ign_laz)
    # ------------------------------------------------------------------
    def _plugin_root(self) -> Path:
        return Path(__file__).resolve().parents[3]

    def _pick_dalles_on_canvas(self) -> None:
        """Active l'outil de sélection des dalles sur la carte QGIS."""
        try:
            from qgis.utils import iface

            from ..map_tools.grid_layer import (
                charger_apercu,
                load_quadrillage_layer,
                zoom_to_france_metro_if_hidden,
            )
            from ..map_tools.tile_picker_tool import TilePickerMapTool
        except ImportError:
            QMessageBox.warning(self, "Erreur", "API QGIS non disponible.")
            return
        if iface is None or iface.mapCanvas() is None:
            QMessageBox.warning(self, "Erreur", "Canevas QGIS indisponible.")
            return
        if self._tile_tool is not None:
            # Auto-réparation : si l'outil est posé mais plus actif sur le canevas
            # (teardown précédent avorté), on nettoie l'état périmé puis on continue
            # — sinon le bouton resterait bloqué jusqu'à un redémarrage de QGIS.
            if iface.mapCanvas().mapTool() is self._tile_tool:
                return  # réellement actif
            logger.warning("Sélection dalles : état périmé (_tile_tool inactif) → nettoyage")
            self._teardown_dalles_selection()

        layer = load_quadrillage_layer(self._plugin_root())
        if layer is None:
            QMessageBox.warning(
                self,
                "Quadrillage introuvable",
                "Le quadrillage IGN (data/quadrillage_france/) est introuvable ou "
                "invalide. Placez le shapefile TA_diff_pkk_lidarhd_classe.shp (et son "
                "index .qix) dans ce dossier.",
            )
            return
        # Toujours 0 dalle au départ (décision du 2026-12-01) ; la liste du champ se reprend par le bouton
        # « Reprendre la liste » de la barre (avant : présélection d'office, 2026-11-10).
        layer.removeSelection()
        charger_apercu(layer)   # aplat de la couverture, visible tant que la grille est masquée
        self._ajouter_fond_si_aucun()
        zoom_to_france_metro_if_hidden(layer)  # cadre la métropole si la vue est perdue (U1)

        canvas = iface.mapCanvas()
        self._grid_layer = layer
        self._prev_map_tool = canvas.mapTool()
        tool = TilePickerMapTool(canvas, layer)
        # Le compteur suit la COUCHE (source de vérité), pas le seul outil : une sélection faite avec l'outil
        # natif de QGIS ou depuis le panneau Couches compte aussi (déconnecté au teardown).
        layer.selectionChanged.connect(self._on_grid_selection_changed)
        tool.cancelled.connect(self._on_tiles_cancel)
        tool.too_zoomed_out.connect(self._on_too_zoomed_out)
        self._tile_tool = tool
        canvas.setMapTool(tool)
        self._pousser_barre_dalles()

        # Bandeau persistant + suivi de l'échelle : tant que la grille est masquée
        # (vue trop dézoomée), un avertissement reste affiché et se met à jour ;
        # il disparaît dès que la grille redevient visible.
        self._scale_canvas = canvas
        canvas.scaleChanged.connect(self._on_canvas_scale_changed)
        self._refresh_scale_notice()

        self._voies["carte"].setEnabled(False)
        # Dégager le canevas en MASQUANT l'assistant (2026-11-12) : sa taille et sa place ne
        # changent plus (l'ancien resserrement contre le bord droit, H-02, les modifiait) ; une
        # barrette flottante dit qu'il attend, la barre de message de QGIS porte le compte et
        # « Valider ». NE PAS utiliser lower() ni la réduire : sur Windows, abaisser une
        # fenêtre possédée par QGIS minimise QGIS, et la réduire laisse une barre minuscule.
        try:
            win = self.window()
            if hasattr(win, "masquer_vers_barrette"):
                win.masquer_vers_barrette("Choix des dalles sur la carte")
                self._masquee_pour_la_carte = True
        except Exception:
            self._masquee_pour_la_carte = False

    def _ajouter_fond_si_aucun(self) -> None:
        """Ajoute et affiche le Plan IGN quand le projet n'a aucun fond (``grid_view.fond_a_ajouter``) : sans
        repère, la grille cadrée sur la France paraissait absente (retour de séance, 2026-11). Le fond reste
        dans le projet après le choix des dalles, dans le groupe « Fonds de carte » du catalogue."""
        try:
            from qgis.core import Qgis, QgsProject, QgsRasterLayer
            from qgis.utils import iface

            from ...app.services import fonds_publics as fp
            from ...app.services.grid_view import fond_a_ajouter
            from ..fonds_page import FondsPage
        except ImportError:
            return
        couches = QgsProject.instance().mapLayers().values()
        fond_id = fond_a_ajouter(types_couches=["raster" if isinstance(c, QgsRasterLayer) else "vector"
                                                for c in couches])
        if not fond_id:
            return
        try:
            _service, fonds = fp.charger(self._plugin_root() / fp.CATALOGUE)
            fond = next(f for f in fonds if f.id == fond_id)
            page = FondsPage(self._plugin_root(), iface=iface)
            ajoutes, _deja = page.ajouter_fonds([fond], visibles={fond_id})
            indisponible = bool(page.indisponibles)
            page.deleteLater()
        except Exception:  # noqa: BLE001 — un fond de confort ne doit jamais empêcher de choisir les dalles
            logger.exception("Fond de repère non ajouté")
            return
        if iface is None:   # hors QGIS de bureau (rendu hors écran) : pas de barre de message
            return
        bar = iface.messageBar()
        if ajoutes:
            bar.pushMessage("Fond de carte", f"« {fond.titre} » ajouté pour vous repérer (groupe « Fonds de carte »)",
                            level=Qgis.MessageLevel.Info, duration=6)
        elif indisponible:
            bar.pushMessage("Fond de carte", f"« {fond.titre} » indisponible (connexion ?) : ajoutez un fond de "
                            "carte pour vous repérer", level=Qgis.MessageLevel.Warning, duration=8)

    def _pousser_barre_dalles(self) -> None:
        """Barre de message QGIS (compteur, Valider, Tout effacer, Annuler) : reste visible même si le dialogue
        est réduit. Remise par le compteur si l'utilisateur l'a fermée par sa croix (le bouton est alors détruit)."""
        from qgis.core import Qgis
        from qgis.utils import iface

        layer = self._grid_layer
        bar = iface.messageBar()
        widget = bar.createMessage(
            "Sélection des dalles IGN",
            "Cliquez une dalle (bascule), encadrez pour ajouter, Ctrl+encadré pour retirer. "
            "Échap pour annuler.",
        )
        self._validate_btn = QPushButton("Valider (0 dalle)", widget)
        self._validate_btn.clicked.connect(self._on_tiles_validate)
        self._on_tiles_selection_changed(layer.selectedFeatureCount())   # barre remise : le compte en cours
        clear_btn = QPushButton("Tout effacer", widget)
        clear_btn.clicked.connect(self._on_clear_selection)
        cancel_btn = QPushButton("Annuler", widget)
        cancel_btn.clicked.connect(self._on_tiles_cancel)
        widget.layout().addWidget(self._validate_btn)
        n_liste = len(self._urls_du_champ())
        if n_liste:   # seulement si le champ porte déjà une liste (choix précédent sur la carte, ou fichier fourni)
            reprendre_btn = QPushButton(f"Reprendre la liste ({n_liste} dalle{'s' if n_liste > 1 else ''})", widget)
            reprendre_btn.setToolTip("Ajoute à la sélection les dalles déjà retenues")
            reprendre_btn.clicked.connect(lambda: self._preselectionner_depuis_le_champ(self._grid_layer))
            widget.layout().addWidget(reprendre_btn)
        widget.layout().addWidget(clear_btn)
        widget.layout().addWidget(cancel_btn)
        bar.pushWidget(widget, Qgis.MessageLevel.Info)
        self._msg_item = widget

    def _urls_du_champ(self) -> list:
        """Adresses des dalles de la liste ``.txt`` du champ (choix précédent sur la carte, ou liste fournie) ;
        ``[]`` si le champ n'en porte pas."""
        from ...app.services.tile_selection import urls_de_la_liste

        chemin = Path(self._source_edit.text().strip())
        if chemin.suffix.lower() != ".txt" or not chemin.is_file():
            return []
        try:
            return urls_de_la_liste(chemin.read_text(encoding="utf-8"))
        except OSError:
            return []

    def _preselectionner_depuis_le_champ(self, layer) -> None:
        """Bouton « Reprendre la liste » : AJOUTE à la sélection les dalles de la liste du champ (celles déjà
        prises sur la carte restent). Silencieux si le champ n'en porte pas."""
        from qgis.core import Qgis

        urls = self._urls_du_champ()
        if not urls or layer is None:
            return
        valeurs = ", ".join("'" + u.replace("'", "''") + "'" for u in urls)
        layer.selectByExpression(f'"url_telech" IN ({valeurs})', Qgis.SelectBehavior.AddToSelection)
        logger.info("Sélection dalles : %s dalle(s) de la liste du champ resélectionnée(s) (liste : %s)",
                    layer.selectedFeatureCount(), len(urls))

    def _on_grid_selection_changed(self, *_args) -> None:
        if self._grid_layer is not None:
            self._on_tiles_selection_changed(self._grid_layer.selectedFeatureCount())

    def _on_tiles_selection_changed(self, n: int) -> None:
        from qgis.PyQt import sip

        if self._validate_btn is not None and sip.isdeleted(self._validate_btn):
            self._pousser_barre_dalles()  # barre fermée par sa croix : elle revient avec le bon compte
            return
        if self._validate_btn is not None:
            from ...app.services.tile_selection import estimate_download_size

            est = estimate_download_size(n)
            suffix = f" {est}" if est else ""
            self._validate_btn.setText(f"Valider ({n} dalle{'s' if n > 1 else ''}{suffix})")

    def _on_clear_selection(self) -> None:
        if self._grid_layer is not None:
            self._grid_layer.removeSelection()
            self._on_tiles_selection_changed(0)

    def _on_too_zoomed_out(self) -> None:
        # Clic/encadré tenté alors que la grille est masquée (vue trop dézoomée).
        try:
            from qgis.core import Qgis
            from qgis.utils import iface

            if iface is not None:
                iface.messageBar().pushMessage(
                    "Zoomez davantage pour afficher et sélectionner les dalles",
                    level=Qgis.MessageLevel.Warning,
                    duration=3,
                )
        except Exception:
            pass

    def _on_canvas_scale_changed(self, *_args) -> None:
        # ``QgsMapCanvas.scaleChanged`` émet l'échelle ; on n'a besoin que de l'état.
        self._refresh_scale_notice()

    def _refresh_scale_notice(self) -> None:
        """Affiche / actualise / retire le bandeau « zoomez pour voir les dalles ».

        Persistant tant que la grille est masquée (vue trop dézoomée) ; le texte suit
        l'échelle courante ; il disparaît dès que la grille redevient visible. On ne
        re-pousse qu'à l'apparition (sinon ``setText`` sur l'item existant).
        """
        try:
            from qgis.core import Qgis
            from qgis.utils import iface

            from ...app.services.grid_view import grid_is_hidden
        except ImportError:
            return
        layer = self._grid_layer
        canvas = self._scale_canvas
        if iface is None or layer is None or canvas is None:
            return
        hidden = grid_is_hidden(
            layer.hasScaleBasedVisibility(), canvas.scale(), layer.minimumScale()
        )
        bar = iface.messageBar()
        if hidden:
            cur = f"{int(canvas.scale()):,}".replace(",", " ")
            req = f"{int(layer.minimumScale()):,}".replace(",", " ")
            text = f"Zoomez pour afficher les dalles — échelle 1:{cur} (requise ≤ 1:{req})"
            if self._scale_msg_item is None:
                item = bar.createMessage("Sélection des dalles", text)
                bar.pushWidget(item, Qgis.MessageLevel.Warning)
                self._scale_msg_item = item
            else:
                try:
                    self._scale_msg_item.setText(text)
                except Exception:
                    pass
        elif self._scale_msg_item is not None:
            try:
                bar.popWidget(self._scale_msg_item)
            except Exception:
                pass
            self._scale_msg_item = None

    def _on_tiles_validate(self) -> None:
        layer = self._grid_layer
        if layer is None:
            self._defer_teardown()
            return
        ids = layer.selectedFeatureIds()
        if not ids:
            QMessageBox.information(
                self, "Aucune dalle", "Sélectionnez au moins une dalle (clic ou encadré)."
            )
            return  # rester en mode sélection
        from qgis.core import QgsFeatureRequest

        from ...app.services.tile_selection import estimate_download_size, format_dalles_urls, urls_de_la_liste
        from ...app.services.zone_etude import nom_liste_carte

        n = len(ids)
        if n > _LARGE_SELECTION_THRESHOLD:
            box = QMessageBox(self)
            box.setWindowTitle("Téléchargement volumineux")
            box.setIcon(QMessageBox.Icon.Question)
            box.setText(f"{n} dalles choisies ({estimate_download_size(n)}).")
            telecharger = box.addButton(f"Télécharger {n} dalles", QMessageBox.ButtonRole.AcceptRole)
            box.addButton("Revenir à la sélection", QMessageBox.ButtonRole.RejectRole)
            box.setDefaultButton(telecharger)
            box.exec()
            if box.clickedButton() is not telecharger:
                return  # rester en mode sélection

        # Lecture des entités + écriture du fichier : si ça échoue (champ illisible,
        # dossier non inscriptible…), on NE déclenche PAS le teardown — la sélection
        # est conservée et « Annuler » reste la porte de sortie (qui réactive le
        # bouton). Sans ce garde-fou, un échec laissait l'outil/le bouton bloqués
        # jusqu'au redémarrage de QGIS.
        try:
            tiles = [
                (
                    str(f["nom_pkk"]) if f["nom_pkk"] else "",
                    str(f["url_telech"]) if f["url_telech"] else "",
                )
                for f in layer.getFeatures(QgsFeatureRequest().setFilterFids(ids))
            ]
            export_dir = self._plugin_root() / "data" / "temp_zones"
            export_dir.mkdir(parents=True, exist_ok=True)
            contenu = format_dalles_urls(tiles)
            out_path = export_dir / nom_liste_carte(contenu)   # un fichier par sélection (recette 100.9)
            out_path.write_text(contenu, encoding="utf-8")
            n_ecrites = len(urls_de_la_liste(contenu))   # sans URL http ou en double : pas écrites
        except Exception:
            logger.exception("Échec de l'enregistrement de la sélection (n=%s)", n)
            QMessageBox.warning(
                self,
                "Échec de l'enregistrement",
                "Impossible d'enregistrer la sélection des dalles. La sélection est "
                "conservée — réessayez ou cliquez « Annuler ».",
            )
            return  # rester en mode sélection
        try:
            from qgis.core import Qgis
            from qgis.utils import iface

            if iface is not None:
                iface.messageBar().pushMessage(
                    f"{n_ecrites} dalle(s) enregistrée(s)", level=Qgis.MessageLevel.Success, duration=4
                )
        except Exception:
            pass
        self._defer_teardown()
        self._poser_la_source(str(out_path))   # relit le compte même si le chemin n'a pas changé

    def _on_tiles_cancel(self) -> None:
        self._defer_teardown()

    def _defer_teardown(self) -> None:
        # Différé : on est dans le slot d'un bouton de la barre de message ; la
        # détruire de façon synchrone (popWidget) supprimerait l'émetteur courant.
        QTimer.singleShot(0, self._teardown_dalles_selection)

    def cancel_dalles_selection_if_active(self) -> None:
        """Ferme proprement une sélection en cours (fermeture/unload/run/mode).

        Synchrone (pas appelée depuis le slot d'un widget de la barre de message)
        → nécessaire pour un teardown immédiat à la fermeture/l'unload.
        """
        if (
            self._tile_tool is not None
            or self._grid_layer is not None
            or self._msg_item is not None
            or self._scale_msg_item is not None
            or self._scale_canvas is not None
        ):
            self._teardown_dalles_selection()

    def _teardown_dalles_selection(self) -> None:
        """Restaure l'outil-carte, retire la barre de message et la couche. Idempotent."""
        try:
            from qgis.utils import iface
        except ImportError:
            iface = None
        canvas = iface.mapCanvas() if iface is not None else None
        if canvas is not None and self._tile_tool is not None:
            if self._prev_map_tool is not None:
                canvas.setMapTool(self._prev_map_tool)
            else:
                canvas.unsetMapTool(self._tile_tool)
        if self._tile_tool is not None:
            try:
                self._tile_tool.cleanup()
            except Exception:
                pass
        if iface is not None and self._msg_item is not None:
            try:
                iface.messageBar().popWidget(self._msg_item)
            except Exception:
                pass
        # Déconnecter le suivi d'échelle (sinon le signal fuiterait d'une session de
        # sélection à l'autre) et retirer le bandeau persistant.
        if self._scale_canvas is not None:
            try:
                self._scale_canvas.scaleChanged.disconnect(self._on_canvas_scale_changed)
            except (TypeError, RuntimeError):
                pass  # déjà déconnecté / objet C++ détruit
        if iface is not None and self._scale_msg_item is not None:
            try:
                iface.messageBar().popWidget(self._scale_msg_item)
            except Exception:
                pass
        if self._grid_layer is not None:
            try:
                self._grid_layer.selectionChanged.disconnect(self._on_grid_selection_changed)
            except (TypeError, RuntimeError):
                pass  # déjà déconnecté / objet C++ détruit
        try:
            from ..map_tools.grid_layer import remove_quadrillage_layer

            remove_quadrillage_layer()
        except Exception:
            pass
        self._tile_tool = None
        self._grid_layer = None
        self._prev_map_tool = None
        self._msg_item = None
        self._validate_btn = None
        self._scale_msg_item = None
        self._scale_canvas = None
        # Ne ré-activer le bouton que hors lecture seule (run en cours).
        if not self._lecture_seule:
            self._voies["carte"].setEnabled(True)
        # Remontrer l'assistant, tel qu'il était, à la fin du choix sur la carte.
        try:
            win = self.window()
            if getattr(self, "_masquee_pour_la_carte", False):
                self._masquee_pour_la_carte = False
                win.show()
            win.raise_()
            win.activateWindow()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Validation (bordure : ok / warn / error)
    # ------------------------------------------------------------------
    def _on_source_text_changed(self) -> None:
        if self._loading:      # changement de point de départ ou chargement : _apply_mode_ui relit une fois
            return
        # Tapé au clavier : une lecture par pause, pas par touche ; posé par un geste : tout de suite.
        self._refresh_source_validation(differe=self._source_edit.hasFocus())
        self._refresh_output_validation()   # « dossier des résultats dans vos données » dépend des deux
        self._stash_current_source()
        self.changed.emit()

    def _on_output_changed(self) -> None:
        self._refresh_output_validation()
        if self._nom_auto:
            self._nom_edit.setText(nom_par_defaut(self._output_edit.text()))
        if not self._loading:
            self.changed.emit()

    def _on_nom_edited(self, texte: str) -> None:
        self._nom_auto = est_automatique(texte, self._output_edit.text())
        if not self._loading:
            self.changed.emit()

    def _refresh_source_validation(self, differe: bool = False, deja_lu: bool = False) -> None:
        """Relit la source et met l'aperçu à jour. La lecture (existence du chemin comprise : un dossier
        réseau injoignable ne doit pas figer l'écran) tourne dans un fil d'arrière-plan ; l'aperçu dit
        « lecture en cours » d'ici là. ``deja_lu`` : revenir à un point de départ reprend l'aperçu déjà lu."""
        self._jeton += 1                      # toute lecture en cours est périmée
        self._abandon.set()
        self._minuteur.stop()
        self._lecture = False
        texte = self._source_edit.text().strip()
        connu = self._apercus.get((self._mode, texte)) if deja_lu else None
        if not texte or connu is not None:
            self._montrer(connu or zone_etude.apercu_vide(self._mode))
            return
        self._lecture = True
        self._montrer(zone_etude.apercu_lecture(self._mode))
        if differe:
            self._minuteur.start(_DELAI_SAISIE_MS)
        else:
            self._lire_la_source()

    def _lire_la_source(self) -> None:
        jeton, mode, texte = self._jeton, self._mode, self._source_edit.text().strip()
        couche = self._couche[1] if texte == self._couche[0] else ""
        racine = self._plugin_root()
        abandon = self._abandon = threading.Event()

        def emettre(signal, *args) -> None:
            try:
                signal.emit(*args)
            except RuntimeError:
                pass    # la page a été détruite pendant la lecture

        def avance(i: int, n: int) -> None:
            if i == n or i % max(1, n // 100) == 0:
                emettre(self._lecture_avance, jeton, i, n)

        def travail() -> None:
            apercu = zone_etude.lire(mode, texte, racine, couche=couche, cancel=abandon.is_set, progression=avance)
            emettre(self._lecture_finie, jeton, apercu, (mode, texte))

        threading.Thread(target=travail, name="archeologia-apercu", daemon=True).start()

    def _sur_lecture_avance(self, jeton: int, fait: int, total: int) -> None:
        if jeton == self._jeton:
            self._montrer(zone_etude.apercu_lecture(self._mode, fait, total))

    def _sur_lecture_finie(self, jeton: int, apercu, cle) -> None:
        if jeton != self._jeton:
            return
        self._lecture = False
        if apercu.etat == "ok":             # une erreur se relit : le dossier a pu être corrigé entre-temps
            self._apercus[cle] = apercu
        self._montrer(apercu)

    def lecture_en_cours(self) -> bool:
        """Une lecture de la source est-elle attendue (rendu hors écran, recette automatique) ?"""
        return self._lecture

    def _montrer(self, apercu) -> None:
        ign = self._mode == "ign_laz"
        self._apercu.montrer(apercu, liens=ign and apercu.etat in ("ok", "erreur"))
        if not ign:
            self._attendu.montrer(apercu.lignes)
        voie = self._voie() if ign else ""
        for cle, carte in self._voies.items():
            carte.set_on(cle == voie)
        self._set_state(self._source_edit, "error" if apercu.etat == "erreur" else "ok")

    def _refresh_output_validation(self) -> None:
        state = path_state(self._output_edit.text(), expect_dir=True, allow_create=True)
        self._set_state(self._output_edit, state)
        texte = message_sortie(self._output_edit.text(), state, self._source_edit.text())
        self._output_edit.setToolTip(self._output_edit.text() or "Dossier des résultats")   # chemin long tronqué
        # Sans message à dire, la ligne rappelle ce qu'est le champ ; elle reste toujours là (hauteur constante).
        self._output_msg.set_texte(texte or "Dossier des résultats · à part de vos données")
        refus = state == "error" or texte.startswith("Ce dossier est dans")
        self._output_msg.setProperty("kind", "error" if refus else "")
        self._output_msg.style().unpolish(self._output_msg)
        self._output_msg.style().polish(self._output_msg)

    @staticmethod
    def _set_state(edit: QLineEdit, state: str) -> None:
        edit.setProperty("state", state)
        edit.style().unpolish(edit)
        edit.style().polish(edit)

    # ------------------------------------------------------------------
    # Persistance
    # ------------------------------------------------------------------
    def current_mode(self) -> str:
        return self._mode

    def summary(self) -> str:
        """Résumé court pour le sous-libellé du rail (étape Source)."""
        return mode_info(self._mode).banner_label   # le nom de la frise : un seul nom par point de départ

    def set_readonly(self, ro: bool) -> None:
        """Verrouille la saisie pour consultation pendant un run (lecture seule).

        N'agit que sur ``setEnabled``/``setReadOnly`` (jamais ``setText``/…),
        donc n'émet aucun signal ``changed`` et ne déclenche pas l'autosave.
        """
        if ro:
            # Un run démarre : on referme une sélection de dalles en cours
            # AVANT de désactiver le bouton (sinon il resterait actif).
            self.cancel_dalles_selection_if_active()
        self._lecture_seule = ro
        self._source_edit.setReadOnly(ro)
        self._output_edit.setReadOnly(ro)
        self._nom_edit.setReadOnly(ro)
        for btn in (self._browse_btn, self._out_browse_btn, *self._voies.values()):
            btn.setEnabled(not ro)
        self._apercu.verrouiller(ro)                    # « Modifier » et « Effacer » suivent le verrou
        for btn in self._stage_buttons.values():
            btn.setEnabled(not ro)

    def load_from(self, config: dict) -> None:
        files = (config.get("app") or {}).get("files") or {}
        prev = self._loading
        self._loading = True
        try:
            for mode in ordered_modes():
                key = mode_info(mode).config_key
                self._source_values[key] = str(files.get(key) or "")
            self._apercus.clear()             # configuration chargée : tout se relit
            self._mode = str(files.get("data_mode") or "ign_laz")
            if self._mode not in [s.mode for s in pipeline_stages() if s.mode]:
                self._mode = "ign_laz"
            self._output_edit.setText(str(files.get("output_dir") or ""))
            # Config sans nom (antérieure à 0.19.0, ou nom vidé) : la proposition, suivie.
            nom = str(files.get("nom_analyse") or "").strip()
            self._nom_auto = est_automatique(nom, self._output_edit.text())
            self._nom_edit.setText(nom or nom_par_defaut(self._output_edit.text()))
            self._apply_mode_ui()
        finally:
            self._loading = prev

    def collect_into(self, config: dict) -> None:
        self._stash_current_source()
        files = config.setdefault("app", {}).setdefault("files", {})
        files["data_mode"] = self._mode
        for mode in ordered_modes():
            key = mode_info(mode).config_key
            files[key] = self._source_values.get(key, "")
        files["output_dir"] = self._output_edit.text().strip()
        files["nom_analyse"] = self._nom_edit.text().strip()
