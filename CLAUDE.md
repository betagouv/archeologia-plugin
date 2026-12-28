# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

QGIS plugin (Python) that runs a LiDAR processing pipeline → DTM / density / RVT indices, with an optional ONNX-based computer-vision detection step. README.md (French) is the developer entry point and `aide/*.md` the user manual — read the relevant section before doing anything non-trivial. This file captures only what isn't obvious from the file tree.

## Vérification — trois règles (2026-10-20)

- **Un correctif = son test qui échouait avant, dans le même commit** (c'était déjà le cas pour 32 des 35 `fix` de 0.14.1 à 0.16.1 ; l'écrire verrouille).
- **Preuve = la sortie de la commande**, jamais « les tests passent » : coller les dernières lignes de `run_tests.py`, de `ruff`, du rendu hors écran.
- **Tout rendu hors écran se lance sous les deux QGIS** (3.44/Qt5 par OSGeo4W, 4.0.3/Qt6) : les largeurs de texte diffèrent.

Deux hooks Claude Code (`.claude/settings.json`, scripts `dev/hooks/`) les tiennent : `Stop` lance `run_tests.py -q -x` dès que `src/` ou `tests/` a changé et bloque si rouge ; `PostToolUse` sur Edit/Write balaie les énumérations Qt plates et `ruff` sur chaque fichier de `src/` touché.

## QGIS vivant par MCP (règle 2026-11-18)

Le serveur MCP `qgis` (extension « QGIS MCP » de nkarasiak, installée dans les profils `default` de QGIS 3 et 4, serveur MCP en portée utilisateur) donne accès au QGIS **ouvert** de l'utilisateur : couches, canevas, journal, `execute_code`, `reload_plugin`. Il n'écoute que si l'utilisateur a cliqué « Run MCP » (bouton de la barre des extensions, port 9876, un seul QGIS à la fois) ; `ping` d'abord, et lui rappeler d'arrêter le serveur après la séance (`execute_code` = Python libre dans le profil de développement).

- **Un contrôle reproductible devient un script hors écran, jamais une séance MCP** : ce qui se vérifie sans l'utilisateur va dans `dev/controle_livrable.py`, `dev/recette_auto.py` ou `dev/rendu_hors_ecran.py`, sous les deux QGIS. MCP ne voit qu'un QGIS et l'état du poste : **jamais une preuve** de la règle « Vérification ».
- **Ce que MCP fait que rien d'autre ne fait** : (1) jouer les gestes de recette qui exigent le canevas ou un traitement réel (`/recette` les marque « en séance »), l'utilisateur gardant le contrôle visuel final ; (2) diagnostiquer en direct un défaut qu'il voit — `get_message_log`, état des couches, puis `reload_plugin` après correctif ; (3) séances de validation des détections (zoom objet par objet, verdict de l'utilisateur écrit dans le champ `validation`) — faux positifs réels vers training-models, mesure de la fiabilité annoncée, et observation du geste de validation pour l'interface.
- **Ne rien perdre** : `load_project` remplace le projet ouvert — lire `get_project_info` avant et demander si le projet courant a un fichier ou des couches ; ne jamais `save_project` un `livrable/projet.qgs` (il est écrit par le plugin) ; ne jamais écrire dans un GeoPackage hors séance de validation demandée.
- Pas de « mode Claude » dans le plugin livré : rien ne le demande.

## Trois dépôts — où travailler (règle 2026-09-28)

| Sujet | Dépôt |
|---|---|
| Plugin QGIS : UI, pipeline local, CV, onglet ② (lecture du catalogue) | **ici** (public) |
| Calcul distant + **publication Géoplateforme** : livraisons, pyramides, grille et format des tuiles, offres, clé, écriture du catalogue de l'onglet ② | `C:/projets/Archeologia/archeologia-infra` (**privé**) : son `CLAUDE.md`, son runbook `.claude/commands/publish-gpf.md`, son `.venv`, ses `tests/` |
| Entraînement, évaluation, corpus des modèles | `C:/projets/Archeologia/training-models` (cf. « Installation d'un modèle » plus bas) |
| Carte des dépôts, skills communs aux dépôts | marketplace locale `C:/projets/Archeologia/claude-plugins` (plugin Claude Code `archeologia`, enregistré par `.claude/settings.local.json`, gitignoré) : `/archeologia:depots` à invoquer dès qu'une demande touche un autre dépôt |

Un défaut **vu dans le flux** (qualité des tuiles, grille, 401/403) se diagnostique et se corrige dans `archeologia-infra` (GitHub `betagouv/archeologia-infra`), jamais ici : le plugin ne fait qu'ouvrir les descripteurs `GDAL_WMS` que cet outil écrit dans `data/local_catalogue/` (gitignoré, porte la clé d'accès). Session ouverte ici pour un tel sujet : le dire, lire le `CLAUDE.md` et les `.claude/commands/` de l'autre dépôt **avant** d'agir, y faire les modifications et y lancer ses tests — sans jamais recopier ici son code, ses secrets ni ses documents (dépôt public).

## Workflows et outillage — par où commencer

| Besoin | Point d'entrée |
|---|---|
| Livrer une version | `/livraison` (`.claude/commands/livraison.md`, versionné) |
| Savoir ce qu'il reste à vérifier dans QGIS | `/recette` (`.claude/commands/recette.md`) |
| Une fonctionnalité visible change | skill `manuel-integre` : le chapitre du manuel dans le même commit |
| Installer un modèle, écrire une fiche de classe | `/archeologia:installer-modele-plugin` puis `/archeologia:fiche-classe-plugin` (skills partagés, § Installation d'un modèle) |
| Un sujet d'un autre dépôt, un fichier produit ici et lu ailleurs | `/archeologia:depots` |
| Rejouer la recette de l'interface sans QGIS de bureau (§ 61–70, verdicts JSON + captures) | `python-qgis.bat dev/recette_auto.py --sortie <dossier>` — **sous les deux QGIS** ; ce qui demande un traitement réel ou le canevas reste à jouer en séance |
| Vérifier une fenêtre sans QGIS de bureau | `C:/OSGeo4W/bin/python-qgis.bat dev/rendu_hors_ecran.py captures\|manuel\|profil\|journal\|arbre` (§ Branches, worktrees) — **sous les deux QGIS** (OSGeo4W = 3.44/Qt5, `"C:/Program Files/QGIS 4.0.3/bin/python-qgis.bat"` = Qt6) : les largeurs de texte diffèrent, un débord vu seulement sous Qt6 a été livré trois fois |
| Contrôler l'affichage d'un vrai dossier de sortie (légende ↔ données, cases cochées, contour seul, mosaïques, CRS) | `python-qgis.bat dev/controle_livrable.py <dossier de sortie>…` — **sous les deux QGIS** ; verdicts JSON, à passer sur un traitement récent avant chaque livraison |
| Rejouer la mise en dalles des nuages par le vrai PDAL | `python-qgis.bat <lanceur pytest> <racine> tests/integration/test_mise_en_dalles_pdal.py -q` — **sous les deux QGIS** (sauté par `run_tests.py` hors QGIS : pdal introuvable) |
| Contrôler que chaque source du Catalogue des flux (indices, fonds publics, essais, contexte moderne) se charge et rend une image | `python-qgis.bat dev/controle_flux.py --sortie <dossier> [--seulement <motif>]` — **sous les deux QGIS**, ~10 min, réseau ; sépare panne du serveur et défaut du plugin |
| Contrôler le panneau « Coupe » ouvert (trait tracé, couches de l'utilisateur, mesures, planches, terrain choisi) sans donnée réelle | `python-qgis.bat dev/controle_coupe_ouverte.py --sortie <dossier>` — **sous les deux QGIS** ; fabrique son traitement synthétique, verdicts JSON + captures ; règles dans `docs/contrats.md` § Panneau « Coupe » |
| Jouer la recette de la coupe sur de vrais traitements (vrai nuage, grille IGN, deux traitements qui se recouvrent), copiés avant d'être ouverts | `python-qgis.bat dev/controle_coupe_reel.py --sortie <dossier> <traitement> [<second>] [--partie <nom>]` — **sous les deux QGIS** |
| Contrôler qu'un terrain rangé autrement (pixels rectangulaires, image tournée, centimètres, pieds, Web Mercator) se mesure juste ou se refuse dans la coupe | `python-qgis.bat dev/controle_terrains_choisis.py --sortie <dossier>` — **sous les deux QGIS** |
| Rejouer la recette des grands fichiers et des nuages mis en dalles (§§ 109–110) : ce que disent les étapes 1 et 4 (`interface`), un vrai traitement lancé par l'assistant, annulation comprise (`traitement`) | `python-qgis.bat dev/controle_mise_en_dalles.py interface\|traitement --sortie <dossier> …` — **sous les deux QGIS** |
| Agir dans le QGIS **ouvert** de l'utilisateur (geste de recette au canevas, diagnostic en direct, séance de validation) | serveur MCP `qgis` (§ QGIS vivant par MCP) — jamais une preuve de livraison |
| Le schéma de la chaîne de traitement change (manuel + README) | éditer `dev/docs/schema_pipeline.svg`, puis `python-qgis.bat dev/schema_pipeline.py` → `aide/img/pipeline.png` (2×) |
| Refaire la capture de la légende de fiabilité | `python-qgis.bat dev/capture_legende.py --run <dossier de sortie v3>` (projet de validation reconstruit avec le code courant, arbre des couches + carte hors écran) |
| Situer les zones d'une fiche nouvelle sur la carte « Appris sur » | `python-qgis.bat dev/fiches/zones_corpus.py` → `data/zones_corpus.json` (`test_carte_zones` rouge sinon) |
| Grille IGN à jour (avant chaque livraison) | `python dev/build_quadrillage_from_wfs.py` |
| Binaire CV périmé (`test_binaire_a_jour` rouge) | `python dev/runner_onnx/build.py` |
| Règles stables de données et de rendu | `docs/contrats.md` (fiabilité, fiches, OPNS, manuel, profil des scores, lots 0.15, système de coordonnées) |

## Règles spécialisées (`.claude/rules/`, depuis le 2026-12-22)

Chaque fichier se charge seul quand on ouvre un fichier qu'il concerne. **Pour concevoir ou répondre sans ouvrir ces fichiers, le lire d'abord.** Une règle nouvelle va dans le fichier de son sujet, pas ici.

| Fichier | Sujets |
|---|---|
| `.claude/rules/interface.md` | choix des dalles, étape 1, vue d'exécution, arborescence v3 du dossier de sortie, réinitialisation, QGIS sombre, vignettes, manuel, profil des scores, couleurs des classes, coût d'un modèle |
| `.claude/rules/detection.md` | halo inter-dalles, seuils de confiance, contrats des fiches et de la fiabilité, entités et comparaison A/B, carte graphique |
| `.claude/rules/calcul.md` | mosaïques VRT au re-run, noms des dossiers d'indices, grands rasters, système de coordonnées, échelle en mètres, accélération 0.15.0 |
| `.claude/rules/livraison.md` | nom et contenu du ZIP, grille IGN |
| `.claude/rules/outils-dev.md` | rendu hors écran d'une fenêtre |

Interdits à connaître partout (détail dans ces fichiers) :

- Jamais d'estimation de durée dans l'interface.
- Lancer un traitement ne ferme jamais une couche ouverte ; un dossier v2 n'est jamais migré en silence.
- Le seuil de confiance est **par entité** : jamais un seuil global côté symbologie, sinon des détections disparaissent.
- Un seuil par défaut de modèle n'est jamais « = F1-max ».
- Jamais de couleur de classe attribuée par rang dans une liste.
- Ne jamais mélanger rasters rognés et non rognés pour une même inférence.
- Mêmes `rvt_params` à la création et à la lecture d'un indice.
- `model_orchestrator` n'importe jamais `pipeline.cv`.
- Jamais `"EPSG:2154"` en dur sur une sortie des modes existants, jamais de reprojection.
- Grands rasters et grands nuages : dalles de 1 km par `decoupe.py` et `mise_en_dalles.py` seulement, une cellule n'est jamais calculée sans sa marge ; jamais `import rvt` global dans `src/` ; CVAT ne passe pas par `processing.run`.
- L'adresse du dépôt privé n'est jamais commitée ; le préfixe du ZIP reste `archeologia`.

## Two execution contexts

Code in this repo runs in **one of two contexts**, and most surprises come from confusing them:

1. **Inside QGIS** (production): `__init__.py` → `main.py:ArcheologiaPipelinePlugin` is loaded by QGIS. `qgis.core`, `qgis.processing`, and `osgeo` are available. UI is the 5-step wizard `src/ui/wizard_dialog.py` (pages in `src/ui/steps/`, run view in `src/ui/run_view.py`). Since 2026-10-09 the former « Lancer » step is two rail steps: 4 « Vérifications » (`LaunchPage`: préflight, récap, workers) and 5 « Traitement » (`RunView`, built by the wizard); launching moves to step 5, and `RunView.preview` follows the config only before the first run. Pipeline modules under `src/pipeline/` import QGIS at module load time.
2. **Standalone** (tests / dev tooling): no QGIS available. `conftest.py` and `pytest.ini` deliberately exclude `src/ui/` and `src/pipeline/` from pytest collection (`norecursedirs`, `collect_ignore_glob`) because they would fail to import. Only modules under `src/app/` and pure helpers can be unit-tested directly. Don't add `from qgis.*` imports at module top level in code that needs to be testable — defer them inside functions, as `main.py:run()` already does.

## Qt5 / Qt6 compatibility (QGIS 3.34+ and 4.x)

The UI must run under **both Qt5 (QGIS 3.34–3.x) and Qt6 (QGIS 4.x)** from a single codebase (`metadata.txt`: `qgisMinimumVersion=3.34`, `qgisMaximumVersion=4.99`). QGIS 4.0 is the first Qt6 release; the original crash was flat enum access (`Qt.WindowMinimizeButtonHint`), which Qt6 removed. Two rules keep it dual-compatible:

- **Always scope enums** — the scoped form also works in PyQt5, so it's the *only* form to use: `Qt.AlignmentFlag.AlignCenter`, `Qt.WindowType.WindowMinimizeButtonHint`, `Qt.CursorShape.PointingHandCursor`, `Qt.PenStyle.NoPen`, `QFrame.Shape.HLine`, `QPainter.RenderHint.Antialiasing`, etc. (never `Qt.AlignCenter`). **This applies to every Qt class, not just the `Qt` namespace** — e.g. `QEvent.Type.Resize`, `QScrollArea.Shape.NoFrame`, `QAbstractSpinBox.ButtonSymbols.NoButtons`, `QTextCursor.MoveOperation.StartOfBlock`/`QTextCursor.MoveMode.KeepAnchor`. Same for QGIS class enums: `QgsWkbTypes.GeometryType.PolygonGeometry`, `QgsEditFormConfig.EditorLayout.TabLayout`, `QgsVectorFileWriter.WriterError.NoError`. Use `.exec()` not `.exec_()`. **Exception**: keep `.raise_()`/`.lower_()` with the trailing underscore (`raise` is a Python keyword, so PyQt6 retains it). Don't add `supportsQt6` to `metadata.txt` — removed in QGIS 4.
- Import Qt only via the `qgis.PyQt.*` shim (already the case everywhere), never `PyQt5`/`PyQt6` directly.

`src/ui/` isn't covered by pytest (standalone has no QGIS), so a flat-enum regression only surfaces at runtime in QGIS. **Verify by class, not by a fixed token list** (a closed list misses classes like `QEvent`/`QScrollArea` — that exact mistake shipped once). Sweep and confirm every hit is a scoped form (`QClass.EnumType.Value`) or a call (`(`):
- `rg "\bQ[A-Z]\w*\.[A-Z]\w+" src/` — all Qt widget/event classes
- `rg "\bQt\.[A-Z]\w+" src/` — the `Qt` namespace (separate: `Qt` is `Q`+lowercase)
- `rg "\bQgs\w*\.[A-Z]\w+|\bQgis\.[A-Z]\w+" src/` — QGIS classes

Any terminal `QClass.Value` (not followed by another `.Value`, not a `(...)` call) is a flat enum to scope.

## Common commands

```bash
# Tests — run from repo root, NOT pytest directly (run_tests.py sets sys.path)
python run_tests.py                  # all tests

# Dev tooling (all under dev/, excluded from packaged ZIP)
python dev/package_plugin.py --repo-url http://host/qgis/   # + generates matching plugins.xml
python dev/runner_onnx/build.py [--gpu|--clean]   # compile cv_runner_onnx executable
python dev/runner_onnx/export_to_onnx.py ...      # convert .pt/.pth → .onnx (see README Tâche 2)
C:/OSGeo4W/bin/python-qgis.bat dev/rendu_hors_ecran.py captures|manuel [--tous]|profil|journal   # UI rendue hors écran (cf. § Branches, worktrees)

```

QGIS-side manual test checklist: `tests/TESTS_MANUELS_QGIS.md` (`/recette` liste ce qui reste à jouer).
⚠ Le harnais Docker de `D:\tests_fonctionnement_plugin` (17 cas, 4 modes) date du 2026-08-05 et attend un
`metadata.json` à la racine du dossier de sortie : l'arborescence v3 (`livrable/` + `technique/`, 2026-10-08) le
rend obsolète tant qu'il n'est pas adapté — ne pas s'y fier sans l'avoir mis à jour.

## Pipeline architecture (the parts that span multiple files)

Entry: `main.py` → `WizardDialog` (étape 4 `LaunchPage` → étape 5 `RunView`) → worker thread → `PipelineController.run(ctx, reporter, cancel)` (`src/app/pipeline_controller.py`).

`PipelineController` does **three things only**:
1. `run_preflight(...)` — `src/pipeline/preflight.py` checks CLI tools (`pdal`, `gdalwarp`, `gdal_translate`, optional `gdaladdo`), QGIS Processing availability, RVT algos, and input paths. Returns False → pipeline aborts.
2. `get_runner(ctx.mode)` — `src/app/runners/registry.py` dispatches on `data_mode` to one of 4 runners.
3. `runner.run(...)` — runner does its mode-specific work, then calls the **shared** `finalize_pipeline(...)` from `src/app/services/finalize_service.py`.

The 4 modes (registered in `src/app/runners/registry.py`):

| `data_mode` | Runner | Purpose |
|---|---|---|
| `ign_laz` | `IgnOrLocalRunner` | Download IGN LiDAR HD tiles → MNT/RVT |
| `local_laz` | `IgnOrLocalRunner` | Same flow, local LAZ instead of download |
| `existing_mnt` | `ExistingMntRunner` | Skip LiDAR, compute RVT from existing DTM |
| `existing_rvt` | `ExistingRvtRunner` | Skip everything, just run CV on existing RVT TIFs |

All runners implement the `ModeRunner` Protocol (`src/app/runners/base.py`).

`RunContext` (frozen dataclass, `src/app/run_context.py`) is built from `config.json` by `build_run_context(config)`. The UI also writes `last_ui_config.json` for session persistence (gitignored).

**Arborescence v3 du dossier de sortie (2026-10-08).** Deux racines, une règle pour l'utilisateur : `livrable/` (`projet.qgs`, `rapport.html`, `traitement.json`, `indices/<PRODUIT>/tif/`, `detections/<slug>/` — dont `_axes_centres/` depuis le 2026-12-01 : axes des linéaires et centres des ponctuelles, écrits à la finalisation par `app/services/axes_centres.py`, jamais comptés, chargés décochés) se garde et se transmet ; `technique/` (`sources/`, `intermediaires/`, `png/<PRODUIT>/`, `detection/<modèle>/`, `journaux/`) se supprime. Source unique des chemins : `src/pipeline/output_paths.py` (`livrable_dir`, `technique_dir`, `projet_qgs_path`, `traitement_json_path`, `journaux_dir`, `dalles_urls_path`, `indice_png_dir` → `technique/png/<P>`, `detection_technique_dir` → `technique/detection/<m>`) ; `layer_purge` purge `livrable/` et les racines v2. La finalisation écrit la trace **complète** (avec `ui_config` et ses chemins de poste) dans `technique/journaux/metadata_<ts>.json` à côté du `pipeline_log_<ts>.txt` du même lancement, et `livrable/traitement.json` **sans** `ui_config`, chemins relatifs, `plugin_version` réelle et `arborescence: 3` ; `meta["rapport"]` vaut `livrable/rapport.html`. Un dossier v2 est **migré sur proposition, jamais en silence** : `app/services/arborescence.py` (pur : `etat`, `plan_migration` → `decrire` → `appliquer` par `os.replace`, `non_reconnus`), `run_view.start_run` pose le `QMessageBox`, purge les couches, applique, et refuse le lancement si un déplacement échoue ; ce qui n'est pas reconnu (`MNT/`, `RVT/` de la v1, fichiers de l'utilisateur, destination déjà prise) ne bouge jamais ; un ancien `detections_validation.qgs` suit son dossier `detections/` et reste valide (chemins relatifs). `validate_run_context` refuse un dossier de sortie **dans** le dossier source et signale l'inverse. `fiabilite_observee.agreger` lit les deux arborescences. Recette §43.

### Computer vision: inference vs post-processing (critical distinction)

The CV pipeline is split across two execution boundaries:

- **Inference** is done by the external `cv_runner_onnx` subprocess (compiled binary in `data/third_party/cv_runner_onnx/<os>/`). It only emits raw JSON/TXT detections + optional annotated JPGs. If the runner is missing, `src/pipeline/cv/runner.py:_run_fallback_inference()` runs ONNX in-process via `computer_vision_onnx.py`.
- **Shapefile generation, polygon merging, overlap suppression, DBSCAN clustering, sub-threshold confidence filtering, and class filtering** all happen in the plugin's Python (under `src/pipeline/cv/`). The runner does **not** depend on `shapely`/`geopandas`/`fiona` — those are required only on the QGIS side. The consolidated `.qgs` project itself is written separately (see below), **not** under `src/pipeline/cv/`.

Per-model behavior (clustering, SAHI slicing, image size, task type) lives in each model's `args.yaml` (in `data/models/<name>/`). `selected_classes` filtering: `None` = all classes, `[]` = short-circuit (no inference), `[x, y]` = explicit filter. The empty-list short-circuit is in `run_cv_on_folder()` and runs **before** any inference.

Multiple CV models can run in one pipeline (`computer_vision.runs` array in config). The consolidated output is always a single `livrable/projet.qgs`, written by **`src/ui/qgs_writer.py:write_validation_project`** via the QGIS API (`QgsProject.write`) on the **main thread**, triggered from `run_view._on_load_layers` (same path as live layer loading). It is **not** written by `finalize_service` (worker thread, QGIS API not thread-safe) — `finalize_service` only emits the `load_layers` signal. Both the live load (`ui/layer_loader.py`) and the `.qgs` write share the layer factory `build_detection_vector_layer`.

## Branches, worktrees et dossier du plugin (règle 2026-10-07)

Le dossier `plugins/archeologia-pipeline` du profil QGIS est **ce que QGIS charge** : la branche qui y est extraite est celle que l'utilisateur teste. Le travail parallèle (une autre conversation, une branche de fonctionnalité) se fait dans un worktree **hors** de `plugins/` : `git worktree add -b <branche> C:/projets/Archeologia/worktrees/<branche> refs/heads/dev` (écrire `refs/heads/dev`, `dev` seul est ambigu avec le dossier `dev/`). Un worktree posé dans `plugins/` serait chargé par QGIS comme une seconde extension. Trois pièges vécus :

- **Ne jamais commiter depuis un worktree détaché** (`git switch --detach`) : le commit existe mais la branche n'avance pas, et l'utilisateur qui a extrait la branche dans le dossier principal ne voit rien (2026-10-07 : images du manuel « invisibles »). Après avoir détaché un worktree pour libérer la branche, commiter depuis le dossier qui la porte, ou rattacher le worktree.
- **Le packaging se fait depuis le dossier principal** : la grille IGN, les modèles et le binaire CV sont gitignorés et n'existent que là. La branche livrée doit donc y être extraite au moment du `package_plugin.py`.
- `data/models/**` étant gitignoré, un worktree n'a pas de modèle : pour un rendu hors écran de l'étape 3 ou des fiches, poser des **jonctions** `data/models/<modèle>` vers le dossier principal (PowerShell `New-Item -ItemType Junction`), jamais une copie.

## Installation d'un modèle : skills partagés dans le plugin Claude Code `archeologia` (règle 2026-09-15, marketplace depuis le 2026-10-08)

Un modèle est entraîné dans `C:/projets/Archeologia/training-models` (corpus, notebook Colab,
`tools/courbes_eval.py`, `verif_poids_evalues.py`, `verif_parite_onnx.py`, `tableau_modeles.py`)
et installé ici (`data/models/<id>/`, contrat `docs/model_contract.md`, validateur
`scripts/validate_models_metadata.py`, fiches `dev/fiches/`, zones d'apprentissage
`dev/fiches/zones_corpus.py` → `data/zones_corpus.json`). La procédure est portée par deux skills
**partagés, qui n'existent qu'une fois** : dans la marketplace locale
`C:/projets/Archeologia/claude-plugins` (plugin `archeologia`, lu en place), enregistrée par le
`.claude/settings.local.json` de chaque dépôt (`extraKnownMarketplaces` + `enabledPlugins` ; gitignoré,
il porte un chemin de poste) ; le `.claude/settings.json` suivi ne porte que les hooks Claude Code
(scripts `dev/hooks/`), à côté de `commands/` et du skill `manuel-integre` ; le reste de `.claude/` est gitignoré.
`/archeologia:installer-modele-plugin` puis `/archeologia:fiche-classe-plugin` (chaîne `suivant:`
héritée de training-models), et `/archeologia:depots` pour la carte des dépôts : **les invoquer dès
que le sujet apparaît**, jamais re-dériver la procédure. Modifier un skill partagé = l'éditer et le
commiter là-bas (`/reload-plugins` pour la session courante) ; le script de synchronisation et les
tests de divergence ont été retirés le 2026-10-08. Le code n'est jamais dupliqué entre les dépôts.
Les tests de logique pure du plugin vivent ici, jamais dans training-models (les doublures
« informatives » qu'il gardait ont été rapatriées le 2026-09-15 : `tests/unit/test_reset_defauts_ui.py`,
`tests/unit/test_seuils_par_classe.py`), et `tests/unit/test_doc_fiches.py` garde
`dev/fiches/README.md` en phase avec les outils, comme `test_doc_cli.py` le fait là-bas.

## Packaging conventions

Nom et contenu du ZIP, grille IGN : `.claude/rules/livraison.md`.

**Jamais de `visualizations/` dans `data/models/<id>/`** (règle utilisateur 2026-09-15) : prédictions de test et planches d'inférence d'un run : Drive `runs/training/<run>/visualizations/`, ou `D:\brouillons\<chantier>\` le temps d'un test. `scripts/validate_models_metadata.py` signale le dossier en ERREUR. Les 7 modèles installés ont été purgés le 2026-09-15, chaque fichier vérifié présent à l'identique sur le Drive avant suppression.

## Versionnage

Source de vérité : `metadata.txt` → `[general] version` (lu au runtime par `src/app/plugin_metadata.py`, affiché dans le titre du dialogue). Schéma : **SemVer**, mais on est en `0.x` → pas encore de stabilité publique garantie.

La procédure de livraison complète (grille, manuel, binaire, Talisman, PR, tag, packaging, dépôt) est le runbook **`/livraison`** (`.claude/commands/livraison.md`, versionné).

**Règles de bump (à proposer à l'utilisateur, jamais à appliquer silencieusement) :**

| Changement | Bump | Exemple |
|---|---|---|
| Correctif de bug, doc, lint, refactor interne sans impact utilisateur | **patch** `0.1.0 → 0.1.1` | `fix(ui): ...`, `fix(mnt): ...`, `chore: ...`, `docs: ...` |
| Nouvelle fonctionnalité, nouveau widget UI, nouveau mode, refactor visible (renommage UI, restructuration majeure) — rétro-compatible | **minor** `0.1.0 → 0.2.0` | `feat: ...`, refonte UI, nouvelle option de config |
| Breaking : format `config.json` incompatible, suppression d'un mode, API plugin cassée, ou premier release stable assumé | **major** `0.x.x → 1.0.0` | retrait de `existing_rvt`, changement de structure config |

**Quand proposer un bump :**

- À l'ouverture d'une PR vers `main`, ou quand l'utilisateur évoque « merge », « release », « publication », « PR », « tag », « livraison ».
- Quand l'utilisateur demande explicitement (« faut-il bumper ? »).
- **Ne jamais bumper sur un simple commit intra-branche** — la version marque une livraison utilisateur, pas un point dans l'historique git.

**Comment proposer :**

1. Lister les changements depuis la dernière version (`git log <last-tag>..HEAD --oneline` ou `git log main..HEAD --oneline` si pas de tag).
2. Classer le changement le plus impactant selon le tableau ci-dessus → c'est lui qui fixe le bump.
3. Proposer le nouveau numéro + une nouvelle entrée à ajouter **en tête** du champ `changelog=` de `metadata.txt` (le champ existe et est déjà rempli, vers la ligne 23).
4. Si l'utilisateur valide : éditer **tous les fichiers qui portent la version en dur** — `metadata.txt` (`version=` **et** nouvelle entrée en tête de `changelog=`) **et** `README.md` (ligne ~6 `- Version : **X.Y.Z**`) — puis suggérer `git tag v<version>` au moment du merge. Le reste dérive de `metadata.txt` au runtime (`app/plugin_metadata.py`, le titre du dialogue, et `dev/package_plugin.py:zip_filename` qui nomme le ZIP `archeologia.<version>.zip`) → rien d'autre à éditer. ⚠️ Ne pas toucher aux références **historiques** (historique du `changelog=`, notes sous `dev/docs/` qui citent une version passée). Vérifier par `git grep <ancienne X.Y.Z>` qu'il ne reste pas d'occurrence active.

## Git hooks (Talisman)

A `pre-push` hook based on Talisman lives in `.githooks/` and must be enabled per-clone:

```bash
git config core.hooksPath .githooks
```

`.talismanrc` contains per-file checksums; if you legitimately modify a file Talisman flags, the checksum needs updating (recent commits `f3b5e05`, `a92bb51` are examples). Don't bypass with `--no-verify` without understanding the flag.
