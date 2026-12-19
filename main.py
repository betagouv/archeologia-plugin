import os
from qgis.PyQt.QtWidgets import QAction
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtCore import QCoreApplication

plugin_dir = os.path.dirname(__file__)

class ArcheologiaPipelinePlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.help_action = None
        self.coupe_action = None
        self.dialog = None
        # Bibliothèques installées par l'utilisateur hors du Python de QGIS (macOS/Linux, voir l'aide › Dépannage).
        try:
            from .src.app.services.bibliotheques import ajouter_au_chemin, dossier_bibliotheques

            ajouter_au_chemin(dossier_bibliotheques())
        except Exception:  # noqa: BLE001 — ne jamais empêcher le chargement du plugin
            pass

    def initGui(self):
        icon_path = os.path.join(plugin_dir, 'data', 'icon.png')
        self.action = QAction(QIcon(icon_path), self.tr("Archéolog'IA"), self.iface.mainWindow())
        self.action.triggered.connect(self.run)
        self.iface.addPluginToMenu(self.tr("Archéolog'IA"), self.action)
        self.iface.addToolBarIcon(self.action)
        # Manuel intégré (aide/*.md), aussi accessible par le bouton « Aide » / F1 de l'assistant.
        self.help_action = QAction(self.tr("Aide"), self.iface.mainWindow())
        self.help_action.triggered.connect(self.open_help)
        self.iface.addPluginToMenu(self.tr("Archéolog'IA"), self.help_action)
        # Panneau « Coupe » : la coupe du terrain sous la détection sélectionnée, les verdicts, la suivante.
        # Dans le menu et dans la barre d'outils, à côté de l'assistant : une case qui suit la visibilité du panneau.
        self.coupe_action = QAction(QIcon(os.path.join(plugin_dir, 'data', 'icon_coupe.svg')),
                                    self.tr("Coupe"), self.iface.mainWindow())
        self.coupe_action.setObjectName("ArcheologiaCoupeAction")
        self.coupe_action.setCheckable(True)
        self.coupe_action.setToolTip(self.tr("Coupe : la coupe du terrain sous une détection, un objet de vos couches ou un trait tracé sur la carte ; validation des détections"))
        self.coupe_action.triggered.connect(self.open_coupe)
        self.iface.addPluginToMenu(self.tr("Archéolog'IA"), self.coupe_action)
        self.iface.addToolBarIcon(self.coupe_action)

    def open_coupe(self, coche=True):
        from .src.ui.coupe_dock import masquer, ouvrir

        if coche is False:
            masquer()
        else:
            ouvrir(self.iface)

    def unload(self):
        if self.action is not None:
            self.iface.removeToolBarIcon(self.action)
            self.iface.removePluginMenu(self.tr("Archéolog'IA"), self.action)
            self.action = None
        if self.help_action is not None:
            self.iface.removePluginMenu(self.tr("Archéolog'IA"), self.help_action)
            self.help_action = None
        if self.coupe_action is not None:
            self.iface.removeToolBarIcon(self.coupe_action)
            self.iface.removePluginMenu(self.tr("Archéolog'IA"), self.coupe_action)
            self.coupe_action.setObjectName("")     # le panneau la cherche par son nom : la morte ne doit plus répondre
            self.coupe_action.deleteLater()
            self.coupe_action = None
            try:
                from .src.ui.coupe_dock import fermer

                fermer(self.iface)
            except Exception:  # noqa: BLE001 — ne jamais empêcher le déchargement
                pass
        if self.dialog is not None:
            # Rechargement/désinstallation pendant un run : sans annulation,
            # le thread orphelin continuerait d'écrire avec l'ancien code
            # (AUDIT v2 THR-04). Pas de close() ici → pas de dialogue de
            # confirmation pendant l'unload.
            try:
                self.dialog.request_cancel_if_running()
            except Exception:
                pass
            try:
                self.dialog.liberer()
            except Exception:
                pass
        self.dialog = None

    def run(self):
        from .src.ui.wizard_dialog import WizardDialog

        if self.dialog is None:
            # iface est requis par l'onglet Visualisation (canevas, barre de
            # message) ; le wizard, lui, ne s'en sert pas.
            self.dialog = WizardDialog(parent=self.iface.mainWindow(), iface=self.iface)
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()

    def open_help(self):
        from pathlib import Path
        from .src.ui.dialogs.aide_dialog import ouvrir_aide

        ouvrir_aide(Path(plugin_dir) / "aide", parent=self.iface.mainWindow(), nouveautes_si_non_lues=True)

    def tr(self, message):
        return QCoreApplication.translate('ArcheologiaPipelinePlugin', message)
