#!/usr/bin/env python3
"""Rendu hors écran de l'interface — captures et contrôles sans QGIS de bureau.

À lancer avec le **Python de QGIS** (le plugin importe ``qgis.PyQt``) :

    C:/OSGeo4W/bin/python-qgis.bat dev/rendu_hors_ecran.py captures            # aide/img/etape{1,2,3,4}-*.png (2×)
    C:/OSGeo4W/bin/python-qgis.bat dev/rendu_hors_ecran.py manuel [--chapitre etape-2-produits --ancre tuilage-et-marge] [--recherche mot] [--tous]
    C:/OSGeo4W/bin/python-qgis.bat dev/rendu_hors_ecran.py journal                             # vue d'exécution : renvoi ⚠ cliquable
    C:/OSGeo4W/bin/python-qgis.bat dev/rendu_hors_ecran.py profil [--modele crateres_seg_ld_v1]
    C:/OSGeo4W/bin/python-qgis.bat dev/rendu_hors_ecran.py arbre [--fixture tests/fixtures/arbre_analyse.qgs]

Monte un ``QgsApplication`` en ``QT_QPA_PLATFORM=offscreen`` avec le thème QSS du plugin, puis :

- ``captures`` : l'assistant aux étapes 1 à 4 (la 4 à corriger, puis prête, puis données refusées dans ``--sortie``), la ligne d'une structure en réglages, les fiches en fenêtre
  ouvert sur une image puis sur une structure, et la vue d'exécution (en cours, puis à la fin avec
  « Par où commencer »), avec des
  chemins neutres dans les champs et quelques produits cochés, en **double résolution**
  (``QT_SCALE_FACTOR=2``, posé avant la création de l'application) → ``aide/img/``. L'étape 4 est
  au vert : Processing et le fournisseur de rvt-qgis sont chargés hors écran, les contrôles du
  préflight sont les vrais, seul le dossier personnel est remplacé dans leurs détails.
- ``manuel`` : la fenêtre du manuel sur un chapitre (et une ancre), PNG dans ``--sortie`` + contrôle
  que la barre horizontale est à 0 px (une image trop large la ferait apparaître) ; ``--recherche``
  vérifie la recherche dans tout le manuel ; ``--tous`` rend chaque chapitre, puis l'historique et le
  zoom — c'est le contrôle de non-régression du runbook ``/livraison``.
- ``journal`` : la vue d'exécution hors run, avec une ligne ⚠ dont le renvoi au manuel est un lien ; puis les
  étapes 4 et 5 de l'assistant : bouton principal, « Suivant » vers le suivi pendant un run, journal gardé.
- ``profil`` : la fiche de classe et la fiche ⓘ d'un modèle, avec la figure du profil des scores,
  puis l'étape 3 en réglages (mini-profil déplié sur les lignes des structures du modèle).
- ``arbre`` : l'arbre des couches d'une analyse sur un livrable synthétique, écrit (``projet.qgs``) puis
  chargé en direct, et une analyse déjà chargée à l'ancienne rechargée ; même contrôle
  (``nom_analyse.ecarts_arbre``) ; ``--fixture`` copie le ``.qgs`` écrit pour le test pytest.

Ce qu'il faut savoir (appris le 2026-10-07) : l'écran virtuel fait 800×600, d'où ``resize()`` après
``show()`` ; le ``.bat`` avale stdout, les contrôles sont écrits dans ``<sortie>/controles.txt`` ;
la faute de segmentation à la sortie (``exitQgis``) est bénigne ; ``--sombre palette|night`` rend en
mode sombre (``--images`` déplace les captures, jamais dans ``aide/img`` en sombre) ; un worktree n'a pas de modèle
(``data/models`` gitignoré) : lancer depuis le dossier du plugin, ou poser des jonctions.
"""
from __future__ import annotations

import argparse
import os
import sys
import types
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]


#: Palette de Qt 6.11 sous Windows en mode sombre, style Fusion (relevée sur un poste réel : la
#: plateforme ``offscreen`` ne la donne pas). C'est ce que reçoit QGIS 4 réglé sur « fusion ».
_PALETTE_SOMBRE = {
    "Active": {"Window": "#1e1e1e", "WindowText": "#ffffff", "Base": "#2d2d2d", "AlternateBase": "#001a68",
               "ToolTipBase": "#3c3c3c", "ToolTipText": "#d4d4d4", "Text": "#ffffff", "Button": "#3c3c3c",
               "ButtonText": "#ffffff", "BrightText": "#99ebff", "Highlight": "#0078d4",
               "HighlightedText": "#ffffff", "Link": "#99ebff", "LinkVisited": "#4cc2ff", "Light": "#787878",
               "Midlight": "#5a5a5a", "Dark": "#1e1e1e", "Mid": "#282828", "Shadow": "#000000",
               "PlaceholderText": "#ffffff"},
    "Disabled": {"WindowText": "#9d9d9d", "Base": "#1e1e1e", "AlternateBase": "#343434", "ToolTipBase": "#ffffdc",
                 "ToolTipText": "#000000", "Text": "#9d9d9d", "ButtonText": "#9d9d9d", "Link": "#308cc6",
                 "LinkVisited": "#ff00ff"},
    "Inactive": {"Highlight": "#1e1e1e"},
}

#: Mode sombre demandé par ``--sombre`` : "" (clair), "palette" ou "night".
_SOMBRE = ""
#: ``--theme-par-fenetre`` : en clair aussi, le thème est posé sur chaque fenêtre et non sur
#: l'application — ce que fait QGIS (le bloc 2 de l'étape 1 y mesure 2 px de plus).
_PAR_FENETRE = False


def _qss_du_plugin() -> str:
    qss = (RACINE / "src" / "ui" / "theme" / "v2.qss").read_text(encoding="utf-8")
    return qss.replace("@ICONS@", (RACINE / "src" / "ui" / "theme" / "icons").as_posix())


def _palette_sombre():
    from qgis.PyQt.QtGui import QColor, QPalette

    pal = QPalette()
    for groupe in ("Active", "Disabled", "Inactive"):
        couleurs = dict(_PALETTE_SOMBRE["Active"])
        couleurs.update(_PALETTE_SOMBRE.get(groupe, {}))
        for role, couleur in couleurs.items():
            r = getattr(QPalette.ColorRole, role, None)
            if r is not None:      # PlaceholderText : absent avant Qt 5.12
                pal.setColor(getattr(QPalette.ColorGroup, groupe), r, QColor(couleur))
    return pal


def _habiller(widget) -> None:
    """En sombre, le thème du plugin n'est pas posé sur l'application (QGIS ne le fait pas non plus) :
    une fenêtre que le script monte seule alors qu'elle vit dans l'assistant le reçoit comme lui."""
    if not (_SOMBRE or _PAR_FENETRE) or widget.styleSheet() or widget.parentWidget() is not None:
        return
    try:
        from archeo.src.ui.theme import habiller
    except ImportError:            # avant l'isolement du thème : la feuille seule, comme l'assistant d'alors
        widget.setStyleSheet(_qss_du_plugin())
    else:
        habiller(widget)


def _app(echelle: float, sombre: str = "", par_fenetre: bool = False):
    """QgsApplication hors écran + police + thème QSS. ``echelle`` : facteur avant création.

    ``sombre`` : "palette" pose la palette sombre de Qt 6 sous Windows (style Fusion), "night" le
    thème « Night Mapping » de QGIS. Dans les deux cas le thème du plugin n'est **pas** posé sur
    l'application : chaque fenêtre le porte elle-même, comme dans QGIS."""
    global _SOMBRE, _PAR_FENETRE
    _SOMBRE, _PAR_FENETRE = sombre, par_fenetre
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if echelle and echelle != 1:
        os.environ["QT_SCALE_FACTOR"] = str(echelle)
    # Le plugin s'importe comme un paquet (imports relatifs ``...app``) : alias sur sa racine.
    paquet = types.ModuleType("archeo")
    paquet.__path__ = [str(RACINE)]
    sys.modules["archeo"] = paquet

    from qgis.core import QgsApplication
    from qgis.PyQt.QtGui import QFont, QFontDatabase

    QgsApplication.setPrefixPath(os.environ.get("QGIS_PREFIX_PATH", ""), True)
    app = QgsApplication([], True)
    app.initQgis()
    polices = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    for nom in ("segoeui.ttf", "segoeuib.ttf", "consola.ttf", "seguisym.ttf"):
        if (polices / nom).is_file():
            QFontDatabase.addApplicationFont(str(polices / nom))
    app.setFont(QFont("Segoe UI", 9))
    if sombre == "palette":
        app.setStyle("Fusion")
        app.setPalette(_palette_sombre())
    elif sombre == "night":
        app.setStyle("Fusion")
        QgsApplication.setUITheme("Night Mapping")
        if not app.styleSheet():
            raise RuntimeError("thème « Night Mapping » introuvable dans cette installation de QGIS")
    elif not par_fenetre:
        app.setStyleSheet(_qss_du_plugin())
    return app


class _Journal:
    """Les contrôles vont dans un fichier : le .bat de QGIS n'affiche pas stdout."""

    def __init__(self, sortie: Path):
        sortie.mkdir(parents=True, exist_ok=True)
        self._f = open(sortie / "controles.txt", "w", encoding="utf-8")

    def __call__(self, *morceaux) -> None:
        self._f.write(" ".join(str(m) for m in morceaux) + "\n")
        self._f.flush()


# ----------------------------------------------------------------------
def _journal_en_cours(app, img: Path, log) -> None:
    """aide/img/run-journal.png : la vue d'exécution V2 pendant une détection (états posés à la
    main, sans worker ni préflight — la frise porte l'état, le journal raconte)."""
    import time

    from archeo.src.ui.run_view import RunView, _fmt_hms

    cfg = {"app": {"files": {"data_mode": "ign_laz", "output_dir": "C:/Temp/archeologia_demo/sortie"}},
           "processing": {"products": {"MNT": True, "SVF": True, "LD": True}},
           "computer_vision": {"enabled": True, "runs": [{"selected_model": "crateres_seg_ld_v1", "target_rvt": "LD"}]}}
    v = RunView(cfg)
    _habiller(v)
    v.show()
    v.resize(880, 520)
    v._apply_stage_sequence()
    v._running = True
    v._run_started_at = time.monotonic() - 1575
    v._activity_dot.setVisible(True)
    v._cancel_btn.setEnabled(True)
    v._cancel_btn.setVisible(True)                   # à côté du chrono, pendant le traitement seulement
    v._open_log_btn.setEnabled(True)
    for ligne in ("▶ Démarrage du traitement — Dalles IGN à télécharger", "📍 Zone : 12 dalles à télécharger",
                  "      ↳ Dalle 12/12 : 174 Mo", "✓ 12 dalles téléchargées", "✓ MNT et indices : 12 dalles, 3 produits",
                  "🔍 « Modèle cratères LD v1 » sur LD : 43 images"):
        v._append_log("INFO", ligne)
    # la sous-progression : dans le journal ET sous la frise
    v._update_transient_log("cv", "INFO", "      ↳ Image 31/43 : LHD_FXX_0945_6766_LD_A_LAMB… (fenêtre d'analyse 10/16)")
    v._on_stage_id("download")
    v._on_metric(12, 12, "dalles")
    v._on_stage_id("products")
    v._step_elapsed[0] = 61
    v._timeline.set_timing(0, _fmt_hms(61))
    v._on_metric(12, 12, "dalles")
    v._on_stage_id("detection")
    v._step_elapsed[1] = 1202
    v._timeline.set_timing(1, _fmt_hms(1202))
    v._active_started = time.monotonic() - 312
    v._on_metric(31, 43, "images")
    v._tick_active()
    v._update_header()
    app.processEvents()
    v.grab().save(str(img / "run-journal.png"))
    log("run-journal :", v.width(), "x", v.height(), "| fil :", v._fil_gauche.text(), "|", v._fil_droite.text())


def _journal_fin(app, img: Path, log) -> bool:
    """aide/img/run-fin.png : la vue d'exécution à la fin d'un run avec détection — synthèse dans la
    ligne du haut, frise faite avec ses durées, cadre « Par où commencer ». Run simulé : états et
    bilan posés à la main, classes déjà présentes dans le registre de couleurs du profil."""
    import time

    from archeo.src.app.services.bilan_fiabilite import LigneBilan
    from archeo.src.app.services.fiabilite import Categorie
    from archeo.src.ui.run_view import RunView, _fmt_hms

    cfg = {"app": {"files": {"data_mode": "ign_laz", "output_dir": "C:/Temp/archeologia_demo/sortie"}},
           "processing": {"products": {"MNT": True, "SVF": True, "LD": True}},
           "computer_vision": {"enabled": True, "runs": [
               {"selected_model": "crateres_seg_ld_v1", "target_rvt": "LD"},
               {"selected_model": "lineaires_seg_v3_1", "target_rvt": "LD"},
               {"selected_model": "ponctuelles_2cl_det_ld_v1", "target_rvt": "LD"}]}}
    v = RunView(cfg)
    _habiller(v)
    v.show()
    v.resize(880, 620)                               # tout tient sans défilement (rangées du bilan à 34 px)
    v._apply_stage_sequence()
    v._running = True
    durees = (61, 1202, 590, 82)                     # 32min 15s au total
    v._run_started_at = time.monotonic() - sum(durees)
    for ligne in ("▶ Démarrage du traitement — Dalles IGN à télécharger", "✓ 12 dalles téléchargées",
                  "✓ MNT et indices : 12 dalles, 3 produits",
                  "✓ « Modèle cratères LD v1 » : 43 images analysées en 3min 12s (≈ 4s par image)",
                  "✓ « Structures linéaires 3 classes (LD) » : 43 images analysées en 3min 40s (≈ 5s par image)",
                  "✓ « Modèle ponctuelles LD v1 » : 43 images analysées en 2min 58s (≈ 4s par image)",
                  "📦 Assemblage des résultats finaux (mosaïque, projet QGIS)…"):
        v._append_log("INFO", ligne)
    for i, (sid, metrique) in enumerate((("download", (12, 12, "dalles")), ("products", (12, 12, "dalles")),
                                          ("detection", (43, 43, "images")), ("finalize", None))):
        v._on_stage_id(sid)
        if i:
            v._step_elapsed[i - 1] = durees[i - 1]
            v._timeline.set_timing(i - 1, _fmt_hms(durees[i - 1]))
        if metrique:
            v._on_metric(*metrique)
    v._active_started = time.monotonic() - durees[-1]

    def niveaux(coupures, parts):
        noms = ("douteux", "possible", "probable", "quasi_certain")
        return tuple(Categorie(n, c, g, g, 100) for n, c, g in zip(noms, coupures, parts))

    v._bilan = [
        LigneBilan("crateres", "Cratères", "cratere", "cratere", "crateres_seg_ld_v1",
                   niveaux((0.29, 0.35, 0.5, 0.65), (0.0, 0.35, 0.6, 0.85)),
                   {"quasi_certain": 412, "probable": 158, "possible": 61, "douteux": 97},
                   ecartes={"quasi_certain": 9, "probable": 14, "possible": 11, "douteux": 31}),   # grisés : contexte moderne
        LigneBilan("parcellaire", "Parcellaire ancien", "parcellaire", "parcellaire", "lineaires_seg_v3_1",
                   niveaux((0.26, 0.3, 0.45, 0.6), (0.0, 0.35, 0.6, 0.85)),
                   {"quasi_certain": 18, "probable": 46, "possible": 39, "douteux": 22}),
        LigneBilan("talus_fosse", "Talus et fossés", "talus_fosse", "talus_fosse", "lineaires_seg_v3_1",
                   niveaux((0.25, 0.3, 0.45, 0.7), (0.0, 0.35, 0.6, 0.85)),
                   {"quasi_certain": 9, "probable": 31, "possible": 27, "douteux": 14}),
        LigneBilan("charbonnieres", "Charbonnières", "charbonniere", "charbonniere", "ponctuelles_2cl_det_ld_v1",
                   niveaux((0.2, 0.3, 0.45, 0.6), (0.0, 0.35, 0.6, 0.85)),
                   {"quasi_certain": 6, "probable": 4, "possible": 3, "douteux": 5},
                   ecartes={"douteux": 2}),
    ]
    v._couches_a_charger = ((), (), (), ())          # le projet s'ouvrirait au clic : bouton actif
    v._on_run_enabled(True)
    v._open_report_btn.setEnabled(True)              # rapport.html absent du dossier de démonstration
    v._contexte_btn.setEnabled(True)                 # hors QGIS de bureau, pas d'interface : actif pour la capture
    # pas de traitement.json dans le dossier de démonstration : la ligne d'état posée à la main
    v._contexte_etat.setText("Contexte moderne : 67 détections grisées, 148 avec une information · "
                             "données de l'IGN lues le 12/11/2026")
    v._contexte_etat.setVisible(True)
    for _ in range(5):                               # le cadre apparu relance la mise en page de la zone défilante
        app.processEvents()
    v.grab().save(str(img / "run-fin.png"))
    from qgis.PyQt.QtWidgets import QScrollArea
    defile = v.findChild(QScrollArea).verticalScrollBar().maximum()
    log("run-fin :", v.width(), "x", v.height(), "| fil :", v._fil_gauche.text(), "| cadre visible :",
        v._bilan_box.isVisible(), "| défilement", defile, "px (attendu 0)")
    return v._bilan_box.isVisible() and not defile


def _ligne_reglages(app, w, img: Path, log, entite: str = "parcellaire") -> bool:
    """aide/img/etape3-ligne-reglages.png : la ligne d'une structure, seuils et réglages dépliés —
    confiance à deux décimales, aire minimale, « ↺ », profil des scores déplié, seuil en orange."""
    from qgis.PyQt.QtWidgets import QScrollArea

    page = w._detection_page
    page._on_entity_toggled(entite, True)
    app.processEvents()
    ligne = page._rows.get(entite)
    if ligne is None:
        log("ligne réglages : structure absente :", entite)
        return False
    ligne._basculer_reglages()   # « ▸ Réglages » de la ligne, comme un clic
    ligne.deplier_profil(True)
    app.processEvents()
    zone = page.findChild(QScrollArea)
    if zone is not None:
        zone.ensureWidgetVisible(ligne, 0, 20)
    app.processEvents()
    ligne.grab().save(str(img / "etape3-ligne-reglages.png"))
    log("ligne réglages :", entite, ligne.width(), "x", ligne.height(), "| décimales :",
        ligne._conf_spin.decimals(), "| infobulle :", ligne._conf_spin.toolTip().split("\n")[0])
    ligne.deplier_profil(False)
    ligne._basculer_reglages()
    app.processEvents()
    return ligne._conf_spin.decimals() == 2


def _fiches_fenetres(app, w, img: Path, log) -> bool:
    """aide/img/etape2-fiche-produit.png et etape3-fiche-classe.png : la fiche d'une image (étape 2)
    puis d'une structure (étape 3), chacune dans sa fenêtre à part (2026-10-25)."""
    def _fiche(sorte: str, nom_png: str) -> bool:
        for _ in range(3):
            app.processEvents()
        dlg = w._fiches.get(sorte)
        ok = dlg is not None and dlg.isVisible()
        if dlg is not None:
            dlg.grab().save(str(img / nom_png))
            log(f"fiche {sorte} :", dlg.windowTitle(), "| visible :", dlg.isVisible(),
                "| fenêtre :", dlg.width(), "x", dlg.height())
            dlg.close()
        app.processEvents()
        return ok

    w._goto_step(2)
    w._indices_page.fiche_requested.emit("SVF")
    ok_image = _fiche("Produit", "etape2-fiche-produit.png")
    w._goto_step(3)
    w._detection_page.fiche_requested.emit("cratere")
    ok_structure = _fiche("Structure", "etape3-fiche-classe.png")
    log("assistant après les fiches : fenêtre", w.width(), "x", w.height(), "(attendu 980)")
    return ok_image and ok_structure and w.width() == 980


def _processing_hors_ecran(log) -> bool:
    """Processing et le fournisseur rvt-qgis dans l'application hors écran, comme dans QGIS :
    sans eux le préflight de l'étape 4 est rouge (« QGIS processing », « Algorithmes RVT »)."""
    import importlib.util

    try:
        prefixe = Path(os.environ.get("QGIS_PREFIX_PATH", r"C:\OSGeo4W\apps\qgis"))
        sys.path.insert(0, str(prefixe / "python" / "plugins"))
        from processing.core.Processing import Processing

        Processing.initialize()
        rvt = RACINE.parent / "rvt-qgis"            # extension sœur du profil QGIS
        sys.path.insert(0, str(rvt))                # ses algorithmes importent ``rvt.*``
        spec = importlib.util.spec_from_file_location(
            "rvt_qgis", rvt / "__init__.py", submodule_search_locations=[str(rvt)])
        sys.modules["rvt_qgis"] = importlib.util.module_from_spec(spec)
        from qgis.core import QgsApplication
        from rvt_qgis.processing_provider.provider import Provider

        QgsApplication.processingRegistry().addProvider(Provider())
        return True
    except Exception as e:  # noqa: BLE001
        log("Processing / rvt-qgis non chargés hors écran :", repr(e))
        return False


def _etape4_a_corriger(app, w, img: Path, log, fichiers) -> bool:
    """aide/img/etape4-a-corriger.png : le bandeau rouge rangé par étape et le bouton gris qui
    dit pourquoi, avec un dossier de sortie effacé."""
    del fichiers   # le champ de la page est la source de vérité : on passe par lui
    champ = w._source_page._output_edit
    sauve = champ.text()
    champ.setText("")
    w._refresh_validation()
    w._goto_step(4)
    app.processEvents()
    etat = w._launch_page._banner.property("state")
    log("étape 4 à corriger : bandeau =", etat, "| bouton actif :", w._next_btn.isEnabled(),
        "| indication :", w._next_hint.text())
    w.grab().save(str(img / "etape4-a-corriger.png"))
    ok = etat == "incomplete" and not w._next_btn.isEnabled() and bool(w._next_hint.text())
    champ.setText(sauve)
    w._refresh_validation()
    app.processEvents()
    return ok


def _etape4_donnees_refusees(app, w, sortie: Path, log, fichiers) -> bool:
    """<sortie>/etape4-donnees-refusees.png : MNT existants à deux résolutions (0,5 et 1 m) → bandeau rouge
    « Les données fournies ne peuvent pas être traitées en l'état : Résolution des rasters », sans renvoi
    « Un outil manque » (audit Fable 2026-11-02, A3)."""
    import re
    import tempfile
    import time

    from osgeo import gdal

    dossier = Path(tempfile.mkdtemp(prefix="archeo_resolutions_"))
    for nom, pas, x0 in (("a_0m50.tif", 0.5, 700000), ("b_1m.tif", 1.0, 700100), ("c_1m.tif", 1.0, 700200)):
        n = int(100 / pas)
        ds = gdal.GetDriverByName("GTiff").Create(str(dossier / nom), n, n, 1, gdal.GDT_Float32)
        ds.SetGeoTransform((x0, pas, 0, 6700100, 0, -pas))
        ds.SetProjection("EPSG:2154")
        ds.GetRasterBand(1).Fill(100.0)
        ds = None
    sauve = dict(fichiers)
    fichiers.update({"data_mode": "existing_mnt", "existing_mnt_dir": str(dossier)})
    w._source_page.load_from(w._config)
    w._refresh_validation()
    w._goto_step(1)
    w._goto_step(4)
    limite = time.monotonic() + 120
    while w._launch_page._preflight_status == "pending" and time.monotonic() < limite:
        app.processEvents()
        time.sleep(0.05)
    for _ in range(8):
        app.processEvents()
    sortie.mkdir(parents=True, exist_ok=True)
    w.grab().save(str(sortie / "etape4-donnees-refusees.png"))
    brut = w._launch_page._banner.text()
    bandeau = re.sub("<[^>]+>", " ", brut)
    statut = w._launch_page._preflight_status
    log("étape 4 données refusées : préflight =", statut, "| bandeau :", bandeau.strip(),
        "| largeur bandeau :", w._launch_page._banner.width(), "/", w.width())
    fichiers.clear()
    fichiers.update(sauve)
    w._source_page.load_from(w._config)
    w._refresh_validation()
    return (statut == "err" and "Les données fournies ne peuvent pas être traitées en l'état" in bandeau
            and "Résolution des rasters" in bandeau and "outil manque" not in bandeau
            and "manuel:depannage" not in brut)


def _etape4_donnees_grossieres(app, w, sortie: Path, log, fichiers) -> bool:
    """<sortie>/etape4-donnees-grossieres.png : MNT existants à 5 m, SVF + LD cochés → bandeau orange qui liste
    « LD : rayon de 1 à 2 px à 5 m/pixel… » et la ligne SVF, bouton Lancer actif (crash test it_piemonte,
    2026-11-02 : rien ne le disait avant le journal) ; récapitulatif à « 5,00 m/pixel », pas le réglage de
    l'étape 2 (#39)."""
    import re
    import tempfile
    import time

    from osgeo import gdal

    dossier = Path(tempfile.mkdtemp(prefix="archeo_grossier_"))
    for i in range(3):
        ds = gdal.GetDriverByName("GTiff").Create(str(dossier / f"mnt_{i}.tif"), 200, 200, 1, gdal.GDT_Float32)
        ds.SetGeoTransform((700000 + 3000 * i, 5.0, 0, 6701000, 0, -5.0))
        ds.SetProjection("EPSG:2154")
        ds.GetRasterBand(1).Fill(100.0)
        ds = None
    sauve = dict(fichiers)
    fichiers.update({"data_mode": "existing_mnt", "existing_mnt_dir": str(dossier)})
    w._source_page.load_from(w._config)
    w._refresh_validation()
    w._goto_step(1)
    w._goto_step(4)
    limite = time.monotonic() + 120
    while w._launch_page._preflight_status == "pending" and time.monotonic() < limite:
        app.processEvents()
        time.sleep(0.05)
    for _ in range(8):
        app.processEvents()
    sortie.mkdir(parents=True, exist_ok=True)
    w.grab().save(str(sortie / "etape4-donnees-grossieres.png"))
    bandeau = re.sub("<[^>]+>", " ", w._launch_page._banner.text())
    etat = w._launch_page._banner.property("state")
    from qgis.PyQt.QtWidgets import QLabel
    textes = [lbl.text() for lbl in w._launch_page.findChildren(QLabel)]
    recap_ok = "5,00 m/pixel" in textes and "0,50 m/pixel" not in textes   # #39 : résolution des MNT fournis
    log("étape 4 données grossières : récapitulatif à 5 m :", recap_ok, "| préflight =", w._launch_page._preflight_status, "| état :", etat,
        "| bandeau :", bandeau.strip(), "| bouton actif :", w._next_btn.isEnabled(),
        "| largeur bandeau :", w._launch_page._banner.width(), "/", w.width())
    fichiers.clear()
    fichiers.update(sauve)
    w._source_page.load_from(w._config)
    w._refresh_validation()
    return (recap_ok and etat == "warn" and "LD : rayon de 1 à 2 px à 5 m/pixel" in bandeau
            and "SVF : rayon de 1 px à 5 m/pixel" in bandeau and w._next_btn.isEnabled())


def _etape6(app, w, img: Path, log) -> bool:
    """aide/img/etape6-resultats.png : deux traitements fictifs de ce poste, avec leurs gestes."""
    from archeo.src.app.services.resultats_connus import Resultat

    base = Path("C:/Temp/archeologia_demo")
    fictifs = [
        Resultat(base / "foret_de_parroy", "2026-10-24T09:30:00", "Dalles IGN à télécharger", ("MNT", "SVF", "LD"),
                 ("Cratères", "Parcellaire ancien", "Talus et fossés"), 952, base / "foret_de_parroy/livrable/projet.qgs",
                 base / "foret_de_parroy/livrable/rapport.html", base / "foret_de_parroy/technique/journaux/metadata_20261024_093000.json"),
        Resultat(base / "verdun_nord", "2026-10-18T14:05:00", "Nuages LiDAR", ("MNT", "LD"),
                 ("Cratères",), 4120, base / "verdun_nord/livrable/projet.qgs",
                 base / "verdun_nord/livrable/rapport.html", None),
    ]
    w._goto_step(6)
    w._resultats_page.set_resultats(fictifs)
    w._refresh_rail_subs()
    app.processEvents()
    w.grab().save(str(img / "etape6-resultats.png"))
    log("étape 6 :", w._resultats_page.summary(), "| bouton :", w._next_btn.text(), "| actif :", w._next_btn.isEnabled())
    # Aucun bouton plus étroit que son texte : à la largeur minimale de la fenêtre, Qt5 rognait la dernière
    # lettre de « Ajouter au projet QGIS courant » depuis l'ajout d'un quatrième bouton (2026-12-07).
    from qgis.PyQt.QtWidgets import QPushButton
    rognes = [(b.text(), b.width(), b.sizeHint().width())
              for b in w._resultats_page.findChildren(QPushButton) if b.isVisible() and b.width() < b.sizeHint().width()]
    log("étape 6, boutons rognés (texte, largeur, largeur voulue) :", rognes or "aucun")
    return len(w._resultats_page.resultats()) == 2 and not w._next_btn.isEnabled() and not rognes


def _consulter_flux(app, w, img: Path, log) -> bool:
    """Contrôle de la page « Relief par zone » sur un catalogue fictif (départements neutres,
    vignettes du poste si présentes) — jamais le catalogue local, qui porte des zones de test."""
    from archeo.src.app.services.visu_catalogue import CatalogItem, Catalogue, Department

    tabs = getattr(w, "_tabs", None)
    visu = w._visu_tab
    if tabs is None or visu is None:
        log("onglet Catalogue des flux masqué (VISUALISATION_TAB_ENABLED faux, 0.18.1) : capture conservée, non refaite")
        return True
    vignettes = RACINE / "data" / "local_catalogue" / "thumbs"

    def dept(code, nom, date, images, featured=False):
        items = [CatalogItem(k, f"https://exemple.org/flux/{code}/{k}", f"21_{k}.png", go) for k, go in images]
        return Department(code, nom, items, date, 0.5, featured)

    visu._catalogue = Catalogue([
        dept("21", "Côte-d'Or", "2026-09", [("M_HS", 2.4), ("SVF", 1.1), ("LD", 1.3)], featured=True),
        dept("30", "Gard", "2026-08", [("M_HS", 3.0), ("SVF", 1.4), ("LD", 1.6)]),
        dept("35", "Ille-et-Vilaine", "2026-06", [("M_HS", 2.1), ("LD", 1.2)]),
        dept("55", "Meuse", "2026-10", [("M_HS", 2.8), ("SVF", 1.3), ("LD", 1.5)]),
    ], "2026-10")
    visu._catalogue_dir = vignettes
    visu._erreur_catalogue = None
    visu._cat_stamp.setText("catalogue 2026-10")
    visu._refresh_rail()
    tabs.setCurrentIndex(1)
    visu.montrer_page(1)                      # page « Relief par zone »
    for _ in range(6):
        app.processEvents()
    # Pas de capture : la page « Relief par zone » reste cachée dans le plugin publié et le manuel ne la décrit
    # pas (2026-11-19). Le contrôle de la page, lui, reste.
    log("consulter les flux : départements", len(visu._catalogue.covered), "| vignettes :", vignettes.is_dir(),
        "| mur :", visu._wall_title.text())
    relief_ok = len(visu._catalogue.covered) == 4 and visu._wall_title.text() == "Côte-d'Or"
    # Les fonds de carte tels que les voit un poste livré : sans catalogue de flux, pas de barre de pages
    # (2026-11-19 : la capture montrait « Relief par zone », absent du plugin publié).
    barre = visu._page_btns[0].parentWidget()
    barre.setVisible(False)
    fonds_ok = _fonds_de_carte(app, w, visu, img, log)
    barre.setVisible(True)
    tabs.setCurrentIndex(0)
    app.processEvents()
    return relief_ok and fonds_ok


def _fiche_fond(app, w, visu, img: Path, log) -> bool:
    """aide/img/fiche-fond.png : la fiche d'un fond dans sa fenêtre (bouton « i » de la ligne), avec
    sa carte de couverture. Contrôle : chaque fond a une fiche complète et une couverture mesurée."""
    from qgis.PyQt.QtWidgets import QLabel

    from archeo.src.app.services import fonds_publics as fp
    from archeo.src.ui.dialogs.class_info_dialog import FicheDialog
    from archeo.src.ui.dialogs.fond_info_dialog import CarteCouverture

    page = visu._fonds_page
    recus = []
    visu.fiche_fond_demandee.connect(lambda corps, titre: recus.append((corps, titre)))
    page._lignes["cassini"].info.click()
    app.processEvents()
    if not recus:
        log("fiche de fond : le bouton « i » n'a rien émis")
        return False
    corps, titre = recus[0]
    dlg = FicheDialog(corps, titre, "IndiceInfoDialog", taille=(640, 900))
    _habiller(dlg)
    dlg.show()
    dlg.resize(640, 900)
    for _ in range(6):
        app.processEvents()
    dlg.grab().save(str(img / "fiche-fond.png"))
    # Le feuilleteur construit la première fiche puis celle demandée : on ne contrôle que ce qui se voit.
    textes = [x.text() for x in dlg.findChildren(QLabel) if x.isVisible()]
    cartes = [c for c in dlg.findChildren(CarteCouverture) if c.isVisible()]
    incomplete = any("Fiche incomplète" in t.title() or "FICHE INCOMPLÈTE" in t for t in textes)
    racine = RACINE
    fiches = fp.charger_fiches(racine / fp.FICHES)
    couvertures = fp.charger_couvertures(racine / fp.COUVERTURE)
    manques = {f.id: fiches[f.id].manques if f.id in fiches else ("absente",) for f in page._fonds
               if f.id not in fiches or not fiches[f.id].est_complete}
    log("fiche de fond :", titre, "| carte de couverture :", len(cartes), "| phrase :",
        next((t for t in textes if "France métropolitaine" in t), "-")[:90], "| incomplète :", incomplete,
        "| fiches manquantes ou incomplètes :", manques, "| couvertures :", len(couvertures), "/", len(page._fonds))
    dlg.close()
    return (len(cartes) == 1 and not incomplete and not manques and len(couvertures) == len(page._fonds))


def _fonds_de_carte(app, w, visu, img: Path, log) -> bool:
    """aide/img/fonds-de-carte.png + contrôle du geste : les fonds cochés arrivent décochés dans un
    groupe mutuellement exclusif posé sous « Structures », les repères dans un groupe libre au-dessus,
    dans l'ordre du catalogue, et « Tout retirer » ne laisse ni couche ni groupe."""
    from qgis.core import QgsProject, QgsVectorLayer, QgsWkbTypes
    from qgis.PyQt.QtCore import Qt
    from qgis.PyQt.QtWidgets import QFrame

    from archeo.src.app.services import fonds_publics as fp

    page = visu._fonds_page
    visu.montrer_page(0)
    # États « ici » d'un endroit type (Lorraine), sans réseau : c'est ce que la sonde écrirait.
    aucun_coche = not page.coches() and not page._bouton.isEnabled()
    for ident in ("etat_major", "photos_1950", "photos", "plan_ign", "cadastre", "batiments", "routes_chemins"):
        page._lignes[ident].case.setChecked(True)
    for _ in range(6):
        app.processEvents()
    w.grab().save(str(img / "fonds-de-carte.png"))
    # La section des données vectorielles est sous la liste des images : seconde capture, défilée en bas.
    from qgis.PyQt.QtWidgets import QScrollArea
    defile = page.findChildren(QScrollArea)[0].verticalScrollBar()
    # Les thèmes de données vectorielles sont repliés à l'ouverture : on déplie le premier qui porte des
    # fonds du catalogue (« Bâti, routes et eau »), on replie les images, et on défile jusqu'à lui.
    for bandeau, _ids in page._sections:
        bandeau.ouvert = bandeau.theme == "Bâti, routes et eau"
    page.appliquer()
    for _ in range(4):
        app.processEvents()
    cible = next(b for b, _ids in page._sections if b.theme == "Bâti, routes et eau")
    defile.setValue(min(defile.maximum(), cible.y()))
    for _ in range(4):
        app.processEvents()
    w.grab().save(str(img / "objets-cliquables.png"))
    defile.setValue(0)
    coches = [f.id for f in page.coches()]
    log("fonds de carte :", len(page._fonds), "lignes | aucun coché au départ :", aucun_coche, "|", len(coches), "cochés | bouton :", page._bouton.text(),
        "| largeur page :", page.width(), "| plus large ligne :", max(x.sizeHint().width() for x in page._lignes.values()))

    fiche_ok = _fiche_fond(app, w, visu, img, log)

    projet = QgsProject.instance()
    racine = projet.layerTreeRoot()
    relief = QgsVectorLayer("Point?crs=EPSG:2154", "Dominance locale", "memory")
    projet.addMapLayer(relief)
    racine.insertGroup(0, "Structures")
    ajoutes, deja = page.ajouter()
    page._sur_ajout()                          # second clic : rien de plus, et la page le dit
    ordre = [n.name() for n in racine.children()]
    fonds = racine.findGroup(fp.GROUPE_FONDS)
    reperes = racine.findGroup(fp.GROUPE_REPERES)
    objets = racine.findGroup(fp.GROUPE_OBJETS)
    noms = [n.name() for n in fonds.findLayers()] if fonds else []
    attendus = [f.nom_couche for f in page._fonds if f.id in coches and not f.repere and not f.objets]
    decoches = fonds is not None and not any(n.itemVisibilityChecked() for n in fonds.findLayers())
    if fonds is not None and len(fonds.findLayers()) >= 2:
        a, b = fonds.findLayers()[:2]
        a.setItemVisibilityChecked(True)
        b.setItemVisibilityChecked(True)
        un_seul = (not a.itemVisibilityChecked()) and b.itemVisibilityChecked()
    else:
        un_seul = False
    visu._sync_footer()
    pied = visu._footer_state.text()
    message = page._message.text()
    log("ajout :", ajoutes, "ajoutés,", deja, "déjà là | arbre :", ordre, "| exclusif :", bool(fonds and fonds.isMutuallyExclusive()),
        "| ordre du catalogue :", noms == attendus, "| tous décochés :", decoches, "| un seul visible :", un_seul,
        "| repères :", [n.name() for n in reperes.findLayers()] if reperes else None, "| pied :", pied, "| message :", message)
    from qgis.core import QgsLayerTreeModel

    modele = QgsLayerTreeModel(racine)
    # Une couche « wms » porte d'abord son nœud de légende distante (vide pour des tuiles directes),
    # puis l'image posée par setLegendPlaceholderImage : c'est elle qu'on cherche.
    legendes = {n.name(): any(type(x).__name__ == "QgsImageLegendNode" for x in modele.layerLegendNodes(n))
                for g in (fonds, reperes, objets) for n in g.findLayers()}
    replies = not any(n.isExpanded() for g in (fonds, reperes, objets) for n in g.findLayers())
    log("légendes :", legendes, "| repliées :", replies)
    bati = next((n.layer() for n in objets.findLayers() if n.layer().customProperty(fp.PROPRIETE) == "batiments"), None)
    route = next((n.layer() for n in objets.findLayers() if n.layer().customProperty(fp.PROPRIETE) == "routes_chemins"), None)
    objets_ok = (bati is not None and bati.providerType() == "WFS" and bati.hasScaleBasedVisibility()
                 and int(bati.minimumScale()) == fp.ECHELLE_MIN_OBJETS and bati.displayExpression() == '"nature"'
                 and bati.renderer().symbol().symbolLayer(0).brushStyle() == Qt.BrushStyle.NoBrush
                 and route is not None and route.geometryType() == QgsWkbTypes.GeometryType.LineGeometry
                 and not objets.isMutuallyExclusive())
    log("vecteur bâtiments :", None if bati is None else (bati.providerType(), bati.isValid(), int(bati.minimumScale()),
                                                          bati.displayExpression()), "| conforme :", objets_ok)
    avec_legende = [f.nom_couche for f in page._fonds if f.id in coches and f.legende]
    ok = (fiche_ok and objets_ok and aucun_coche and replies and all(legendes[n] for n in avec_legende)
          and not any(v for n, v in legendes.items() if n not in avec_legende)
          and ajoutes == len(coches) and deja == 0
          and ordre[:4] == ["Structures", fp.GROUPE_OBJETS, fp.GROUPE_REPERES, fp.GROUPE_FONDS]
          and fonds.isMutuallyExclusive() and not reperes.isMutuallyExclusive() and noms == attendus and decoches
          and un_seul and "déjà" in message and f"{ajoutes} fonds de carte" in pied)
    visu._remove_all()
    reste = [n.name() for n in racine.children()]
    log("après « Tout retirer » :", reste, "| fonds restants :", len(page.presents()))
    ok = ok and reste == ["Structures", "Dominance locale"] and not page.presents()
    sections = [w.property("sorte") for w in page.findChildren(QFrame) if w.objectName() == "FondSection"]
    log("sections de la page :", sections)
    # Un bandeau par thème : les thèmes d'images, puis ceux de données vectorielles (2026-11-12).
    ok = ok and {"images", "objets"} == set(sections) and sections == sorted(sections)      # les images d'abord
    projet.removeMapLayer(relief.id())
    racine.removeChildNode(racine.findGroup("Structures"))
    visu.montrer_page(1)
    return ok


def _etape4(app, w, img: Path, log) -> bool:
    """aide/img/etape4-verifications.png : bandeau, état du système au vert, récapitulatif."""
    import time

    import archeo.src.pipeline.preflight as pf
    from dataclasses import replace

    if not _processing_hors_ecran(log):
        return False
    brut = pf.collect_preflight_results
    maison = str(Path.home())

    def neutre(**kw):  # le chemin du moteur de détection passe par le profil de l'utilisateur
        return [replace(r, details=r.details.replace(maison, r"C:\Users\utilisateur")) for r in brut(**kw)]

    pf.collect_preflight_results = neutre
    try:
        w._goto_step(4)
        limite = time.monotonic() + 120
        while w._launch_page._preflight_status == "pending" and time.monotonic() < limite:
            app.processEvents()
            time.sleep(0.05)
    finally:
        pf.collect_preflight_results = brut
    # Les résultats viennent d'arriver : chaque niveau de mise en page poste sa demande au
    # suivant (grille → carte → page → zone défilante). Plusieurs passes, sinon la capture
    # montre la page tassée dans l'ancienne hauteur (descendantes rognées, liste écrasée).
    for _ in range(8):
        app.processEvents()
    w.grab().save(str(img / "etape4-verifications.png"))
    statut = w._launch_page._preflight_status
    log("étape 4 : préflight =", statut, "| bouton :", w._next_btn.text(), "| actif :", w._next_btn.isEnabled())
    if statut != "ok":      # dit quel contrôle bloque : le poste change, le rendu doit le nommer
        log("étape 4 : contrôles en échec :", w._launch_page._pf_manquants, "| avertissements :",
            w._launch_page._pf_avertissements)
    return statut == "ok" and w._next_btn.isEnabled()


def _etape4_bibliotheques_manquantes(app, w, sortie: Path, log) -> bool:
    """<sortie>/etape4-bibliotheques-manquantes.png : macOS/Linux sans geopandas ni scipy (portage, 2026-11-27) →
    bandeau rouge qui porte la commande pip toute prête, sélectionnable, sans déborder de l'assistant. Les
    résultats du préflight sont simulés : le poste a ces bibliothèques."""
    import re
    import time

    from archeo.src.pipeline.preflight import CheckResult

    resultats = [
        CheckResult("Moteur d'indices intégré", False, "ModuleNotFoundError: No module named 'scipy' — LD non "
                    "calculable(s)", True),
        CheckResult("cv_runner_onnx (external)", True, "par le Python de QGIS", False),
        CheckResult("python:geopandas", False, "ModuleNotFoundError(\"No module named 'geopandas'\")", True),
        CheckResult("Dossier de sortie", True, "/home/utilisateur/sortie · 120 Go libres", True),
    ]
    w._goto_step(4)
    page = w._launch_page
    limite = time.monotonic() + 120   # la vérification de fond rendrait par-dessus les résultats simulés
    while page._preflight_status == "pending" and time.monotonic() < limite:
        app.processEvents()
        time.sleep(0.05)
    page._render_preflight(resultats)
    for _ in range(8):
        app.processEvents()
    sortie.mkdir(parents=True, exist_ok=True)
    w.grab().save(str(sortie / "etape4-bibliotheques-manquantes.png"))
    texte = page._banner.text()
    ok = ("<code>" in texte and "--target" in texte and "scipy geopandas" in texte
          and page._banner.width() <= w.width())
    log("étape 4 bibliothèques manquantes :", ok, "| bandeau :", re.sub("<[^>]+>", " ", texte).strip(),
        "| largeur bandeau :", page._banner.width(), "/", w.width())
    return ok


def _etape4_indice_non_coche(app, w, sortie: Path, log) -> bool:
    """<sortie>/etape4-indice-non-coche.png : LD décoché à l'étape 2, structures sur LD gardées (constat
    2026-11-27) → bandeau rouge « Étape 2 : Les détections de N modèles lisent l'indice LD… », étape 2 « à
    corriger » sur le rail, lancement grisé."""
    import re

    from archeo.src.app.services.validation_ui import classer_erreurs, etat_rail

    page2 = w._indices_page
    page2._products["LD"] = False
    page2._refresh()
    page2.changed.emit()
    w._refresh_validation()
    w._goto_step(4)
    for _ in range(8):
        app.processEvents()
    sortie.mkdir(parents=True, exist_ok=True)
    w.grab().save(str(sortie / "etape4-indice-non-coche.png"))
    texte = re.sub("<[^>]+>", " ", w._launch_page._banner.text())
    rail = etat_rail(2, 4, classer_erreurs(w._validation_errors))
    ok = ("lisent l'indice LD" in texte and "Étape 2" in texte and rail == "a_corriger"
          and not w._next_btn.isEnabled() and w._launch_page._banner.width() <= w.width())
    log("étape 4 indice non coché :", ok, "| rail étape 2 :", rail, "| bouton actif :", w._next_btn.isEnabled(),
        "| bandeau :", texte.strip(), "| largeur bandeau :", w._launch_page._banner.width(), "/", w.width())
    page2.activate_product("LD")
    w._refresh_validation()
    app.processEvents()
    return ok


def _etape4_dossier_inaccessible(app, w, sortie: Path, log) -> bool:
    """<sortie>/etape4-dossier-inaccessible.png : dossier de sortie sur un lecteur absent (recette en séance
    2026-11-27, disque D: débranché) → colonne « volume inaccessible », jamais « trouvé » ; bandeau
    « Introuvable ou inaccessible », jamais « Un outil manque »."""
    import re
    import string
    import time

    from qgis.PyQt.QtWidgets import QLabel

    lettre = next(c for c in reversed(string.ascii_uppercase) if not Path(f"{c}:/").exists())
    champ = w._source_page._output_edit
    sauve = champ.text()
    champ.setText(f"{lettre}:/archeologia_absent/sortie")
    w._refresh_validation()
    w._goto_step(1)
    w._goto_step(4)
    page = w._launch_page
    limite = time.monotonic() + 120
    while page._preflight_status == "pending" and time.monotonic() < limite:
        app.processEvents()
        time.sleep(0.05)
    for _ in range(8):
        app.processEvents()
    sortie.mkdir(parents=True, exist_ok=True)
    w.grab().save(str(sortie / "etape4-dossier-inaccessible.png"))
    g = page._preflight_grid
    colonne = ""
    for r in range(g.rowCount()):
        cases = [g.itemAtPosition(r, c) for c in range(3)]
        textes = [c.widget().text() if c and isinstance(c.widget(), QLabel) else "" for c in cases]
        if textes[1] == "Dossier de sortie":
            colonne = textes[2]
    bandeau = re.sub("<[^>]+>", " ", page._banner.text()).strip()
    ok = ("inaccessible" in colonne and "trouvé" not in colonne and "Introuvable ou inaccessible" in bandeau
          and "outil manque" not in bandeau and page._banner.width() <= w.width())
    log("étape 4 dossier inaccessible :", ok, "| colonne :", colonne, "| bandeau :", bandeau,
        "| largeur bandeau :", page._banner.width(), "/", w.width())
    champ.setText(sauve)
    w._refresh_validation()
    app.processEvents()
    return ok


def _fond_de_repere(app, w, sortie: Path, log) -> bool:
    """<sortie>/fond-repere-france.png et fond-repere-zone.png : projet sans fond (retour de séance 2026-11, grille
    « invisible » faute de repère) → le choix des dalles ajoute le Plan IGN, visible, dans « Fonds de carte »,
    une seule fois ; rendu réel (tuiles du réseau) à l'échelle de la France puis d'une zone de travail.
    Vide le projet : à garder en dernier."""
    from qgis.core import (QgsCoordinateReferenceSystem, QgsMapRendererSequentialJob, QgsMapSettings, QgsProject,
                           QgsRectangle)
    from qgis.PyQt.QtCore import QSize

    from archeo.src.app.services import fonds_publics as fp
    from archeo.src.ui.map_tools.grid_layer import APERCU_LAYER_NAME, charger_apercu, load_quadrillage_layer

    projet = QgsProject.instance()
    projet.clear()
    grille = load_quadrillage_layer(RACINE)
    charger_apercu(grille)   # aplat de la couverture, visible seulement quand la grille est masquée
    apercus = projet.mapLayersByName(APERCU_LAYER_NAME)
    apercu_ok = len(apercus) == 1 and apercus[0].featureCount() > 100
    w._source_page._ajouter_fond_si_aucun()
    w._source_page._ajouter_fond_si_aucun()   # une seconde fois : jamais de doublon
    fonds = [c for c in projet.mapLayers().values() if c.customProperty(fp.PROPRIETE) == "plan_ign"]
    groupe = projet.layerTreeRoot().findGroup(fp.GROUPE_FONDS)
    noeud = projet.layerTreeRoot().findLayer(fonds[0].id()) if fonds else None
    racine = projet.layerTreeRoot()
    noms = [n.name() for n in racine.children()]
    # La grille AU-DESSUS du fond opaque (vu en séance : le groupe du fond s'insérait en tête et la recouvrait).
    ordre_ok = noms.index("Quadrillage IGN") < noms.index(fp.GROUPE_FONDS) if fp.GROUPE_FONDS in noms else False
    structure_ok = (grille is not None and len(fonds) == 1 and fonds[0].isValid() and groupe is not None
                    and noeud is not None and noeud.isVisible() and ordre_ok)
    rendus = {}
    for nom, emprise in (("france", (99000, 6046000, 1243000, 7111000)), ("zone", (640000, 6850000, 660000, 6866000))):
        ms = QgsMapSettings()
        ms.setLayers([c for c in racine.layerOrder() if racine.findLayer(c.id()).isVisible()])   # l'ordre réel
        ms.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:2154"))
        ms.setOutputSize(QSize(900, 700))
        ms.setExtent(QgsRectangle(*emprise))
        job = QgsMapRendererSequentialJob(ms)
        job.start()
        job.waitForFinished()
        image = job.renderedImage()
        sortie.mkdir(parents=True, exist_ok=True)
        image.save(str(sortie / f"fond-repere-{nom}.png"))
        couleurs = {image.pixel(x, y) for x in range(0, 900, 15) for y in range(0, 700, 15)}
        rendus[nom] = (len(couleurs), round(ms.scale()))
    ok = structure_ok and apercu_ok and all(n > 20 for n, _e in rendus.values())
    log("fond de repère :", ok, "| Plan IGN ajouté une fois, visible, dans « Fonds de carte », sous la grille :",
        structure_ok, "| aperçu :", apercu_ok, apercus[0].featureCount() if apercus else 0, "bandes | arbre :", noms,
        "| rendus (couleurs distinctes, échelle) :", rendus)
    projet.clear()
    return ok


def _axes_centres(app, sortie: Path, log) -> bool:
    """<sortie>/axes-centres.png : parcellaire lissé avec ses axes, charbonnières avec leurs centres (2026-12-01),
    écrits par ``axes_centres.ecrire`` puis chargés par le vrai chargeur : couches dérivées chargées décochées,
    trait pour les axes, disque pour les centres, même couleur que leur polygone, « douteux » en pointillé
    (polygone et axe). Données fabriquées, avec un fiabilite.json minimal. Vide le projet."""
    import json
    import logging
    import tempfile

    import geopandas as gpd
    from qgis.core import (QgsCoordinateReferenceSystem, QgsLineSymbol, QgsMapRendererSequentialJob,
                           QgsMapSettings, QgsMarkerSymbol, QgsProject)
    from qgis.PyQt.QtCore import QSize, Qt
    from shapely.geometry import LineString, Point

    from archeo.src.app.services import axes_centres as ac
    from archeo.src.app.services.finalize_service import _collect_shapefiles
    from archeo.src.ui.layer_loader import detacher_couches_du_dossier, load_result_layers, rattacher_couches

    sortie_run = Path(tempfile.mkdtemp(prefix="archeo_axes_"))
    det = sortie_run / "livrable" / "detections"
    sidecar = {"categories": [{"categorie": "douteux", "seuil": 0.1, "garanti": 0.0, "mesure": 0.2, "n": 40},
                              {"categorie": "probable", "seuil": 0.5, "garanti": 0.6, "mesure": 0.7, "n": 40}],
               "modele": "essai", "provenance": "", "effectifs": {}}
    for dossier, couche, classe, geoms in (
            ("parcellaire", "Parcellaire ancien", "parcellaire",
             [LineString([(650000, 6860000), (650120, 6860040), (650200, 6860150)]).buffer(3),
              LineString([(650000, 6860100), (650080, 6860100)]).buffer(3)]),
            ("charbonnieres", "Charbonnières", "charbonniere",
             [Point(650100, 6860120).buffer(6), Point(650150, 6860060).buffer(5)])):
        (det / dossier).mkdir(parents=True)
        gpd.GeoDataFrame({"fiabilite": ["Probable", "Douteux"], "confidence": [0.8, 0.2]}, geometry=geoms,
                         crs="EPSG:2154").to_file(det / dossier / f"{dossier}.gpkg", layer=couche, driver="GPKG")
        (det / dossier / "fiabilite.json").write_text(json.dumps({couche: dict(sidecar, classe=classe)}), encoding="utf-8")
    ecrites = ac.ecrire(det)
    projet = QgsProject.instance()
    projet.clear()
    load_result_layers([], _collect_shapefiles(det), None, logging.getLogger("axes"), 0.1, titre_analyse="Essai")
    racine = projet.layerTreeRoot()
    par_nom = {c.name(): c for c in projet.mapLayers().values()}
    controles = {}
    for derive, source, genre in (("Parcellaire ancien · axes", "Parcellaire ancien", QgsLineSymbol),
                                  ("Charbonnières · centres", "Charbonnières", QgsMarkerSymbol)):
        d, src = par_nom.get(derive), par_nom.get(source)
        if d is None or src is None:
            controles[derive] = "absente"
            continue
        # categories() rend des copies : les garder en vie tant qu'on lit leurs symboles (sinon accès mémoire
        # libérée, plantage natif sous QGIS 4).
        garde_d, garde_s = list(d.renderer().categories()), list(src.renderer().categories())
        cats_d = {c.value(): c for c in garde_d}
        cats_s = {c.value(): c for c in garde_s}
        controles[derive] = {
            "décochée": not racine.findLayer(d.id()).itemVisibilityChecked(),
            "symbole": all(isinstance(c.symbol(), genre) for c in garde_d),
            # la couleur de classe est dans le CONTOUR du polygone (remplissage transparent)
            "même couleur": all(cats_d[k].symbol().color().name() == cats_s[k].symbol().symbolLayer(0).strokeColor().name()
                                for k in cats_s if k in cats_d),
        }
        racine.findLayer(d.id()).setItemVisibilityChecked(True)   # pour le rendu
    garde_p = list(par_nom["Parcellaire ancien"].renderer().categories())
    garde_a = list(par_nom["Parcellaire ancien · axes"].renderer().categories())
    douteux_poly = next(c for c in garde_p if c.value() == "Douteux").symbol()
    douteux_axe = next(c for c in garde_a if c.value() == "Douteux").symbol()
    controles["douteux en pointillé"] = (douteux_poly.symbolLayer(0).strokeStyle() == Qt.PenStyle.DashLine
                                         and douteux_axe.symbolLayer(0).penStyle() == Qt.PenStyle.DashLine)
    # Relance dans le même dossier : les couches sont détachées puis rebranchées, style intact. Joué depuis un
    # dossier courant qui contient un shapefile de polygones (séance du 2026-12-07, QGIS lancé dans « Documents ») :
    # une source vide y était lue comme ce dossier, la couche « en attente » se branchait sur le shapefile et
    # les axes et les centres perdaient leur rendu.
    import os
    piege = Path(tempfile.mkdtemp(prefix="archeo_cwd_"))
    gpd.GeoDataFrame({"a": [1]}, geometry=[Point(0, 0).buffer(1)], crs="EPSG:2154").to_file(piege / "piege.shp")
    def _rendus():
        return {n: (type(c.renderer()).__name__, len(getattr(c.renderer(), "categories", lambda: [])())) for n, c in par_nom.items()}
    avant, ici = _rendus(), os.getcwd()
    os.chdir(piege)
    try:
        detachees = detacher_couches_du_dossier(str(sortie_run), logging.getLogger("axes"))
        en_attente = [c.name() for c in par_nom.values() if c.isValid()]
        rattacher_couches(detachees, logging.getLogger("axes"))
    finally:
        os.chdir(ici)
    controles["style gardé après relance"] = len(detachees) == len(par_nom) and not en_attente and avant == _rendus()
    for n in racine.findLayers():   # tous les niveaux cochés pour le rendu
        for c in getattr(n.layer().renderer(), "categories", lambda: [])():
            n.layer().renderer().updateCategoryRenderState(n.layer().renderer().categoryIndexForValue(c.value()), True)
    ms = QgsMapSettings()
    ms.setLayers([n.layer() for n in racine.findLayers()])
    ms.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:2154"))
    ms.setOutputSize(QSize(900, 650))
    ms.setExtent(par_nom["Parcellaire ancien"].extent().buffered(30))
    job = QgsMapRendererSequentialJob(ms)
    job.start()
    job.waitForFinished()
    sortie.mkdir(parents=True, exist_ok=True)
    job.renderedImage().save(str(sortie / "axes-centres.png"))
    ok = ecrites == 2 and controles["douteux en pointillé"] and controles["style gardé après relance"] and all(
        isinstance(v, dict) and all(v.values()) for v in controles.values() if isinstance(v, dict))
    log("axes et centres :", ok, "| couches écrites :", ecrites, "| contrôles :", controles)
    projet.clear()
    return ok


def _nuages_a_mettre_en_dalles(app, w, sortie: Path, log, fichiers) -> bool:
    """<sortie>/etape1-nuages-a-decouper.png et etape4-nuages-a-decouper.png : un dossier de nuages LiDAR avec un
    nuage de 2 km × 1 km et deux moitiés d'un même carré (fabriqués par PDAL, quelques points). L'aperçu de
    l'étape 1 l'annonce sans rouge, l'étape 4 porte la ligne « Mise en dalles de 1 km des nuages » en ✓, et la
    fenêtre garde sa largeur (2026-12-17)."""
    import json
    import subprocess
    import tempfile
    import time

    from archeo.src.pipeline.executables import trouver_executable

    pdal = trouver_executable("pdal")
    if not pdal:
        log("nuages à mettre en dalles : pdal introuvable, contrôle sauté")
        return False
    dossier = Path(tempfile.mkdtemp(prefix="archeo_nuages_"))
    for nom, (x0, y0, x1, y1) in (("grand_chantier.laz", (923000, 6684000, 924999.99, 6684999.99)),
                                  ("moitie_ouest.laz", (926000, 6684000, 926499.99, 6684999.99)),
                                  ("moitie_est.laz", (926500, 6684000, 926999.99, 6684999.99))):
        pipeline = {"pipeline": [
            {"type": "readers.faux", "mode": "uniform", "count": 2000, "bounds": f"([{x0},{x1}],[{y0},{y1}],[100,110])"},
            {"type": "writers.las", "filename": str(dossier / nom), "compression": "laszip", "a_srs": "EPSG:2154",
             "scale_x": 0.01, "scale_y": 0.01, "scale_z": 0.01, "offset_x": "auto", "offset_y": "auto",
             "offset_z": "auto"}]}
        f = dossier / "p.json"
        f.write_text(json.dumps(pipeline), encoding="utf-8")
        subprocess.run([pdal, "pipeline", str(f)], capture_output=True)
        f.unlink()
    sauve = dict(fichiers)
    largeur_avant = w.width()
    fichiers.update({"data_mode": "local_laz", "local_laz_dir": str(dossier)})
    w._source_page.load_from(w._config)
    w._refresh_validation()
    w._refresh_rail_subs()
    w._goto_step(1)
    fin = time.time() + 60
    while w._source_page.lecture_en_cours() and time.time() < fin:
        app.processEvents()
        time.sleep(0.01)
    for _ in range(8):
        app.processEvents()
    sortie.mkdir(parents=True, exist_ok=True)
    w.grab().save(str(sortie / "etape1-nuages-a-decouper.png"))
    lignes = [(str(t.property("kind")), t.toolTip(), getattr(t, "_texte", "")) for _p, t in w._source_page._attendu._lignes]
    log("étape 1 nuages à mettre en dalles : lignes =", lignes, "| largeur", w.width(), "(avant", largeur_avant, ")")
    w._goto_step(4)
    limite = time.monotonic() + 120
    while w._launch_page._preflight_status == "pending" and time.monotonic() < limite:
        app.processEvents()
        time.sleep(0.05)
    for _ in range(8):
        app.processEvents()
    w.grab().save(str(sortie / "etape4-nuages-a-decouper.png"))
    from qgis.PyQt.QtWidgets import QLabel
    textes = [x.text() for x in w._launch_page._preflight_host.findChildren(QLabel)]
    statut = w._launch_page._preflight_status
    k = textes.index("Mise en dalles de 1 km des nuages") if "Mise en dalles de 1 km des nuages" in textes else -1
    log("étape 4 nuages à mettre en dalles : préflight =", statut, "| ligne :", textes[k - 1:k + 2] if k > 0 else "ABSENTE",
        "| largeur", w.width())
    fichiers.clear()
    fichiers.update(sauve)
    w._source_page.load_from(w._config)
    w._refresh_validation()
    w._refresh_rail_subs()
    return (k > 0 and textes[k - 1] == "✓" and "sera découpé" in textes[k + 1] and "seront réunis" in textes[k + 1]
            and all(kind != "ko" for kind, _, _ in lignes) and w.width() == largeur_avant)


def captures(app, sortie: Path, log, img: Path = None) -> int:
    """Étapes 1 à 4 et 6 de l'assistant, la fiche d'une classe, la vue d'exécution et l'onglet
    « Catalogue des flux » → aide/img/, chemins neutres, SVF + LD cochés, détection activée."""
    from archeo.src.ui.wizard_dialog import WizardDialog

    img = img or RACINE / "aide" / "img"
    img.mkdir(parents=True, exist_ok=True)
    _journal_en_cours(app, img, log)
    fin_ok = _journal_fin(app, img, log)
    # Une capture du manuel ne montre pas la pastille « nouveautés non lues », qui dépend du poste.
    import archeo.src.ui.wizard_dialog as _wd
    _wd.nouveautes_non_lues = lambda: False
    w = WizardDialog()
    _habiller(w)
    w.show()
    w.resize(980, 760)
    app.processEvents()

    def _fichiers(cfg):
        if isinstance(cfg, dict):
            if isinstance(cfg.get("files"), dict):
                return cfg["files"]
            for v in cfg.values():
                r = _fichiers(v)
                if r is not None:
                    return r
        return None

    fichiers = _fichiers(w._config)
    if fichiers is not None:
        fichiers["data_mode"] = "ign_laz"      # le scénario de démonstration, quel que soit le dernier mode utilisé sur le poste
        # Douze dalles « choisies sur la carte » (noms de la grille, adresses factices) : l'aperçu de l'étape 1 les
        # dessine et les compte. Rangées comme le fait le plugin, dans un dossier temp_zones.
        liste = sortie / "temp_zones" / "dalles_selection.txt"
        liste.parent.mkdir(parents=True, exist_ok=True)
        liste.write_text("".join(
            f"LHD_FXX_{x:04d}_{y:04d}_PTS_LAMB93_IGN69.copc.laz,https://exemple.invalid/LHD_FXX_{x:04d}_{y:04d}_PTS_LAMB93_IGN69.copc.laz\n"
            for x, y in [(923, 6685), (924, 6685), (925, 6685), (926, 6685), (923, 6684), (924, 6684), (925, 6684),
                         (926, 6684), (924, 6683), (925, 6683), (926, 6683), (927, 6684)]), encoding="utf-8")
        fichiers["input_file"] = str(liste)
        fichiers["output_dir"] = "C:/Temp/archeologia_demo/sortie"
        w._source_page.load_from(w._config)
        w._refresh_validation()
        w._refresh_rail_subs()                 # sinon le rail garde le mode du poste (« MNT existant » sous « Dalles IGN »)
    w._goto_step(1)
    import time
    fin = time.time() + 30
    while w._source_page.lecture_en_cours() and time.time() < fin:   # l'aperçu se lit dans un fil d'arrière-plan
        app.processEvents()
        time.sleep(0.01)
    for _ in range(5):   # un texte à la ligne prend sa hauteur à la passe suivante : sinon l'image le tronque
        app.processEvents()
    w.grab().save(str(img / "etape1-source.png"))
    for cle in ("SVF", "LD"):
        w._indices_page.activate_product(cle)
    w._goto_step(2)
    app.processEvents()
    w.grab().save(str(img / "etape2-produits.png"))
    w._detection_page._enable_check.setChecked(True)
    w._goto_step(3)
    app.processEvents()
    n = len(getattr(w._detection_page, "_rows", {}) or [])
    log("structures affichées à l'étape 3 :", n, "(0 = aucun modèle sous data/models)")
    w.grab().save(str(img / "etape3-detection.png"))
    ligne_ok = _ligne_reglages(app, w, img, log)
    fiche_ok = _fiches_fenetres(app, w, img, log)
    etape4_ok = _etape4(app, w, img, log)
    etape6_ok = _etape6(app, w, img, log)
    flux_ok = _consulter_flux(app, w, img, log)
    # Après l'étape 4 prête : un second passage lance une vérification de fond pendant que
    # Processing s'initialise, et la première finissait en « QGIS processing » manquant.
    corriger_ok = _etape4_a_corriger(app, w, img, log, fichiers) if fichiers is not None else False
    refus_ok = _etape4_donnees_refusees(app, w, sortie, log, fichiers) if fichiers is not None else False
    grossier_ok = _etape4_donnees_grossieres(app, w, sortie, log, fichiers) if fichiers is not None else False
    biblio_ok = _etape4_bibliotheques_manquantes(app, w, sortie, log)
    indice_ok = _etape4_indice_non_coche(app, w, sortie, log)
    dossier_ok = _etape4_dossier_inaccessible(app, w, sortie, log)
    fond_ok = _fond_de_repere(app, w, sortie, log)
    axes_ok = _axes_centres(app, sortie, log)
    nuages_ok = _nuages_a_mettre_en_dalles(app, w, sortie, log, fichiers) if fichiers is not None else False
    log("captures écrites dans", img, "— taille de l'assistant :", w.width(), "x", w.height())
    log("contrôles : structures", bool(n), "| fin", fin_ok, "| ligne", ligne_ok, "| fiches", fiche_ok,
        "| à corriger", corriger_ok, "| étape 4", etape4_ok, "| étape 6", etape6_ok, "| flux", flux_ok,
        "| données refusées", refus_ok, "| données grossières", grossier_ok, "| bibliothèques", biblio_ok,
        "| indice non coché", indice_ok, "| dossier inaccessible", dossier_ok,
        "| fond de repère", fond_ok, "| axes et centres", axes_ok, "| nuages à mettre en dalles", nuages_ok)
    return 0 if (n and fin_ok and ligne_ok and fiche_ok and corriger_ok and etape4_ok and etape6_ok and flux_ok
                 and refus_ok and grossier_ok and biblio_ok and indice_ok and dossier_ok and fond_ok and axes_ok
                 and nuages_ok) else 1


def manuel(app, sortie: Path, log, chapitre: str, ancre: str, recherche: str = "", tous: bool = False) -> int:
    from archeo.src.ui.dialogs.aide_dialog import ouvrir_aide

    dlg = ouvrir_aide(RACINE / "aide", metadata_path=RACINE / "metadata.txt")
    app.processEvents()
    log("chapitres :", [c.cle for c in dlg._chapitres])
    if tous:
        # Contrôle de non-régression (runbook /livraison) : chaque chapitre rendu,
        # barre horizontale à 0 px, PNG par chapitre ; puis historique et zoom.
        echecs = []
        for c in dlg._chapitres:
            dlg.ouvrir(c.cle)
            app.processEvents()
            b = dlg._texte.horizontalScrollBar().maximum()
            log(f"  {c.cle:<22} barre horizontale {b} px | hauteur {dlg._texte.verticalScrollBar().maximum()} px")
            dlg.grab().save(str(sortie / f"manuel_{c.cle}.png"))
            if b:
                echecs.append(c.cle)
        n = len(dlg._chapitres)
        dlg._precedent()
        app.processEvents()
        log("historique :", len(dlg._historique), "entrées ; après Précédent :", dlg._cle,
            "(attendu :", dlg._chapitres[n - 2].cle + ")")
        ok_hist = dlg._cle == dlg._chapitres[n - 2].cle
        dlg._suivant()
        app.processEvents()
        ok_hist = ok_hist and dlg._cle == dlg._chapitres[n - 1].cle
        dlg.ouvrir(dlg._chapitres[1].cle)
        for _ in range(3):
            dlg._zoomer(1)
        app.processEvents()
        bz = dlg._texte.horizontalScrollBar().maximum()
        log(f"zoom {round(dlg._zoom * 100)} % : barre horizontale {bz} px")
        dlg.grab().save(str(sortie / "manuel_zoom_130.png"))
        dlg._zoomer(0)
        app.processEvents()
        log("chapitres en échec (barre horizontale) :", echecs or "aucun", "| historique :", "OK" if ok_hist else "ECHEC")
        return 0 if not echecs and ok_hist and bz == 0 else 1
    if chapitre:
        dlg.ouvrir(chapitre, ancre)
        app.processEvents()
    if recherche:
        dlg._recherche.setText(recherche)
        dlg._chercher()
        app.processEvents()
        log(f"recherche « {recherche} » : mode résultats = {dlg._mode_resultats}, "
            f"{dlg._sommaire.topLevelItemCount()} chapitre(s) dans le sommaire, chapitre ouvert = {dlg._cle}, "
            f"{len(dlg._texte.extraSelections())} occurrence(s) surlignée(s)")
        dlg._chercher()
        app.processEvents()
        log(f"  Entrée à nouveau : {len(dlg._texte.extraSelections())} surlignée(s), défilement "
            f"{dlg._texte.verticalScrollBar().value()} px")
    barre = dlg._texte.horizontalScrollBar().maximum()
    log(f"chapitre {dlg._cle} / ancre {ancre or '-'} : barre horizontale {barre} px",
        "(doit être 0)", "| défilement", dlg._texte.verticalScrollBar().value(), "px")
    chemin = sortie / f"manuel_{dlg._cle}{('_' + ancre) if ancre else ''}{'_recherche' if recherche else ''}.png"
    dlg.grab().save(str(chemin))
    log("rendu :", chemin)
    return 0 if barre == 0 else 1


def profil(app, sortie: Path, log, modele: str) -> int:
    from qgis.PyQt.QtWidgets import QScrollArea

    from archeo.src.app.services.class_fiche import build_all_fiches
    from archeo.src.app.services.model_orchestrator import discover_installed_models, load_model_card
    from archeo.src.ui.dialogs.class_info_dialog import ClassInfoDialog
    from archeo.src.ui.dialogs.model_info_dialog import ModelInfoDialog
    from archeo.src.ui.widgets.profil_scores import ProfilScoresWidget

    modeles = {m.name: m for m in discover_installed_models(RACINE / "data" / "models")}
    if modele not in modeles:
        log("modèle inconnu :", modele, "— installés :", sorted(modeles))
        return 1
    m = modeles[modele]
    card = load_model_card(m.model_dir)
    card = card[0] if isinstance(card, tuple) else card
    fiches = build_all_fiches(card)
    dlg = ClassInfoDialog(fiches, model_dirs={f.modele_id: m.model_dir for f in fiches}, titre=modele)
    dlg.resize(900, 640)
    _habiller(dlg)
    dlg.show()
    app.processEvents()
    figures = dlg.findChildren(ProfilScoresWidget)
    debord = dlg.findChild(QScrollArea).horizontalScrollBar().maximum()
    log(modele, "fiche de classe : figures =", len(figures), "| barre horizontale", debord, "px (attendu 0)")
    if figures:
        zone = dlg.findChild(QScrollArea)
        if zone is not None:
            zone.ensureWidgetVisible(figures[0], 0, 60)
        app.processEvents()
        figures[0].grab().save(str(sortie / f"profil_widget_{modele}.png"))
    dlg.grab().save(str(sortie / f"profil_fiche_{modele}.png"))
    md = ModelInfoDialog(m)
    md.resize(620, 820)
    _habiller(md)
    md.show()
    app.processEvents()
    figures_modele = md.findChildren(ProfilScoresWidget)
    log(modele, "fiche ⓘ : figures =", len(figures_modele))
    if figures_modele:
        zone = md.findChild(QScrollArea)
        if zone is not None:
            zone.ensureWidgetVisible(figures_modele[0], 0, 80)
        app.processEvents()
    md.grab().save(str(sortie / f"profil_modele_{modele}.png"))
    # Étape 3 en réglages avancés : le mini-profil et son bilan sur la carte de
    # chaque entité du modèle (aide au choix du seuil).
    from archeo.src.ui.wizard_dialog import WizardDialog

    w = WizardDialog()
    _habiller(w)
    w.show()
    w.resize(980, 900)
    page = w._detection_page
    page._enable_check.setChecked(True)
    for eid in m.coverage:
        page._on_entity_toggled(eid, True)
    for ligne in page._rows.values():
        ligne.set_advanced(True)
    page._refresh()
    for ligne in page._rows.values():
        ligne.deplier_profil(True)
    w._goto_step(3)
    app.processEvents()
    minis = [f for f in page.findChildren(ProfilScoresWidget) if f.objectName() == "ProfilScoresMini" and f.isVisible()]
    log(modele, "étape 3 avancée : mini-profils visibles =", len(minis))
    if minis:
        zone = page.findChild(QScrollArea)
        if zone is not None:
            zone.ensureWidgetVisible(minis[0], 0, 120)
        app.processEvents()
        log("  bilan :", minis[0].phrase_bilan())
    w.grab().save(str(sortie / f"lignes_{modele}.png"))
    return 0 if figures and not debord else 1


def journal(app, sortie: Path, log) -> int:
    """La vue d'exécution hors run : lignes info / ⚠ / ✗, le renvoi ⚠ est un lien."""
    from archeo.src.ui.run_view import RunView

    v = RunView({})
    _habiller(v)
    v.show()
    v.resize(900, 520)
    v._append_log("INFO", "▶ Démarrage du traitement")
    v._append_log("WARNING", "LD : le noyau atteint 40 px mais la marge n'en fait que 20 — bords dégradés")
    v._append_log("ERROR", "Les vérifications préalables ont échoué : pdal introuvable")
    v._update_transient_log("img", "INFO", "      ↳ Image 3/12 : dalle_0881_6546.png")
    app.processEvents()
    html_journal = v._journal.toHtml()
    n_liens = html_journal.count('href="manuel:')
    log("journal : lignes =", v._journal.document().blockCount(), "| liens vers le manuel =", n_liens, "(attendu 2)")
    log("  texte copié :", v._journal.toPlainText().replace("\n", " ¶ ")[:300])
    # Bilan de fiabilité de fin de run, sur des lignes fabriquées.
    from archeo.src.app.services.bilan_fiabilite import LigneBilan
    from archeo.src.app.services.fiabilite import Categorie

    cats = (Categorie("douteux", 0.29, 0.0, 0.26, 100), Categorie("possible", 0.35, 0.35, 0.45, 100),
            Categorie("probable", 0.5, 0.6, 0.72, 100), Categorie("quasi_certain", 0.65, 0.85, 0.92, 100))
    v._bilan = [
        LigneBilan("parcellaire", "Parcellaire ancien", "parcellaire", "parcellaire", "m", cats,
                   {"quasi_certain": 12, "probable": 30, "possible": 41, "douteux": 20}),
        LigneBilan("crateres", "Cratères", "cratere", "cratere", "m", cats,
                   {"quasi_certain": 240, "probable": 90, "possible": 35, "douteux": 60}),
        LigneBilan("charbonnieres", "Charbonnières", "charbonniere", "charbonniere", "m", cats,
                   {"probable": 3, "possible": 1}),
    ]
    v._run_started_at = __import__("time").monotonic() - 125
    v._on_run_enabled(True)          # V2 : synthèse dans le fil + cadre « Par où commencer »
    app.processEvents()
    log("bilan : cadre visible =", v._bilan_box.isVisible(), "| fil :", v._fil_gauche.text(), "| phrases :", [ligne.phrase() for ligne in v._bilan])
    v.grab().save(str(sortie / "journal.png"))
    # Étapes 4 « Vérifications » et 5 « Traitement » (scindées le 2026-10-09) : bouton
    # principal, « Suivant » vers le suivi pendant un run, lecture seule des workers, et
    # le journal d'un run passé qui survit à la navigation. Sans worker : run simulé.
    from archeo.src.ui.wizard_dialog import WizardDialog

    w = WizardDialog()
    _habiller(w)
    w.show()
    w.resize(1120, 700)
    w._goto_step(4)
    app.processEvents()
    etape4 = (w._stack.currentIndex(), w._next_btn.text())
    w._run_view._running = True
    w._enter_review_mode()
    w._goto_step(4)
    app.processEvents()
    pendant = (w._next_btn.text(), w._review_pill.isVisible(), w._launch_page._workers_body.isEnabled())
    w._on_next()
    app.processEvents()
    suivi = (w._current_step, w._next_btn.text(), w._next_btn.isEnabled())
    w.grab().save(str(sortie / "etape5_pendant_run.png"))
    w._run_view._running = False
    w._run_view._run_started_at = 0.0
    w._run_view._append_log("INFO", "✓ Terminé")
    w._exit_review_mode()
    w._goto_step(2)
    w._goto_step(5)
    app.processEvents()
    garde = "Terminé" in w._run_view._journal.toPlainText()
    etapes_ok = (etape4 == (3, "Lancer le traitement") and pendant == ("Suivant  →", True, False)
                 and suivi == (5, "Lancer le traitement", False) and garde)
    log("étape 4 (page, bouton) =", etape4, "| pendant un run (bouton, pastille, workers actifs) =", pendant,
        "| Suivant → (étape, bouton, actif) =", suivi, "| journal gardé après navigation =", garde,
        "| attendu (3, 'Lancer le traitement'), ('Suivant  →', True, False), (5, 'Lancer le traitement', False), True")
    return 0 if n_liens == 2 and v._bilan_box.isVisible() and etapes_ok else 1


def _livrable_synthetique(dossier: Path) -> tuple:
    """Un petit livrable v3 : mosaïques MNT, LD, SVF, COUVERTURE, DENSITE (10 × 10 px en Lambert-93), une
    couche de détection et la couche des zones mal couvertes. Rend ``(vrts, détections, qa)``."""
    from osgeo import gdal, ogr, osr

    gdal.UseExceptions()
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(2154)
    vrts = []
    for produit in ("SVF_R10_D16_V1_N0", "COUVERTURE", "LD_A15_Rmin10_Rmax20_H1p7_V1", "DENSITE", "MNT"):
        d = dossier / "livrable" / "indices" / produit / "tif"
        d.mkdir(parents=True, exist_ok=True)
        tif = d / f"{produit}_0995_6746.tif"
        ds = gdal.GetDriverByName("GTiff").Create(str(tif), 10, 10, 1, gdal.GDT_Byte)
        ds.SetGeoTransform((995000, 100, 0, 6746000, 0, -100))
        ds.SetProjection(srs.ExportToWkt())
        ds.GetRasterBand(1).Fill(128)
        ds = None
        vrt = d / f"index_{produit}.vrt"
        gdal.BuildVRT(str(vrt), [str(tif)])
        vrts.append(str(vrt))

    def gpkg(chemin: Path, couche: str) -> str:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        src = ogr.GetDriverByName("GPKG").CreateDataSource(str(chemin))
        lyr = src.CreateLayer(couche, srs, ogr.wkbPolygon)
        f = ogr.Feature(lyr.GetLayerDefn())
        f.SetGeometry(ogr.CreateGeometryFromWkt("POLYGON((995100 6745100,995300 6745100,995300 6745300,995100 6745100))"))
        lyr.CreateFeature(f)
        src = None
        return str(chemin)

    from archeo.src.pipeline.coverage_polygons import GPKG_LAYER_NAME

    det = gpkg(dossier / "livrable" / "detections" / "enclos" / "enclos.gpkg", "Enclos")
    qa = gpkg(dossier / "livrable" / "qualite" / "zones_mal_couvertes.gpkg", GPKG_LAYER_NAME)
    return vrts, [f"{det}|layername=Enclos"], [qa]


def _arbre_vivant(noeud) -> dict:
    """L'arbre d'un projet chargé, sous la forme que contrôle ``nom_analyse.ecarts_arbre``."""
    from qgis.core import QgsLayerTree

    couche = QgsLayerTree.isLayer(noeud)
    return {"nom": noeud.name(), "couche": couche, "coche": noeud.isItemVisibilityCheckedRecursive() if couche
            else noeud.itemVisibilityChecked(), "exclusif": (not couche) and noeud.isMutuallyExclusive(),
            "enfants": [] if couche else [_arbre_vivant(n) for n in noeud.children()]}


def arbre(app, sortie: Path, log, fixture: str = "") -> int:
    """L'arbre des couches d'une analyse (2026-11-18), écrit dans ``projet.qgs`` puis chargé en direct, contrôlé
    par la même règle (``nom_analyse.ecarts_arbre``) ; puis le chargement d'une analyse déjà présente rangée à
    l'ancienne (couverture dans « Indices », couche QA en tête du groupe) : rangée, sans doublon."""
    import logging

    from qgis.core import QgsProject, QgsRasterLayer

    from archeo.src.app.services import nom_analyse as na
    from archeo.src.ui.layer_loader import build_low_coverage_vector_layer, load_result_layers
    from archeo.src.ui.qgs_writer import write_validation_project

    lg = logging.getLogger("arbre")
    titre = "Synthèse · arbre — 18/11/2026 10:00"
    vrts, dets, qas = _livrable_synthetique(sortie / "livrable_synthetique")
    qgs = sortie / "livrable_synthetique" / "livrable" / "projet.qgs"
    write_validation_project(qgs, vrts, dets, qa_paths=qas, logger=lg, titre_analyse=titre)
    ecrit = na.ecarts_arbre(na.arbre_du_qgs(qgs.read_text(encoding="utf-8")), titre)
    log("projet.qgs écrit :", ecrit or "conforme")
    if fixture:
        # Seul l'arbre des couches tel que QGIS l'a écrit (le reste du .qgs : WKT, styles, 140 Ko).
        import xml.etree.ElementTree as ET

        racine = ET.fromstring(qgs.read_text(encoding="utf-8"))
        extrait = ET.Element("qgis", {"version": racine.get("version", "")})
        extrait.append(racine.find("layer-tree-group"))
        ET.indent(extrait)
        Path(fixture).write_text(ET.tostring(extrait, encoding="unicode") + "\n", encoding="utf-8")
        log("  arbre écrit dans", fixture)

    projet = QgsProject.instance()
    projet.clear()
    load_result_layers(vrts, dets, None, lg, qa_paths=qas, titre_analyse=titre)
    direct = na.ecarts_arbre(_arbre_vivant(projet.layerTreeRoot()), titre)
    log("chargement en direct :", direct or "conforme")

    # Une analyse chargée avant ce changement : couverture dans « Indices », couche QA en tête du groupe.
    projet.clear()
    parent = na.groupe_analyse(projet.layerTreeRoot(), titre)
    indices = parent.addGroup(na.GROUPE_INDICES)
    for v in vrts:
        from archeo.src.app.services.vocabulaire import titre_dossier_image
        from archeo.src.ui.layer_loader import _rvt_type_of

        couche = QgsRasterLayer(v, titre_dossier_image(_rvt_type_of(v)), "gdal")
        projet.addMapLayer(couche, False)
        indices.addLayer(couche)
    ancienne_qa = build_low_coverage_vector_layer(qas[0], 30.0, lg)
    projet.addMapLayer(ancienne_qa, False)
    parent.insertLayer(0, ancienne_qa)
    avant = len(projet.mapLayers())
    load_result_layers(vrts, dets, None, lg, qa_paths=qas, titre_analyse=titre)
    rangee = na.ecarts_arbre(_arbre_vivant(projet.layerTreeRoot()), titre)
    doublons = len(projet.mapLayers()) - avant - 2           # nouvelles : la détection et les courbes de niveau
    log("analyse déjà chargée, rechargée :", rangee or "conforme", "| couches en double :", doublons)
    log("arbre en direct :", [(n["nom"], [(e["nom"], e["coche"]) for e in n["enfants"]])
                             for n in _arbre_vivant(projet.layerTreeRoot())["enfants"][0]["enfants"]])
    return 0 if not (ecrit or direct or rangee or doublons) else 1


def coupe(app, sortie: Path, log, dossier: str, nombre: int = 3, image_manuel: bool = False) -> int:
    """Le panneau « Coupe » (2026-12-12) sur un dossier de sortie réel (lu, jamais écrit) : pour chaque couche
    de détections, la coupe des premières détections, puis les états vides. Sans le thème de l'assistant :
    le panneau vit dans la fenêtre de QGIS."""
    from qgis.core import QgsProject

    from archeo.src.app.services import coupe as cp
    from archeo.src.ui import coupe_dock as cd

    app.setStyleSheet("")
    projet = QgsProject.instance()
    projet.clear()
    panneau = cd.CoupePanel(projet)
    for case, etat in ((panneau._enchainer, False), (panneau._souris_3d, True)):
        case.blockSignals(True)                      # les choix du script ne s'écrivent pas dans les réglages de QGIS
        case.setChecked(etat)
        case.blockSignals(False)
    cd.CoupePanel._garder = staticmethod(lambda cle, valeur: None)
    panneau.show()
    panneau.resize(1100, 250)
    app.processEvents()
    panneau.grab().save(str(sortie / "coupe_vide_sans_couche.png"))
    log("sans couche :", panneau._dessin._message == cp.VIDE_AUCUNE_COUCHE)
    from archeo.src.ui import vue_3d

    log("vue 3D proposée par ce QGIS :", vue_3d.disponible())
    qgs = Path(dossier) / "livrable" / "projet.qgs"
    if not projet.read(str(qgs)):
        log("projet illisible :", qgs)
        return 1
    couches = cd.couches_de_detections(projet)
    log("couches de détections :", [c.name() for c in couches])
    panneau.afficher()
    app.processEvents()
    panneau.grab().save(str(sortie / "coupe_vide_sans_selection.png"))
    grises = not (panneau._pente.isEnabled() or panneau._trait_case.isEnabled() or panneau._bouton_3d.isEnabled())
    log("sans détection, cases et bouton 3D grisés :", grises, "|", panneau._bouton_3d.toolTip())
    ko_vide = 0 if grises else 1
    ko = ko_vide + (0 if couches else 1)
    manuel_ecrit = ""
    for c in couches:
        fids = panneau._fids_de(c)
        log(f"« {c.name()} » : {len(fids)} affichées sur {c.featureCount()}")
        if not fids:                                 # tous les niveaux décochés dans la légende : rien à parcourir
            panneau._couche = c
            panneau._aller(1)
            log("  suivante :", panneau._etat.texte())
            ko += 0 if panneau._etat.texte().startswith("⚠ " + cp.VIDE_RIEN_D_AFFICHE) else 1
            continue
        for k, fid in enumerate(fids[:: max(1, len(fids) // nombre)][:nombre]):
            panneau.montrer_entite(c, fid)
            for i in range(len(panneau._segments)):
                panneau._choisir_coupe(i)
                app.processEvents()
                p = panneau._dessin.profil()
                nom = "".join(ch if ch.isalnum() else "_" for ch in c.name())[:40]
                panneau.grab().save(str(sortie / f"coupe_{nom}_{k}_{i}.png"))
                # L'image du manuel (``--manuel``, à lancer avec ``--echelle 2``) : la première détection dont
                # la coupe a un tronçon sans point sol, à défaut la première coupe rendue.
                parlante = any("sans point sol" in fait for fait in panneau._faits)
                if image_manuel and i == 0 and (parlante or not manuel_ecrit) and manuel_ecrit != "parlante":
                    # Deux marques, comme un utilisateur qui mesure : le bord de la détection et son point le
                    # plus haut (ou le plus bas) sur ce qui est dessiné ; retirées après la capture.
                    vu = cp.redresse(p) if panneau._dessin.pente_retiree() else p
                    dedans = [j for j, d in enumerate(vu.dedans) if d and vu.altitudes[j] == vu.altitudes[j]]
                    if len(dedans) > 2:
                        extreme = max(dedans, key=lambda j: abs(vu.altitudes[j] - vu.altitudes[dedans[0]]))
                        panneau._dessin._poser_les_marques(sorted({dedans[0], extreme}))
                        app.processEvents()
                        log("  marques de l'image du manuel :", panneau._etat.texte())
                    panneau.grab().save(str(RACINE / "aide" / "img" / "coupe-detections.png"))
                    panneau._dessin._poser_les_marques([])
                    app.processEvents()
                    manuel_ecrit = "parlante" if parlante else "premiere"
                log(f"  fid {fid} coupe {i} :", panneau._titre.texte(), "|", panneau._etat.texte(),
                    "| mesurée" if p is not None and p.mesure else "| SANS PROFIL")
                ko += 0 if p is not None and p.mesure else 1
        # Navigation : « Suivante » avance d'une détection affichée.
        panneau.montrer_entite(c, fids[0])
        panneau._passer.setChecked(False)
        panneau._aller(1)
        attendu = fids[1] if len(fids) > 1 else fids[0]
        log("  suivante :", panneau._fid == attendu, panneau._rang.text())
        ko += 0 if panneau._fid == attendu else 1
    if image_manuel:                                # trois coupes comparées, de la première couche compacte qui en a trois
        for c in couches:
            fids = sorted(f.id() for f in c.getFeatures())[:3]
            panneau.montrer_entite(c, fids[0])
            app.processEvents()
            if len(fids) == 3 and "Grand axe" in [b.text() for b in panneau._groupe_coupes.buttons()]:
                for fid in fids:
                    panneau.montrer_entite(c, fid)
                    panneau._choisir_coupe(0)
                    panneau._ajouter_a_la_comparaison()
                app.processEvents()
                panneau.grab().save(str(RACINE / "aide" / "img" / "coupe-comparaison.png"))
                panneau._vider_la_comparaison()
                break
    # Survol : la lecture en clair au milieu de la coupe.
    d = panneau._dessin
    if d.profil() is not None:
        d._i_survol = len(d.profil().distances) // 2
        d.update()
        app.processEvents()
        panneau.grab().save(str(sortie / "coupe_survol.png"))
    # Thème sombre : le dessin suit la palette (aucune couleur de texte ou de fond écrite en dur).
    from qgis.PyQt.QtGui import QColor, QPalette

    claire, sombre = QPalette(panneau.palette()), QPalette(panneau.palette())
    for role, teinte in ((QPalette.ColorRole.Base, "#1e1e1e"), (QPalette.ColorRole.Window, "#2b2b2b"),
                         (QPalette.ColorRole.Text, "#e6e6e6"), (QPalette.ColorRole.WindowText, "#e6e6e6"),
                         (QPalette.ColorRole.Button, "#3a3a3a"), (QPalette.ColorRole.ButtonText, "#e6e6e6")):
        sombre.setColor(role, QColor(teinte))
    panneau.setPalette(sombre)
    app.processEvents()
    panneau.grab().save(str(sortie / "coupe_theme_sombre.png"))
    panneau.setPalette(claire)
    app.processEvents()
    # Points sol du nuage (dalles IGN encore dans le dossier technique) ; sinon la case dit pourquoi.
    log("points du nuage :", "possible" if panneau._nuage.isEnabled() else f"non — {panneau._nuage.toolTip()}")
    if panneau._nuage.isEnabled():
        for cle in ("sol", "tout"):
            panneau._nuage.setCurrentIndex(panneau._nuage.findData(cle))
            app.processEvents()
            log(f"  nuage « {cle} » :", len(d._points), "points,", len({c for _d, _z, c in d._points}), "classe(s) |",
                panneau._etat.texte()[-150:])
            panneau.grab().save(str(sortie / f"coupe_nuage_{cle}.png"))
            ko += 0 if d._points else 1
        panneau._nuage.setCurrentIndex(panneau._nuage.findData("sol"))
    # Coupe libre : direction et longueur choisies, centrée sur la détection.
    if panneau._segments:
        panneau._choisir_coupe(-1)
        panneau._direction.setValue(0)
        panneau._longueur.setValue(60)
        app.processEvents()
        p = d.profil()
        coche = panneau._groupe_coupes.checkedButton()
        log("coupe libre 0° 60 m :", p is not None and round(p.longueur), "m |", p.orientation if p else "",
            "| bouton enfoncé :", coche.text() if coche is not None else None)
        panneau.grab().save(str(sortie / "coupe_libre.png"))
        ko += 0 if p is not None and p.mesure and round(p.longueur) == 60 and p.orientation == "nord → sud" else 1
        ko += 0 if coche is not None and coche.text() == "Libre" else 1
    # Barre de la vue 3D : pas d'affichage 3D hors écran, une doublure note ce que le panneau lui demande.
    appels = []

    class Doublure:
        exageration, habillage, azimut, detections, trait = 2.0, "couches", 315.0, True, True
        souris, sur_touche = False, None
        _ouverte = False

        def regler_souris(self, v):
            self.souris = v
            appels.append(("souris", v))

        def ouverte(self):
            return self._ouverte

        def produits(self):
            return {"MNT", "DENSITE"}

        def possible(self, couche):
            return None

        def bouger(self, geste):
            appels.append(("caméra", geste))

        def habillages(self, couche):
            from archeo.src.app.services import vue_3d as v3

            return v3.habillages([("id_ld", "LD · Structures en relief · A15_Rmin10_Rmax20_H1p7_V1")])

        def montrer(self, couche, entite=None, recadrer=False):
            self._ouverte = True
            appels.append(("montrer", couche.name(), entite is not None))
            if recadrer:
                appels.append(("recadrer",))

        def tracer(self, segment, repere=None, pieds=()):
            appels.append(("tracer", segment is not None, repere is not None))

        def regler_exageration(self, v):
            self.exageration = v
            appels.append(("exagération", v))

        def regler_habillage(self, v):
            self.habillage = v
            appels.append(("habillage", v))

        def regler_azimut(self, v):
            self.azimut = v
            appels.append(("azimut", v))

        def montrer_detections(self, v):
            self.detections = v
            appels.append(("détections", v))

        def montrer_trait(self, v):
            self.trait = v
            appels.append(("trait", v))

    panneau.brancher_3d(Doublure())
    app.processEvents()
    fermee = (panneau._barre_3d.isHidden(), panneau._bouton_3d.text(), panneau.minimumSizeHint().height())
    panneau.grab().save(str(sortie / "coupe_barre_3d_fermee.png"))
    panneau._bouton_3d.click()
    app.processEvents()
    ouverte = (not panneau._barre_3d.isHidden(), panneau._bouton_3d.text(), panneau.minimumSizeHint().height())
    log("barre 3D repliée vue fermée :", fermee, "| vue ouverte :", ouverte)
    ko += 0 if (fermee[:2] == (True, "Voir le relief en 3D") and ouverte[:2] == (True, "Recadrer la vue 3D")) else 1
    panneau._bouton_3d.click()                       # vue ouverte : le même bouton recadre
    ko += 0 if ("recadrer",) in appels else 1
    from qgis.PyQt.QtWidgets import QPushButton

    from archeo.src.app.services import vue_3d as v3

    for bouton in panneau._camera_3d.findChildren(QPushButton):
        bouton.click()
    gestes_vus = [a[1] for a in appels if a[0] == "caméra"]
    log("commandes de caméra :", gestes_vus, "| touches actives :", all(r.isEnabled() for r in panneau._raccourcis_3d),
        "| largeur minimale de la barre :", panneau._barre_3d.minimumSizeHint().width())
    ko += 0 if gestes_vus == [c[0] for c in v3.COMMANDES_CAMERA] and all(r.isEnabled() for r in panneau._raccourcis_3d) else 1
    panneau._souris_3d.setChecked(False)
    panneau._souris_3d.setChecked(True)
    log("souris de la vue 3D :", [a for a in appels if a[0] == "souris"], "| touches de la vue vers le panneau :",
        panneau._vue3d.sur_touche is not None)
    ko += 0 if [a for a in appels if a[0] == "souris"] == [("souris", False), ("souris", True)] else 1
    panneau._exag.setValue(5)
    panneau._habillage.setCurrentIndex(panneau._habillage.findData("ombre"))
    panneau._soleil.setValue(9)
    panneau._detections_3d.setChecked(False)
    panneau._trait_case.setChecked(False)
    panneau._aller(1)
    app.processEvents()
    panneau.grab().save(str(sortie / "coupe_barre_3d.png"))
    log("  largeur minimale du panneau, relief ombré et soleil montrés :", panneau.minimumSizeHint().width())
    attendus = [("montrer", couches[-1].name(), True), ("exagération", 5), ("habillage", "ombre"), ("azimut", 135),
                ("détections", False), ("trait", False)]
    log("barre 3D :", appels)
    manque = [a for a in attendus if a not in appels]
    suit = sum(1 for a in appels if a[0] == "montrer") >= 2 and ("tracer", True, False) in appels
    log("  réglages transmis :", not manque, manque, "| la vue suit « Suivante » et reçoit le trait :", suit,
        "| soleil montré :", not panneau._soleil.isHidden(), panneau._soleil_valeur.text())
    ko += 0 if (not manque and suit and not panneau._soleil.isHidden() and panneau._soleil_valeur.text() == "sud-est") else 1
    panneau._pente.setChecked(False)
    app.processEvents()
    panneau.grab().save(str(sortie / "coupe_altitudes.png"))
    # Verdict : sur une copie d'un GeoPackage (jamais dans le dossier lu). Écrit, relu, puis effacé au second clic.
    import shutil

    from qgis.core import QgsVectorLayer

    source = couches[0].source()
    gpkg = Path(source.split("|")[0])
    copie = sortie / "_verdict" / "livrable" / "detections" / gpkg.parent.name / gpkg.name
    copie.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(gpkg, copie)
    suffixe = source[len(source.split("|")[0]):]
    c = QgsVectorLayer(f"{copie}{suffixe}", "Copie pour le verdict", "ogr")
    c.setRenderer(couches[0].renderer().clone())
    projet.addMapLayer(c)
    fid = next(c.getFeatures()).id()
    panneau.montrer_entite(c, fid)
    app.processEvents()

    def relu() -> str:
        return str(next(QgsVectorLayer(f"{copie}{suffixe}", "relu", "ogr").getFeatures(f"$id = {fid}"))["validation"])

    log("copie sans MNT :", panneau._dessin._message == cp.VIDE_SANS_MNT, "| verdicts actifs :",
        panneau._verdicts["oui"].isEnabled())
    panneau._donner_verdict("peut-être")
    ecrit = relu()
    coche = panneau._verdicts["peut-être"].isChecked()
    libelle_donne, compteur = panneau._verdicts["peut-être"].text(), panneau._rang.text()
    panneau.grab().save(str(sortie / "coupe_verdict_sans_mnt.png"))
    panneau._donner_verdict("peut-être")
    efface = relu()
    log("verdict écrit :", ecrit, "| bouton coché :", coche, "| second clic :", efface, "| en édition :", c.isEditable())
    ko += 0 if (ecrit == "peut-être" and coche and efface in ("NULL", "None", "") and not c.isEditable()) else 1
    log("  bouton du verdict donné :", libelle_donne, "| compteur :", compteur, "→", panneau._rang.text())
    def avec_verdict(texte: str) -> int:             # « 1 sur 58 affichées · 14 avec verdict » → 14
        return int(texte.split("·")[-1].split()[0]) if "avec verdict" in texte else -1

    # Le dossier lu peut déjà porter des verdicts (séance de recette) : le compte baisse d'un à l'effacement.
    ko += 0 if (libelle_donne == "✓ Peut-être" and avec_verdict(compteur) >= 1
                and avec_verdict(panneau._rang.text()) == avec_verdict(compteur) - 1) else 1
    # « Passer à la suivante après le verdict » : cochée, le verdict écrit amène la détection suivante.
    from qgis.PyQt.QtCore import QEventLoop, QTimer

    panneau._passer.setChecked(False)
    panneau._enchainer.setChecked(True)
    panneau._donner_verdict("non")
    attente = QEventLoop()
    QTimer.singleShot(cd.DELAI_ENCHAINER_MS + 250, attente.quit)
    attente.exec()
    suivant = cp.suivante(panneau._fids_de(c), fid, 1, boucle=True)
    log("verdict puis suivante :", relu(), "|", panneau._fid == suivant, f"({fid} → {panneau._fid})")
    ko += 0 if (relu() == "non" and panneau._fid == suivant) else 1
    panneau._enchainer.setChecked(False)
    # Compléments du verdict (facultatifs) : la raison donne le « non » et crée sa colonne, la nature écrit
    # ``corr_pred``, la note part au champ ``validation_note`` ; un autre verdict efface la raison.
    panneau.montrer_entite(c, fid)
    app.processEvents()

    def relu_champ(nom: str) -> str:
        couche_relue = QgsVectorLayer(f"{copie}{suffixe}", "relu", "ogr")
        if couche_relue.fields().indexFromName(nom) < 0:
            return "(absent)"
        return str(next(couche_relue.getFeatures(f"$id = {fid}"))[nom])

    colonnes_avant = (relu_champ(cp.CHAMP_RAISON), relu_champ(cp.CHAMP_NOTE))
    panneau._donner_verdict("oui")
    panneau._donner_raison("végétation")
    panneau._note.setText("  vu sur   la coupe ")
    panneau._ecrire_la_note()
    natures = [panneau._nature.itemData(i) for i in range(1, panneau._nature.count())]
    if natures:
        panneau._donner_nature(natures[-1])
    app.processEvents()
    panneau.grab().save(str(sortie / "coupe_complements.png"))
    etat = (relu(), relu_champ(cp.CHAMP_RAISON), relu_champ(cp.CHAMP_NOTE), relu_champ(cp.CHAMP_NATURE))
    montre = (panneau._raison.currentData(), panneau._note.text(), panneau._nature.currentData())
    log("compléments — colonnes avant :", colonnes_avant, "| écrit :", etat, "| montré :", montre,
        "| natures proposées :", natures, "| en édition :", c.isEditable())
    ko += 0 if (etat[:3] == ("non", "végétation", "vu sur la coupe") and montre[:2] == ("végétation", "vu sur la coupe")
                and (not natures or (etat[3] == natures[-1] == montre[2])) and not c.isEditable()) else 1
    panneau._donner_verdict("oui")                  # plus un « non » : la raison s'efface, la note reste
    log("  verdict « oui » ensuite :", relu(), "| raison :", relu_champ(cp.CHAMP_RAISON), "| note :", relu_champ(cp.CHAMP_NOTE),
        "| liste :", panneau._raison.currentIndex())
    ko += 0 if (relu() == "oui" and relu_champ(cp.CHAMP_RAISON) in ("NULL", "None", "")
                and relu_champ(cp.CHAMP_NOTE) == "vu sur la coupe" and panneau._raison.currentIndex() == 0) else 1
    panneau.ranger()
    projet.clear()
    return 1 if ko else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("commande", choices=("captures", "manuel", "profil", "journal", "arbre", "coupe"))
    parser.add_argument("--dossier", default="", help="coupe : dossier de sortie d'un traitement (lu, jamais écrit)")
    parser.add_argument("--manuel", action="store_true",
                        help="coupe : écrire aussi aide/img/coupe-detections.png et coupe-comparaison.png (à lancer avec --echelle 2)")
    parser.add_argument("--fixture", default="", help="arbre : copier le projet.qgs écrit vers ce chemin")
    parser.add_argument("--sortie", type=Path, default=RACINE / "dev" / "docs" / "_local" / "rendu",
                        help="dossier des PNG de contrôle (gitignoré par défaut)")
    parser.add_argument("--chapitre", default="", help="manuel : clé du chapitre (ex. etape-2-produits)")
    parser.add_argument("--ancre", default="", help="manuel : slug du titre (ex. tuilage-et-marge)")
    parser.add_argument("--recherche", default="", help="manuel : mot à chercher et surligner")
    parser.add_argument("--tous", action="store_true",
                        help="manuel : rendre chaque chapitre (barre horizontale à 0), puis historique et zoom")
    parser.add_argument("--modele", default="crateres_seg_ld_v1", help="profil : dossier du modèle")
    parser.add_argument("--echelle", type=float, default=None,
                        help="facteur d'échelle Qt (défaut : 2 pour captures, 1 sinon)")
    parser.add_argument("--sombre", choices=("palette", "night"), default="",
                        help="rendre en mode sombre : palette sombre de Qt 6 sous Windows, ou thème « Night Mapping »")
    parser.add_argument("--theme-par-fenetre", action="store_true",
                        help="en clair aussi, poser le thème sur chaque fenêtre et non sur l'application, comme QGIS "
                             "(référence pour comparer clair et sombre ; toujours le cas avec --sombre)")
    parser.add_argument("--images", type=Path, default=None,
                        help="captures : dossier des images (défaut aide/img ; <sortie>/img en sombre)")
    args = parser.parse_args(argv)
    if (args.sombre or args.theme_par_fenetre) and args.images is None:
        args.images = args.sortie / "img"      # jamais de capture sombre dans le manuel
    echelle = args.echelle if args.echelle is not None else (2.0 if args.commande == "captures" else 1.0)
    log = _Journal(args.sortie)
    app = _app(echelle, args.sombre, args.theme_par_fenetre)
    try:
        if args.commande == "captures":
            code = captures(app, args.sortie, log, args.images)
        elif args.commande == "manuel":
            code = manuel(app, args.sortie, log, args.chapitre, args.ancre, args.recherche, args.tous)
        elif args.commande == "journal":
            code = journal(app, args.sortie, log)
        elif args.commande == "arbre":
            code = arbre(app, args.sortie, log, args.fixture)
        elif args.commande == "coupe":
            code = coupe(app, args.sortie, log, args.dossier, image_manuel=args.manuel)
        else:
            code = profil(app, args.sortie, log, args.modele)
    except Exception as exc:  # noqa: BLE001 — le .bat n'affiche rien : tout va dans le journal
        import traceback

        log("ERREUR :", repr(exc))
        log(traceback.format_exc())
        code = 2
    log("RESULTAT :", "OK" if code == 0 else f"ECHEC ({code})")
    app.exitQgis()
    return code


if __name__ == "__main__":
    sys.exit(main())
