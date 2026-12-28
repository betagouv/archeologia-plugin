# Tests manuels — Plugin ArchéologIA pipeline

Ces tests doivent être exécutés **dans QGIS avec le plugin chargé**.
Les tests automatisés (pytest) couvrent la logique métier hors QGIS :

```bash
python run_tests.py
```

## Pré-requis

- QGIS 3.34+ installé
- Plugin activé dans QGIS
- PDAL, GDAL (`gdalwarp`, `gdal_translate`, `gdaladdo`) dans le `PATH`
- Runner ONNX compilé dans `data/third_party/cv_runner_onnx/<os>/`
- Au moins un modèle ONNX dans `data/models/` avec `classes.txt`

---

## Priorités après le refactor (branche `refactor/architecture-improvements`)

Cette grille indique, pour chaque vague livrée, **quelles sections de tests sont prioritaires** pour valider la non-régression.

| Vague livrée | Quoi a changé | Sections critiques à tester |
|---|---|---|
| **V1.1 / V1.2** | `tile_splitter.py` supprimé, `IGN_TILE_SIZE_M` déplacé | §10 (`existing_mnt`), §11 (`existing_rvt`) — tous les régimes (small/standard/large) |
| **V2.1** (Detection dataclass) | Format des détections en mémoire unifié, JSON disque inchangé | §12 (Détection IA) sur **modèle bbox** + **modèle segmentation** |
| **V2.2** (ModelProfile) | Lecture unifiée de `args.yaml` et sidecar `.json` | §12 et §13 (clustering) — vérifier que les paramètres SAHI / clustering / post-process sont bien lus |
| **V2.4** (split runner.py) | Découpage en 4 modules (orchestration / cache / inférence / shapefiles) | §12 — runner externe + fallback Python |
| **V3.2** (CvPostService) | Logique CV post-loop dédupliquée | §8 (`ign_laz` avec CV), §10 (`existing_mnt` avec CV) |
| **V3.4** (helpers éclaté) | `log_section`, `safe_float` déplacés | §8.1, §10.1, §11.1 — vérifier que les bandeaux de section s'affichent correctement |
| **V3.5** (InputStrategy) | Acquisition LAZ refactorée | §8 (`ign_laz`) **et** §9 (`local_laz`) — surtout la **progression** de la barre |

**Tests à faire en priorité (P0)** : §8, §9, §10, §11 (les 4 modes), §12 (CV), §13 (clustering si modèle configuré).

**Tests qui n'ont pas été touchés par le refactor** (UI, validation, sauvegarde config) — toujours utile de revérifier mais moins critique : §1, §2, §3, §4, §5, §6, §7, §14, §15, §16, §17, §18.

---

## 1. Chargement du plugin

- [ ] **1.1 Démarrage QGIS**
  - Ouvrir QGIS
  - Vérifier qu'aucune erreur n'apparaît dans la console Python
  - Vérifier que le plugin apparaît dans le menu Extensions
- [ ] **1.2 Ouverture du plugin (assistant 4 étapes)**
  - Cliquer sur le menu/icône du plugin
  - Vérifier que l'assistant (`WizardDialog`) s'ouvre sans erreur
  - Vérifier le titre « Archéolog'IA » + numéro de version
  - Vérifier la présence : rail latéral 4 étapes, boutons Précédent / Suivant, en-tête avec « Charger une config » / « Enregistrer la config »
- [ ] **1.3 Fermeture et réouverture**
  - Fermer puis rouvrir le plugin
  - Vérifier que la configuration précédente est conservée (`last_ui_config.json`, dossier de profil QGIS)

---

## 2. Navigation de l'assistant

- [ ] **2.1 Rail latéral**
  - Vérifier que l'étape courante est mise en évidence dans le rail
  - Vérifier que les sous-libellés du rail reflètent les choix (mode, produits, entités)
- [ ] **2.2 Précédent / Suivant**
  - Parcourir les 4 étapes dans les deux sens
  - Vérifier que les saisies sont conservées en revenant en arrière
- [ ] **2.3 Erreurs bloquantes**
  - Laisser un champ obligatoire vide → le rail signale l'étape en erreur et le bouton Lancer (étape 4) est désactivé avec une explication

---

## 3. Sources de données

- [ ] **3.1 Changement de mode de données**
  - Sélectionner chaque mode (Téléchargement IGN, Nuages locaux, MNT déjà calculés, Indices existants)
  - Vérifier que le label de l'étape 2 change selon le mode
  - Vérifier que la description (texte italique) change
  - Vérifier que le placeholder du champ source change
- [ ] **3.2 Restauration de la source par mode**
  - En mode « Téléchargement IGN », renseigner un chemin `.shp`
  - Basculer en « Nuages locaux », renseigner un dossier
  - Revenir en « Téléchargement IGN »
  - Vérifier que le chemin `.shp` est restauré automatiquement
- [ ] **3.3 Sélection du dossier de sortie**
  - Cliquer sur « Parcourir » à côté du dossier de sortie
  - Sélectionner un dossier valide → le chemin s'affiche
- [ ] **3.4 Validation visuelle des chemins**
  - Renseigner un chemin invalide → fond rose sur le champ
  - Renseigner un chemin valide → fond normal
  - Laisser un champ obligatoire vide → bouton Lancer désactivé avec tooltip expliquant ce qui manque
- [ ] **3.5 Visibilité des produits selon le mode**
  - En mode « Indices existants » : la section Produits est masquée
  - En mode « MNT déjà calculés » : MNT et DENSITÉ sont masqués
  - En mode « Téléchargement IGN » : tous les produits sont visibles

---

## 4. Produits de visualisation

- [ ] **4.1 Cocher / décocher chaque produit**
  - MNT, DENSITÉ, HS, M-HS, SVF, SLO, LD, SLRM, VAT
  - Vérifier que le bouton Lancer est désactivé si aucun produit coché (hors mode « Indices existants »)
  - Vérifier que HS est sélectionnable **seul** comme indice de visualisation

---

## 5. Détection par IA (étape 3 — sélection par entités)

- [ ] **5.1 Cocher une entité**
  - À l'étape 3, cocher une entité (carte) dans son panneau morphologique
  - Vérifier qu'un run apparaît dans « Runs IA programmés » (modèle, indice cible)
- [ ] **5.2 Info modèle**
  - Cliquer le bouton ⓘ d'un run programmé
  - Vérifier que le dialogue d'information du modèle s'ouvre (classes, indice, paramètres)
- [ ] **5.3 Multi-entités**
  - Cocher plusieurs entités couvertes par des modèles/indices différents
  - Vérifier que les runs sont regroupés par couple (modèle, indice cible)
- [ ] **5.4 Seuil par entité**
  - Ouvrir les réglages avancés d'une entité et modifier son seuil de confiance
  - Vérifier que le seuil modifié est rappelé à la réouverture
- [ ] **5.5 Décocher une entité**
  - Décocher l'entité → le run correspondant disparaît de « Runs IA programmés »
- [ ] **5.6 Info modèle (bouton ℹ)**
  - Cliquer ℹ sur un modèle
  - Vérifier la boîte de dialogue avec les paramètres d'entraînement
  - Vérifier le bouton « Ouvrir le dossier »
- [ ] **5.7 Colonnes expert** (mode Expert uniquement)
  - Vérifier la colonne « Indice cible » (combo RVT)
  - Vérifier la colonne « Aire min (m²) » (spinbox)
  - Modifier les valeurs et vérifier la sauvegarde
- [ ] **5.8 Seuils expert** (mode Expert uniquement)
  - Modifier le seuil de confiance
  - Vérifier le label dynamique (« Très permissif » → « Très strict ») avec la couleur correspondante
  - Modifier le seuil IoU

---

## 6. Sauvegarde / chargement config

- [ ] **6.1 Autosave automatique**
  - Modifier n'importe quel paramètre (ex. cocher un produit)
  - Fermer puis rouvrir le plugin
  - Vérifier que le changement est conservé (`config.json` mis à jour)
- [ ] **6.2 Exporter configuration** (Sauvegarder config)
  - Cliquer « Sauvegarder config »
  - Choisir un emplacement et nom de fichier `.json`
  - Vérifier que le fichier est créé et contient les paramètres
- [ ] **6.3 Importer configuration** (Charger config)
  - Modifier les paramètres
  - Cliquer « Charger config » et sélectionner le fichier exporté
  - Vérifier que les paramètres sont restaurés
- [ ] **6.4 Reset Paramètres MNT** (mode Expert)
  - Modifier les résolutions et l'expression de filtrage
  - Cliquer « Remettre par défaut » dans la section MNT
  - Vérifier : résolution MNT = 0.5, densité = 1.0, filtre par défaut
- [ ] **6.5 Reset Paramètres RVT** (mode Expert)
  - Modifier des paramètres RVT
  - Cliquer « Remettre par défaut » dans la section RVT
  - Vérifier les valeurs par défaut (MDH : 16 directions, 35° élévation, etc.)
- [ ] **6.6 Reset Performance** (mode Expert)
  - Modifier max workers
  - Cliquer « Remettre par défaut » dans la section Performance
  - Vérifier : max workers = 4

---

## 7. Preflight (`run_preflight`)

- [ ] **7.1** Dépendances OK → preflight passe sans erreur
- [ ] **7.2** PDAL manquant → erreur affichée dans les logs (mode `ign_laz`)
- [ ] **7.3** Chemin d'entrée invalide → erreur « introuvable » dans les logs

---

## 8. Mode `ign_laz` ⭐ P0

> **Pré-requis** : Fichier polygone (shapefile) délimitant la zone d'étude.

- [ ] **8.1 Lancement avec fichier valide + MNT + LD**
  - Vérifier la boîte de confirmation (récapitulatif)
  - Vérifier la progression (StructuredLogger : bandeaux de section)
  - Vérifier les fichiers générés dans le dossier de sortie
  - **V3.5** : vérifier la barre de progression — phases 0-25 % téléchargement, 25-35 % fusion, 35-95 % produits
- [ ] **8.2 Annulation en cours** → arrêt propre (CancelToken)
- [ ] **8.3 Tous les produits activés** (y compris SLRM) → tous générés

---

## 9. Mode `local_laz` ⭐ P0

> **Pré-requis** : Dossier contenant des fichiers LAZ/LAS.

- [ ] **9.1** Dossier valide + MNT + LD → fichiers générés
  - **V3.5** : vérifier la progression — pas de phase téléchargement, échelle 0-100 % sur les produits
- [ ] **9.2** Dossier vide ou inexistant → erreur preflight

---

## 10. Mode `existing_mnt` ⭐ P0

> **Pré-requis** : Dossier contenant des MNT (GeoTIFF).
>
> **V1** : tester les 3 régimes — **standard** (~1×1 km IGN-aligné), **small** (<1 km ou non aligné), **large** (>1.05 km dans une dimension).

- [ ] **10.1 MNT valide + LD + SVF → produits RVT générés**
  - Régime standard
  - Régime small
  - Régime large
- [ ] **10.2 Avec détection activée** → inférence après les produits
  - **V3.2** : vérifier que la section « COMPUTER VISION » apparaît dans les logs
  - **V3.2** : vérifier la progression à 80 %

---

## 11. Mode `existing_rvt` ⭐ P0

> **Pré-requis** : Dossier contenant des RVT (GeoTIFF).
>
> **V1** : tester les 3 régimes (idem §10).

- [ ] **11.1** RVT valide → copie TIF, nettoyage orphelins. ⚠️ La conversion PNG+PGW n'a lieu **que si une détection est cochée** (les PNG ne servent qu'à l'inférence) : sans CV, aucun `technique/png/` ne doit apparaître, et le run se termine en ✓ (« Publication des indices n/N » dans le journal, jamais « Préparation des images »).
- [ ] **11.2 Avec détection activée** → inférence ONNX sur les JPG, shapefiles
  - Régime large : SAHI doit slicer en mémoire (pas de pré-découpage)

---

## 12. Détection IA — Exécution ⭐ P0

> **Pré-requis** :
> - Runner ONNX : `data/third_party/cv_runner_onnx/<os>/cv_runner_onnx[.exe]`
> - Modèle ONNX dans `data/models/` avec `classes.txt`

- [ ] **12.1 Runner externe trouvé**
  - Vérifier dans les logs : « Runner externe trouvé »
  - Vérifier les labels (`.txt`) dans le dossier de sortie
  - Vérifier les images annotées (si option activée)
  - **V2.1** : ouvrir un `.json` produit, vérifier la structure inchangée (`bbox_absolute` ou `polygon`, `confidence`, `class_id`)
- [ ] **12.2 Runner externe absent → fallback Python ONNX**
  - Renommer temporairement le binaire
  - Vérifier dans les logs : « fallback interne ONNX »
  - Vérifier que l'inférence fonctionne quand même
  - **V2.4** : vérifier que la délégation `runner.py → runner_inference.py` fonctionne
- [ ] **12.3 Génération shapefiles**
  - Activer « Générer des shapefiles » (mode Expert)
  - Vérifier les `.shp` (ou `.gpkg`) dans le dossier de sortie
  - Vérifier le chargement automatique dans le projet QGIS
- [ ] **12.4 Filtrage de classes**
  - Désélectionner certaines classes dans la liste
  - Lancer le pipeline
  - Vérifier que seules les classes cochées sont détectées
- [ ] **12.5 Détection désactivée** → aucune détection effectuée
- [ ] **12.6 Détection activée sans classes** → avertissement
  - Activer la détection, désélectionner toutes les classes
  - Cliquer Lancer → message d'avertissement
- [ ] **12.7 Tester un modèle bbox** (détection)
  - **V2.1** : vérifier que les bbox sont correctement géoréférencées
- [ ] **12.8 Tester un modèle segmentation** (avec polygones)
  - **V2.1** : vérifier que les polygones sont fidèles aux masques
  - **V2.1** : si modèle RF-DETR Seg avec trous, vérifier que `polygon_holes` est bien dans le `.json` et que les trous apparaissent dans le shapefile

---

## 13. Clustering ⭐ P0 (si modèle configuré)

> **Pré-requis** : Modèle avec `clustering` configuré dans `args.yaml`.

- [ ] **13.1 Zones cluster générées**
  - Vérifier les shapefiles cluster (attribut `nb_detect`)
  - Vérifier que les zones cluster sont chargées dans QGIS
  - Vérifier le style hachures croisées sur les couches cluster
  - **V2.2** : vérifier que `min_confidence`, `eps_m`, `min_cluster_size` du `args.yaml` sont bien appliqués
- [ ] **13.2 Cible dérivée « Regroupement de cratères »** (UI étape 3, sélection par entités)
  - À l'étape 3, cocher l'entité **« Regroupement de cratères »**
  - Vérifier qu'un badge **« ↳ regroupement automatique en zones »** s'affiche (et **non** une case « Regrouper en clusters »)
  - Panneau « Runs IA programmés » : **1 run** `Modèle Cratères d'obus` · `🔗 LD` · classes `cratere, zone_crateres`
  - Via « Changer ▾ », basculer sur `verdun_3_classes_1` → le run passe sur `🔗 SVF`
  - Lancer sur un RVT LD existant → GeoPackage avec polygones `zone_crateres` (zones) **ET** points/masques `cratere` (dépressions individuelles)
  - Cocher en plus « Cratères » (même modèle par défaut) → toujours **un seul run** (fusion, pas de double inférence)
  - **Entité incluse (2026-09-15)** : « Regroupement de cratères » cochée seule → la carte « Cratères » passe cochée d'elle-même avec le badge **« ↳ inclus dans « Regroupement de cratères » »**, compteur « 2 sur N sélectionnées » ; cliquer « Cratères » ne la décoche PAS (tooltip : décocher la carte du regroupement) ; décocher le regroupement → « Cratères » revient à son état d'avant
  - Réglages avancés : sur « Regroupement de cratères » le seuil est libellé **« Confiance des cratères »** (aide : le relever change les zones) ; sur « Cratères » incluse, confiance et aire sont grisées et montrent la valeur réglée sur le regroupement
  - Résultat QGIS : un seul groupe « Regroupement de cratères » (zones + couche « Cratères » avec TOUS les cratères au seuil), aucune couche « cratere » à la racine ; décocher la couche des cratères dans l'arbre suffit pour ne garder que les zones

---

## 14. Finalisation

- [ ] **14.1** VRT générés dans chaque `livrable/indices/<PRODUIT>/tif/`
  - [ ] **14.1.a Nom distinctif** : le fichier s'appelle `index_<PRODUIT>.vrt` (ex. `index_MNT.vrt`, `index_CVAT.vrt`, `index_SLO_U0_V1.vrt`) — **pas** le générique `index.vrt` — et correspond au nom de la couche dans QGIS (`index_<PRODUIT>`). Au chargement manuel d'un `.vrt` depuis l'explorateur, le nom de couche est donc immédiatement identifiable.
- [ ] **14.2 Shapefiles collectés et chargés dans QGIS**
  - Vérifier le style par confiance (couleurs par bin)
- [ ] **14.3 Zoom automatique sur l'étendue des résultats**
  - [ ] **14.3.a** Projet QGIS neuf, CRS par défaut (EPSG:4326) : à la fin du pipeline, le canvas doit se centrer sur les couches Lambert-93 chargées (transformation CRS appliquée). Log attendu : `Zoom sur l'étendue des résultats`.
  - [ ] **14.3.b** Projet QGIS configuré en EPSG:2154 : zoom direct, sans transformation, doit se centrer correctement.
  - [ ] **14.3.c** Re-run avec la **même** sortie (couches déjà présentes dans le projet) : les logs indiquent « Couche … déjà présente », et le zoom doit **quand même** se déclencher sur l'étendue cumulée.
- [ ] **14.4** Logs de fin de pipeline (`StructuredLogger.end_pipeline`)
- [ ] **14.5 CRS des sorties = EPSG:2154 (pas de « unnamed »)**
  - Après un run `local_laz`/`ign_laz` sur dalle(s) LiDAR HD : `gdalsrsinfo -o epsg <output>/livrable/indices/MNT/tif/index_MNT.vrt` → **EPSG:2154** (et non `EPSG:-1`)
  - Vérifier qu'aucun message **« Pas de transformation disponible entre unnamed et EPSG:2154 / Point outside of projection domain »** n'apparaît au chargement/zoom
  - Cas où le MNT sortait en CRS local : log attendu `CRS absent/local sur le MNT → affecté EPSG:2154` (côté pipeline) ou `CRS absent/local sur « … » → affecté EPSG:2154` (garde-fou chargement)
  - Les couches chargées s'affichent bien en Lambert-93 et le zoom se centre sur la zone (cf. §14.3)

---

## 15. Interface — logs et boutons

- [ ] **15.1 Zone de logs**
  - Vérifier le splitter redimensionnable (config en haut, logs en bas)
  - Vérifier le scroll automatique vers le bas
  - Vérifier le bouton « Nettoyer logs »
- [ ] **15.2 Barre de progression**
  - Vérifier que la barre progresse pendant l'exécution
  - Vérifier le label d'étape à côté de la barre
- [ ] **15.3 Bouton Lancer** (vert stylisé)
  - Grisé si config incomplète, vert si config valide
  - Tooltip explicatif quand désactivé
  - Boîte de confirmation avant lancement
- [ ] **15.4 Bouton Annuler**
  - Désactivé quand le pipeline ne tourne pas
  - Activé pendant l'exécution → annulation propre
- [ ] **15.5 Désactivation pendant l'exécution**
  - Vérifier que toute la zone config est grisée pendant le run
  - Vérifier que les boutons Charger / Sauvegarder sont désactivés

---

## 16. Labels dynamiques (mode Expert)

- [ ] **16.1 Label confiance**
  - 0.1 → « Très permissif » (rouge)
  - 0.3 → « Détection large » (orange)
  - 0.5 → « Équilibré » (vert)
  - 0.7 → « Sélectif » (bleu)
  - 0.9 → « Très strict » (violet)
- [ ] **16.2 Hint RAM workers**
  - 2 workers → « ≈ 4 Go RAM disponible nécessaire »
  - 4 workers → « ≈ 8 Go RAM disponible nécessaire »

---

## 17. Robustesse

- [ ] **17.1** Dossier de sortie en lecture seule → erreur appropriée
- [ ] **17.2** Fichier LAZ/MNT corrompu → erreur gérée proprement
- [ ] **17.3** Annulation pendant le téléchargement IGN → arrêt propre

---

## 18. Logs fichier

- [ ] **18.1** Fichier `pipeline_log_*.txt` créé dans `technique/journaux/` du dossier de sortie
- [ ] **18.2** Contenu du fichier cohérent avec les logs affichés dans l'UI

---

## 19. Consultation lecture-seule pendant un run ⭐ P0

- [ ] **19.1** Lancer un run ; pendant l'exécution, cliquer **étape 1** dans le rail → page Source affichée, bandeau « 🔒 Lecture seule — run en cours » visible ; chemins, boutons « Parcourir… »/« Couche / groupe QGIS » et frise de mode **inactifs** mais valeurs lisibles
- [ ] **19.2** **Étape 2** → « Réglages avancés… » fonctionne, bascule entre les onglets RVT fonctionne ; tous les spinbox/checkbox/combos grisés-inactifs ; **tous** les boutons « ↺ Défauts » des onglets et celui de la carte Tuilage inactifs ; valeurs lancées affichées
- [ ] **19.3** **Étape 3** → interrupteur, cartes d'entités, combos « Changer ▾ », case « Regrouper », case « Générer images annotées » **inactifs** ; chips de filtre morphologique + scroll **utilisables** ; cocher « Réglages avancés » révèle les seuils par entité (en lecture seule)
- [ ] **19.4** Cliquer **étape 4** dans le rail (1 clic) → retour au **RunView en direct** (pas le récap), la progression continue ; bandeau lecture-seule disparu
- [ ] **19.5** Enchaîner « Suivant » de l'étape 1 jusqu'à l'étape 4 pendant le run → autorisé ; sur l'étape 4 le bouton « ▶ Lancer le pipeline » reste **désactivé** (pas de relance)
- [ ] **19.6** Fin / annulation du run → les 3 étapes redeviennent **éditables**, bandeau disparu, autosave + validation refonctionnent, l'étape 4 réaffiche le récap
- [ ] **19.7** Mode `existing_rvt` : étape 2 « sans objet » (sections masquées) reste masquée en lecture-seule ; détection désactivée → empty-state non activable pendant le run

---

## Résumé

- **Total tests** : 60+
- **Tests passés** : ☐ / 60
- **Tests échoués** : ☐ / 60

| Champ | Valeur |
|---|---|
| Date | __________________ |
| Testeur | __________________ |
| Version QGIS | __________________ |
| Version plugin | __________________ |
| Branche / commit | __________________ |

---

## 20. Produit Couverture (QA points sol)

- [ ] **20.1 Étape 2 — carte et réglage**
  - Mode IGN/LAZ local : carte « Couverture » (Couverture des points sol) à côté de « MNT » et « Densité », même gabarit que les cartes d'indices, décochée par défaut
  - Mode MNT existant : la carte « Modèle de base » (et donc Couverture) reste masquée
  - Réglages avancés > onglet **Couverture** : « Seuil zones mal couvertes (%) » (défaut 30, bornes 5–95), persisté entre sessions
- [ ] **20.2 Run avec Couverture seule (sans Densité)**
  - La passe densité tourne quand même (sert de source au calcul)
  - `livrable/indices/COUVERTURE/tif/*.tif` créés, **pas** de dossier `livrable/indices/DENSITE/`
- [ ] **20.3 Run avec Couverture + Densité**
  - La passe densité ne tourne qu'**une** fois par dalle (vérifier le journal)
  - Les deux dossiers `livrable/indices/DENSITE/` et `livrable/indices/COUVERTURE/` existent
- [ ] **20.4 Polygones et couches QGIS**
  - `livrable/indices/COUVERTURE/zones_mal_couvertes.gpkg` créé s'il existe des zones sous le seuil
  - Couche « Zones mal couvertes (<30 %) » hachurée rouge **tout en haut** de l'arbre
  - Raster `index_COUVERTURE` en pseudo-couleur : 0 % rouge → seuil orange → 100 % transparent
- [ ] **20.5 Projet de validation**
  - Rouvrir `livrable/projet.qgs` : mêmes couches, mêmes styles (vecteur QA + raster COUVERTURE)
- [ ] **20.6 Mode MNT existant avec config résiduelle**
  - Éditer `last_ui_config.json` pour forcer `COUVERTURE: true` puis lancer en mode MNT existant
  - Warning « Produit Couverture indisponible… » dans le journal, pas d'erreur
- [ ] **20.7 Cohérence terrain**
  - Sur une zone partiellement boisée : les polygones correspondent aux masses boisées/plans d'eau (recouper visuellement avec `index_DENSITE`)

---

## 21. Sélection des dalles IGN sur la carte (mode `ign_laz`) ⭐ P0

> **Pré-requis** : `data/quadrillage_france/TA_diff_pkk_lidarhd_classe.shp` + `.qix`
> (générer le `.qix` via `python dev/build_quadrillage_index.py`). Avoir un fond de
> carte chargé dans QGIS et être zoomé sur une zone couverte par le LiDAR HD.

- [ ] **21.1 Visibilité du bouton** : « Sélectionner les dalles » visible **uniquement** en mode `ign_laz` (masqué dans les autres modes).
- [ ] **21.1 bis Fraîcheur de la grille** (2026-10-08) : en mode `ign_laz`, le bandeau du mode se termine par « Grille IGN du <jour> <mois> <année>, <N> dalles. Les dalles publiées depuis n'y sont pas encore. » — la date est celle de l'en-tête du `.dbf` livré (régénération par `build_quadrillage_from_wfs.py`), l'effectif celui du fichier (524 687 au 7 octobre 2026) ; rien de tel dans les trois autres modes.
- [ ] **21.2 Activation** (à rejouer, lot 9 du 2026-10-24) : clic → la couche « Quadrillage IGN LiDAR HD » apparaît (contour seul, intérieur transparent) dans un groupe « Quadrillage IGN » ; **l'assistant est masqué sans changer de taille** (barrette en haut à droite de QGIS, cf. § 77) ; une barre de message QGIS « Valider (0 dalle) / Tout effacer / Annuler » s'affiche.
- [ ] **21.3 Orientation + garde (U1)** : depuis une vue monde/ailleurs, le clic sur le bouton **zoome automatiquement à une échelle où la grille rend**, centré sur la zone visée (bornée à la France) ; tant que la vue est trop dézoomée (grille masquée), un clic/encadré **ne sélectionne rien** et affiche « Zoomez davantage… » ; après zoom, la sélection fonctionne. Dézoomé sur toute la France, la grille n'est pas dessinée (pas de figeage) ; en zoomant elle apparaît et reste fluide (index `.qix`).
- [ ] **21.4 Clic toggle + estimation (U2)** : cliquer une dalle → surlignée ; recliquer → désélectionnée ; le bouton affiche « Valider (N dalles ≈ X–Y Go/Mo) ».
- [ ] **21.5 Glisser-boîte (ajout)** : tracer un rectangle → toutes les dalles intersectées s'ajoutent ; rectangle **orange** ; compteur à jour.
- [ ] **21.5 bis Glisser-boîte + Ctrl (retrait)** : **Ctrl** enfoncé → rectangle **gris** ; encadrer des dalles sélectionnées → elles sont **retirées** ; compteur à jour.
- [ ] **21.5 ter Tout effacer** : le bouton « Tout effacer » remet la sélection à 0 (compteur « Valider (0 dalle) »).
- [ ] **21.6 CRS** : projet en EPSG:3857 (fond OSM/Google) → les clics tombent bien sur la dalle visée (transformation canevas→couche OK).
- [ ] **21.7 Échap / Annuler** : la sélection est abandonnée, la couche + le groupe retirés, la barre de message disparaît, l'outil-carte précédent est restauré, le champ source **inchangé**, le dialogue revient au premier plan.
- [ ] **21.8 Valider sans sélection** → message « Aucune dalle », on reste en mode sélection.
- [ ] **21.9 Valider 2–3 dalles** → `data/temp_zones/dalles_selection.txt` créé (lignes `nom_pkk,url_telech`, en-tête `#`) ; message vert « N dalle(s) enregistrée(s) » ; le champ source pointe ce fichier (bordure « ok ») ; couche retirée ; barre de message disparue ; dialogue ramené au premier plan.
- [ ] **21.9 bis Grosse sélection (U2)** : sélectionner > 50 dalles puis Valider → boîte de confirmation « Téléchargement volumineux… » ; « Non » garde la sélection ; « Oui » écrit le fichier.
- [ ] **21.10 Bout-en-bout** : renseigner le dossier de sortie puis lancer → le téléchargement démarre **directement** (pas d'étape « résolution des dalles » : `IgnDownloadStrategy` voit un `.txt`).
- [ ] **21.11 Réutilisation** : relancer la sélection sans fermer → pas de double-chargement de la couche.
- [ ] **21.12 Lecture seule pendant un run** : lancer un run, revenir à l'étape 1 → bouton désactivé ; si une sélection était active au lancement, elle est refermée proprement.
- [ ] **21.13 Fermeture / rechargement pendant la sélection** : fermer le dialogue (croix) ou recharger le plugin pendant une sélection active → pas de crash, pas d'outil-carte ni de couche orphelins.
- [ ] **21.14 Quadrillage absent** : renommer le `.shp` → clic sur le bouton affiche un message clair, l'outil ne s'active pas.
- [ ] **21.15 Persistance de la liste (reprise après interruption)** : lancer un run `ign_laz` à partir d'une **sélection sur carte**. Dès le début du téléchargement, `<output_dir>/dalles_urls.txt` est créé (lignes `nom,url`, en-tête `#`) et le journal indique « Liste des dalles enregistrée: dalles_urls.txt ». **Interrompre** le run après quelques dalles → le fichier est toujours présent et complet (toutes les dalles sélectionnées, pas seulement celles téléchargées).
- [ ] **21.16 Reprise** : relancer en mode `ign_laz` avec ce `dalles_urls.txt` comme source et le **même** `output_dir` → les dalles déjà présentes dans `technique/sources/dalles/` sont **sautées** (« déjà présente (vérifiée) » au 2ᵉ lancement), seules les manquantes sont récupérées.

> **Consolidation affichage (anti-« grille absente, réparée par redémarrage »)** — ⭐ P0

- [ ] **21.17 Rendu fiable à l'activation (régression bug principal)** : zoomé sur une ville (échelle ≤ 1:1 500 000), cliquer « Sélectionner les dalles » → le quadrillage orange **apparaît immédiatement** (pas besoin de déplacer/zoomer). Répéter activer → Annuler **5 fois de suite** → la grille s'affiche **à chaque fois** (plus d'intermittence). Le journal Python QGIS montre `Quadrillage : chargement frais …` ou `… → reuse/readd`.
- [ ] **21.18 Réutilisation avec nœud retiré de l'arbre** : pendant une sélection active, supprimer **manuellement** la couche « Quadrillage IGN LiDAR HD » depuis le panneau Couches, puis relancer la sélection → la grille **réapparaît** (ré-ajoutée au groupe, journal `… in_tree=False → readd`), pas de couche orpheline invisible.
- [ ] **21.19 Recadrage métropole (remplace l'ancien U1)** : depuis une vue trop dézoomée (monde / hors France), cliquer le bouton → la vue **se recadre sur la France métropolitaine** (Brest→Strasbourg, Lille→Perpignan). À cette échelle la grille reste masquée (le bandeau 21.20 invite à zoomer). **Si la vue est déjà zoomée** sur une zone (grille visible), cliquer le bouton **ne change pas la vue** (on ne perturbe pas une vue de travail).
- [ ] **21.20 Bandeau persistant + suivi d'échelle** : trop dézoomé → un bandeau **persistant** « Zoomez pour afficher les dalles — échelle 1:N (requise ≤ 1:1 500 000) » reste affiché et **le N se met à jour** en zoomant ; il **disparaît** dès que la grille devient visible ; il **réapparaît** en dézoomant à nouveau ; il est **absent** après Annuler/Valider (pas de signal `scaleChanged` fuité — vérifier qu'aucun bandeau ne ré-apparaît en zoomant après la fin de la sélection).
- [ ] **21.21 Compte juste** (2026-11-10) : valider 25 dalles → message vert « 25 dalle(s) enregistrée(s) » et, sous le champ, « 25 dalles choisies sur la carte » (l'en-tête `#` du fichier n'est plus comptée : c'était « 26 ») ; fermer et rouvrir l'assistant → même nombre.
- [ ] **21.22 Seconde validation** (2026-11-10) : valider 5 dalles, puis « Choisir sur la carte », compléter à 25, Valider → le libellé passe à « 25 dalles choisies sur la carte » (il restait figé sur le premier nombre, le chemin du champ ne changeant pas).
- [ ] **21.23 Reprise de la sélection** (2026-11-10) : le champ pointant `dalles_selection.txt` (25 dalles), cliquer « Choisir sur la carte » → les 25 dalles sont surlignées d'emblée et le bouton dit « Valider (25 dalles ≈ …) » ; en retirer une (clic) → 24 ; « Tout effacer » → 0. Sélectionner des dalles avec l'outil de sélection natif de QGIS pendant que la barre est affichée → le compteur suit aussi. Après Valider ou Annuler, sélectionner dans une autre couche ne déclenche rien (signal déconnecté).
- [ ] **21.21 Échec d'enregistrement (robustesse ré-entrée)** : rendre `data/temp_zones` non inscriptible (ou la verrouiller), sélectionner des dalles puis Valider → message « Échec de l'enregistrement », la **sélection est conservée**, « Annuler » fonctionne, et **après**, « Sélectionner les dalles » est de nouveau **cliquable** (le bouton ne reste jamais grisé bloqué).
- [ ] **21.22 Auto-réparation d'état périmé** : changer l'outil-carte QGIS (p. ex. « Identifier les entités ») **pendant** une sélection active, puis recliquer « Sélectionner les dalles » → l'état périmé est nettoyé (journal `… état périmé … → nettoyage`) puis la sélection se ré-active proprement, **sans double barre de message**.

---

## 22. Re-run dans le même dossier de sortie (ajout de dalle, VRT régénéré) ⭐ P0

> **Contexte** : un re-run dans le **même** `output_dir` régénérait bien les `index_<PRODUIT>.vrt`
> sur disque, mais comme les couches du run précédent restaient chargées, QGIS
> réécrivait sa version périmée par-dessus → les dalles ajoutées étaient invisibles.
> Parade : purge des couches du dossier au **lancement** du run (thread principal,
> avant la régénération) + relecture défensive d'une couche réutilisée.

- [ ] **22.1 Premier run** : lancer un run `ign_laz`/`local_laz` sur ≥ 2 dalles contiguës dans un `output_dir` neuf → couches `index_*` chargées, mosaïque complète. **Ne pas fermer QGIS.**
- [ ] **22.2 Re-run avec dalle ajoutée** : relancer dans **le même** `output_dir` en ajoutant 1 dalle (distante de préférence). Au lancement, le journal indique « N couche(s) périmée(s) … retirée(s) avant régénération ». À la fin, les couches `index_*` affichent **toutes** les dalles (ancienne(s) + nouvelle).
- [ ] **22.3 Vérif disque** : dans `livrable/indices/<PRODUIT>/tif/index_<PRODUIT>.vrt`, le nombre de `<SourceFilename>` = nombre de TIF présents (toutes dalles incluses), et chaque source pointe un TIF présent. ⚠️ Ni un bloc `STATISTICS_*` ni une balise `<OverviewList>` ne signalent une réécriture périmée : les premiers sont écrits en fin de run par la création des couches de `livrable/projet.qgs`, la seconde est dérivée par `gdalbuildvrt` (GDAL ≥ 3.11) des pyramides `.ovr` — seul le compte des sources discrimine (recette 0.14.0).
- [ ] **22.4 Persistance** : sauvegarder le projet QGIS puis le rouvrir → toujours toutes les dalles visibles.
- [ ] **22.5 Dossier différent (non-régression)** : relancer dans un `output_dir` **différent** → aucune couche du premier run n'est retirée ; fonds de carte, polygone d'emprise (étape 1) et couche quadrillage restent **intacts** (jamais purgés).
- [ ] **22.6 Détections** : si des détections existent, le re-run rafraîchit aussi les couches `livrable/detections/<entité>/*.gpkg` (pas de doublon, données à jour).

## 23. Brique enclos (entité dérivée « Enclos ») ⭐ P0

> **Contexte** : première brique de synthèse non-DBSCAN (`type: enclosure` dans
> `args.yaml:clustering` du modèle formes linéaires). Fermeture vectorielle des
> détections `parcellaire` (talus_fosse retiré après test Bretagne : ne créait
> que des faux positifs — dilatation T/2 + ré-extension des
> trous) puis scoring : `closure_ratio`, `isolement`, `rectangularite`,
> `compacite`, `elongation`, `forme`, `nb_sources`, `enclos_id`. Publication =
> seuils durs aire/élongation/fermeture uniquement, l'archéologue trie par
> attributs.

- [ ] **23.1 Entité cochable** : étape 3, groupe « zone » → carte « Enclos » avec badge « ↳ regroupement automatique en zones » (pas de case « Regrouper en clusters »). En réglages avancés, la boîte de paramètres montre : Pontage des interruptions (m), Surface min/max (m²), Fermeture min, Élongation max — et **pas** les paramètres DBSCAN (Distance max, Densité…).
- [ ] **23.2 Run sur zone de validation** : cocher « Enclos » seul et lancer sur une zone à enclos connus. Le journal montre `Synthèse: 1 règle(s) à traiter` puis `Enclosure [1/1]: … T=10m` et `… enclos 'enclos' publiés`.
- [ ] **23.3 Sorties QGIS** : groupe « Enclos » avec couche `Enclos` (polygones des cours intérieures) + couche `Linéaments sources` (fragments, avec `enclos_id` rempli pour les contributeurs). Couleur stable, distincte des autres entités.
- [ ] **23.4 Attributs** : table de la couche Enclos → colonnes `surface_m2`, `closure_ratio` (≥ 0,6), `isolement`, `rectangularite`, `compacite`, `elongation`, `forme` (quadrangulaire/curviligne/irregulier), `nb_sources`, `enclos_id`, `confidence` (moyenne des fragments). Filtrer `"isolement" < 0.2` doit écarter les mailles de parcellaire mitoyennes.
- [ ] **23.5 Petits enclos préservés** : un enclos < 500 m² (seuil global du modèle) reste présent dans le GPKG — l'exemption du filtre d'aire fonctionne (journal : « couche synthétique 'Enclos' épargnée »).
- [ ] **23.6 Itération sans réinférence** : relancer le même run en changeant seulement « Pontage des interruptions » (ex. 10 → 16 m) → le journal indique la réutilisation du cache (`détections en cache`), pas de nouvelle inférence, et le nombre d'enclos change de façon plausible (plus de trous pontés).
- [ ] **23.7 Enclos emboîtés** : sur un double enclos connu (ou fixture), les deux circuits sortent comme deux polygones distincts (pas de fusion/suppression).
- [ ] **23.8 Non-régression regroupement cratères** : un run « Regroupement de cratères » (DBSCAN) donne le même résultat qu'avant (mêmes zones, mêmes paramètres éditables, libellés désormais « Nb min de détections »).

## 24. Brique axe linéaire (entité dérivée « Axes linéaires ») ⭐ P0

> **Contexte** : troisième brique de synthèse (`type: alignment`). Détecte les
> bandes directionnelles à brins multiples — le signal « spaghettis alignés »
> d'une voie ancienne : plusieurs lignes parallèles de détections parcellaires
> co-orientées (fossés bordiers, agger, tronçons décalés) dans un couloir
> ≤ 40 m, continu sur ≥ 500 m. Zone de référence : la voie romaine repérée
> par le collègue archéologue.

- [ ] **24.1 Entité cochable** : étape 3, groupe « zone » → carte « Axes linéaires » avec badge « regroupement automatique ». En réglages avancés : Largeur max de la bande (m), Tolérance d'orientation (°), Longueur min (m), Interruption max (m), Couverture min, Nb min de fragments — et pas les paramètres enclos/DBSCAN.
- [ ] **24.2 Run sur la zone de référence** : cocher « Axes linéaires » et lancer sur la zone de la voie romaine connue. Journal : `Synthèse: … règle(s)` puis `Alignment [1/1]: … bande=40.0m` et `… axe(s) 'axe_lineaire' publiés`. **La voie connue doit sortir comme UN axe** (pas 3–4 axes parallèles concurrents).
- [ ] **24.3 Sorties QGIS** : groupe « Axes linéaires » avec couche corridor (rectangles orientés) + couche « Fragments sources » (`axe_id` rempli pour les contributeurs).
- [ ] **24.4 Attributs sur la voie connue** : `longueur_m` ≥ 500, `azimut_deg` cohérent avec le tracé, `nb_brins` ≥ 2 attendu (fossés + agger), `couverture` ≥ 0,25, `parallelisme` faible (≈ 0–1), `discordance_deg` élevée si la voie traverse le parcellaire local.
- [ ] **24.5 Anti-faux-positifs** : sur une zone à parcellaire coaxial dense, les corridors sortent avec `parallelisme` ≥ 2 et/ou `connecteurs_perp` élevés → filtrables par expression QGIS.
- [ ] **24.6 Itération sans réinférence** : relancer en passant Longueur min de 500 → 300 m ou la bande de 40 → 60 m → cache réutilisé, nombre d'axes change de façon plausible.
- [ ] **24.7 Cohabitation des briques** : cocher « Enclos » + « Axes linéaires » ensemble → un seul run du modèle, les deux groupes de couches sortent, aucun conflit (les fragments parcellaire portent enclos_id ET axe_id le cas échéant).

---

## 25. Zone d'étude = groupe de couches QGIS (mode `ign_laz`) ⭐ P0

> **Contexte** : le bouton « Couche / groupe QGIS » accepte aussi un **groupe** du
> panneau Couches. Les couches du groupe sont empaquetées dans un seul
> `data/temp_zones/zone_<groupe>.gpkg` multi-couches, et
> `resolve_tiles_from_polygon` unionne **toutes** les couches du fichier en
> reprojetant **chacune** depuis son propre CRS.

- [ ] **25.1 Listing** : créer dans le panneau Couches un groupe « Zones » avec 2 couches vecteur (p. ex. un polygone en EPSG:2154 et des points en EPSG:4326). Mode `ign_laz` → « Couche / groupe QGIS » → la liste affiche `📁 Zones  (2 couches)` **en tête**, puis les couches individuelles.
- [ ] **25.2 Sélection du groupe** : choisir `📁 Zones` → le champ source pointe `data/temp_zones/zone_Zones.gpkg` (bordure « ok ») ; le fichier contient bien **2 couches** (vérifier dans le navigateur QGIS).
- [ ] **25.3 Union + CRS mixtes** : lancer → le journal indique « 2 couches dans le fichier — union de toutes les entités » puis « Reprojection de « … » vers Lambert 93 » pour la couche en 4326. Le nombre de dalles = **union** des dalles des deux zones (ni l'une seule, ni des dalles aberrantes hors zone).
- [ ] **25.4 Re-sélection (pas d'empilement)** : retirer une couche du groupe, re-sélectionner le groupe → le `.gpkg` est **remplacé** (1 seule couche dedans, pas 3).
- [ ] **25.5 Fichier verrouillé** : charger `zone_Zones.gpkg` dans QGIS puis re-sélectionner le groupe → message « Fichier verrouillé » explicite (pas de trace Python), le champ source reste inchangé.
- [ ] **25.6 Groupe imbriqué** : mettre le groupe « Zones » dans un groupe parent « Terrain » → les **deux** apparaissent dans la liste ; choisir « Terrain » donne les mêmes couches (descendants inclus).
- [ ] **25.7 Non-régression couche seule** : choisir une couche **fichier** (shp/gpkg) → le champ pointe directement le fichier d'origine (**pas** de copie dans `temp_zones`). Choisir une couche **mémoire/temporaire** → export en `zone_<nom>.gpkg` et le run aboutit.
- [ ] **25.8 Groupe sans vecteur** : un groupe ne contenant que des rasters n'apparaît **pas** dans la liste.

## 26. Halo inter-dalles : détections non coupées aux frontières (mode `ign_laz`) ⭐ P0

> **Contexte** : l'inférence CV tourne sur les TIF **non rognés** d'`technique/intermediaires/`
> (dalle + marge `tile_overlap`). Un objet à cheval sur la frontière entre deux
> dalles du run doit sortir **entier et une seule fois** dans le `.gpkg` ; le halo
> extérieur au périmètre (NoData) ne doit produire aucune détection.

- [ ] **26.1 Source non rognée** : run `ign_laz` ≥ 2 dalles adjacentes + CV active → le journal montre `Conversion TIF->PNG : LHD_FXX_…_PTS_C_LAMB93_IGN69_<RVT>….tif -> …` (nom **source non rogné**, pas le nom `…_A_LAMB93`).
- [ ] **26.2 PNG à marge** : dans `technique/png/<RVT…>/` (arborescence v3), les PNG débordent de la dalle de 20 % (200 m @ 0,5 m) vers chaque voisine présente — ~2800×2800 px pour une dalle entourée, 2401×2001 px pour deux dalles côte à côte — et s'alignent sur le VRT quand on les charge via leur `.pgw`.
- [ ] **26.3 Objet à cheval** : une structure traversant la frontière entre deux dalles ressort **continue** (pas de coupure rectiligne à x/y multiple de 1000 m) et **sans doublon** superposé dans la bande de recouvrement.
- [ ] **26.4 Pas de bruit hors périmètre** : aucune détection au-delà de l'union des dalles commandées (halo extérieur clippé).
- [ ] **26.5 Cache invalidé** : relancer dans un `output_dir` d'un run antérieur → journal `cache(s) de détection plus ancien(s) que leur PNG — purgé(s), ré-inférence` au premier passage ; résultats stables au second.
- [ ] **26.6 VRT intact** : `livrable/indices/<X>/tif/` ne contient que des TIF 1 km rognés ; le VRT `index_<X>` s'affiche sans recouvrements ni doublons.
- [ ] **26.7 Autres modes** : un run `existing_rvt` / `existing_mnt` fabrique son halo depuis les dalles voisines — voir §29.

## 27. Comparaison A/B : deux modèles pour une même entité ⭐ P0

> **Contexte** : le menu « Changer ▾ » d'une carte d'entité (étape 3) est à cases
> non exclusives — cocher 2 modèles lance un run **par modèle**, avec des sorties
> **qualifiées par modèle** (dossiers `livrable/detections/<slug>--<modèle>/`, couches
> `<classe> — <modèle>`, groupe QGIS commun « <Entité> (comparaison) »).

- [ ] **27.1 Menu multi-coche** : étape 3, cocher « Parcellaire », menu « Changer ▾ » → cocher les DEUX modèles → la carte affiche « 2 modèles (comparaison) » (tooltip : les deux noms) ; le récap montre 2 runs, chacun avec la pastille « Parcellaire — <modèle> ».
- [ ] **27.2 Dossiers séparés** : après le run, `livrable/detections/` contient `parcellaire--<modele_A>/` **et** `parcellaire--<modele_B>/`, chacun avec son `.gpkg` propre ; aucun dossier `parcellaire/` nu ; nombre d'entités différent entre les deux (modèles différents).
- [ ] **27.3 Groupe QGIS** : l'arbre de couches (live **et** `detections_validation.qgs`) montre un groupe « Parcellaire (comparaison) » contenant les 2 couches `parcellaire — <modèle>`, de **couleurs différentes**.
- [ ] **27.4 model_name** : ouvrir la table d'attributs de chaque couche → `model_name` = le modèle de SA variante (pas le même sur les deux).
- [ ] **27.5 Symbologie par variante** : avec des seuils par défaut différents entre les deux modèles, chaque couche affiche toutes ses tranches `conf_bin` (aucune tranche basse invisible).
- [ ] **27.6 Retour au mono-modèle** : décocher l'un des deux dans le menu → la carte réaffiche un seul nom ; re-run → sorties dans `livrable/detections/parcellaire/` (non qualifié), comme avant.
- [ ] **27.7 Persistance** : fermer/rouvrir l'assistant → la sélection 2 modèles est restaurée (`last_ui_config.json` : `entity_model_overrides` en liste).
- [ ] **27.8 Non-régression** : une entité à un seul modèle coché (ex. Enclos) garde slug/dossier/couches/groupes identiques à avant.

## 28. Préflight RVT réel + invalidation du cache paramètres ⭐ P0

> **Contexte** (bugs SRA HDF 2026-08-31) : (a) le préflight supposait les algos
> `rvt:*` disponibles (« expected available in QGIS ») — avec un rvt-qgis
> absent/trop vieux (non chargé par QGIS 4), le run mourait au premier
> `processing.run("rvt:...")` avec un « Algorithm not found » opaque ; (b) un
> re-run dans le même `output_dir` après changement de résolution MNT/densité
> réutilisait silencieusement les TIF du run 1 (« Terminé en 0.0s »). Parades :
> vérification réelle du registre Processing (bloquante) ; sidecar
> `technique/intermediaires/run_params.json` + purge du seul cache `technique/intermediaires/` ;
> **publication par fraîcheur** dans `results.py` (un intermédiaire recalculé,
> plus récent, écrase le TIF final de même nom — `livrable/indices/` n'est jamais
> supprimé, c'est le livrable accumulé multi-zones, cf. §22).

- [ ] **28.1 Préflight rvt-qgis absent** *(révisé 0.15.0 : ne vaut plus qu'avec `ARCHEO_INDICES_MOTEUR=processing` ; sinon voir § 53)* : désactiver (décocher) le plugin « Relief Visualization Toolbox » dans le gestionnaire d'extensions, cocher un indice RVT (ex. LD) à l'étape 2 → le panneau « État du système » de l'étape 4 affiche un ✗ **critique** « Algorithmes RVT (Processing) » mentionnant l'installation/mise à jour via Extensions ; **▶ Lancer** refuse de démarrer le pipeline (préflight KO **avant** tout téléchargement).
- [ ] **28.2 Préflight rvt-qgis présent** *(révisé 0.15.0, même condition)* : réactiver rvt-qgis, redémarrer QGIS → le même check passe au ✓ (« N algorithme(s) rvt:* disponibles ») et le run démarre normalement.
- [ ] **28.3 Re-run, paramètre changé** : run 1 `ign_laz` (1 dalle suffit) avec résolution MNT 0,5 m ; puis étape 2 → résolution MNT 2 m et re-run dans le **même** `output_dir` → la **fenêtre du wizard** affiche « ⚠️ Paramètres de traitement modifiés → cache des intermédiaires invalidé » ; la dalle est **réellement recalculée** (durée non nulle, pas de « Terminé en 0.0s »), le fichier de log montre « TIF publié » et le TIF de `livrable/indices/MNT/tif/` a la nouvelle résolution (propriétés de la couche : taille de pixel 2 m — le fichier existant a bien été **écrasé**). Si la CV est active : le PNG d'inférence est régénéré (« PNG plus ancien que sa source, régénération ») et l'inférence re-tourne (pas de « déjà traité »).
- [ ] **28.4 Re-run, paramètres identiques (reprise)** : relancer une 3e fois **sans rien changer** → pas de purge, reprise rapide sur le cache — dans le **fichier de log** (`*.txt`, canal technique, pas la fenêtre), chercher « (cache intermédiaire) » : une ligne par produit (« MNT réutilisé… », « Densité réutilisée… », « LD réutilisé… », « LAZ fusionné réutilisé… » — accord au féminin pour Densité/COUVERTURE), pas de « TIF publié », « PNG déjà présent » si PNG activés, et **aucune** ré-inférence CV (cache de détections conservé) — le comportement §22 (ajout de dalle) reste intact.
- [ ] **28.5 Bornes de la purge** : après 28.3, vérifier que `technique/sources/dalles/*.laz` (pas de re-téléchargement) et `livrable/detections/` (si présents) n'ont **pas** été supprimés ; `technique/intermediaires/run_params.json` existe et reflète les derniers paramètres.
- [ ] **28.6 Multi-zones (livrables préservés)** : run 1 zone A (dalle A) à 0,5 m, puis run 2 zone B (dalle B, autre liste) à 2 m dans le **même** `output_dir` → après le run 2, `livrable/indices/MNT/tif/` contient **encore** le TIF de la dalle A (à 0,5 m, non recalculée — anciens paramètres, c'est documenté) **et** celui de la dalle B (2 m) ; le VRT `index_MNT.vrt` mosaïque les deux. Aucun livrable détruit.
- [ ] **28.7 Purge verrouillée (Windows)** : après un run, charger dans QGIS un TIF de `technique/intermediaires/` (cf. §26), changer la résolution MNT et relancer → le run s'arrête avec un message actionnable « … est verrouillé — fermez les couches QGIS chargées depuis ce dossier… » (pas de traceback WinError brut) ; retirer la couche et relancer → la purge passe.
- [ ] **28.8 Extension de zone (halo re-fusionné)** : run 1 sur la dalle A seule (CV active), puis run 2 même `output_dir`, mêmes paramètres, sélection élargie {A, B} (B contiguë) → le fichier de log montre « Jeu de voisins modifié → re-fusion : A…_merged.laz » ; A est **recalculée** (MNT/RVT/PNG régénérés, ré-inférence de A) — sa marge vers B est désormais de la vraie donnée ; aucune détection « fantôme » de A (bruit de l'ancienne marge fabriquée) n'apparaît dans la cellule de B ; `technique/intermediaires/A…_merged.inputs.json` liste le voisin. Run 3 identique → « LAZ fusionné réutilisé » (pas de re-fusion).

## 30. Fiabilité affichée : catégories par classe (légende, infobulles, étape 3) ⭐ P0

Recette de référence : zone test de Fénétrange (mode `existing_mnt` ou `ign_laz`), entité
« Grandes dépressions » (modèle `depressions_grandes_seg_ld_v1`, seuil 0,29) et une entité
ponctuelle (charbonnières / fours) pour vérifier les coupures par classe.

- [ ] Étape 3, « Réglages avancés » coché : sous la case « Confiance » de l'entité, le mini-profil des
      scores (§39.8) remplace l'ancienne ligne « Fiabilité affichée — douteux dès … ». Relever le seuil à
      0,50 → la ligne orange du seuil suit et les niveaux sous le seuil passent en « écartées ».
- [ ] « Voir les détails du modèle » : section FIABILITÉ DES DÉTECTIONS, une ligne par catégorie
      « score ≥ 0.65 : ≥ 85 % de vrais objets sur le banc (mesuré : 95 % sur 1 045 détections) », et la
      provenance. Charbonnières / fours : deux jeux de lignes, un par classe.
- [ ] Journal du run : une ligne « Computer Vision: fiabilité <classe> : douteux dès … » par classe.
- [ ] Sortie : `livrable/detections/<slug>/fiabilite.json` à côté du GeoPackage ; la table attributaire porte
      `fiabilité` (Douteux / Possible / Probable / Très probable) et `fiabilité mesurée au banc (%)`
      (NULL pour une catégorie sous 30 détections au banc, ex. enclos FR).
- [ ] Légende (chargement live ET `detections_validation.qgs` rouvert) : quatre entrées, de « Très
      probable · ≥ 85 % de vrais » à « Douteux · < 35 % de vrais », contour SANS remplissage (le relief
      reste lisible à l'intérieur) dans la COULEUR de l'entité déclinée en luminosité : très probable
      le plus sombre, douteux le plus clair — le même dégradé que les anciennes tranches. Une entité
      garde sa couleur d'un run à l'autre ; deux entités superposées restent distinguables par leur teinte.
- [ ] Panneau des couches : survoler la couche → infobulle avec le résumé (une ligne par catégorie avec
      la valeur mesurée) ; Propriétés › Métadonnées › Résumé porte le même texte.
- [ ] Vue › Afficher les infobulles, survoler une détection : « <classe> — fiabilité Probable / Sur le banc,
      71 % des détections de cette tranche étaient de vrais objets (garantie ≥ 60 %) / Score brut 0,52 ·
      <modèle> ».
- [ ] Linéaires (parcellaire) : trois catégories seulement, « Possible » dès 0,26, « Probable » dès 0,30,
      « Très probable » dès 0,50 — aucune « Douteux » (calibrage au critère couverture sur Haye + Blois) ;
      les bonnes détections de Fénétrange doivent tomber en probable / très probable.
- [ ] Modèle SANS bloc `fiabilite` (cratères Verdun) : légende historique par tranches de score, aucun
      champ `fiabilite`, aucune erreur dans le journal.
- [ ] Entité dérivée (regroupement) : la couche des zones garde son style hachuré ; seules les détections
      individuelles portent la fiabilité.

## 29. Halo inter-dalles fabriqué depuis les voisins (modes `existing_rvt` / `existing_mnt`) ⭐ P0

> **Contexte** : sans `technique/intermediaires/`, l'inférence découpe **dalle + 50 m** dans la
> mosaïque des dalles fournies (`technique/intermediaires/halo/<indice>/`). Un objet à cheval sur
> deux dalles du run doit sortir **entier et une seule fois** ; la bande noire du halo
> extérieur au périmètre ne doit produire aucune détection.

- [ ] **29.1 Halo fabriqué** : run `existing_rvt` sur ≥ 2 dalles 1 km adjacentes + CV → journal `Halo inter-dalles depuis les voisins (marge 50 m) : N fabriqué(s), 0 réutilisé(s), K dalle(s) sans voisin` ; `technique/intermediaires/halo/RVT/` contient un `.tif` + `.inputs.json` par dalle ayant un voisin.
- [ ] **29.2 PNG à marge** : `technique/png/RVT/*.png` (arborescence v3) font 2200×2200 px (dalles 2000 px @ 0,5 m) et s'alignent sur les TIF via leur `.pgw` (origine décalée de 50 m).
- [ ] **29.3 Objet à cheval** : Fénétrange (`tif_test`, 43 dalles LD), dépression GT `train:12785` (48.838776, 6.920619) à cheval sur y = 6 867 000 → **un seul** polygone entier (IoU ≥ 0,7 avec le masque SAM), plus de coupure rectiligne à y = 6 867 000 ; charbonnière à 48.883707, 6.922291 → boîte non tronquée à y = 6 872 000.
- [ ] **29.4 Pas de bruit hors périmètre** : aucune détection au-delà de l'union des dalles ; pas de polygones le long des bords extérieurs.
- [ ] **29.5 Reprise** : relancer dans le même `output_dir` → `N réutilisé(s)`, PNG non régénérés, cache CV conservé (pas de ré-inférence). Ajouter une dalle voisine → seuls les halos des dalles touchées sont re-fabriqués et ré-inférés.
- [ ] **29.6 Dalle seule / raster large** : 1 seule dalle ou raster > 1 km → pas de ligne « Halo inter-dalles », comportement historique.
- [ ] **29.7 `existing_mnt`** (révisé par l'audit Fable du 2026-11-02, P2) : sur un lot de dalles 1 km jointives, les indices sont calculés sur « dalle + 50 m » découpés dans les MNT voisins (`technique/intermediaires/MNT_EXT_<x>_<y>_MNT.tif` 1 100 × 1 100 px à 1 m, 1 050 × 1 050 px pour une dalle de coin, sidecar `MNT_EXT_<x>_<y>_MNT.inputs.json`), le journal dit « Marge inter-dalles : N dalles étendues de 50 m depuis leurs voisines ; K dalles de 1 km sans voisine ; M MNT traités seuls (hors grille du km ou plus grands qu'une dalle) » (parties nulles omises, « aucune dalle de 1 km sur la grille » pour un lot de fenêtres seules — révisé le 2026-11-02, point 33) ; une fenêtre d'environ 1 km dont un bord s'écarte de plus d'un demi-pixel de la grille du km (gb_sct `mnt_canmore_41004.tif`, 1 010 m décalée de 18-26 m) est « hors grille », traitée seule et publiée à son emprise entière, sans bande NoData (point 32) ; la détection lit ces indices non rognés : la ligne « Halo inter-dalles depuis les voisins … » n'apparaît plus (`NeighborHalo` : 0 fabriqué). Un lot en L (trois dalles, la diagonale manquante) : les trois dalles sont étendues, aucune ligne « Marge inter-dalles impossible … source(s) sautée(s) » (corrigé le 2026-11-02). Relance à l'identique : rien n'est recalculé. Une voisine remplacée : la dalle et ses indices sont recalculés.
- [ ] **29.8 Règle du centroïde** : journal `Halo inter-dalles : N détection(s) centrée(s) hors de la cellule de leur image écartée(s)` à la conversion ; aucune détection dont un bord tombe à ± 50 m d'une ligne de dalle (bord du halo) et aucun doublon superposé dans la bande de recouvrement — y compris en `ign_laz` (§26.3).

## 31. Fiche d'une structure détectable (étape 3) ⭐ P0

> **Contexte** : chaque classe porte un bloc `classes[].fiche` dans son `model_card.yaml`
> (résumé, signature, hors-cible, contexte d'usage, vignettes, provenance des données
> d'entraînement). Le bloc est **optionnel** : une classe sans bloc doit rester utilisable,
> avec une fiche dégradée et un cadre d'attente à la place de l'image. Les 8 classes
> installées ont leur bloc depuis le 2026-09-10.

- [ ] **31.1 Vignette sur la carte** : étape 3, chaque entité couverte affiche une vignette 44 px à gauche de son libellé ; les libellés restent alignés d'une carte à l'autre. Une entité sans modèle (Cratères, Tranchées, Abris) n'affiche ni vignette utile ni bouton « Fiche ».
- [ ] **31.2 Hauteur inchangée** : cocher / décocher une entité, activer les réglages avancés → la hauteur des cartes ne bouge pas (le gabarit verrouillé est préservé malgré la colonne de vignette).
- [ ] **31.3 Ouverture** (révisé 2026-10-08) : seul le lien « Fiche » ouvre le dialogue, sans cocher l'entité. Un clic **n'importe où** sur une carte décochée la coche, vide du bas compris ; sur une carte cochée, un clic sur la vignette, le titre, la description, la ligne du modèle ou le vide sous les réglages la décoche, mais un clic dans la bande des réglages (case ou badge de regroupement, ligne Confiance, aide de fiabilité, figure du profil, paramètres de regroupement) ne change **pas** la sélection.
- [ ] **31.4 Contenu** : titre = libellé de classe, nom technique en monospace ; aperçu avec bascule « Relief seul » / « Vérité terrain » et, à côté, « Reconnaître », « Dans quelle optique l'utiliser », « Ne détecte pas » ; puis **dans cet ordre** (2026-10-08) : « Ce que le modèle a appris » (corpus et annotation en puces quand le model_card les écrit en liste, zones nommées avec tuiles et objets, répartition train/valid/test, total), « Fiabilité mesurée au banc » d'un seul tenant (texte, sous-titre « Profil des scores à l'évaluation » avec la figure, « Tester un seuil », sous-titre « Par zone d'évaluation »), « Limites connues du modèle », et en fin « Contexte technique » (indice RVT, résolution, « Seuil de confiance déployé », modèle, statut) avec le lien « Fiche du modèle ».
- [ ] **31.4bis Lieu seul** : sous la vignette n'apparaît que le lieu (`vignettes[].zone`, ex. « Alès, garrigues nord-est (30) »), jamais la légende.
- [ ] **31.5 Vérité terrain** : le bouton « Vérité terrain » est actif quand la vignette a un cadre annoté et affiche bien l'annotation (contours ou boîtes jaunes) ; il est grisé sinon.
- [ ] **31.6 Plusieurs cadres** : sur `enclos` (2 vignettes), les flèches ‹ › et le compteur « 1 / 2 » apparaissent et font défiler ; sur une classe à une seule vignette ils sont absents.
- [ ] **31.7 Comparaison A/B** : une entité confiée à deux modèles ouvre une fiche par modèle, sélectionnables dans la liste de gauche (la liste est cachée quand il n'y en a qu'une).
- [ ] **31.8 Dégradé** : renommer temporairement `data/models/<modèle>/vignettes/` → la fiche s'ouvre quand même, cadre d'attente « Vignette introuvable », aucun plantage ; la carte affiche le cadre pointillé ocre.
- [ ] **31.9 Chiffres justes** : les effectifs affichés (par zone et par split) correspondent au `corpus_manifest.yaml` du corpus concerné.
- [ ] **31.10 Qt6** : rejouer 31.3 à 31.6 sous QGIS 4 (Qt6) — aucun `AttributeError` d'énuméré dans le journal Python.
- [ ] **31.11 Cadrage de l'icône** : la vignette 44 px montre la fenêtre définie par `vignettes[].cadrage` (zoom sur la structure), pas la dalle entière — comparer avec le grand aperçu de la fiche, qui lui reste plein cadre. Retirer le `cadrage` d'une classe → l'icône reprend l'image complète, sans erreur.

---

## 32. Paramètres du modèle de base : un onglet par produit (étape 2) ⭐ P0

- [ ] **32.1 Plus de doublon** : la carte « Modèle de base » n'affiche plus de champ « Résolution MNT » — seulement les cartes MNT / Densité / Couverture et le rappel « Réglages avancés… ».
- [ ] **32.2 Un onglet par produit** : « Réglages avancés… » montre les onglets **MNT** (filtre PDAL + « Résolution MNT (m/pixel) », défaut **0,50**), **Densité** (« Résolution densité (m) », défaut 1,00) et **Couverture** (« Seuil zones mal couvertes (%) », défaut 30) — aucun paramètre d'un produit dans l'onglet d'un autre.
- [ ] **32.3 Badge OFF + activation** : les onglets Densité et Couverture portent le badge « OFF » tant que le produit n'est pas coché ; leur case « Produit activé » coche/décoche la carte correspondante de la vue d'ensemble, et inversement. L'onglet MNT n'a pas de case (le MNT reste piloté par les cartes et par les indices RVT).
- [ ] **32.4 Résolution effective** : passer la résolution MNT à 1,00 → le récap de l'étape 4 et la pastille « Produits » de la timeline affichent « 1 m/pixel », et le diagnostic « Contexte fourni aux noyaux RVT » (carte Tuilage) se recalcule.
- [ ] **32.5 Persistance / réinit.** : la valeur survit à la fermeture du dialogue (`last_ui_config.json`) et à Charger / Enregistrer config ; le bouton « ↺ Défauts » de **l'onglet MNT** la ramène à 0,50 et le toast nomme le produit.
- [ ] **32.6 Modes sans nuage** : en `existing_mnt` / `existing_rvt`, les onglets MNT / Densité / Couverture sont grisés-inactifs (les onglets RVT restent utilisables).
- [ ] **32.7 Lecture seule pendant un run** : rejouer 19.2 — la résolution MNT est grisée comme les autres champs avancés.

---

## 33. Fiche d'un produit de visualisation (étape 2) ⭐ P0

Pendant, côté produits, de la recette § 31. Les textes viennent de
`data/indices_fiches.json`, les images de `data/indices_vignettes/`.

- [ ] **33.1 Accès, même visuel qu'à l'étape 3** : chaque carte de produit — les trois du « Modèle de base » comme les neuf indices — porte une vignette carrée à gauche et un lien « Fiche » dans son en-tête, au même format que les cartes d'entités de l'étape 3.
- [ ] **33.2 Le clic ne coche pas** : cliquer la vignette **ou** le lien « Fiche » ouvre la fiche **sans** cocher ni décocher le produit ; cliquer ailleurs sur la carte le coche comme avant.
- [ ] **33.3 Contenu** : la fiche ouvre sur le produit cliqué et montre, dans l'ordre : titre métier + sigle + nom technique, résumé, « Ce que montre l'image », « Dans quelle optique l'utiliser », « Ce que ce produit ne montre pas », « Comment c'est calculé », « Réglages (étape 2 → Réglages avancés…) », « Sources ».
- [ ] **33.4 Feuilletage** : la liste de gauche présente les douze produits dans l'ordre du mur (MNT d'abord, Densité et Couverture en dernier) ; passer de SVF à LD sans refermer la fenêtre.
- [ ] **33.5 Réglages justes** : pour SVF, la fiche annonce rayon **10 px, soit 5 m**, 16 directions, bruit 0 — confronter aux valeurs réelles de « Réglages avancés… » (onglet SVF). Idem LD (10–20 px, 15°, 1,7 m) et MSTP (échelle large **100–400 px**, défaut du plugin, pas les 223–2023 de RVT).
- [ ] **33.6 Sources cliquables** : dans « Sources », un clic sur une citation ouvre le DOI ou la page dans le navigateur.
- [ ] **33.7 Dégradé sans vignette** : tant que `data/indices_vignettes/` est vide, la carte montre le cadre pointillé ocre « ◌ » et la fiche affiche « Illustration à produire pour ce produit » — aucun plantage.
- [ ] **33.8 Dégradé sans fichier** : renommer temporairement `data/indices_fiches.json` → l'étape 2 s'ouvre normalement, les fiches se replient sur la description du catalogue et signalent « Fiche incomplète ».
- [ ] **33.9 Cadrage de l'icône** : une fois les vignettes installées, la vignette 44 px montre la fenêtre de `vignettes[].cadrage`, pas l'image entière ; le grand aperçu de la fiche reste plein cadre.
- [ ] **33.10 Qt6** : rejouer 33.1 à 33.6 sous QGIS 4 (Qt6) — aucun `AttributeError` d'énuméré dans le journal Python.
- [ ] **33.12 Vignettes nettes, sans liseré** : sur un écran à **125 % ou 150 %** (Windows → Paramètres d'affichage → Mise à l'échelle), ouvrir une fiche de produit **et** une fiche de classe (étape 3) : l'image de l'aperçu remplit son cadre — **aucune bande claire à gauche ni à droite** — et le grain est net, pas rééchantillonné. Idem pour les vignettes de 44 px des cartes des deux étapes. À 100 %, rien ne doit changer par rapport à avant.
- [ ] **33.13 Comparer les produits** : la liste de gauche de la fiche s'ouvre sur une première entrée « ⊞ Comparer les produits » ; elle affiche les deux tableaux traduits de la documentation RVT — « Caractéristiques des visualisations » (8 colonnes) et « Quel produit pour quel type de forme » (6 colonnes) — avec les **quatorze** lignes dans l'ordre des cartes de l'étape 2 et la légende à quatre niveaux `-` / `o` / `+` / `++` (plus les deux formes étoilées). Les cases portent le symbole publié, coloré : vert foncé gras pour `++`, vert pour `+`, ocre pour `o`, gris pour `-`. **MNT, Densité et Couverture n'ont aucun verdict** : ligne entière de points pâles, infobulle « non évalué par la source » (Kokalj n'évalue que des visualisations de relief). Survoler un en-tête de colonne donne sa légende ; survoler une case la redonne — vérifier en particulier que **Complexité** dit bien « ++ très complexe » et non « excellent ». Sous chaque tableau, la ligne de source cite Kokalj 2025 et sa licence CC BY.
- [ ] **33.14 Comparaison absente** : retirer le bloc `_comparaison` de `data/indices_fiches.json` → l'entrée disparaît simplement de la liste, la fiche du produit cliqué s'ouvre normalement, aucune erreur au journal.

### 33.11 Sens du gris de la pente (SLO) — confirmation

**Tranché le 2026-09-16 par la mesure**, pas à l'œil : sur la dalle
`LHD_FXX_0392_6818` du run `demo_comite`, la valeur du TIF 8 bits corrèle à
**−0,995** avec la pente vraie recalculée depuis le MNT (0–1° → 251 en moyenne ;
20–90° → 114). RVT écrit donc l'inversion **dans le fichier** : plat = blanc,
pentu = noir, saturation au-delà de 51°. La fiche le dit maintenant sans détour
et aucune symbologie n'est à poser au chargement.

- [ ] Charger `livrable/indices/SLO_U0_V1/tif/index_SLO_U0_V1.vrt` dans QGIS, sans style particulier, et vérifier d'un coup d'œil sur un talus franc que le pentu est bien **sombre** — si ce n'était pas le cas, c'est que rvt-qgis a changé de convention et la fiche SLO serait à reprendre.

---

## 34. Réinitialisation ciblée aux valeurs par défaut ⭐ P0

Les deux boutons globaux sont supprimés : la portée d'une réinitialisation est
désormais **un produit** (étape 2) ou **une entité** (étape 3).

### Étape 2 — un bouton par produit

- [ ] **34.1 Plus de bouton global** : « Réglages avancés… » — l'en-tête ne porte plus que « ← Vue d'ensemble » et le titre. Aucun bouton de réinitialisation à droite.
- [ ] **34.2 Un bouton par onglet** : chacun des douze onglets porte « ↺ Défauts » en haut à droite, à côté de la case « Indice activé » / « Produit activé » quand elle existe. L'infobulle nomme le produit.
- [ ] **34.3 Portée réellement isolée** : changer une valeur dans **trois** onglets différents (par exemple SVF → Rayon 25, LD → Rayon max 40, MNT → Résolution 1,00), puis cliquer « ↺ Défauts » **sur le seul onglet SVF**. Le rayon du SVF revient à 10 ; **le LD reste à 40 et le MNT à 1,00**. C'est le cœur de la recette.
- [ ] **34.4 Les trois produits de base ne se confondent pas** : ils écrivent tous dans la même section de configuration. Régler la résolution densité **et** le seuil de couverture, puis réinitialiser **le seul onglet Densité** → le seuil de couverture est intact.
- [ ] **34.5 Toast nommé** : la confirmation dit le produit et le nombre, par exemple « ↺ Sky-View Factor : 2 réglages remis aux valeurs par défaut ». Recliquer sans rien changer affiche « déjà aux valeurs par défaut ».
- [ ] **34.6 Tuilage** : la carte « Tuilage & overlap » a son propre bouton ; il ne remet que la marge, et aucun paramètre d'indice.
- [ ] **34.7 Persistance** : après une réinitialisation ciblée, fermer puis rouvrir le dialogue → seules les valeurs réinitialisées sont revenues au défaut, les autres ont gardé leur réglage (`last_ui_config.json`).

### Étape 3 — un bouton par entité

- [ ] **34.8 Plus de bouton global** : cocher « Réglages avancés (seuils par entité) » — la ligne d'en-tête ne porte plus « ↺ Réinit. val. défaut du modèle ».
- [ ] **34.9 Un bouton par carte** : chaque carte d'entité cochée affiche un « ↺ » discret au bout de sa ligne Confiance / Aire min. Il est **grisé** tant que cette entité n'a pas été réglée.
- [ ] **34.10 Portée réellement isolée** : régler la confiance de **deux** entités (par exemple Cratères 0,45 et Fours 0,35), puis cliquer « ↺ » **sur Cratères seulement**. Cratères revient au défaut du modèle, **Fours reste à 0,35**.
- [ ] **34.11 Extinction** : après le clic, le « ↺ » de Cratères est grisé, celui de Fours reste actif.
- [ ] **34.12 Paramètres de regroupement** : sur une entité qui en propose, modifier un paramètre de cluster puis cliquer son « ↺ » → les paramètres de regroupement **et** les seuils de cette entité reviennent aux valeurs du modèle, les autres entités sont intactes.
- [ ] **34.13 Entité incluse par une dérivée** : cocher « Regroupement de cratères » → la carte « Cratères » passe en « inclus dans », sa ligne avancée est désactivée, **son ↺ aussi**. Le réglage se fait, et se réinitialise, sur la carte de la dérivée.
- [ ] **34.14 Lecture seule** : pendant un run, rejouer 19.2 — tous les « ↺ » des deux étapes sont inactifs.
- [ ] **34.15 Qt6** : rejouer 34.3 et 34.10 sous QGIS 4 (Qt6) — aucun `AttributeError` d'énuméré, aucun `ValueError` de dépaquetage dans le journal Python.


## 35. Coût de calcul d'un modèle : fenêtres d'analyse et durée réelle (étape 3) ⭐ P0

Aucune durée n'est annoncée avant un run (règle du projet : pas d'estimation
inventée). L'étape 3 donne un **fait** — le nombre de fenêtres que le modèle
analyse par dalle, calculé de `sahi.slice` d'`args.yaml` — et le journal donne
la **durée réelle** de chaque modèle une fois le run terminé.

### Avant le run — étape 3

- [ ] **35.1 Menu « Changer ▾ »** : sur une entité couverte par plusieurs modèles (Cratères), chaque entrée du menu porte son coût : « Modèle cratères LD v1 — 100 fenêtres d'analyse par dalle ». Les modèles à fenêtre 648/672 px affichent 16, le modèle cratères (252 px) affiche 100.
- [ ] **35.2 Infobulle du nom de modèle** : survoler le nom du modèle sur la carte → une phrase entière : « … analyse une dalle de 1 km en 100 fenêtres de 252 px (196 avec la marge inter-dalles de l'étape 2). À recouvrement égal, deux fois plus de fenêtres = deux fois plus de calcul. Aucune durée n'est annoncée … ». Aucun chiffre de minutes, aucun « ×6 », aucun pictogramme.
- [ ] **35.3 Comparaison A/B** : cocher deux modèles → l'infobulle porte une phrase par modèle, séparées par une ligne vide.
- [ ] **35.4 Dialogue ⓘ du modèle** : section ARCHITECTURE, ligne « Fenêtres d'analyse : 252 px, recouvrement 20 % → 100 fenêtres par dalle de 1 km (2 000 px à 0,5 m), 196 avec la marge inter-dalles ». Absente pour un modèle dont l'`args.yaml` n'a pas de bloc `sahi`.
- [ ] **35.5 Carte inchangée** : aucun widget de plus sur la carte d'entité (pas de nouvelle ligne, largeur des colonnes identique à 125 %).

### Après le run — journal

- [ ] **35.6 Ligne ✓ par modèle** : run `existing_rvt` de 2 dalles avec 2 modèles → après chaque modèle, une ligne « ✓ « Modèle … » : 2 images analysées en 35s (≈ 17s par image) », dans le journal QGIS **et** dans `pipeline_log_*.txt`. Cohérente avec le chrono de la pastille DÉTECTION de la timeline.
- [ ] **35.7 Cache** : relancer le même run dans le même dossier de sortie → les images sont servies par le cache (« déjà traitée(s) — inférence sautée »), **aucune** ligne ✓ n'apparaît pour ce modèle.
- [ ] **35.8 Cache partiel** : ajouter une dalle et relancer → la ligne ✓ compte **1 image analysée**, pas 3.
- [ ] **35.9 Mode LiDAR** : en `ign_laz`/`local_laz`, la ligne ✓ apparaît aussi (même chemin de code) ; les images non rognées font ~36 fenêtres au lieu de 16, la durée par image est donc environ double de 35.6.
- [ ] **35.10 Qt6** : rejouer 35.1 à 35.4 sous QGIS 4 — aucun `AttributeError` dans le journal Python.

## 36. Produit OPNS : openness, un seul réglage de type (étape 2) ⭐ P0

L'openness était jusqu'ici calculée sept fois par run (dans le VAT, le CVAT, le
PRISM et le CRIM) sans jamais être écrite. Elle est désormais un produit à part
entière, avec **un seul réglage de type** — positive ou négative — comme
l'algorithme `rvt:rvt_opns` de rvt-qgis. Le type figure en tête du suffixe de
dossier, donc deux runs de types différents cohabitent.

### La carte et l'onglet

- [ ] **36.1 Carte présente** : étape 2, section indices → une carte « OPNS / Openness / Saillies OU creux, au choix », entre SVF et SLO. La cocher force MNT, comme les autres indices RVT.
- [ ] **36.2 Onglet de réglages** : « Réglages avancés… » → un onglet OPNS, avec Type d'ouverture (combo), Suppression du bruit, Nombre de directions, Rayon, Facteur VE, Export 8 bits. Le bandeau de l'onglet explique le rôle du type.
- [ ] **36.3 Bornes des champs** : le rayon refuse < 10 et > 50, les directions < 8 et > 64, le bruit > 3 — ce sont les bornes dures de `rvt:rvt_opns`, au-delà l'algorithme échouerait.
- [ ] **36.4 Réinitialisation ciblée** : modifier deux champs OPNS, cliquer le « ↺ » de l'onglet → seuls les champs OPNS reviennent aux défauts (type Positive, bruit 0, 16 directions, rayon 10, VE 1, 8 bits coché) ; l'onglet SVF est intact.
- [ ] **36.5 Onglet grisé** : décocher OPNS → l'onglet passe en gris avec le badge « OFF », comme les autres.

### Le calcul

- [ ] **36.6 Run positive** : run `existing_mnt` ou `ign_laz` avec OPNS seul, type Positive → dossier `livrable/indices/OPNS_Pos_R10_D16_V1_N0/tif/`, mosaïque `index_OPNS_Pos_R10_D16_V1_N0.vrt` chargée dans QGIS sous le même nom (règle du 14.1.a : la mosaïque porte le nom complet du dossier).
- [ ] **36.7 Lecture positive** : sur l'image 8 bits, les tertres, crêtes et lèvres de cratère sont **clairs**, les fossés sombres, le terrain plan d'un gris uniforme. Aucune ombre portée, aucune direction privilégiée : tourner mentalement la dalle ne change rien.
- [ ] **36.8 Run négative, même dossier de sortie** : relancer avec le type Négative → un **second** dossier `livrable/indices/OPNS_Neg_R10_D16_V1_N0/`, le premier intact. Les deux couches coexistent dans QGIS.
- [ ] **36.9 Lecture négative** : les creux (chemins creux, fossés, fonds de carrière) sont **sombres**, comme en positive — RVT inverse l'échelle à l'export 8 bits. ⚠ En décochant « Export 8 bits », l'inversion disparaît : un creux y devient clair. C'est écrit dans la fiche.
- [ ] **36.10 Rayon** : relancer avec un rayon de 40 px → troisième dossier `OPNS_Pos_R40_…`, et des formes plus larges deviennent visibles. Vérifier qu'aucun raccord de dalle n'apparaît (la marge de tuilage doit rester plus large que le rayon : 40 px = 20 m < 200 m par défaut).
- [ ] **36.11 Valeur hors bornes par la config** : écrire `"radius": 200` à la main dans `config.json`, relancer → le journal dit « RVT OPNS: RADIUS=200 hors des bornes de rvt:rvt_opns, ramené à 50 », le dossier s'appelle `OPNS_Pos_R50_…` (le nom ne ment pas) et le run aboutit.
- [ ] **36.12 rvt-qgis absent** : désactiver le plugin rvt-qgis, lancer un run avec OPNS → le préflight l'annonce comme indisponible avant de lancer quoi que ce soit, comme pour le SVF.

### La fiche

- [ ] **36.13 Fiche accessible** : cliquer « Fiche » sur la carte OPNS → résumé, lecture, usages, limites, méthode, les six réglages avec leurs défauts, quatre sources cliquables, et **deux vignettes navigables** (1/2, 2/2) : la positive puis la négative sur la même fenêtre. Sur la carte, l'icône 44 px est la positive.
- [ ] **36.14 Tableaux comparatifs** : les deux tableaux en tête de fiche affichent un point sur la ligne OPNS — la source transcrite (Kokalj 2025) n'évalue pas l'openness seule. Survoler une case donne bien « non évalué par la source ».
- [ ] **36.15 Fiches voisines** : rouvrir les fiches VAT et PRISM → elles renvoient maintenant à OPNS comme produit cochable, et ne disent plus que l'openness n'existe pas seule.
- [ ] **36.16 Qt6** : rejouer 36.2, 36.4 et 36.13 sous QGIS 4 (Qt6) — aucun `AttributeError` d'énuméré dans le journal Python (le combo de type est le point à surveiller).

## 37. Métriques d'évaluation dans la fiche ⓘ d'un modèle (étape 3) ⭐ P0

La fiche ⓘ d'un modèle montre désormais son évaluation : un résumé chiffré tiré
de `entrainement/evaluation*/metriques_eval.json` et les courbes PNG produites par
`courbes_eval.py`. Le ZIP embarque ces seuls fichiers de `entrainement/` —
jamais `appariements.json`, les tfevents, les journaux ni les `comparaison_*/`.

- [ ] **37.1 Section pliée** : étape 3, ⓘ du modèle tranchées → une section « ▸ MÉTRIQUES D'ÉVALUATION » **fermée**, entre « Fiabilité des détections » (ou « Regroupement ») et « Notes & limites ».
- [ ] **37.2 Résumé** : la déplier → « Jeu d'évaluation : 294 images, 5 271 objets annotés (valid + test) », « Critère : recouvrement IoU ≥ 0.5 avec un objet annoté (masque) », « Au seuil F1-max (0.34) : précision 0.55 · rappel 0.51 · F1 0.53 · AP50 0.49 ».
- [ ] **37.3 Courbes** : sous le résumé, « Précision, rappel et F1 selon le seuil de confiance » puis « Rappel par zone et qualité de la localisation », à la largeur de la fenêtre, **nettes** à 125 % / 150 % d'échelle d'écran (pas floues, pas de liseré).
- [ ] **37.4 Taille réelle** : cliquer une courbe → elle s'ouvre dans la visionneuse d'images du système, en pleine résolution ; le curseur est une main au survol, l'infobulle dit « Cliquer pour ouvrir l'image en taille réelle ».
- [ ] **37.5 Critère couverture** : tranchées et linéaires ont une **seconde** section « MÉTRIQUES D'ÉVALUATION — CRITÈRE COUVERTURE » (« couverture ≥ 0.5 des objets annotés : tolère une détection fragmentée ou décalée »). Les autres modèles n'en ont qu'une.
- [ ] **37.6 Multi-classes** : ponctuelles et linéaires montrent aussi « F1 par classe », entre les deux autres courbes. Les ponctuelles affichent les chiffres de leur propre bloc (précision 0.70 · rappel 0.59), pas ceux du modèle comparé.
- [ ] **37.7 Installation par ZIP** : installer le ZIP produit par `dev/package_plugin.py` dans un profil vierge → les sections et les courbes sont présentes ; le dossier `entrainement/` installé ne contient que `evaluation*/` avec des `.png` et `metriques_eval.json`.
- [ ] **37.7 bis Fiches distinguées** (option A, 2026-10-08) : fiche de Cratères → titre de fenêtre « Structure · Cratères », liseré rouge (couleur de la couche) en haut, étiquette « ● STRUCTURE DÉTECTABLE » rouge foncé au-dessus du titre ; passer à « Regroupement de cratères » dans la liste recolore liseré et étiquette. Lien « Fiche du modèle » avec une icône de puce ardoise → fiche du modèle : titre « Modèle · … » (sans doublon si le nom commence par « Modèle »), liseré ardoise, étiquette « MODÈLE DE DÉTECTION · ONNX », ligne « Détecte : ● Cratère … » avec la pastille de chaque classe. Enclos circulaires (cyan) : l'étiquette reste lisible (cyan assombri).
- [ ] **37.7 quater Vérité terrain en couleur de la classe** (2026-10-08) : fiche de Cratères, bouton « Vérité terrain » → les contours ont la couleur de la couche Cratères du projet (celle du registre de couleurs du profil QGIS : elle varie d'un profil à l'autre), plus jaunes ; de même pour Parcellaire et Enclos circulaires, chacun dans sa teinte ; le relief sous les contours est inchangé et « Relief seul » ne montre aucun contour. En comparaison A/B, la couleur est celle de la couche « classe — Modèle ».
- [ ] **37.7 ter Appris sur** (2026-10-08) : fiche de Charbonnière → en tête de « Ce que le modèle a appris », un bandeau : carte de France avec huit disques (couleur de la couche, Rambouillet le plus gros), et à droite « Appris sur · 8 zones · 12 225 objets annotés » puis une ligne par zone (nom, barre, « 5 510 objets · 1 237 tuiles ») ; survoler une ligne la teinte de la couleur de la couche et entoure son disque ; survoler un disque l'entoure, teinte sa ligne et donne son nom et ses effectifs en infobulle (le petit disque de La Capelle, posé sur celui des Garrigues d'Alès, se survole ; les Garrigues se survolent sur leur couronne) ; quitter la carte ou la liste efface les deux. La liste « Zones d'apprentissage » en texte n'apparaît plus en dessous. Fiche d'Enclos circulaires → carte de l'Irlande, neuf disques. Aucune carte dans « Par zone d'évaluation ».
- [ ] **37.8 Depuis la fiche de classe** : étape 3, « Fiche » d'une entité → sous « Contexte technique », un lien « Fiche du modèle » ouvre la fiche ⓘ du modèle **de la classe affichée** par-dessus ; la fermer ramène à la fiche de classe. En comparaison A/B (deux modèles cochés sur Cratères), chaque classe de la liste de gauche mène à son propre modèle.
- [ ] **37.9 Qt6** : rejouer 37.1 à 37.4 et 37.8 sous QGIS 4 — aucun `AttributeError` dans le journal Python.

## 38. Manuel intégré et aide contextuelle ⭐ P0

Le manuel (`aide/*.md`) remplace la notice Word. Il est non modal : on le garde ouvert à côté de l'assistant.

- [ ] **38.1 Menu** : Extensions → Archéolog'IA → **Manuel** ouvre la fenêtre « Manuel d'Archéolog'IA — v<version> » sur « Installer et mettre à jour » ; sommaire à gauche (11 chapitres, le dernier « Nouveautés »), texte à droite avec titres, tableaux et listes rendus.
- [ ] **38.2 Bouton « Aide »** : dans l'assistant, le bouton **Aide** de l'en-tête (icône info, même style que « Charger une config ») et **F1** ouvre le chapitre de l'étape affichée — étape 2 → « Étape 2 · Produits », étape 3 → « Étape 3 · Détection », étape 4 → « Étape 4 · Vérifications », étape 5 (y compris pendant un run) → « Étape 5 · Traitement ». Rouvrir depuis une autre étape change le chapitre sans ouvrir une seconde fenêtre.
- [ ] **38.3 Sommaire** : cliquer une section (ex. Étape 2 › « Tuilage et marge ») fait défiler le texte jusqu'au titre ; cliquer un chapitre revient en haut.
- [ ] **38.4 Liens internes** : dans « Dépannage › Le dépôt ne s'affiche pas connecté », le lien « le proxy » ouvre « Installer et mettre à jour » sur la section « Réseau d'entreprise : le proxy » et le sommaire suit. Dans « Dépannage › Signaler un problème », le lien GitHub s'ouvre dans le navigateur.
- [ ] **38.5 Recherche** : chapitre « Vos résultats dans QGIS », taper `fiabilite` puis Entrée : l'occurrence courante est surlignée en **jaune franc**, les autres du chapitre en jaune clair, le texte défile jusqu'à elle ; Entrée à nouveau passe à la suivante et reboucle en fin de chapitre ; vider le champ efface le surlignage ; changer de chapitre aussi. **Ctrl+F** depuis n'importe où dans la fenêtre met le focus dans le champ et sélectionne son contenu, **F3** passe à l'occurrence suivante.
- [ ] **38.6 Nouveautés** : le chapitre liste les versions du changelog de `metadata.txt`, la plus récente en tête, une puce par ligne. Descendre jusqu'à **0.7.1** : l'entrée « archeologia.<version>.zip » est entière et les puces suivantes ne sont pas vides (le texte brut du changelog est échappé avant rendu).
- [ ] **38.6 bis Images** : « Installer et mettre à jour » montre quatre captures (dépôt, authentification, ZIP, proxy) et les chapitres des étapes 1 à 3 une capture de l'assistant chacune, toutes ramenées à la largeur de la zone de lecture, **sans barre de défilement horizontale**, **nettes** à 125 % / 150 % d'échelle d'écran (lissage à la densité d'écran, captures de l'assistant en double résolution) ; un clic sur une capture l'ouvre en taille réelle dans la visionneuse du système.
- [ ] **38.7 Export PDF** : « Exporter en PDF » propose `manuel-archeologia-v<version>.pdf` ; le fichier s'ouvre et contient tous les chapitres, tableaux compris.
- [ ] **38.8 Renvoi du journal** : lancer un run MNT existant sur un petit raster avec un rayon LD trop grand → la ligne ⚠ du journal se termine par « · voir Manuel › Dépannage › « Le noyau atteint N pixels » », et cette rubrique existe dans le manuel.
- [ ] **38.9 Journal cliquable** (2026-10-08) : sur la ligne du 38.8, le renvoi est un lien (main au survol) ; un clic ouvre le manuel sur « Dépannage » à la rubrique, sans passer par les Nouveautés ; **Copier** garde le texte « · voir Manuel › Dépannage › … » en clair ; les pastilles ⚠/✗, le filtrage et la ligne de sous-progression réécrite (« ↳ Image 3/12 », puis « (fenêtre d'analyse 10/16) » et « (16 fenêtres d'analyse) » : une seule ligne par modèle, 2026-11-02) fonctionnent comme avant.
- [ ] **38.10 Quoi de neuf** : après installation d'une nouvelle version (ou en effaçant le réglage `archeologia/aide/nouveautes_vues` dans Préférences › Options › Avancé), le bouton de l'assistant affiche **« Aide • »** en bleu avec l'infobulle « Nouveautés de cette version non lues » ; un clic ouvre le manuel sur **Nouveautés** ; le bouton redevient « Aide » dès que le chapitre est affiché, et le clic suivant ouvre le chapitre de l'étape. Le menu **Manuel** fait de même ; un renvoi du journal (38.9) n'est jamais détourné vers les Nouveautés.
- [ ] **38.11 Recherche dans tout le manuel** : taper `proxy` puis Entrée → le sommaire devient la liste des résultats « Installer et mettre à jour (n) › Réseau d'entreprise : le proxy — … », « Dépannage (n) › … » ; le premier est ouvert et surligné en jaune ; cliquer un autre résultat saute dedans ; Entrée à nouveau passe à l'occurrence suivante du chapitre ouvert ; `fiabilite` (sans accent) trouve « fiabilité » ; un mot absent donne l'infobulle « n'apparaît pas dans le manuel » ; vider le champ rend le sommaire et retire le surlignage.
- [ ] **38.12 Historique et zoom** : ouvrir un lien interne puis **←** (ou Alt+←) revient au chapitre précédent à la même section, **→** rejoue ; les flèches sont grisées quand il n'y a rien à rejouer. **Ctrl+molette** agrandit le texte (titres, tableaux et code compris, jusqu'à 200 %) sans perdre la position de lecture ; Ctrl+0 revient à 100 %.
- [ ] **38.13 Installation par ZIP** : dans un profil vierge, le ZIP produit par `dev/package_plugin.py` contient `aide/*.md` (et pas `docs/`) ; le Manuel s'ouvre et affiche les 10 chapitres.
- [ ] **38.14 Qt6** : rejouer 38.1 à 38.5 et 38.7 sous QGIS 4 — aucun `AttributeError` dans le journal Python ; fenêtre, sommaire et rendu identiques.

## 39. Profil des scores dans les fiches ⭐ P1

La figure derrière les quatre niveaux de fiabilité : barres par bande de score (0,05), fausses détections en gris, vraies dans la couleur de la classe déclinée par niveau (les teintes de la légende), coupures tracées, niveau nommé sous l'axe avec sa part mesurée et son effectif.

- [ ] **39.1 Fiche de classe** : étape 3, « Fiche » de Cratères → dans le bloc « FIABILITÉ MESURÉE AU BANC », sous le texte, le sous-titre « Profil des scores à l'évaluation » et la figure : barres grises sous « seuil 0,29 », barres rouges (couleur de la classe) au-dessus, de plus en plus foncées de « Douteux » à « Très probable » ; sous l'axe « écartées · 136 486 au banc », puis « Possible 45 % · 69 893 », « Probable 72 % · 61 613 », « Très probable 92 % · 90 087 » ; « Douteux 26 % · 34 318 » décalé d'une rangée (bande étroite). Graduation 20 k à gauche.
- [ ] **39.2 Échelle** : fiche d'Enclos (corpus français) → les barres au-dessus du seuil restent lisibles (graduation 20) ; les barres écartées dépassent et sont rognées en haut, leur effectif « 5 656 au banc » sous « écartées ».
- [ ] **39.3 Fiche ⓘ du modèle** : ⓘ du modèle de formes linéaires → sous la section « Fiabilité des détections », trois figures « Profil des scores au banc — parcellaire / talus_fosse / chemin_creux », chacune dans la couleur de sa classe. Un modèle sans évaluation livrée n'a pas de figure, et rien d'autre ne change.
- [ ] **39.4 Infobulle** : survoler une figure → la liste des niveaux avec coupure, part mesurée et effectif.
- [ ] **39.5 Densité d'écran** : à 125 % / 150 %, traits et textes nets, rien de rogné en bas (rangée décalée comprise).
- [ ] **39.5 bis Libellés sans chevauchement** (2026-10-08) : sur toutes les figures (carte, fiche de classe, petits multiples par zone, fiche ⓘ), les noms des niveaux sous l'axe ne se superposent jamais : un niveau étroit descend d'une rangée avec un tiret vers sa bande, deux niveaux étroits voisins prennent deux rangées, et la figure s'allonge d'autant. Rétrécir la fenêtre de la fiche (ou la carte à 50 % de largeur) → les rangées se réorganisent, rien ne se chevauche ni ne sort du cadre.
- [ ] **39.6 Qt6** : rejouer 39.1 et 39.3 sous QGIS 4 — aucun `AttributeError` dans le journal Python.
- [ ] **39.7 Repère d'équilibre et infobulle par barre** (2026-10-08) : fiche de Cratères → une ligne **pointillée** à 0,37 avec « équilibre (F1) 0,37 » sur la rangée du haut, la ligne du seuil en **orange** gras sur halo blanc (les autres coupures en gris) — idem dans la fiche ⓘ du modèle (39.3), à droite de « seuil 0,29 » (sans chevauchement) ; survoler la barre 0,30–0,35 → « Scores de 0,3 à 0,35 : N vraies, N fausses — P % de vrais objets » ; survoler une barre grise sous le seuil → « · écartées par le seuil ». En haut à droite du tracé, « précision 66 % · rappel 65 % · F1 66 % » (banc, au seuil courant). L'infobulle de la figure commence par « Au seuil 0,29, le banc garde 168 060 détections correctes et 87 851 fausses ; 136 486 sont écartées. »
- [ ] **39.8 Mini-profil sur la carte** : étape 3, cocher « Réglages avancés », cocher Parcellaire → sous « Fiabilité affichée », une figure basse (barres grises, barres bleues, ligne **orange** « seuil 0,26 » en gras sur halo blanc — les autres coupures en gris fin —, pointillé de l'équilibre) avec les niveaux écrits sous l'axe (« écartées · possible · probable · très probable », « douteux » décalé d'une rangée s'il est étroit) ; **pas** de texte « Fiabilité affichée — … » au-dessus ni de phrase sous la figure. Survoler la figure (hors barre) → infobulle commençant par « Au seuil 0,26, le banc garde 3 370 détections correctes et 1 831 fausses ; 124 018 sont écartées. ». Monter la confiance à 0,40 : la ligne orange se déplace, les barres entre 0,26 et 0,40 passent en gris, les niveaux sous l'axe se recalent, l'infobulle devient « En montant le seuil à 0,4 : −N détections correctes (−P %) et −N fausses (−P %) par rapport au seuil du modèle (0,26), sur le banc. » Baisser à 0,15 → « En baissant… +N … ». « ↺ » ramène « Au seuil 0,26… ». Décocher « Réglages avancés » cache la figure ; une entité incluse par une dérivée (Cratères sous Regroupement de cratères) n'a pas de figure, la carte du regroupement l'a.
- [ ] **39.8 bis ↺ immédiat** : modifier la confiance d'une entité (au clavier ou aux flèches) active le « ↺ » de sa carte **à l'instant** (il restait grisé jusqu'à une autre action, constat 2026-10-08) ; un clic ramène la valeur du modèle, la ligne orange et la phrase « Au seuil … » suivent.
- [ ] **39.8 ter Libellés du haut** (option A, 2026-10-08) : sur la carte Cratères à 0,59 (et en rétrécissant la fenêtre), la rangée du haut ne porte que « précision … · rappel … · F1 … », calée à droite ; en dessous, « seuil 0,59 » en orange gras et « équilibre (F1) 0,37 » à côté de sa ligne pointillée, sans jamais se toucher : en approchant le seuil de 0,37, l'équilibre passe de l'autre côté de sa ligne, puis devient « F1 0,37 », puis disparaît (ligne seule) quand les deux lignes sont collées. Même règle dans les fiches, où les coupures 0,35 / 0,5 / 0,65 se rangent aussi sans recouvrement.
- [ ] **39.8 quater Plage des niveaux** (2026-10-08) : sous les graduations de chaque figure, une barre segmentée — gris pour les écartées, puis un segment par niveau dans sa teinte de la légende, de sa coupure à la suivante (très probable : de 0,5 ou 0,65 jusqu'au bout de l'axe) — avec le nom du niveau centré dessous. En réglant le seuil, le segment gris s'allonge et le premier niveau raccourcit. Dans la fiche, aucun libellé du haut ne traverse la ligne orange du seuil ni ne chevauche les barres.
- [ ] **39.9 Seuil réglé dans la fiche** : avec Parcellaire à 0,40, ouvrir sa Fiche → la figure porte « seuil 0,4 », les niveaux recalculés, la légende se termine par « Seuil réglé à 0,40 (modèle : 0,26). » ; l'infobulle de la figure porte le bilan du 39.8.
- [ ] **39.9 bis Tester un seuil** (2026-10-08) : sous la légende de la fiche, « Tester un seuil [0,40] ↺ précision … · rappel … » (la légende au-dessus dit que c'est un essai sans effet sur le seuil du traitement) ; **aucune barre de défilement horizontale** dans la fiche, et la ligne ne bouge pas d'un pixel quand on change la valeur. Monter à 0,60 : la ligne orange, les niveaux, le texte en haut à droite du tracé et les petits multiples par zone suivent ; « ↺ » revient à 0,40. Fermer la fiche : la case Confiance de la carte est **toujours à 0,40** et le run applique 0,40. Même ligne sous chaque figure de la fiche ⓘ du modèle (départ = seuil du modèle).
- [ ] **39.9 ter Largeur de la fiche** (2026-10-09) : ouvrir la Fiche de Cratères, de Parcellaire et de Charbonnières (modèles à plusieurs classes : liste des classes à gauche) sans redimensionner → **aucune barre horizontale**, le texte n'est coupé nulle part ; dans le bandeau « Appris sur », un nom de zone long passe à la ligne, barres et effectifs restent alignés.
- [ ] **39.10 Par zone d'évaluation** : fiche de Parcellaire → bloc « PAR ZONE D'ÉVALUATION » avec deux petites figures « Foret de haye — N détections » et « Blois — N détections » (les zones déclarées pour la fiabilité) ; fiche de Cratères (une seule zone) → pas de bloc. Fiche d'Enclos circulaires (neuf zones, critère objet) → chaque petit profil porte « précision … · rappel … · F1 … » en haut à droite (suivant la case « Tester un seuil ») et sa propre ligne pointillée « équilibre (F1) » calculée sur la zone ; fiche de Parcellaire (critère de couverture) → « précision … » seul, et l'infobulle explique « pas de rappel par zone au critère de couverture ». Fiche de Fours (ponctuelles) → seules les zones où des fours sont annotés ont un petit profil ; sous le titre, « N zones sans objet annoté de cette classe (Besancon chailluz, Blois, …) : on n'y compte que des fausses détections, rien à mesurer — non affichées ». Un petit profil dont rien ne passe le seuil garde une échelle lisible (barres écartées entières, pas un axe à 1).
- [ ] **39.11 Export** : clic droit sur une figure → « Enregistrer l'image… » propose `profil_<classe>.png` dans le dossier personnel ; le PNG est net (double résolution), fond blanc. « Copier l'image » → coller dans un document.
- [ ] **39.12 Comparaison A/B** : cocher deux modèles sur une entité (comparaison) → le mini-profil de la carte et la figure de la fiche sont dans la couleur de la couche « classe — Modèle » du run (la même que la légende après le run), pas dans celle de la classe seule.

## 40. Bilan de fiabilité en fin de run ⭐ P1

Une ligne par entité, effectifs par niveau du plus sûr au plus douteux : dans le journal, dans `metadata.json` et en barres sous le bandeau de fin (2026-10-08).

- [ ] **40.1 Journal** : run avec détection (Cratères + Parcellaire) → avant « ✅ Traitement terminé », un bloc « 📊 Bilan de fiabilité — par où commencer : » puis « • Cratères : N détections — n très probables, n probables, n possibles, n douteuses » et la ligne de Parcellaire ; les effectifs sont ceux de la table attributaire (filtrer `fiabilite` dans QGIS pour vérifier un niveau).
- [ ] **40.2 Barres** (révisé V2, 2026-10-08) : à la fin du run, sous la frise, le cadre « Par où commencer — N détections, du plus sûr au plus douteux » avec une barre par entité, longueur proportionnelle au nombre de détections, segments du plus sûr au plus douteux dans la couleur de la couche (les teintes de la légende), total à droite ; survoler une barre → la phrase du 40.1 ; légende « très probable · probable · possible · douteux » à droite des boutons. Le cadre disparaît au lancement du run suivant ; pour un run sans détection ni fiabilité mesurée, il s'intitule « Résultats » et ne porte que les boutons.
- [ ] **40.2 bis Taille de la fenêtre** (2026-10-08) : à la fin d'un run à quatre entités, l'apparition du cadre **n'agrandit pas** la fenêtre ; si la place manque, la vue défile (fil, frise et cadre en haut, journal en dessous) et les boutons « Log complet » et « Annuler » restent visibles en bas sans défiler.
- [ ] **40.3 traitement.json** : dans `livrable/traitement.json` (et dans la trace complète `technique/journaux/metadata_<date>.json`), clé `bilan_fiabilite`, une entrée par couche (`slug`, `label`, `couche`, `total`, `effectifs` par catégorie) ; vide (`[]`) pour un run sans CV.
- [ ] **40.4 Comparaison A/B et dérivées** : deux lignes « Parcellaire — Modèle A » / « — Modèle B » ; une entité à plusieurs classes a une ligne par couche (« Entité · classe ») ; un regroupement de cratères n'a pas de ligne (sortie de synthèse sans fiabilité), ses cratères sources en ont une.

## 41. Rapport de traitement (rapport.html) ⭐ P1

Un HTML à la racine du dossier de sortie, écrit par la finalisation, ouvert d'un clic (2026-10-08).

- [ ] **41.1 Bouton** (révisé V2) : pendant le run, aucun bouton « Rapport » ; à la fin, « Rapport » dans le cadre « Par où commencer », à côté de « Ouvrir le projet QGIS » ; un clic ouvre `livrable/rapport.html` dans le navigateur. Le journal porte « 📄 Rapport du traitement : livrable/rapport.html — bouton « Rapport » ou dossier de sortie ».
- [ ] **41.2 Contenu** (run IGN, 2 dalles, SVF + LD, Cratères ; révisé 2026-10-08) : en-tête « Rapport de traitement — Archéolog'IA v<version> — date — Téléchargement IGN », une mise en garde encadrée (les détections sont des hypothèses à vérifier sur le relief, le rapport ne localise rien), « Traitement terminé en <durée mesurée> » **sans** chemin de dossier ; « Zone traitée » : la vignette de la mosaïque SVF (pas le MNT), 720 px de plus grand côté, puis « 2 km² couverts, en 2 dalles. » et **aucun nom de dalle** ; « Produits » : une ligne par produit lancé avec ses réglages en mots (« facteur de vue du ciel (SVF) : rayon 10 px, 16 directions, sans suppression du bruit », « modèle de terrain (MNT) : sans réglage »), jamais un produit non lancé ; « Détection automatique » : Entités | Modèle (son nom, « sur LD ») | Seuil (0,29) | Analyse « N images en <durée> (≈ … par image) » — la même durée que le journal ; « Bilan de fiabilité » : la table du §40 avec une colonne « Par km² » et la légende « très probable : au moins 85 % de vrais objets · probable : au moins 60 % · possible : au moins 35 % · douteux : moins de 35 % » ; « Durées par étape » : Téléchargement, Produits, Détection, Finalisation, chacune avec son détail et sa durée mesurée ; « Avertissements du journal » : les ⚠/✗ du run, « (×N) » quand un message se répète, avec « voir le manuel › Dépannage › … » quand une rubrique existe ; « Sources » : LiDAR HD de l'IGN Licence Ouverte 2.0, Relief Visualization Toolbox, les modèles sous leur nom.
- [ ] **41.3 Sans CV / annulé** : run MNT seul → « Pas de détection automatique », « Aucune détection avec fiabilité mesurée » ; run annulé → « Traitement annulé » en ambre, rapport quand même écrit avec les dalles faites.
- [ ] **41.4 Hors ligne** : copier `livrable/rapport.html` + `livrable/rapport_vignette.png` sur une clé → s'ouvre et s'imprime sans réseau ; `livrable/traitement.json` porte `"rapport": "livrable/rapport.html"`.
- [ ] **41.5 Rien ne situe la zone** (2026-10-08) : run MNT existant dont un raster est trop petit pour le rayon LD → l'avertissement du rapport ne contient ni le chemin du raster ni ses coordonnées (le nom de fichier seul, coordonnées remplacées par « … ») ; Ctrl+F dans le rapport sur « \\ », « :/ » et le début d'une coordonnée de dalle : rien. En mode Indices existants : « Produits » dit que les indices sont fournis et leurs réglages inconnus, « Sources » ne cite pas la Relief Visualization Toolbox. Avec un run sans détection : la mise en garde se réduit à « ne localise pas la zone ».

## 42. Fiabilité observée sur vos runs ⭐ P1

Vos verdicts (champ `validation` : oui / non / peut-être) agrégés par modèle, classe et niveau sur les runs lancés depuis ce poste, affichés dans la fiche de classe à côté de la mesure du banc (2026-10-08).

- [ ] **42.1 Vocabulaire** : sur une couche de détections chargée en direct (fin de run) comme dans le projet `.qgs`, le champ `validation` est une liste déroulante oui / non / peut-être (pas un texte libre).
- [ ] **42.2 Registre** : après un lancement, `<profil QGIS>/archeologia/runs_connus.json` contient le dossier de sortie (un dossier relancé remonte en fin, 50 derniers conservés).
- [ ] **42.3 Chez vous** : saisir dans QGIS une dizaine de verdicts sur Parcellaire (oui/non, quelques peut-être, un `corr_pred` vers chemin_creux), enregistrer la couche ; étape 3 › Fiche de Parcellaire → sous « FIABILITÉ MESURÉE AU BANC », les niveaux concernés portent « · chez vous : 3 vraies sur 4 vérifiées, 1 à revoir » (pourcentage à partir de 20 vérifications) ; le « oui » corrigé vers chemin_creux compte comme faux pour Parcellaire ; en dessous, la note « « Chez vous » = vos verdicts … sur N run(s) connus, n vérification(s) ».
- [ ] **42.4 Sans verdict** : une classe jamais vérifiée affiche « Aucun verdict pour cette classe dans vos N run(s) connus : renseignez le champ « validation » … » ; sans registre (poste neuf), rien de plus que le banc.

## 43. Arborescence du dossier de sortie : livrable/ et technique/ ⭐ P0

Deux racines (2026-10-08) : `livrable/` se garde et se transmet (projet.qgs, rapport.html, traitement.json, indices/, detections/), `technique/` se supprime (sources/, intermediaires/, png/, detection/, journaux/). Chemins : `src/pipeline/output_paths.py` ; migration : `src/app/services/arborescence.py`.

- [ ] **43.1 Dossier neuf** : run IGN (2 dalles, SVF + LD, Cratères) dans un dossier vide → à la racine, exactement `livrable/` et `technique/` ; `livrable/projet.qgs`, `livrable/rapport.html`, `livrable/traitement.json`, `livrable/indices/MNT/tif/index_MNT.vrt`, `livrable/indices/SVF_…/tif/`, `livrable/detections/crateres/crateres.gpkg` + `fiabilite.json` ; `technique/sources/dalles/*.laz`, `technique/sources/dalles_urls.txt`, `technique/intermediaires/`, `technique/png/SVF_…/` et `technique/png/LD_…/`, `technique/detection/<modèle>/raw_detections/`, `technique/sources/fichier_tri.txt`, `technique/journaux/pipeline_log_<date>.txt` **et** `metadata_<date>.json` (même `<date>`). Aucun `png/` sous `livrable/indices/`, aucun `metadata.json` ni `pipeline_log_*.txt` à la racine.
- [ ] **43.2 traitement.json** : `plugin_version` = la version du titre de la fenêtre, `arborescence` = 3, `structure` en chemins relatifs (`livrable/indices`, `livrable/detections`), `detections_entities[].gpkg` en `livrable/detections/…`, **pas** de clé `ui_config` ; `technique/journaux/metadata_<date>.json` porte tout, `ui_config` compris.
- [ ] **43.3 Livrable transmissible** : copier `livrable/` seul sur une clé, ouvrir `projet.qgs` depuis la clé → toutes les couches (mosaïques et GeoPackages) se chargent, styles compris ; « Rapport » s'ouvre.
- [ ] **43.4 Boutons de la vue** : « Rapport » ouvre `livrable/rapport.html`, « Log complet » ouvre le dernier `technique/journaux/pipeline_log_*.txt`, « Ouvrir le dossier » ouvre la racine.
- [ ] **43.5 Migration proposée** : relancer un run dans un dossier de sortie d'avant (ex. une copie de `output_pipeline_plugin_fenetrange`) → un dialogue « Réorganiser le dossier de sortie ? » liste `indices → livrable/indices`, `detections → livrable/detections`, `intermediaires → technique/intermediaires`, les journaux, `metadata.json → technique/journaux/metadata_<date>.json`, et « Non déplacé, inconnu du plugin : MNT, RVT, … » ; **Annuler** → rien ne bouge, le journal dit « Lancement annulé », le dossier est intact ; **Oui** → le journal porte une ligne « Réorganisation : … » par déplacement, les anciennes couches QGIS du dossier sont retirées puis rechargées en fin de run, l'ancien `detections_validation.qgs` est sous `livrable/detections/` et s'ouvre encore (chemins relatifs valides), `MNT/` et `RVT/` n'ont pas bougé, un second lancement ne propose plus rien.
- [ ] **43.6 Migration bloquée** : charger dans QGIS un TIF de `intermediaires/` d'un dossier ancien, lancer → après **Oui**, « ❌ Réorganisation incomplète — fermez les couches QGIS… » avec le déplacement en cause ; fermer la couche, relancer → la migration finit (destination déjà faite : ignorée, le reste déplacé).
- [ ] **43.7 Entrée et sortie imbriquées** : mode Indices existants avec un dossier de sortie **dans** le dossier source → l'étape 4 refuse (« Le dossier de sortie est dans le dossier source ») ; dossier source dans le dossier de sortie → avertissement dans le journal, le run part, le dossier source n'est jamais déplacé par la migration.
- [ ] **43.8 La source n'est jamais rangée** (2026-12-17) : dossier de sortie vide, y déposer une liste de dalles nommée `dalles_urls.txt`, la choisir comme « Fichier de zone… » et lancer → aucune boîte de réorganisation, le traitement démarre et lit la liste là où elle est ; une copie est écrite dans `technique/sources/`.
- [ ] **43.8 Fiabilité observée** : les verdicts saisis dans un GeoPackage de `livrable/detections/` d'un run v3 **et** ceux d'un run ancien (`detections/`) du registre comptent tous les deux dans la fiche (§42.3).
- [ ] **43.9 Qt6** : rejouer 43.1 et 43.5 sous QGIS 4 — aucun `AttributeError`.

## 44. Vue d'exécution V2 : la frise porte l'état, le journal raconte ⭐ P0

Validée le 2026-10-08. Plus de carte d'étape, plus de bandeau, plus de barre de progression : une ligne d'état au-dessus de la frise, la frise, le cadre « Par où commencer » à la fin, le journal. Le projet QGIS ne s'ouvre qu'au clic.

- [ ] **44.1 Avant le lancement** : à l'arrivée sur l'étape 5 avant tout lancement, par le rail (config : IGN, SVF + LD, Cratères), la ligne du haut dit « Téléchargement IGN · facteur de vue du ciel (SVF), détection des dépressions locales (LD) · 1 modèle » et, à droite, « prêt à lancer » ; la frise montre quatre pastilles numérotées avec leurs sous-libellés ; le journal vide porte la phrase « Le journal s'écrira ici, ligne par ligne, dès le lancement. » ; « Annuler » grisé.
- [ ] **44.2 En cours** : après « Lancer le pipeline », à droite « ● en cours · 4s » puis le chrono avance (point pulsé) ; la pastille active est encadrée, porte son compteur (« 3/12 dalles », puis « 31/43 images ») et son chrono « 1min 01s » ; **le fil qui suit la pastille active se remplit** à proportion du compteur (bleu), les fils des phases faites sont verts ; aucune barre de progression, aucun pourcentage ; la fusion LAZ (sans compteur) montre seulement son chrono.
- [ ] **44.3 Terminé** : la ligne du haut devient « ✓ Terminé en 32min 15s · aucun avertissement » en vert (gris « Annulé après … », rouge « ✗ En échec après … — voir le journal »), le chrono de droite disparaît, toutes les pastilles sont vertes avec leur durée ; le cadre « Par où commencer » apparaît sous la frise avec « Ouvrir le projet QGIS » (bleu plein), « Ouvrir le dossier » et « Rapport » côte à côte ; en bas, seulement « Log complet » et « Annuler ». Un seul format de durée partout : « 32min 15s » dans la ligne, la frise, le journal et le rapport, jamais « 0:32:15 ».
- [ ] **44.4 Projet QGIS au clic** : à la fin du run, **aucune couche n'a été ajoutée** au projet QGIS courant ; cliquer « Ouvrir le projet QGIS » → journal « ⏳ Chargement des couches dans QGIS… » puis « 📂 N couches ajoutées au projet QGIS », les mosaïques et les GeoPackages stylés apparaissent ; le bouton se grise ensuite (infobulle : déjà chargées). `livrable/projet.qgs` existe dès la fin du run, avant tout clic, et s'ouvre à la main.
- [ ] **44.5 Sans détection** : run MNT seul → cadre « Résultats » sans barre, « Ouvrir le projet QGIS » actif (les mosaïques), « Rapport » actif.
- [ ] **44.6 Relance** : lancer un second run → la ligne du haut revient aux choix, le cadre disparaît, le journal se vide, la frise repart ; les couches chargées au clic précédent sont retirées du projet au lancement (§22).
- [ ] **44.7 Qt6** : rejouer 44.1 à 44.4 sous QGIS 4 — aucun `AttributeError`.
- [ ] **44.8 Le journal reste accessible** (2026-10-08, revu le 2026-10-09) : à la fin d'un run, cliquer l'étape 2 dans le rail puis l'étape 5 → la frise, le cadre « Par où commencer » et le journal sont toujours là. Les boutons « ←  Récapitulatif » et « Journal du traitement  → » n'existent plus : voir §45.

## 45. Étapes 4 « Vérifications » et 5 « Traitement » ⭐ P0

Demandé le 2026-10-09 : l'ancienne étape « Lancer » est scindée en deux étapes du rail. L'étape 4 vérifie (bandeau, état du système, récapitulatif, workers), l'étape 5 montre l'avancement (frise, journal, cadre de fin).

- [ ] **45.1 Rail** : cinq étapes, « Vérifications » (sous-libellé « État du système & récap ») puis « Traitement » (« Frise & journal ») ; l'en-tête de l'étape 4 dit « Vérifications avant lancement » sur « Étape 4 sur 5 · État du système & récapitulatif », celui de l'étape 5 « Suivi du traitement » sur « Étape 5 sur 5 · Frise des phases & journal » ; le liseré de progression avance d'un cinquième par étape.
- [ ] **45.2 Lancer depuis l'étape 4** : config valide → le bouton du bas dit « Lancer le pipeline » (icône lecture) ; un clic passe à l'étape 5 et le run démarre (« ● en cours » à droite). Config invalide → bouton grisé, infobulle « Corrigez avant de lancer », pastille rouge sur l'étape fautive du rail.
- [ ] **45.3 Pendant le run** : à l'étape 5, « Lancer le pipeline » est grisé (infobulle « Run en cours — relance impossible »). Cliquer l'étape 4 dans le rail → pastille « Lecture seule — run en cours » dans l'en-tête, workers grisés dans les paramètres avancés, bouton du bas « Suivant  → » qui ramène à l'étape 5. Les étapes 1 à 3 gardent leur pastille et leur lecture seule.
- [ ] **45.4 Étape 5 avant tout run** : changer le mode à l'étape 1 (Téléchargement → MNT existant), puis cliquer l'étape 5 → la frise n'a plus de phase Téléchargement et la ligne du haut reprend le nouveau mode, « prêt à lancer » à droite ; « Lancer le pipeline » y lance aussi.
- [ ] **45.5 Après le run** : la frise, le cadre « Par où commencer » et le journal restent à l'étape 5 quel que soit le chemin dans le rail ; changer un réglage à l'étape 2 puis revenir ne les efface pas ; « Lancer le pipeline » (étape 4 ou 5) relance et vide le journal.
- [ ] **45.6 Aide** : F1 à l'étape 4 ouvre « Étape 4 · Vérifications », à l'étape 5 « Étape 5 · Traitement » ; le sommaire du manuel liste les deux chapitres puis « Vos résultats dans QGIS ».
- [ ] **45.7 Qt6** : rejouer 45.2 et 45.3 sous QGIS 4 — aucun `AttributeError`.

## 46. Correctifs de la 0.14.1 (défauts de la recette 0.14.0) ⭐ P0

La recette de la 0.14.0, jouée par script sous QGIS 3.44 et 4.0.3 le 2026-10-10, a relevé ces défauts ; chaque point vérifie son correctif.

- [ ] **46.1 Dalle isolée** : run IGN sur **une seule** dalle sans voisine (MNT + LD) → ✓ ; le journal technique dit « Prétraitement terminé » puis calcule le MNT. Avant : « _merged.laz introuvable » (la dalle COPC copiée sous `_merged.laz` était refusée par le fournisseur pdal de QGIS). Rejouer dans un dossier de sortie d'une 0.14.0 où ce run avait échoué : le `_merged.laz` en cache est réécrit, le run aboutit.
- [ ] **46.2 Export PDF sous Qt6** : QGIS 4, Manuel → « Exporter en PDF » → un PDF de plus de 100 Ko, toutes les pages lisibles, et la boîte « Manuel enregistré ». Avant : fichier vide (`print_` inconnu de PyQt6).
- [ ] **46.3 Chapitre Résultats sous Qt6** : QGIS 4, Manuel › « Vos résultats dans QGIS » → aucune barre de défilement horizontale (l'arborescence débordait de 5 px).
- [ ] **46.4 Légende du seuil** : fiche d'une classe dont le seuil réglé diffère de celui du modèle → la légende finit par « Seuil réglé à 0,40 (modèle : 0,26). », avec un point final, pas une virgule.
- [ ] **46.5 `fichier_tri.txt`** : run IGN ou LAZ locaux dans un dossier vide → à la racine, seulement `livrable/` et `technique/` ; la liste triée est dans `technique/sources/fichier_tri.txt`.
- [ ] **46.6 Erreur fatale sans trace Python** : provoquer une erreur fatale (dossier de sortie verrouillé, §28.7, ou URL de dalle invalide) → le journal de l'assistant affiche « Erreur fatale du pipeline : … » sans `Traceback (most recent call last)` ; la trace complète reste dans `technique/journaux/pipeline_log_<date>.txt`.
- [ ] **46.7 Indices existants sans détection** : mode Indices existants, aucune entité cochée → ✓ « Terminé », les TIF et la mosaïque publiés, le journal dit « Publication des indices n/N ». Avant : « ✗ En échec · aucune dalle n'a produit de sortie » et « Préparation des images ».
- [ ] **46.8 Journal lisible** : relancer un run IGN dans le même dossier → « Dalle 2/2 déjà présente » (plus « téléchargée ») ; les modèles sont nommés par leur nom d'affichage (« Cratères d'obus (LD) »), jamais par leur identifiant (`crateres_seg_ld_v1`), dans le journal et dans les durées du rapport.
- [ ] **46.9 Qt6** : rejouer 46.1, 46.6 et 46.7 sous QGIS 4.

## 47. Cache des détections : seuil changé, dossier d'une version précédente ⭐ P0

Le cache `technique/detection/<modèle>/raw_detections/` porte une clé (`cle_cache.json`) : fichiers du modèle, SAHI, seuils, IoU, moteur de détection. Clé différente ou absente → les images en cache sont purgées et ré-analysées.

- [ ] **47.1 Seuil abaissé, même dossier** : lancer une détection (un modèle, une ou deux dalles), puis relancer dans le même dossier de sortie avec un seuil de confiance plus bas (étape 3, réglages avancés de l'entité) → le journal dit « Computer Vision [<modèle>] : N image(s) en cache calculée(s) avec un autre modèle, d'autres seuils ou un autre moteur — purgée(s), ré-inférence », les images sont réellement ré-analysées (durée du modèle mesurée en fin de run), et la couche compte plus d'objets qu'au premier lancement. Avant : les détections du premier lancement étaient resservies, seuil sans effet.
- [ ] **47.2 Relance identique** : relancer sans rien changer, dans le même dossier → pas de message de purge, le journal dit « inférence sautée » et aucune durée de modèle n'est annoncée (0 image analysée) ; le résultat est identique.
- [ ] **47.3 Dossier écrit par la 0.14.1** : relancer, avec cette version, dans un dossier de sortie produit par la 0.14.1 (détections déjà présentes, sans clé) → le journal annonce la purge et la ré-inférence ; `technique/detection/<modèle>/raw_detections/cle_cache.json` apparaît. Une relance suivante, identique, réutilise le cache (47.2).
- [ ] **47.4 Qt6** : rejouer 47.1 sous QGIS 4.

## 48. Détection impossible : moteur absent ou en échec ⭐ P0

Lot 0d du chantier d'accélération (2026-10-15). Sans le moteur de détection livré avec l'extension, il n'y a pas de repli (onnxruntime n'est installé ni dans QGIS 3.44 ni dans QGIS 4.0) : l'échec doit se voir partout.

- [ ] **48.1 Moteur absent** : renommer `data/third_party/cv_runner_onnx/windows/cv_runner_onnx.exe` du profil en `.exe.bak`, ouvrir l'étape 4 avec une entité cochée → l'état du système est rouge (`python:onnxruntime` critique) et le bandeau dit « l'environnement n'est pas prêt ». Le bouton reste actif (le préflight de l'étape 4 informe, comme en 0.14.1) : « Lancer le pipeline » s'arrête aussitôt sur « Préflight check : au moins une vérification CRITIQUE a échoué », sans rien écrire d'autre que `technique/journaux/pipeline_log_<ts>.txt`.
- [ ] **48.2 Moteur en échec** : copier `C:\Windows\System32\where.exe` à la place de `cv_runner_onnx.exe` (il refuse l'option `--config`), lancer un run Indices existants (une dalle, Cratères) → la ligne du haut dit « ✗ Détection impossible après … : moteur de détection en échec (…) » en rouge, jamais « ✓ Terminé » ; le journal a une ligne ✗ « Détection impossible » avec le renvoi « voir Manuel › Dépannage › La détection est impossible » ; aucun GeoPackage dans `livrable/detections/` ; les TIF de `livrable/indices/` sont publiés.
- [ ] **48.3 Traces** : après 48.2, `livrable/traitement.json` porte `"cv_engine": "none"` et `"cv_motif"` sans chemin du poste ; « Rapport » ouvre un rapport qui dit « Traitement terminé sans détection », puis « Détection impossible : … », et la colonne d'analyse du modèle dit « détection impossible ».
- [ ] **48.4 Retour du moteur** : remettre le vrai `cv_runner_onnx.exe`, relancer dans le même dossier → ✓ Terminé, détections produites, `traitement.json` porte `"cv_engine": "binaire"` et plus de `cv_motif`.
- [ ] **48.5 Un modèle sur deux en échec** (seulement si une structure est couverte par deux modèles installés, en comparaison) : faire échouer l'un des deux → la ligne de fin, le journal et le rapport nomment le modèle en échec (« « Modèle … » : … ») et disent que les autres modèles ont détecté normalement, jamais « aucune détection n'a été cherchée ».
- [ ] **48.5 Qt6** : rejouer 48.2 et 48.4 sous QGIS 4 — aucun `AttributeError`.

## 49. MNT reproductible : fusion en un passage ⭐ P0

Lot 1 du chantier d'accélération (2026-10-15) : la fusion d'une dalle avec ses voisines est un seul `pdal pipeline --stream`, tout en lecture ordonnée ; l'ancienne fusion reste derrière `ARCHEO_FUSION_LEGACY=1` pendant une version.

- [ ] **49.1 Reproductible** : deux runs LAZ locaux (bloc 3×3, MNT seul) dans deux dossiers vides → les `technique/intermediaires/*_merged.laz` ont le même sha256 deux à deux (`Get-FileHash`), les `livrable/indices/MNT/tif/*.tif` aussi.
- [ ] **49.2 Dossier d'une version précédente** : relancer dans un dossier de sortie écrit par la 0.14.1 → le journal dit « ⚠️ Méthode de calcul mise à jour → cache des intermédiaires invalidé », aucune ligne « LAZ fusionné réutilisé » ; fusionnés et MNT recalculés ; chaque `*_merged.inputs.json` porte `"fusion": "flux-2"`.
- [ ] **49.3 Dalle isolée, dalle de bord** : run sur une dalle seule (`dalle_A.txt`) puis sur une zone de bord (`zone_ACB.txt`) → ✓, MNT produit, aucune ligne « Échec merge ».
- [ ] **49.4 Voisine illisible** : en LAZ locaux, remplacer une voisine par une copie tronquée de 1 Mo → ✓ ; le journal technique dit « voisine(s) illisible(s) écartée(s) → nouvelle fusion » pour les dalles qui la touchent.
- [ ] **49.5 Trace** : `livrable/traitement.json` porte `pdal_version` (« 2.10.0 … » sous QGIS 4.0.3, « 2.9.0 … » sous QGIS 3.44) et `"fusion_laz": "flux-2"`.
- [ ] **49.6 Interrupteur** : lancer QGIS avec `ARCHEO_FUSION_LEGACY=1` (ou `true`, `oui`) dans l'environnement et relancer dans le même dossier → « Méthode de calcul mise à jour », `technique/intermediaires/` contient de nouveau des `*_neighbor_N.laz`, `traitement.json` porte `"fusion_laz": "pdal-merge"`.
- [ ] **49.8 Annulation pendant une voisine illisible** : LAZ locaux 3 × 3 avec une voisine tronquée (49.4), « Annuler » pendant « Validation PDAL profonde » → le traitement s'arrête en moins d'une minute, sans attendre la relecture des autres voisines ; aucun `.partial`.
- [ ] **49.7 Qt6** : rejouer 49.1 et 49.2 sous QGIS 4.

## 50. Téléchargement : note « vérifiée » et fichier `.partial` ⭐ P0

Lot 3 du chantier d'accélération (2026-10-15) : une dalle lue en entier reçoit une note `<dalle>.verifie.json` (taille + date) et n'est plus relue ; un téléchargement s'écrit dans `<dalle>.partial`.

- [ ] **50.1 Relance dans le même dossier** : deux lancements `ign_laz` ou LAZ locaux dans le même dossier → `technique/sources/dalles/` porte un `.verifie.json` par dalle ; le journal du 2ᵉ lancement dit « déjà présente (vérifiée) » pour chaque dalle et aucune ligne « Validation PDAL profonde ».
- [ ] **50.2 Dalle modifiée** : ajouter un octet à une dalle, relancer → elle est relue en entier (« Validation PDAL profonde ») puis, si elle est tronquée, retéléchargée.
- [ ] **50.3 Interruption** : fermer QGIS pendant un téléchargement → seul `<dalle>.partial` est sur le disque, aucun LAZ sous le nom final ; relancer → le `.partial` est supprimé et la dalle retéléchargée en entier.
- [ ] **50.4 Qt6** : rejouer 50.1 sous QGIS 4.
- [ ] **50.5 Note impossible à écrire** : rendre `technique/sources/dalles/` en lecture seule après le téléchargement, relancer → le journal complet dit « Note « vérifiée » de … non écrite (…) : la dalle sera relue en entier à la prochaine relance » et le traitement continue.
- [ ] **50.6 Dalle qui n'avance plus** (2026-10-19, vu sur data.geopf.fr : 19 Mo reçus puis un filet d'octets pendant 8 min, aucune reprise) : sur un vrai lancement de plusieurs dalles, si une dalle reste sans progression, le journal complet doit porter au plus 2 min après « ⚠️ <dalle> : aucun octet reçu depuis 120 s, connexion coupée » puis « Tentative 1/3 échouée … » et « 📥 Reprise de <dalle> à l'octet N sur M », et la dalle finit par « Validation PDAL rapide » ; la ligne ⚠️ renvoie à « Le téléchargement échoue » dans le journal de l'assistant. Impossible à simuler dans QGIS (liste blanche des hôtes) : le cas est couvert par `tests/unit/test_telechargement_blocage.py` (serveur local qui n'envoie qu'un octet par seconde).
- [ ] **50.7 Annulation pendant un blocage** : annuler pendant qu'une dalle n'avance plus → « Traitement annulé » en une à deux secondes, aucun `.partial` laissé dans `technique/sources/dalles/`.

## 51. Moteur d'indices intégré : mêmes images, sans Processing ⭐ P0

> **Contexte** (0.15.0, lots 4 et 6 du chantier d'accélération) : les indices sont calculés par le plugin avec une
> copie figée de la bibliothèque rvt (`src/pipeline/ign/products/rvt_embarque/`, `LICENSE` et `NOTICE` Apache 2.0).
> Les images doivent être identiques à celles de la version précédente — la preuve automatique est le banc N2 —,
> sauf MSTP et M-HS 8 bits (§ 52).

- [ ] **51.1 LD** : un traitement avec la dominance locale → le journal complet du dossier de sortie (`technique/journaux/pipeline_log_*.txt`) porte, pour chaque dalle, `[PARAMS RVT/LD] … moteur=interne` ; l'image LD ressemble à celle d'un dossier calculé par la version précédente.
- [ ] **51.2 Ancien calcul forcé** : QGIS lancé depuis une console où `set ARCHEO_INDICES_MOTEUR=processing`, même traitement dans un autre dossier → `moteur=processing` dans le journal, mêmes images (l'extension rvt-qgis est alors requise).
- [ ] **51.4 Produits seuls** : HS, SVF, OPNS, SLO et SLRM cochés → `moteur=interne` sur leur ligne `[PARAMS RVT/…]` ; un MNT existant de plus de 2 801 px de côté (régime « large ») → le journal dit « au-delà d'une dalle standard : chaque produit recalcule ses couches ».
- [ ] **51.5 Compositions** : VAT, CVAT, PRISM et CRIM cochés avec les indices simples → `moteur=interne` sur leurs lignes ; les quatre images ressemblent à celles de la version précédente (preuve au pixel : banc N2).
- [ ] **51.3 Qt6** : rejouer 51.1 sous QGIS 4.

## 52. MSTP à la luminosité réglée ; M-HS 8 bits à l'élévation réglée ⭐ P0

> **Contexte** (0.15.0) : rvt-qgis arrondissait la luminosité du MSTP à l'entier et ignorait l'élévation et
> l'exagération du M-HS 8 bits. Les deux sont maintenant appliquées ; les noms de dossier ne changent pas, une note
> `<intermédiaire>.calcul` fait recalculer une fois un intermédiaire d'avant.

- [ ] **52.1 MSTP par défaut à 0,9** : « ↺ » dans l'onglet MSTP → la luminosité vaut 0,9 ; le MSTP calculé s'écrit dans `MSTP_L3-21_M23-203_B100-400_Li0p9` et, à côté de celui d'un dossier de la version précédente dans QGIS, il est un peu plus sombre (10 niveaux sur 255 au plus), avec les mêmes formes et les mêmes couleurs.
- [ ] **52.1 bis MSTP à 1,2** : luminosité 1,2 → dossier `…_Li1p2`, plus clair que celui de la version précédente (17 niveaux au plus) ; dans un dossier de la version précédente, recalculé une fois.
- [ ] **52.2 Relance dans un dossier d'une version précédente** : relancer à l'identique → le journal complet porte `[PARAMS RVT/MSTP]` et `[PARAMS RVT/M_HS]` pour chaque dalle (recalculés), et « réutilisé (cache intermédiaire) » pour les autres indices ; `technique/intermediaires/` gagne un `.calcul` par MSTP et par M-HS.
- [ ] **52.3 M-HS 8 bits à 50°** : élévation 50° → les ombres sont plus courtes qu'à 35° ; à 35°, l'image est celle de la version précédente.
- [ ] **52.4 Réglages avancés › M-HS** : « Nombre de directions » est masqué quand « Sauver en 8 bits » est coché, réapparaît quand il est décoché ; après « Réinitialiser » et après un chargement de configuration, l'état suit la case ; le dossier reste `M_HS_D16_E35_V1`.
- [ ] **52.4 bis Nom du M-HS 8 bits** : configuration avec `mdh.num_directions = 8` et « Sauver en 8 bits » coché → le dossier produit est `M_HS_D16_E35_V1` (le nombre de directions ne compte pas en 8 bits, le nom ne le porte plus) ; décoché → `M_HS_D8_E35_V1_F32`. Un dossier d'une version précédente qui porte `M_HS_D8_E35_V1` reste en place et le nouveau est écrit à côté (manuel, Résultats › Un dossier d'une version précédente).
- [ ] **52.5 Qt6** : rejouer 52.4 sous QGIS 4.
- [ ] **52.6 Mode de secours** : lancer QGIS avec `ARCHEO_INDICES_MOTEUR=processing`, MNT existant, MSTP et OPNS négative → calculés par rvt-qgis, `technique/intermediaires/` porte un `.calcul` « processing » à côté de chacun ; relancer → « réutilisé (cache intermédiaire) » pour les deux ; relancer sans la variable → recalculés une fois par le moteur intégré. Avec M-HS 8 bits à 100 directions dans la configuration → refusé à l'étape 4 (« hors des bornes du calcul ») dans ce mode seulement.

## 53. Sans l'extension rvt-qgis ⭐ P0

> **Contexte** (0.15.0) : les 12 indices sont calculés avec la bibliothèque rvt intégrée ; l'extension n'est plus
> requise, et l'avoir installée ne change rien (le `rvt` de l'extension et celui du plugin ne se partagent jamais).

- [ ] **53.1** Désactiver « Relief Visualization Toolbox » dans le gestionnaire d'extensions, redémarrer QGIS, cocher les 12 indices → étape 4 : « Moteur d'indices intégré » ✓, aucune ligne « Algorithmes RVT (Processing) » ; le traitement publie les 12 indices ; à l'installation du plugin, QGIS ne propose plus d'installer l'extension.
- [ ] **53.2** Réactiver l'extension, refaire le même traitement dans un autre dossier → mêmes images (deux TIF au hasard, identiques dans QGIS ; la preuve au pixel est le N3, scénarios 8 et 9).
- [ ] **53.3** Le ZIP livré contient `src/pipeline/ign/products/rvt_embarque/LICENSE` et `NOTICE` ; Aide › Installer et Glossaire citent le ZRC SAZU et l'Université de Ljubljana ; le rapport de traitement aussi (Sources).
- [ ] **53.4 Qt6** : rejouer 53.1 sous QGIS 4.

## 54. Réglages qui font ce qu'ils annoncent (audit du 2026-10-16) ⭐ P0

> **Contexte** : chaque réglage de l'assistant a été changé seul et mesuré au pixel (`tests/unit/test_effet_reglages*.py`).
> Les points ci-dessous rejouent dans QGIS les correctifs qui en sont sortis, un par paragraphe.

- [ ] **54.1 Pente en pourcentage** : SLO coché, unité **Pourcentage**, sortie 8 bits → dossier `SLO_U2_V1` ; l'image ressemble à celle en degrés (plat blanc, talus noirs), elle n'est plus presque blanche. Décocher « Sauver en 8 bits », relancer dans un autre dossier → l'outil d'identification donne 36 sur une pente de 20° (pas 0,35). Une configuration d'une version précédente rouverte avec « Pourcentage » garde « Pourcentage ».
- [ ] **54.2 Bascule 8 bits ↔ flottant à la relance** : HS et SVF cochés, lancement ; décocher « Sauver en 8 bits » dans les deux onglets, relancer **dans le même dossier de sortie** → le journal complet porte `[PARAMS RVT/HS]` et `[PARAMS RVT/SVF]` (recalculés, pas « réutilisé ») ; `livrable/indices/` gagne `HS_Az315_E35_V1_F32/` et `SVF_R10_D16_V1_N0_F32/` à côté des dossiers 8 bits, inchangés ; l'outil d'identification lit des valeurs décimales dans les `_F32`.
- [ ] **54.3 Compositions en flottant** : VAT, PRISM et CVAT cochés, « Sauver en 8 bits » décoché dans leurs trois onglets → `livrable/indices/` contient `VAT_T0_B0_F32/`, `PRISM_T0_F32/` et `CVAT_F32/`, chacun avec ses TIF en Float32 (valeurs de 0 à 1) ; le journal ne porte plus « VAT non créé », « PRISM non créé » ni « CVAT : aucun raster produit ».
- [ ] **54.4 Pas du MSTP** : MSTP aux réglages par défaut → dossier `MSTP_L3-21_M23-203_B100-400_Li0p9`, comme avant. Pas de l'échelle locale à 4, relance **dans le même dossier de sortie** → le journal complet porte `[PARAMS RVT/MSTP]` (recalculé, pas « réutilisé ») et `livrable/indices/` gagne `MSTP_L3-21_M23-203_B100-400_Li0p9_P4-18-60/`, à côté du premier, inchangé.
- [ ] **54.5 Openness négative et sans-donnée** : MNT existant avec une zone sans donnée (plan d'eau masqué, bord de dalle étrangère), OPNS type **Négative** → au bord du vide, plus d'anneau clair ou sombre inventé ; le vide reste transparent. Relancer dans un dossier calculé par une version précédente → le journal complet porte `[PARAMS RVT/OPNS]` pour chaque dalle (recalculé une fois), puis « réutilisé » à la relance suivante.
- [ ] **54.6 Bornes des réglages** : onglet LD → la résolution angulaire ne descend pas sous 4 ni ne dépasse 32, les rayons vont de 1 à 100, la hauteur de 0,5 à 20 ; monter le rayon min au-dessus du rayon max relève le max d'autant (et baisser le max sous le min baisse le min), dès l'ouverture de l'onglet. SLRM : rayon de 10 à 50. M-HS : directions de 2 à 64. SVF et OPNS : une configuration avec `svf.radius = 60` ou `opns.num_directions = 100` → refusée à l'étape 4 (« Indice SVF / « Rayon » : 60 hors des bornes du calcul (10 à 50) »), plus de ligne « ramené à 50 » au calcul. Une configuration dont `ldo.angular_res` vaut 2 (éditée à la main dans `last_ui_config.json`, QGIS fermé) → à l'ouverture de l'assistant, un message « Réglage ramené dans ses bornes : LD / « Résolution angulaire » : 2 lu dans la configuration, hors des bornes du réglage (4 à 32) — 4 retenu. » ; l'étape 2 montre 4. De même, `crim.colormap` à `viridis` (non proposé) → « CRIM / « colormap » : viridis lu dans la configuration, n'est pas proposé (OrRd, Reds_r, YlOrRd, Greys_r, gist_earth) — OrRd retenu. », l'onglet CRIM montre « Orangé → rouge (OrRd) » et le dossier produit est `CRIM_COrRd_…`. Un refus de l'étape 4 (bandeau « Indice … hors des bornes du calcul ») pose sa pastille sur l'étape 2, pas sur l'étape 1.
- [ ] **54.7 Champs sans effet** : onglet MSTP → plus de « Facteur VE ». Mode **MNT existant**, réglages avancés → la carte Tuilage ne montre plus la marge, seulement la ligne de diagnostic ; mode **LAZ local** → la marge revient. Infobulle de « Suppression du bruit » (SVF, OPNS) : « « 1 » (faible) n'agit qu'à partir d'un rayon de 15 px ».
- [ ] **54.8 Aire minimale d'une entité** : Parcellaire, Talus et fossés et Chemins creux cochés ; réglages avancés de **Parcellaire** seulement : aire minimale 500 m² → après le traitement, `parcellaire.gpkg` ne garde que des polygones de 500 m² et plus, et `chemins_creux.gpkg` / `talus_et_fosses.gpkg` ont le même nombre de détections qu'avec l'aire à 0 (comparer avec un traitement aux réglages par défaut, même dalle). Le journal complet porte « aire minimale de l'entité parcellaire : 500 m² ». Le cadre « Par où commencer » et `rapport.html` annoncent pour Parcellaire le nombre d'entités de `parcellaire.gpkg` (31 et non 44 sur la dalle du banc).
- [ ] **54.9 Confiance min du regroupement** : Regroupement de cratères coché, « Confiance min » de 0,40 à 0,60 → le journal complet porte, à la ligne du regroupement, `min_confidence=0.6` et une extension `[0.49, 0.6[` (au lieu de `[0.29, 0.6[`) ; les zones sont plus petites ou moins nombreuses qu'à 0,40. Infobulle du champ : « Seuil des détections qui ouvrent une zone… ». Changer ensuite un autre champ du regroupement (distance, taille) : aucune erreur Python dans QGIS, et le journal porte les deux valeurs saisies.
- [ ] **54.10 Noms et textes** : LAZ local à résolution 1 m → `livrable/indices/MNT/tif/…_MNT_A_1M00_LAMB93_IGN69.tif` (à 0,5 m : `…_0M50_…`, comme avant) ; relancer ce même lot à 0,5 m dans le même dossier → le dossier `MNT/tif/` ne garde que les `…_0M50_…`, et `index_MNT.vrt` est à 0,5 m (Propriétés › Information). MNT existant fourni à 1 m → `…_MNT_A_1M00_…`. `rapport.html`, tableau des produits : le MNT dit « résolution 1 m, points retenus : Classification = 2 OR … », la densité « résolution 1 m », la couverture « zones mal couvertes sous 30 % » ; un M-HS 8 bits dit « trois éclairages composés ». Étape 4 › Paramètres avancés : 3 workers par défaut, et la note dit que MNT et indices sont calculés une dalle après l'autre.
- [ ] **54.11 MNT au bon endroit** : LAZ local de 3 × 3 dalles, MNT, densité et HS → la densité publiée a son coin sur un mètre entier (Propriétés › Information : origine sans décimale) ; le journal complet porte, pour chaque dalle, « MNT : grille calée sur … (multiples de 0.5 m) » ; dans QGIS, le MNT publié et le MNT de travail (`technique/intermediaires/…_merged_MNT.tif`) ombrés se superposent exactement au 1:200 (pas de saut d'un quart de mètre en basculant). Relancer le même lot avec une marge de 40 % dans un autre dossier → MNT publiés identiques (différence nulle hors des 50 m de bord). Relancer un dossier d'une version précédente → « ⚠️ Méthode de calcul mise à jour », MNT et indices recalculés une fois.

## 55. Fusion filtrée : le nuage fusionné ne garde que les points du filtre ⭐ P0

> **Contexte** (0.15.0, 2026-10-17) : la fusion en flux applique le filtre des points de l'étape 2 ; le nuage
> fusionné de `technique/intermediaires/` ne contient plus la végétation. Mesuré : MNT 170 → 42 s, 10,7 → 6,3 Go,
> MNT et densité identiques au pixel. Les bornes du nuage avant filtrage sont dans `<dalle>_merged.inputs.json`.

- [ ] **55.1 Nuage filtré** : LiDAR local, une dalle de forêt, MNT et densité → `technique/intermediaires/<dalle>_merged.laz` pèse bien moins que la dalle source (de l'ordre du quart en forêt) ; `pdal info --metadata` donne un nombre de points de l'ordre de celui des classes du filtre ; `<dalle>_merged.inputs.json` porte `"fusion": "flux-2"`, `"filtre"` en syntaxe PDAL (`Classification == 2 || …`) et `"bornes"` (quatre nombres).
- [ ] **55.2 Mêmes images** : le MNT et la densité publiés sont identiques au pixel à ceux d'un traitement de la même dalle fait avant ce changement avec la même grille (comparer dans QGIS par la calculatrice raster, différence nulle partout).
- [ ] **55.3 Filtre non reconnu** : filtre des points `Classification IN (2, 6)` → le journal porte « ⚠️ Filtre des points non reconnu … : fusion sans filtre » avec le renvoi « voir Manuel › Dépannage › Le filtre des points n'est pas reconnu » ; le nuage fusionné garde tous les points (`"filtre": null` dans le sidecar) ; le MNT est produit quand même.
- [ ] **55.4 Relance dans un dossier d'une version précédente** : relancer dans un dossier 0.14.1 → « Méthode de calcul mise à jour → cache des intermédiaires invalidé », fusions et MNT refaits une fois, puis « réutilisé (cache intermédiaire) » à la relance suivante.

## 56. Détection sur la carte graphique (DirectML) ⭐ P0

> **Contexte** (0.15.0, 2026-10-18, vague 3) : option de l'étape 4, décochée par défaut, Windows seulement.
> Le binaire est compilé avec `onnxruntime-directml` 1.24.4 (sa partie processeur = mêmes détections qu'avant).
> Sonde par poste sur la première image (processeur puis chaque carte), carte retenue si plus rapide et mêmes
> détections ; décision mémorisée dans `archeologia/carte_graphique.json` du profil ; repli processeur annoncé.
> Banc 2026-10-15 : ×7,5 sur l'IA, 13 546/13 546 objets finaux retrouvés, écart de confiance ≤ 0,009.

- [ ] **56.1 Cochée par défaut** (révisé le 2026-10-26) : profil neuf, étape 4 › Réglages du poste → « Détection sur la carte graphique » cochée, aperçu replié « … · carte graphique : oui » ; décochée, un run ne porte aucune ligne « carte graphique » dans le journal et `traitement.json` n'a pas de clé `appareil`.
- [ ] **56.2 Première sonde** : cocher l'option, indices existants (LD) avec un modèle, dossier neuf → au premier modèle, juste sous « Modèle 1/N » et avant la ligne « ↳ Image … » (2026-11-02 : la progression attend la décision de la sonde), le journal porte une ligne « ⚡ détection sur la carte graphique « <nom de la carte> » : première image en X s contre Y s sur le processeur, N détection(s) retrouvée(s), écart de confiance max 0,0xx » (X nettement < Y) ; la fin du modèle dit « … images analysées en … sur la carte graphique » ; `rapport.html` colonne Analyse « sur la carte graphique « <nom> » » ; `traitement.json` › `cv_runs[].appareil = "carte_graphique"` et `carte` ; `archeologia/carte_graphique.json` du profil porte une entrée datée.
- [ ] **56.3 Mêmes détections** : comparer le GeoPackage du modèle avec celui d'un run identique sans l'option (dossier à part) : mêmes objets, écarts de confiance ≤ 0,01 sauf bascules au seuil.
- [ ] **56.4 Décision mémorisée** : relancer le même modèle dans un nouveau dossier → pas de sonde, ligne « détection sur la carte graphique « <nom> » (vérifiée sur ce poste) » dès la première image ; durée par image divisée d'autant que 56.2.
- [ ] **56.5 Carte écartée** : sur un poste à carte intégrée seule (ou en bureau à distance), même scénario → « ⚠️ « Modèle » : carte graphique écartée : <carte> : pas plus rapide que le processeur (…) ; détection sur le processeur » avec le renvoi « voir Manuel › Dépannage › La carte graphique n'est pas utilisée » ; la relance suivante dit « écartée sur ce poste le JJ/MM/AAAA (…) ; nouvel essai après 7 jours » sans sonder.
- [ ] **56.6 Sans carte** : poste sans carte (machine virtuelle) → « carte graphique demandée, mais aucune carte graphique utilisable sur ce poste » ; détection sur le processeur, run complet.
- [ ] **56.7 Binaire sans DirectML** : remplacer l'exe par un build `--cpu` → « le moteur de détection livré ne la prend pas en charge » ; `test_binaire_windows_avec_directml` rouge.
- [ ] **56.8 Comparaison A/B** : deux modèles sur une entité, option cochée → chaque modèle a sa propre ligne de sonde et sa propre entrée mémorisée (clé par modèle).

## 57. Niveaux « possible » et « douteux » décochés à l'ouverture ⭐ P1

> **Contexte** (2026-10-19) : dans la légende des couches de détections, seuls « très probable » et « probable »
> sont cochés à l'ouverture ; « possible » et « douteux » restent dans la légende, décochés. Rien n'est filtré.

- [ ] **57.1 Projet** : ouvrir `livrable/projet.qgs` d'un traitement avec détection → chaque couche de détections montre ses quatre niveaux dans la légende, « Possible » et « Douteux » décochés, les deux autres cochés ; cocher « Douteux » fait apparaître les contours clairs sans recharger.
- [ ] **57.2 Chargement direct** : depuis la vue d'exécution, « Ouvrir le projet QGIS » → même état des cases.
- [ ] **57.3 Rien de perdu** : le nombre d'entités de la couche (propriétés › Information, ou la table d'attributs) et le bilan de fin de traitement comptent aussi les détections possibles et douteuses.
- [ ] **57.4 Modèle sans fiabilité** : une couche catégorisée par tranches de score (`conf_bin`) garde toutes ses tranches cochées.
- [ ] **57.5 Parcellaire** (2026-11-10) : dans un traitement avec parcellaire (Fénétrange), la couche « Parcellaire » s'ouvre avec « Possible » **coché** (« Douteux » décoché) ; les autres structures du même traitement (enclos, charbonnières, talus) gardent « Possible » décoché — projet `.qgs` comme « Ajouter au projet QGIS courant ».

## 58. Manuel : schéma de la chaîne, légende, Qt6, renvois du journal ⭐ P1

> **Contexte** (2026-10-20, audit du manuel) : schéma de la chaîne de traitement au chapitre « Premier traitement »,
> capture de la légende refaite (niveaux décochés), débord du chapitre « Vos résultats » sous QGIS 4 corrigé,
> rubrique « Méthode de calcul mise à jour », renvoi « Erreur PDAL ou mémoire » branché sur les vrais messages.

- [ ] **58.1 Schéma** : Manuel › Premier traitement → le schéma suit la liste des cinq phases, texte net à 100 % et à 150 % d'échelle d'écran ; un clic l'ouvre en grand.
- [ ] **58.2 Qt6** : sous QGIS 4, Manuel › Vos résultats dans QGIS → aucune barre de défilement horizontale ; la capture de la légende montre « possible » et « douteux » décochés.
- [ ] **58.3 Renvoi du cache** : relancer dans un dossier calculé par une version précédente → la ligne « ⚠️ Méthode de calcul mise à jour » finit par « voir Manuel › Dépannage › Méthode de calcul mise à jour » ; le clic ouvre la rubrique.
- [ ] **58.4 Libellés** : les noms cités au manuel existent à l'écran : « ↺ Défauts » (étape 2), « Regrouper en zones » (étape 3), les lignes du panneau « État du système » (étape 4), les modes du bandeau (étape 1).

## 59. Correctifs de la recette du 2026-10-21 (séance B) ⭐ P0

> **Contexte** : sur le run `D:\pipeline_results\test` (9 dalles IGN, machine chargée), le MNT d'une dalle a été calculé
> sans interpolation sans le dire, une annulation pendant un téléchargement bloqué a pris 40 s, et la fin de la
> détection annonçait 2 742 « zones » pour 310 détections dans les couches.

- [ ] **59.1 MNT de repli** : si le journal complet porte « Échec création MNT avec pdal:exportrastertin (tentative 1/2) », il porte ensuite soit le MNT calculé à la seconde tentative, soit « (tentative 2/2) » puis, dans le journal de l'assistant, « ⚠️ MNT de la dalle … calculé sans interpolation » avec le renvoi « voir Manuel › Dépannage › Erreur PDAL ou mémoire ». À côté du MNT de travail (`technique/intermediaires/…_MNT.tif`), un fichier `.repli` ; relancer dans le même dossier → ce MNT seul est recalculé, le `.repli` disparaît.
- [ ] **59.2 Annulation pendant un téléchargement** : annuler pendant le téléchargement des dalles (idéalement pendant une dalle lente) → « Traitement annulé » en une à deux secondes. Relancer aussitôt dans le même dossier → le téléchargement repart sans erreur, aucune dalle tronquée.
- [ ] **59.3 Compte de fin de détection** : la ligne « 🔍 Détection terminée : N détections dans les couches » donne la somme des entités des GeoPackages, égale à la somme du bilan « Par où commencer ».

## 60. Seuil abaissé : « douteux » mesuré, fusion en deux passes, critère de l'axe ⭐ P1

> **Contexte** (2026-10-22, rapport sur l'évaluation des linéaires) : un seuil abaissé sous celui du modèle
> prolongeait « possible » sur des polygones vrais à 13 % et tirait les bons polygones vers le bas par fusion ;
> les linéaires sont désormais évalués par la distance de l'axe (5 m) et par polygone fusionné.

- [ ] **60.1 Seuil abaissé** : parcellaire à 0,16 (seuil du modèle 0,26), indices existants → la légende porte « Douteux · sous le seuil du modèle » décoché et « Possible » commence toujours à 0,26 ; le journal complet (bouton « Log complet ») porte « Computer Vision: fiabilité parcellaire : douteux dès 0.16 · possible dès 0.26 · probable dès 0.35 · quasi_certain dès 0.55 » ; l'infobulle d'une détection douteuse commence par « Sous le seuil du modèle : » (mesurée ou non mesurée).
- [ ] **60.2 Deux passes** : comparer avec un run au seuil du modèle (autre dossier) : les polygones ≥ 0,26 sont les mêmes dans les deux runs, en nombre (à 5 % près) et en forme (la plupart au bit près ; quelques contours bougent parce que le moteur de détection tourne au plancher du run, 0,16 contre 0,245, et fusionne ses fenêtres un peu différemment) ; aucun polygone ≥ 0,26 n'est absorbé ni tiré vers le bas par un ajouté, et les ajoutés (< 0,26) sont des polygones distincts. Journal complet : « Fusion intra-classe 'parcellaire' : N polygones (deux passes au seuil du modèle 0.26) ».
- [ ] **60.3 Champs** : la table d'attributs porte `n_membres`, `conf_max`, `longueur_m` ; survoler un polygone à `n_membres` > 1 → « Polygone fusionné de N fragments, le plus sûr à 0,xx » dans l'infobulle ; un modèle de boîtes (ponctuelles) n'a pas cette ligne.
- [ ] **60.4 Fiches** : fiche du modèle linéaires → section « MÉTRIQUES D'ÉVALUATION — CRITÈRE AXE », ligne « Critère : axe de la détection à 5 m au plus de l'axe annoté, comptée par polygone fusionné … » ; fiche de classe parcellaire : niveaux conformes au `model_card`, « Tester un seuil » sous 0,26 montre « douteux » sous le seuil du modèle.
- [ ] **60.5 Modèle au critère objet** : cratères à 0,2 (seuil 0,29) → « Douteux » s'étend à 0,2 comme avant, sans mention « sous le seuil du modèle ».

## 61. Interface rationalisée — lot 1, le lexique ⭐ P1

> **Contexte** (2026-10-24, audit UI/UX, proposition A) : un seul mot par objet dans toute l'interface, le journal
> et le rapport : traitement (plus « pipeline », « run »), produits et indices de visualisation (décision du 2026-10-25 ; plus « images du relief »),
> structures (plus « entités »), dalles (plus « tuiles »), Aide (plus « Manuel » à l'écran), dalles en parallèle
> (plus « workers »). Les produits sont nommés sigle + ce qu'ils montrent (« LD · Structures en relief »).

- [ ] **61.1 Rail et titres** : le rail dit « Vos données · Visualisation du relief · Structures à chercher · Prêt à lancer · Traitement » ; chaque titre d'étape suit (« Vos données », « Quels produits voulez-vous ? »…) ; rien ne déborde du rail de 210 px sous QGIS 3 et 4.
- [ ] **61.2 Frise de l'étape 1** : les quatre points de départ s'appellent « Dalles IGN à télécharger », « Nuages LiDAR », « MNT existant », « Indices de visualisation existants », avec leur exigence en sous-libellé ; le bouton « Choisir sur la carte » remplace « Sélectionner les dalles ».
- [ ] **61.3 Boutons** : « Lancer le traitement » (étape 4), « Journal complet (fichier) » (étape 5), « Charger une configuration » / « Enregistrer la configuration » (en-tête), « Aide » (en-tête, F1, menu Extensions › Archéolog'IA).
- [ ] **61.4 Confirmations** : « Tout remettre aux valeurs par défaut… » → boîte à deux boutons « Tout remettre par défaut » / « Garder mes réglages » ; dossier de sortie v2 au lancement → « Réorganiser et lancer » / « Annuler » ; plus de 50 dalles sur la carte → « Télécharger N dalles » / « Revenir à la sélection ». Aucun Oui/Non, aucun Yes/Cancel.
- [ ] **61.5 Journal et rapport** : la ligne de fin dit « produits : MNT · Relief nu, SVF · Creux & dépressions… » ; la frise de l'étape 5 nomme « Visualisation du relief » et « Structures » ; le rapport écrit les niveaux « très probable / probable / possible / douteux » au masculin singulier.
- [ ] **61.6 Messages de l'étape 4** : avec un champ vide, le bandeau liste « Indiquez le dossier de sortie », « Indiquez la zone d'étude ou choisissez des dalles sur la carte », « Cochez au moins un produit à calculer à l'étape 2 » (plus de « sélectionné mais… n'est configuré »).
- [ ] **61.7 Manuel** : F1 ouvre « Aide — Archéolog'IA » ; les chapitres s'intitulent « Étape 1 · Vos données », « Étape 2 · Visualisation du relief », « Étape 3 · Structures à chercher », « Étape 4 · Prêt à lancer » ; le glossaire porte « Produit », « Indice de visualisation », « Structure », « Point de départ », « Traitement », « Dalles en parallèle ».

## 62. Interface rationalisée — lot 2, l'étape 1 ⭐ P1

> **Contexte** (2026-10-24, proposition A, choix de l'utilisateur) : la frise reste le sélecteur du point de départ,
> les étapes qui le précèdent sont ignorées ; chaque champ porte son message ; les erreurs sont rangées sur
> l'étape et le champ qui les corrigent ; un seul menu « Configuration ▾ ».

- [ ] **62.1 Frise** : cliquer « MNT existant » → les deux premiers stades sont barrés et disent « sautée », le badge « POINT DE DÉPART » se pose sur MNT existant, l'indicateur ◉ le marque et ○ les autres stades cliquables ; Tab puis Espace choisit un stade au clavier, l'anneau de focus bleu se voit.
- [x] **62.2 Messages de l'étape 1** (révisé 2026-12-04, refonte § 100) : sans zone choisie, l'aperçu dit « Votre zone apparaîtra ici une fois choisie. » ; un fichier de zone inexistant → « Le fichier … est introuvable : choisissez-le à nouveau, ou choisissez les dalles sur la carte. » en rouge ; un dossier des résultats dans le dossier des données → « Ce dossier est dans le dossier de vos données : choisissez un dossier à part. » ; après « Choisir sur la carte » et Valider → « N dalles · N km² · ≈ … à télécharger », « choisies sur la carte ». — ✅ 2026-12-07 sous QGIS 3.44 par MCP.
- [ ] **62.3 Rail à états** : sur une configuration sans produit coché, l'étape 2 porte la pastille rouge et le texte « à corriger » (infobulle : le message), même depuis l'étape 1 ; un rayon MSTP incohérent (configuration chargée) marque l'étape 2, pas l'étape 1 ; les étapes parcourues sans erreur portent « ✓ ».
- [ ] **62.4 Menu Configuration ▾** : un seul bouton dans l'en-tête ; entrées « Enregistrer sous… », « Charger : <nom> » par configuration, « Gérer les configurations… », « Importer un fichier… », « Tout remettre aux valeurs par défaut… » ; pendant un traitement, charger, importer et tout remettre sont grisés (infobulle « Indisponible pendant un traitement »), enregistrer reste actif.
- [ ] **62.5 Manuel** : F1 sur l'étape 1 → le chapitre décrit la frise barrée, les messages sous les champs et le menu Configuration.

## 63. Interface rationalisée — lot 3, l'étape 2 ⭐ P1

> **Contexte** (2026-10-24, proposition A) : trois sections, trois produits cochés d'avance à une ouverture vierge,
> un seul bouton de fiche « ⓘ », verrou du MNT en infobulle, réglages en accordéon dans la carte, marge entre
> dalles dans la page, « Comparer les produits » depuis la page.

- [ ] **63.1 Première ouverture** (révisé le 2026-11-12) : profil QGIS neuf (ou dernière configuration supprimée) → **aucun produit coché** ; une configuration enregistrée garde ses coches.
- [ ] **63.2 Sections** (révisé le 2026-11-12) : « 1 · MNT et qualité de la donnée » (MNT, Densité, Couverture ; section masquée depuis un MNT existant), « 2 · Indices de visualisation » (les douze indices, SVF et LD compris) ; plus de section « Recommandé pour commencer » ; depuis des indices de visualisation existants, seule la phrase « cette étape est sans objet » reste.
- [ ] **63.3 Cocher et fiche** : un clic sur la vignette coche la carte (il n'ouvre plus la fiche) ; seul « ⓘ » ouvre la fiche ; Tab puis Espace coche au clavier.
- [ ] **63.4 Verrou du MNT** : avec SVF cochée, cliquer MNT ne fait rien : la carte porte un cadenas dans sa coche et l'infobulle « Nécessaire aux produits cochés : SVF… » ; aucun toast.
- [ ] **63.5 Réglages en accordéon** : sur une carte cochée, « ▸ Réglages (n) » déplie ses champs dans la carte (n = nombre de champs) ; un clic dans les champs ne décoche pas ; « ↺ » de la carte a pour infobulle « Revenir aux valeurs par défaut de « … » » et ne touche que ce produit ; décocher la carte replie ses réglages ; le rayon min de LD pousse toujours le rayon max.
- [ ] **63.6 Marge entre dalles** : la carte est en bas de la page avec son « ↺ » et le diagnostic « ✓ Contexte fourni… » / « ⚠ … » ; masquée depuis des indices de visualisation existants ; champ masqué (diagnostic gardé) depuis un MNT existant.
- [ ] **63.7 Comparer** : le lien « Comparer les produits ▸ » en haut de la page ouvre la fiche, dans sa fenêtre, directement sur les deux tableaux comparatifs.
- [ ] **63.8 Manuel** : F1 sur l'étape 2 → sections, « ⓘ », accordéon, marge et comparaison décrits.

## 64. Interface rationalisée — lot 4, l'étape 3 et les fiches ⭐ P1

> **Contexte** (2026-10-24, proposition A) : une ligne par structure sous sa morphologie (plus de filtres), fiches
> dans un panneau latéral non modal à trois onglets, seuil à deux décimales (seuil du modèle conservé à trois),
> une clé réglée à la fois, réglages d'une structure décochée conservés, « Ce qui sera analysé » en phrases.

- [ ] **64.1 Lignes** : étape 3, détection activée → une ligne par structure sous chaque morphologie, sans pastille de filtre ; les onze lignes tiennent sans défiler à 700 px de haut ; une description longue est coupée par « … », texte complet en infobulle ; aucune barre horizontale, même fenêtre étroite.
- [ ] **64.2 Cocher** : un clic sur la ligne (hors « ⓘ », « Modèle ▾ », « l'ajouter ») coche ; Tab puis Espace coche au clavier ; un clic sur le bandeau de l'interrupteur (titre ou phrase) active ou désactive la détection.
- [ ] **64.3 Fiches en fenêtre** (depuis le 2026-10-25, plus de panneau) : « ⓘ » d'une structure → une fenêtre à part « Structure · Cratères », non modale : la page reste utilisable (cocher une autre ligne, changer d'étape), l'assistant garde sa largeur ; « ⓘ » d'une image à l'étape 2 → fenêtre de l'image ; vignette d'une ligne, « ⓘ » de « Ce qui sera analysé » et lien « Fiche du modèle » → fenêtre du modèle, à côté ; ouvrir une autre structure remplace la fiche à la même place ; Fermer ou Échap ferme la fenêtre ; Échap dans l'assistant le ferme comme avant.
- [ ] **64.4 Fiche dans sa fenêtre** (640 × 720 à l'ouverture, redimensionnable) : vignette au-dessus du texte ; liste déroulante en tête quand plusieurs classes portent la structure, ou pour passer d'une image à l'autre (« Comparer les images » en première entrée) ; aucune barre horizontale ; profil des scores et petits multiples par zone sur une colonne ; « Ouvrir le dossier » en bas de la fiche du modèle.
- [ ] **64.5 Seuils et réglages** : « ▸ Réglages » déplie sous la ligne cochée (depuis le 2026-10-25, plus de case globale) : Confiance à deux décimales, Aire min, « ↺ » dont l'infobulle dit « Revenir au seuil du modèle (0,29)… » ; l'infobulle de la case Confiance montre le seuil appliqué à trois décimales (chemins creux : 0,245 affiché arrondi, « Seuil appliqué : 0,245 (seuil du modèle) » tant qu'on ne touche pas) ; « ▸ Profil des scores » se déplie à la demande et la ligne orange suit la case.
- [ ] **64.6 Une clé à la fois** : régler la Confiance puis changer de modèle (« Modèle ▾ ») : l'aire minimale suit le nouveau modèle (elle n'a pas été figée) ; régler l'aire ne fige pas le seuil ; `last_ui_config.json` ne porte que la clé réglée.
- [ ] **64.7 Décocher conserve** : régler un seuil, décocher la structure, enregistrer la configuration, la recharger, recocher : le seuil est encore là ; l'étape 4 ne récapitule que les structures cochées.
- [ ] **64.8 Regroupement** : « Regrouper en zones » apparaît dès que la ligne est cochée (sans la case des réglages) ; « Regroupement de cratères » coche Cratères d'office avec le badge « inclus dans », seuils grisés sur Cratères.
- [ ] **64.9 Ce qui sera analysé** : une phrase par analyse « Modèle X lit l'image LD : Cratères, Parcellaire » avec son « ⓘ » ; compteur « N analyses » (sans « un modèle lit une image » depuis le 2026-10-26).
- [ ] **64.10 Lecture seule** : pendant un traitement, l'étape 3 est grisée (interrupteur, coches, réglages) mais les « ⓘ » restent cliquables et le panneau s'ouvre.
- [ ] **64.11 Manuel** : F1 sur l'étape 3 → lignes, panneau ⓘ, deux décimales, réglages conservés décrits ; les captures montrent les lignes, le panneau ouvert sur Cratères et une ligne dépliée ; l'étape 2 montre le panneau sur SVF.

## 65. Interface rationalisée — lot 5, l'étape 4 ⭐ P1

> **Contexte** (2026-10-24, proposition A) : bandeau à quatre états, contrôles de l'environnement en
> français (détail en infobulle), « Revérifier », récapitulatif avec « modifier » et « Ce qui sera
> produit », réglages du poste avec la décision mémorisée de la carte graphique et « Oublier », bouton
> gris qui dit pourquoi.

- [ ] **65.1 À corriger** : effacer le dossier de sortie à l'étape 1, aller à l'étape 4 → bandeau rouge « Lancement impossible : • Étape 1 : Indiquez le dossier de sortie » ; à gauche du bouton gris : « Lancement impossible : 1 point à corriger (étape 1) » ; deux points sur deux étapes → « 2 points à corriger (étapes 1, 2) ».
- [ ] **65.2 Vérification puis prêt** : dossier rempli → bandeau gris « Vérification de l'environnement… » puis vert « Prêt à lancer. » ; la pastille de l'Environnement donne N/N.
- [ ] **65.3 Outil manquant** : renommer temporairement `pdal.exe` (ou vider le PATH) → bandeau rouge « Un outil manque : Lecteur de nuages de points (pdal). Voir l'aide › Dépannage » ; le lien ouvre le manuel sur la rubrique ; le bouton reste actif (le traitement s'arrête sur ses vérifications).
- [ ] **65.4 Avertissement** : en MNT existant avec un raster sans CRS lisible → bandeau orange « Prêt à lancer, avec un avertissement : Système de coordonnées des rasters. » Le détail dit « EPSG:2154 supposé · 1 raster(s) sans système de coordonnées… » (inchangé par la règle du 2026-10-31, cf. §71). Un raster en EPSG:25832 n'avertit plus : la ligne est verte « EPSG:25832 · N fichier(s) ».
- [ ] **65.5 Environnement en français** : chaque ligne porte le libellé français (« Reprojection des rasters (gdalwarp) ») et un mot dans la colonne (« trouvé », « manquant », « non requis », « trouvé · 120 Go libres », une version) ; le chemin ou l'erreur n'apparaît qu'en infobulle, sur la colonne et sur le nom (nom technique).
- [ ] **65.6 Revérifier** : le bouton relance les vérifications (pastille « … » puis N/N), grisé pendant qu'elles tournent.
- [ ] **65.7 Récapitulatif** : chaque section porte « modifier » à droite → ramène à l'étape 1 (Données, Dossier de sortie), 2 (Images), 3 (Structures) ; « Ce qui sera produit » liste `livrable/projet.qgs`, `rapport.html`, `traitement.json`, un `indices/<nom>/tif/` par image cochée (nom avec les réglages : `SVF_R10_D16_V1_N0`), un `detections/<slug>/` par structure cochée ; depuis des images existantes, aucun `indices/`.
- [ ] **65.8 Réglages du poste** : après un traitement avec la carte graphique cochée, l'étape 4 montre « Décision mémorisée pour ce poste : carte graphique « … », retenue le jj/mm/aaaa » (ou « processeur (motif), décidé le … ») et « Oublier » ; cliquer efface `archeologia/carte_graphique.json` du profil et masque la ligne ; sans décision, ni ligne ni bouton.
- [ ] **65.9 Lecture seule** : pendant un traitement, les réglages du poste sont grisés, « Revérifier » et « modifier » restent actifs.
- [ ] **65.10 Manuel** : F1 sur l'étape 4 → quatre états, Environnement, Revérifier, Réglages du poste, Oublier, Ce qui sera produit, modifier décrits ; deux captures (à corriger, prête).
- [ ] **65.11 Une seule sonde** (2026-10-26) : après une première sonde qui retient la carte, les traitements suivants disent « ⚡ détection sur la carte graphique « … » (vérifiée sur ce poste) » juste sous « Modèle N/T », avant la ligne d'image, pour un autre modèle comme après une mise à jour du plugin, sans comparer au processeur ; « Oublier » remet la sonde en jeu une fois.
- [ ] **65.12 Données refusées** (audit Fable 2026-11-02) : MNT existant, dossier mêlant des rasters à 0,5 m et à 1 m (`_crash_tests\gb_ie_hillforts\mnt` : 25 à 1 m, 5 à 0,5 m) → ligne « Résolution des rasters » ✗, détail « Résolutions hétérogènes : 25 dalle(s) à 1 m, 5 dalle(s) à 0,5 m — … séparez les dalles par résolution, un dossier et un traitement (dossier de sortie distinct) par résolution. » ; bandeau rouge « Les données fournies ne peuvent pas être traitées en l'état : Résolution des rasters — détail en infobulle du contrôle. », **sans** « Un outil manque » ni lien Dépannage ; lancer quand même → le journal du préflight dit la même chose et aucun traitement ne part. Dossier à une seule résolution → ligne verte « 1 m · 25 dalle(s) ». Capture hors écran : `dev/rendu_hors_ecran.py captures` → `<sortie>/etape4-donnees-refusees.png`, sous les deux QGIS.

## 66. Interface rationalisée — lot 6, la fin de traitement ⭐ P1

> **Contexte** (2026-10-24, proposition A) : deux boutons de fin explicites, « Relancer maintenant » aux
> étapes 1 à 3, les messages d'avant le journal de fichier rejoués dedans, le bilan lisible sans la couleur,
> le rapport dans les couleurs des couches avec les libellés de l'écran, le chemin réel du journal cité.

- [ ] **66.1 Un seul bouton de chargement** (révisé le 2026-10-26) : à la fin d'un traitement avec détection, le cadre « Par où commencer » porte « Ajouter au projet QGIS courant » (bleu), « Ouvrir le dossier », « Rapport » et « Revoir les résultats », sans « Ouvrir livrable/projet.qgs » ; « Ajouter » charge les couches dans le projet ouvert une seule fois puis se grise ; `livrable/projet.qgs` est écrit quand même et s'ouvre depuis QGIS (menu Projet) ou l'explorateur.
- [ ] **66.2 Relancer maintenant** : après un premier traitement, revenir à l'étape 2 → « Relancer maintenant » dans la barre du bas ; cliquer relance (étape 5) ; avec un point à corriger (dossier de sortie effacé), il ramène à l'étape 4 ; invisible avant tout traitement, pendant un traitement et aux étapes 4 et 5.
- [ ] **66.3 Journal de fichier** : lancer avec un avertissement de configuration (marge à 0) → `technique/journaux/pipeline_log_<date>.txt` commence par cet avertissement et « Lancement du traitement… », comme l'écran.
- [ ] **66.4 Bilan lisible** (révisé le 2026-11-19 par le § 78 : le cadre est devenu un tableau) : une rangée de 24 px par structure, une colonne de chiffres par niveau ; la phrase « très probable 120 · probable 80 · possible 40 · douteux 12 » reste dans l'infobulle et dans le rapport.
- [ ] **66.5 Rapport** : les barres du bilan sont dans la couleur de chaque couche déclinée par niveau (comme la légende QGIS) ; la colonne « Par niveau » dit « très probable 12 · probable 30 · … » ; une couche inconnue du registre garde les bleus.
- [ ] **66.6 Échec** : un traitement qui s'interrompt cite « Voir le journal technique/journaux/pipeline_log_<date>.txt ».
- [ ] **66.7 Manuel** : F1 sur l'étape 5 → deux boutons, Relancer maintenant, bilan lisible, journal nommé ; Vos résultats → rapport en couleurs de couche.

## 67. Interface rationalisée — lot 9, revoir un résultat et choisir les dalles sans réduire ⭐ P1

> **Contexte** (2026-10-24, proposition A) : sixième écran « Résultats » du rail (traitements connus de ce poste),
> « Revoir les résultats » à la fin d'un traitement, l'assistant rangé contre le bord de l'écran pendant le choix des dalles.

- [ ] **67.1 Rail** : six étapes ; « Résultats » porte « N traitements connus » ; à l'étape 6, « Suivant » est grisé (dernier écran) ; F1 ouvre « Vos résultats dans QGIS ».
- [ ] **67.2 Liste** : chaque traitement lancé depuis ce poste, du plus récent au plus ancien : date, point de départ, dossier, images, structures, détections ; un dossier supprimé disparaît de la liste ; sans traitement : « Aucun traitement connu sur ce poste. ».
- [ ] **67.3 Gestes** : « Ajouter au projet QGIS courant » charge les couches stylées (seuils et groupes de la trace) **comme à la fin du traitement** : couches nommées « Charbonnières », « Chemins creux » (jamais le nom du fichier « charbonnieres »), légende de fiabilité « Très probable · ≥ 85 % de vrais »… (jamais des tranches « [0.29:0.4[ »), « Possible » et « Douteux » décochés (constat du 2026-11-02, corrigé) ; pas de bouton « Ouvrir livrable/projet.qgs » (retiré le 2026-10-26) ; « Rapport » ouvre le rapport ; « Relancer avec un seuil changé » recharge la configuration de la trace et ouvre l'étape 3 (grisé sans trace complète) ; pendant un traitement, relancer ramène à l'étape 5.
- [ ] **67.4 Fin de traitement** (révisé le 2026-11-12) : le cadre « Par où commencer » ne porte plus de bouton « Revoir les résultats » ; l'étape 6 se rejoint par le rail, où le traitement qui vient de finir est en tête.
- [ ] **67.5 Choisir sur la carte** (révisé le 2026-11-12, cf. § 77) : « Choisir sur la carte » masque l'assistant sans changer sa taille, une barrette le signale en haut à droite de QGIS ; Valider ou Annuler le remontre à la même taille et à la même place ; QGIS n'est jamais minimisé.
- [ ] **67.6 Manuel** : Vos résultats → « Revoir un résultat » ; Premier traitement → six étapes ; Étape 1 → l'assistant rangé contre le bord.

## 68. Interface rationalisée — lot 8, couches nommées, groupe Structures, Catalogue des flux ⭐ P1

> **Contexte** (2026-10-25, proposition A, choix N-01 / N-02 « un groupe Structures » / N-04) : les couches de détections portent
> le nom de leur structure, toutes sous un groupe « Structures » ; les mosaïques portent le nom de l'image ; l'onglet « Consulter
> les flux » est livré avec son chapitre.

- [ ] **68.1 Noms des couches** : après un traitement avec Cratères et Parcellaire, les couches s'appellent « Cratères » et « Parcellaire » (plus « cratere », « parcellaire ») dans `livrable/projet.qgs` comme après « Ajouter au projet QGIS courant » ; une structure à plusieurs classes donne « <Structure> · <classe> » ; en comparaison A/B, « Parcellaire — <modèle> » pour chaque variante.
- [ ] **68.2 Couleurs conservées** : la couleur de « Cratères » est celle que « cratere » avait dans un traitement antérieur (registre du profil : `class_color_registry.json` porte un bloc `alias`) ; la même couleur à l'étape 3 (mini-profil, fiche), dans la légende et dans les barres du rapport ; en A/B, chaque variante garde une couleur propre.
- [ ] **68.3 Groupe Structures** : toutes les couches de détections sont dans un groupe « Structures » en tête de l'arbre, au-dessus des mosaïques ; un regroupement (zones + détections) et une comparaison (« … (comparaison) ») sont des sous-groupes de ce groupe ; la couche « zones mal couvertes » reste au-dessus de tout. Même arbre dans le `.qgs` et au chargement en direct.
- [ ] **68.4 Mosaïques nommées** : les mosaïques s'appellent « MNT · Relief nu », « SVF · Creux & dépressions · R10_D16_V1_N0 », « LD · Structures en relief · A15_Rmin10_Rmax20_H1p7_V1 » ; en point de départ Images existantes, « RVT » ; les fichiers restent `index_<PRODUIT>.vrt`. Un re-run dans le même dossier retire bien les anciennes mosaïques (purge par chemin, pas par nom) et, avec elles, les groupes « Structures » et ses sous-groupes qu'elle a vidés : aucun groupe vide ne reste dans l'arbre pendant le traitement (constat du 2026-10-26) ; après « Ajouter au projet QGIS courant », rien n'est en double.
- [ ] **68.4 bis Lancer un traitement ne ferme aucune couche (2026-11-12)** : projet avec les couches d'un traitement précédent (structures et mosaïques), une couche de détections de ce dossier ouverte à la main, une couche personnelle venue d'ailleurs et un fond du Catalogue des flux ; relancer dans le **même** dossier de sortie → aucune couche ne disparaît de l'arbre ; celles du dossier de sortie portent le signe « indisponible » pendant le calcul, les autres restent affichées ; à la fin (réussite, annulation ou erreur), elles reviennent à leur place, cochées ou non comme avant, avec leur style, et montrent les nouvelles dalles. Le journal complet dit « N couche(s) … mise(s) en attente » puis « N couche(s) rebranchée(s) ». « Ajouter au projet QGIS courant » ensuite : rien en double. ⚠ Révise 68.4 : les groupes ne se vident plus au lancement.
- [ ] **68.5 Catalogue des flux, avec catalogue** (onglet masqué depuis la 0.18.1 par `VISUALISATION_TAB_ENABLED`, sans objet jusqu'à sa réactivation) : l'onglet liste les départements couverts, le mur d'un département avec ses familles, « Afficher dans QGIS » ouvre la couche « <sigle> — <département> » derrière l'assistant, la carte passe en « ouverte », la croix ou un clic sur la carte la retire ; « Tout retirer » ne retire que les couches de l'onglet ; « Voir dans QGIS → » réduit l'assistant ; le compteur de l'onglet suit.
- [ ] **68.6 Catalogue des flux, sans catalogue** (onglet masqué depuis la 0.18.1 par `VISUALISATION_TAB_ENABLED`, sans objet jusqu'à sa réactivation) : sur un poste sans `data/demo_catalogue/` ni `data/local_catalogue/` (installation depuis le ZIP), l'onglet affiche « Aucun catalogue n'est installé sur ce poste… » avec un lien « Aide › Catalogue des flux » qui ouvre le chapitre ; « Actualiser le catalogue » reste actif ; aucun message d'erreur.
- [ ] **68.7 Manuel** (onglet masqué depuis la 0.18.1 par `VISUALISATION_TAB_ENABLED`, sans objet jusqu'à sa réactivation) : chapitre « Catalogue des flux » dans le sommaire avant le Glossaire, avec sa capture ; Vos résultats → « Le projet de validation » et « Le nom d'un dossier d'image » décrivent les nouveaux noms et le groupe Structures ; Premier traitement mentionne l'onglet ; glossaire : « Flux », « Mosaïque ».

## 69. Étape 3 — ligne sans nom de modèle, « ▸ Réglages » par ligne, descriptions courtes ⭐ P1

> **Contexte** (2026-10-25, trois demandes de l'utilisateur) : la ligne d'une structure ne porte plus le nom du modèle ni son « ⓘ »
> (un seul « ⓘ », la structure) ; la case « Seuils et réglages par structure » disparaît au profit d'un « ▸ Réglages » sous
> chaque ligne cochée, comme pour une image à l'étape 2 ; les descriptions du catalogue tiennent sur la ligne.

- [ ] **69.1 Ligne** : cocher Cratères → à droite : le sigle de l'image, puis le seul « ⓘ » (fiche de la structure) ; ni nom de modèle ni second « ⓘ ». Sur une structure couverte par plusieurs modèles (Parcellaire), « Modèle ▾ » apparaît à gauche du « ⓘ » ; son infobulle nomme le ou les modèles retenus avec leur nombre de fenêtres.
- [ ] **69.2 Modèle lisible ailleurs** : « Ce qui sera analysé » donne « Modèle X lit l'image LD : … » avec son « ⓘ » (fiche du modèle, onglet Modèle du panneau) ; la fiche de la structure garde le lien « Fiche du modèle ».
- [ ] **69.3 Comparaison** : « Modèle ▾ » coche deux modèles → « Ce qui sera analysé » montre deux analyses ; la ligne ne change pas d'aspect.
- [ ] **69.4 ▸ Réglages** : cocher une ligne → sous elle, « ▸ Réglages » (et « Regrouper en zones » sur la même rangée quand la structure le propose) ; un clic déplie Confiance, Aire min, « ↺ », « ▸ Profil des scores » et les paramètres du regroupement de cette seule ligne (« ▾ Réglages ») ; un second clic replie ; décocher la ligne replie ; plus de case « Seuils et réglages par structure » en haut de la liste ; Tab atteint le lien, Espace ou Entrée le bascule (anneau de focus visible sur une ligne cochée).
- [ ] **69.5 Descriptions** : à 980 px de large, aucune description de structure ne finit par « … » (Cratères, Dépressions circulaires grandes, Regroupement de cratères, Enclos, Enclos circulaires raccourcies) ; le détail (corpus, résolution) est dans la fiche.
- [ ] **69.6 Vignette** (révisé 2026-10-26) : un clic sur la vignette d'une ligne (cochée ou non) ouvre la fiche de la structure, comme le « i », sans cocher ni décocher la ligne ; curseur main et infobulle « Fiche de la structure » au survol.
- [ ] **69.7 Bouton de fiche** : tous les « ⓘ » (étapes 2 et 3, « Ce qui sera analysé ») sont un « i » gras dans un rond bleu de 24 px, sans second cercle à l'intérieur ; survol bleu clair, anneau de focus au clavier.

## 70. Vocabulaire de l'étape 2 : Visualisation du relief, produits, indices de visualisation ⭐ P1

> **Contexte** (2026-10-25, décision de l'utilisateur) : l'étape 2 s'appelle « Visualisation du relief » ; elle calcule des
> **produits** : le MNT, les produits de qualité de la donnée (densité, couverture) et les **indices de visualisation**
> (SVF, LD, M-HS…). Plus d'« image du relief » nulle part.

- [ ] **70.1 Écrans** : rail et titre de l'étape 2 « Visualisation du relief » ; en-tête « Quels produits voulez-vous ? », sections « Recommandé pour commencer », « Autres indices de visualisation », « Qualité de la donnée » ; compteur « N produits cochés » ; lien « Comparer les produits ▸ » ; étape 1 : point de départ « Indices de visualisation existants » ; étape 3 : infobulle du sigle « Indice de visualisation lu par le modèle : LD », « Ce qui sera analysé » dit « lit l'indice LD » ; étape 4 : section « Visualisation du relief », contrôle « Calcul des indices de visualisation (moteur intégré) », message « Cochez au moins un produit à calculer à l'étape 2 » ; étape 5 : phase « Visualisation du relief », journal « Calcul des indices de visualisation sur N dalles », ligne de fin « produits : … » ; onglet Catalogue des flux : « N produits · publiés … ».
- [ ] **70.2 Manuel et glossaire** : chapitre « Étape 2 · Visualisation du relief », section « Les produits » dont les familles Indice et Composition sont les indices de visualisation ; glossaire « Produit » et « Indice de visualisation » (plus d'« Image du relief ») ; arborescence du dossier de sortie avec `livrable/indices/` (le manuel disait `images/`).

## 71. MNT et indices étrangers : tout CRS projeté en mètres, sorties dans le CRS d'entrée ⭐ P0

> **Contexte** (2026-10-31, décision de l'utilisateur) : en MNT existant et indices existants, le plugin n'exige plus
> EPSG:2154 ; il accepte tout CRS projeté en mètres et écrit toutes ses sorties dans ce CRS, sans reprojeter. Refusés :
> géographique, non métrique, mélange. Données d'essai : quelques fenêtres de
> `D:\brouillons\inventaires_etrangers_2026-10\_audit\de_sh\mnt\` (EPSG:25832, 1 m) ; référence
> `zones/allemagne/de_sh_denkmalliste/raw/de_sh_denkmalliste.gpkg` (EPSG:25832). Joué hors écran le 2026-10-31
> (QGIS 4.0.3 et 3.44, banc run_e2e) : reste à voir dans QGIS de bureau.

- [ ] **71.1 Étape 1** : MNT existant et Indices existants disent « TIF projeté en mètres » sur la frise et « Indiquez le dossier des MNT (TIF dans un système projeté en mètres). » sous le champ vide.
- [ ] **71.2 Étape 4, accepté** : dossier de MNT en EPSG:25832 → ligne « Système de coordonnées des rasters » verte, détail « EPSG:25832 · N fichier(s) » ; bandeau vert « Prêt à lancer. ».
- [ ] **71.3 Étape 4, refusés** : un raster en EPSG:4326 → ✗ « CRS géographique (degrés) « EPSG:4326 » non supporté… » ; en pieds (EPSG:2263) → ✗ « … projeté mais pas en mètres… » ; deux rasters 25832 + 27700 → ✗ « Mélange de CRS détecté (EPSG:25832, EPSG:27700)… » ; bandeau rouge « Les données fournies ne peuvent pas être traitées en l'état : Système de coordonnées des rasters » (plus « Un outil manque », depuis l'audit Fable du 2026-11-02).
- [ ] **71.4 Sorties dans le CRS d'entrée** : traitement MNT existant (HS, LD + une structure) sur des fenêtres EPSG:25832 → dans QGIS, propriétés des mosaïques `index_*` et de la couche de détections : SCR EPSG:25832 ; ouvrir `livrable/projet.qgs` dans un projet neuf : SCR du projet EPSG:25832, zoom sur les données ; ajouter `de_sh_denkmalliste.gpkg` : les monuments tombent sur les reliefs des fenêtres (aucun décalage).
- [ ] **71.5 Trace et rapport** : `livrable/traitement.json` porte `"crs": "EPSG:25832"` ; `rapport.html` dit « Système de coordonnées des couches : EPSG:25832, celui des données d'entrée ».
- [ ] **71.6 Indices existants** : relancer en Indices existants sur les LD produits en 71.4 → mêmes vérifications, détections en EPSG:25832.
- [ ] **71.7 Non-régression France** : un MNT existant en EPSG:2154 et un traitement Téléchargement IGN donnent les mêmes couches qu'avant (SCR EPSG:2154, `"crs": "EPSG:2154"` dans la trace).
- [ ] **71.8 Manuel** : F1 à l'étape 1 → section « Système de coordonnées des rasters fournis » (tout CRS projeté en mètres, pas de reprojection, trois refus) ; Dépannage « CRS des rasters » refusé décrit les trois causes.
- [ ] **71.9 Relance dans un dossier d'un autre CRS** : relancer en MNT existant (fenêtres EPSG:25832) dans un dossier de sortie déjà calculé en EPSG:2154 → ligne « Système de coordonnées du dossier de sortie » en avertissement (« relance dans un dossier calculé en EPSG:2154 (entrées en EPSG:25832) : … choisissez un nouveau dossier de sortie ») ; le lancement reste possible ; même dossier, mêmes entrées : pas d'avertissement.

## 72. Nom de l'analyse : champ de l'étape 1, groupe parent dans QGIS, titre du rapport ⭐ P1

> Joué hors écran le 2026-11-01 (QGIS 3.44 et 4.0.3, plugin chargé comme paquet : champ, arbre réel, deux analyses,
> rechargement, purge, `.qgs` relu) : reste à voir dans QGIS de bureau.

- [ ] **72.1 Pré-remplissage** : étape 1, dossier de sortie `…\_crash_tests\be_vl\indices` → « Nom de l'analyse » = « be_vl · indices » ; changer le dossier → le nom suit.
- [ ] **72.2 Saisie conservée** : écrire « Flandre », changer le dossier → « Flandre » reste ; vider le champ, changer le dossier → la proposition revient.
- [ ] **72.3 Persistance** : fermer/rouvrir l'assistant, « Enregistrer sous… » puis « Charger », « Importer un fichier… », « Relancer avec un seuil changé » (étape 6) → le nom revient ; une configuration enregistrée avant 0.19.0 → la proposition.
- [ ] **72.4 Groupe parent** : fin de traitement, « Ajouter au projet QGIS courant » → un groupe « Flandre — JJ/MM/AAAA HH:MM » en haut du panneau ; dedans : zones mal couvertes (si couverture), « Structures », « Indices » (MNT en bas).
- [ ] **72.5 Deux analyses, rechargement** : ajouter un second traitement → second groupe au-dessus ; étape 6, « Ajouter » du premier → rien de dupliqué, même après avoir renommé son groupe.
- [ ] **72.6 Purge** : relancer dans le même dossier → les couches du précédent et son groupe vide disparaissent au lancement ; un groupe à vous (vide ou non) reste.
- [ ] **72.7 Projet et rapport** : `livrable/projet.qgs` montre le même groupe ; `rapport.html` a pour titre le nom ; `traitement.json` porte `"nom_analyse"`.

## 73. Données grossières : avertissement net de la détection, rayons sous 3 px, avertissements à l'étape 4 ⭐ P1

> Issu des crash tests étrangers du 2026-11-02 (ie_smr_2m à 2 m : 1 enclos sur 18 ; it_piemonte à 5 m : 0 sur 4,
> LD à 1–2 px).

- [ ] **73.1 Étape 4 à 5 m** : MNT existant `…\_crash_tests\it_piemonte\mnt`, LD + SVF cochés → bandeau orange « Prêt à lancer, avec N avertissements » listant « LD : rayon de 1 à 2 px à 5 m/pixel, l'indice ne distingue plus les structures de moins de ~10 m. » et la ligne SVF ; le bouton Lancer reste actif. Le récapitulatif affiche « 5,00 m/pixel » (résolution des MNT fournis) et la frise de l'étape 5 aussi, pas le réglage de l'étape 2.
- [ ] **73.2 Étape 4 à 0,5 m ou 1 m** : aucun de ces avertissements (bandeau vert si le poste est complet).
- [ ] **73.3 Rapport** : après le run à 5 m, « Avertissements du journal » reprend les lignes LD/SVF et, pour les enclos, « À cette résolution, ce(s) modèle(s) ne retrouve(nt) presque plus rien (crash tests : 1/18 à 2 m, 0/4 à 5 m). » ; plus de « relisez avec prudence » pour eux.
- [ ] **73.4 Rapport à 2 m** (`…\ie_smr_2m\mnt`) : rayon du LD « 5 à 10 m (3 à 5 px, soit 6 à 10 m au pixel près) » ; avertissement net des enclos ; aucun avertissement de rayon (3 px).
- [ ] **73.5 Données à 1 m sur les modèles appris à 0,5 m** (`…\de_sh\mnt`) : toujours « relisez … avec prudence », pas l'avertissement net.

## 74. Relance dans un dossier d'une version précédente : une seule couche par structure ⭐ P1

> Fénétrange, 2026-11-03 : relance 0.20.0 sur `D:\pipeline_results\output_pipeline_plugin_fenetrange` (0.13.1) → 6 couches de détections chargées au lieu de 4, enclos 111 = 68 + 43, parcellaire 1 433 = 716 + 717.

- [ ] **74.1 Couches renommées** : relancer les mêmes structures dans un dossier dont les GeoPackages portent les anciens noms de couche (`charbonniere`, `enclos`…) → à la fin, chaque `livrable/detections/<structure>/*.gpkg` n'a qu'une couche, au nom affiché (« Charbonnières »), et l'effectif du bilan est celui du journal de ce run.
- [ ] **74.2 Journal** : « N GeoPackage(s) d'une relance précédente remplacé(s) » une fois par modèle concerné.
- [ ] **74.3 Structure non relancée** : décocher une structure présente dans le dossier → son GeoPackage et sa couche restent tels quels.
- [ ] **74.4 Verdicts** : des verdicts saisis dans une structure relancée sont perdus (le manuel le dit, § Relancer dans le même dossier) ; ceux d'une structure non relancée restent.

## 75. Catalogue des flux — page « Fonds de carte » (fonds publics de l'IGN) ⭐ P1

Contrôlé hors écran sous QGIS 3.44 et 4.0.3 (`dev/rendu_hors_ecran.py captures` : capture, groupes, ordre, retrait) ; l'affichage réel des tuiles reste à jouer en séance.

- [ ] **75.1 Deux pages** : l'onglet « Catalogue des flux » porte deux boutons, « Fonds de carte » et « Relief par zone » ; sans catalogue installé il s'ouvre sur les fonds, avec un catalogue sur le relief ; « Actualiser le catalogue » n'apparaît que sur le relief.
- [ ] **75.2 Lignes** : deux sections, « Fonds de carte » (15 images) puis « Données vectorielles » sur fond vert (7 vecteurs, vignette bordée de leur couleur) ; du plus ancien au plus récent, chacun avec sa vignette, son époque et sa barre sur l'axe 1750-2000 ; les années de l'en-tête tombent au-dessus des graduations des lignes ; pas d'ascenseur horizontal, à 100 % comme à 150 %.
- [ ] **75.3 Rien de coché au départ** : aucune case cochée, bouton « Aucun fond coché » inactif ; la colonne de droite ne porte que « Meuse seulement » et « environs de Paris seulement » ; la page ne fait aucune requête réseau.
- [ ] **75.4 Fond incomplet** : cocher et ajouter les photos 1980-1995 en Lorraine → la couche s'ajoute et reste vide (le manuel le dit) ; en Bretagne elle s'affiche.
- [ ] **75.5 Ajouter** : « Ajouter N fonds au projet QGIS » → groupe « Fonds de carte » sous « Structures » et au-dessus des images du relief, couches nommées « 1820-1866 · Carte de l'état-major », dans l'ordre de la page, **toutes décochées** ; groupe « Repères » juste au-dessus avec le cadastre et les forêts anciennes ; la carte n'a pas changé et la page le dit.
- [ ] **75.5 bis Thèmes repliables (2026-11-12)** : sept bandeaux — trois de fonds de carte (Cartes anciennes, Photos aériennes, Relief, sol et géologie) puis quatre de données vectorielles sur fond vert —, chacun avec son nombre de sources ; les deux premiers dépliés à l'ouverture ; un clic sur un bandeau (ou Espace quand il a le focus) le replie ou le déplie, la flèche suit ; cocher une ligne fait apparaître « 1 coché » à droite du bandeau, qui reste lisible une fois le thème replié. ⚠ Révise 75.2 : il n'y a plus deux sections mais sept thèmes, et la colonne de droite (zone) a disparu.
- [ ] **75.5 bis-2 Lignes** : une source sans fiche porte l'étiquette ocre « à l'essai » après son titre et n'a pas de bouton **i** ; une source locale dit sa zone sous son titre ; une donnée vectorielle n'a ni époque ni barre, mais une phrase (« Explique un talus, un fossé, un chemin creux ») ; dans un thème d'images, les lignes suivent le temps, catalogue et sources à l'essai mêlés.
- [ ] **75.5 bis-3 Recherche et sorte** : taper « carri » → seuls restent les thèmes et lignes qui en parlent, tous dépliés ; effacer → retour à l'état précédent ; « Fonds de carte » / « Données vectorielles » limitent la liste, « Tout » la rend. En bas, « Cochés : … » nomme les fonds cochés, même masqués par la recherche.
- [ ] **75.5 ter Carte affichée** : projet ouvert sur les Vosges, case « Seulement ce qui couvre la carte affichée » cochée → ni Bretagne, ni Strasbourg, ni Calvados, ni Corse dans la liste, et une ligne en bas dit « N sources ne couvrent pas la carte affichée dans QGIS. Les montrer » ; un clic dessus décoche la case et tout revient ; projet vide → rien n'est mis de côté. Déplacer la carte en Bretagne puis rouvrir l'onglet : les sources bretonnes apparaissent.
- [ ] **75.5 quater Chargement** : cocher une source de chaque producteur (IGN, BRGM, Géorisques, DRAC Bretagne, DREAL Auvergne-Rhône-Alpes, Géo2France, Strasbourg) et l'ajouter : chacune arrive dans son groupe et se dessine sur sa zone, sans message d'erreur de téléchargement. Les zones de présomption d'Auvergne-Rhône-Alpes mettent plus longtemps (couche lue en entier).
- [ ] **75.5 bis Légendes** : Cassini, forêts anciennes, carte de 1950, classes LiDAR HD, photos actuelles, Plan IGN et cadastre portent leur légende, **repliée** à l'ajout ; déplier la couche la montre ; les huit autres fonds n'en ont pas.
- [ ] **75.6 Un seul fond visible** : cocher la carte de l'état-major, puis les photos 1950-1965 → la première se décoche ; décocher la seconde → le relief revient ; les contours des détections restent visibles par-dessus un fond.
- [ ] **75.7 Tuiles** : chaque fond coché s'affiche réellement à l'échelle de la dalle, sous QGIS 3.44 **et** 4.0.3 (une adresse mal encodée ne rendait rien sous 3.44, sans erreur) ; le cadastre se lit par-dessus une photo.
- [ ] **75.8 Second clic et retrait** : un second clic n'ajoute rien (« Ces fonds sont déjà dans le projet ») ; « Tout retirer » enlève les fonds et leurs deux groupes, jamais les autres couches ; le pied de page et le compteur de l'onglet suivent, y compris quand un fond est retiré depuis l'arbre des couches.
- [ ] **75.9 Projet enregistré** : enregistrer, rouvrir → les fonds sont là, le groupe ne montre toujours qu'un fond à la fois, et « Tout retirer » les reconnaît.
- [ ] **75.10 Sans réseau** : réseau coupé, la page s'ouvre et l'ajout fonctionne (les couches s'afficheront au retour du réseau).
- [ ] **75.10 bis Fiche d'un fond** : le bouton « i » d'une ligne ouvre la fiche dans une fenêtre non modale (on coche derrière) ; extrait du fond avec son lieu, « Ce que montre le fond », carte de France « Où ce fond existe » avec sa phrase, usage, limites, « Comment il a été fait », sources cliquables ; la liste en tête passe d'un fond à l'autre ; aucune « Fiche incomplète ».
- [ ] **75.10 ter Cartes de couverture** : Cassini sans la Corse ; photos 1980-1995 en partie seulement ; front de Verdun et état-major détaillé réduits à leur zone ; Plan IGN et photos actuelles sur tout le pays ; la carte reste nette à 150 %.
- [ ] **75.10 quater Données vectorielles** : cocher les 7 objets, ajouter → groupe « Données vectorielles » au-dessus de « Repères », couches décochées et non exclusives ; à l'échelle d'une dalle, contours sans remplissage (routes en traits) par-dessus le relief et sous les détections ; l'identification donne la nature (bâtiments, eau, routes, zones), « Section … · parcelle … · commune » (parcelles), le nom du monument (monuments historiques, servitude AC1) et « Prairie », « Forêt »… (occupation du sol vers 1850, jamais un code « EM7.1 ») ; au-delà du 1:25 000 rien ne se charge ; sous QGIS 3.44 **et** 4.0.3 ; les 7 fiches s'ouvrent, avec un extrait sur photo et la carte de couverture.
- [ ] **75.11 Manuel** : chapitre « Catalogue des flux » → sections « Les fonds de carte », « La fiche d'un fond » et « Ajouter les fonds au projet », avec la capture de la page.
- [ ] **75.11 bis Une seule page dans le plugin publié (2026-11-19)** — ⚠ révise 75.1, 75.11 et 75.16 : sans catalogue de flux (le cas du ZIP), l'onglet n'a pas de barre de pages, seulement les fonds de carte ; le chapitre « Catalogue des flux » ne parle plus de « Relief par zone » et finit par « Retirer les fonds, revenir à la carte ».
- [ ] **75.12 Les 40 fonds validés (2026-11-13)** — ⚠ révise 75.2 (55 images au lieu de 15 ; 49 depuis le retrait de six fonds de Strasbourg le 2026-11-19) et 75.5 bis-2 (l'étiquette « à l'essai » ne reste que sur des données vectorielles) : chaque fond de carte a sa vignette, son bouton **i** et sa fiche (extrait, ce qu'il montre, carte de couverture, usage, limites, origine, sources cliquables). Ouvrir au moins une fiche par famille : une carte de Verdun, le plan terrier de Corse, un plan de Strasbourg, une carte allemande, une photo du Calvados, une période de photos nationales, le relief LiDAR HD ombré, l'occupation du sol, la carte géologique harmonisée, la sélection de fouilles de l'INRAP.
- [ ] **75.13 Fonds d'un autre service** : projet ouvert sur Strasbourg, ajouter « Strasbourg : photos aériennes » (1964) et « Carte allemande des voies ferrées » (octobre 1917, et non plus 1905) → les deux s'affichent (révisé le 2026-11-19 : les six autres fonds de Strasbourg, retirés du service de DataGrandEst, ne sont plus au catalogue), sous QGIS 3.44 **et** 4.0.3 ; ajouter la carte géologique harmonisée à Fénétrange → elle s'affiche à l'échelle d'une commune et devient blanche en zoomant très près (la fiche le dit).
- [ ] **75.14 Couvertures** : la carte de couverture des photos du Calvados tient dans le département, celle des photos du littoral et de la carte littorale dessine la bande côtière, celle des plans de Strasbourg tient en un point, celles des photos nationales 2000 à 2023 couvrent le pays.
- [ ] **75.15 Tout décocher (2026-11-13)** : cocher des fonds dans deux thèmes, replier l'un → le bouton « Tout décocher » est apparu à gauche de « Ajouter N fonds » ; un clic décoche tout, y compris dans le thème replié, le bouton disparaît, « Aucun fond coché » revient ; les couches déjà ajoutées à QGIS ne bougent pas.
- [ ] **75.16 Bouton de page** : le bouton du haut s'appelle « Fonds de carte » (plus « · France entière »).
- [ ] **75.17 Archéologie connue et patrimoine (2026-11-13)** — ⚠ révise 75.2 et 75.10 quater (22 vecteurs au lieu de 7 puis 10) : les treize lignes du thème ont une vignette bordée de leur couleur, un bouton **i** et plus d'étiquette « à l'essai » ; les données régionales nomment leur région dans leur titre (« Zones de présomption (Bretagne) ») et sous leur titre. Ouvrir la fiche de « Archéologie des PLU (zones) » : la carte de couverture montre l'Ouest très fourni et le nord-est presque vide.
- [ ] **75.18 Chargement et clic** : carte sur Carnac (Morbihan), sous le 1:25 000, ajouter « Archéologie des PLU (zones) », « Sites archéologiques connus (Bretagne) », « Zones de présomption (Bretagne) » et « Opérations archéologiques (Bretagne) » → les contours s'affichent sous QGIS 3.44 **et** 4.0.3 ; l'identification donne, dans l'ordre, le libellé de la commune, « nature · période · lieu-dit », « commune · zone · arrêté », « nature année · titre ». Carte sur Chinon : « Zones de présomption (Centre-Val de Loire) » donne « commune · zone · seuil ». Carte sur l'Ardèche : « Zones de présomption (Auvergne-Rhône-Alpes) » s'affiche en orange.
- [ ] **75.19 Sites inscrits et classés** : la couche ne dessine que les sites inscrits et classés (pas les biens du patrimoine mondial ni les Grands Sites) ; le clic dit « Site classé · … » ou « Site inscrit · … ».

## 76. Contexte moderne : détections croisées avec les bâtiments et les surfaces en eau de l'IGN ⭐ P0

Logique et écriture testées par pytest (`test_contexte_moderne`, `test_contexte_croisement`, `test_contexte_gpkg`, `test_contexte_finalize`) ; légende relue sous QGIS 3.44 et 4.0.3 sur le run de Fénétrange (`dev/contexte_moderne.py`). Reste à jouer en séance :

- [ ] **76.1 Étape 4** : « Signaler le contexte moderne » est cochée par défaut, avec sa note ; la décocher, fermer, rouvrir → elle reste décochée.
- [ ] **76.2 Traitement** : un traitement en Lorraine avec Enclos et Grandes dépressions → le journal de fin dit « Contexte moderne : sur N détections, X en contexte moderne (catégorie grise, décochée), Y avec une information de contexte » ; `traitement.json` porte un bloc `contexte_moderne`.
- [ ] **76.3 Légende** : chaque couche de détections a une catégorie « Contexte moderne », grise en pointillés, **décochée** ; la cocher montre des détections posées sur des bâtiments ou des bassins ; les quatre niveaux de fiabilité sont inchangés.
- [ ] **76.4 Attributs** : sur une détection grisée, l'identification donne `contexte_moderne` (« bâtiment agricole recouvrant 25 % de la détection », « étang (retenue) recouvrant 80 % de la détection »), la distance, la part recouverte et la source, nommée comme dans le Catalogue des flux (« Bâtiments (BD TOPO, IGN), lue le … ») ; sur une dépression près d'une mare, `contexte_info` (« mare à 6 m … ») sans grisé ; le formulaire du projet de validation montre ces champs en lecture seule.
- [ ] **76.5 Règles par structure** : une même retenue grise un enclos et informe seulement un talus ; une église ou une ruine informe sans griser.
- [ ] **76.6 Avec les contours** : ajouter « Bâtiments » et « Surfaces en eau et mares » depuis le Catalogue des flux → l'objet qui a grisé une détection est visible sous elle.
- [ ] **76.7 Sans réseau** : réseau coupé, le traitement se termine, le journal dit « Contexte moderne non vérifié : la BD TOPO de l'IGN est injoignable », les couches s'ouvrent sans catégorie grise.
- [ ] **76.8 Hors de France** : un traitement en EPSG:27700 → « non vérifié : la BD TOPO ne couvre que la France ».
- [ ] **76.9 Ancien traitement** : ouvrir un projet d'avant cette version → aucune catégorie grise, rien de masqué.
- [ ] **76.10 Vosges** : sur `runs/vosges_complet`, revoir à l'œil un échantillon des enclos grisés et des dépressions informées (projet `livrable/projet_contexte.qgs`).

### 76 bis. Zones d'habitation, ronds-points, cours d'eau, lieux-dits (structures ponctuelles, 2026-11-12)

Sur un traitement qui touche un village, un rond-point et un ruisseau (run des Vosges saônoises : coordonnées Lambert-93 ci-dessous).

- [ ] 943889, 6762564 (révisé le 2026-11-13 : une zone d'habitation ne grise plus) : « dans la zone d'habitation « Hameau du Ruisseau des Écrevisses » » est dans `contexte_info` ; l'enclos n'est gris que si un bâtiment recouvre au moins 5 % de sa surface.
- [ ] 944469, 6757842 : l'enclos et l'enclos circulaire du rond-point sont gris, « rond-point recouvrant N % de la détection » ; `contexte_source` nomme « Routes et chemins ».
- [ ] 943754, 6762884 : l'enclos garde sa couleur ; `contexte_info` dit « cours d'eau traversant la détection ».
- [ ] 945492, 6753702 : `contexte_info` dit « cours d'eau à N m » sur les trois détections.
- [ ] 945745, 6766482 : `contexte_info` de l'enclos circulaire nomme le lieu-dit « Bois de la Tête ».
- [ ] Un talus, un chemin creux, un parcellaire dans un village ou traversé par un ruisseau : aucun de ces quatre motifs, seulement les bâtiments et l'eau.
- [ ] Des ruines, un moulin ou un château de la couche « Zones d'habitation » informent sans griser.
- [ ] Chaque donnée nommée dans `contexte_source` se retrouve, sous le même nom, dans le Catalogue des flux, section « Données vectorielles » (dix lignes) ; « Lieux-dits » s'affiche en points avec leur nom.

### 76 ter. Règles par structure (revue de Fénétrange, 2026-11-12)

- [ ] 986958, 6863673 (Fénétrange, révisé le 2026-11-13 : plus de rayon de 15 m ni de 5 m) : l'enclos et l'enclos circulaire à 14 m du hangar **gardent leur couleur**, sans motif de bâtiment. Un bâtiment grise une détection ponctuelle dès qu'il recouvre 5 % de sa surface ; en dessous, ou à moins de 5 m, il est dans `contexte_info`.
- [ ] 986553, 6859838 : la grande dépression garde sa couleur ; `contexte_info` dit « bâtiment à 1 m ».
- [ ] 988053, 6871483 : la grande dépression garde sa couleur ; `contexte_info` dit « étang (retenue) recouvrant 70 % de la détection ».
- [ ] Couches linéaires (talus et fossés, chemins creux, parcellaire, tranchées) : la légende n'a **pas** de catégorie « Contexte moderne », `contexte_moderne` est vide partout, les bâtiments et l'eau sont dans `contexte_info`.

## 77. « Réduire » masque la fenêtre derrière une barrette flottante (2026-11-12) ⭐ P1

Avant : réduite, la fenêtre devenait une barre de titre minuscule en bas à gauche de l'écran ; pendant le choix des dalles sur la carte, elle se resserrait contre le bord droit.

- [ ] Bouton « réduire » de la barre de titre : la fenêtre disparaît, sans barre minuscule en bas de l'écran ; une barrette « Archéolog'IA · Étape N · … · Rouvrir » apparaît en haut à droite de QGIS, au-dessus de la carte.
- [ ] Clic sur la barrette, ou sur l'icône du plugin : la fenêtre revient à la même taille, à la même place, à la même étape ; la barrette disparaît.
- [ ] Pendant un traitement : réduire ne demande aucune confirmation et n'arrête rien ; la barrette dit « Traitement en cours · » suivi du temps écoulé, qui avance.
- [ ] Catalogue des flux, « Voir dans QGIS → » : même comportement, la barrette dit « Catalogue des flux ».
- [ ] Étape 1, « Choisir sur la carte » : la fenêtre est masquée (plus de resserrement), la barrette dit « Choix des dalles sur la carte » ; Valider ou Annuler dans la barre de QGIS la remontre **à la même taille et à la même place**.
- [ ] La barrette ne passe pas au-dessus des autres applications et n'ajoute pas d'entrée à la barre des tâches.
- [ ] **Rechargement de l'extension (2026-11-19)** : fenêtre réduite en barrette, recharger l'extension (Plugin Reloader ou mise à jour) → aucune barrette ni fenêtre de l'ancienne extension ne reste sur QGIS ; l'icône ouvre une fenêtre neuve, une seule barrette à la réduction suivante.

## 78. Onglet Traitement revu : bilan en tableau, contexte moderne, journal repliable (2026-11-12) ⭐ P1

Sur un traitement avec détection et l'option « Signaler le contexte moderne », dans une zone qui touche un village.

**Pendant le traitement**

- [ ] « Annuler » est à droite du chrono, sur la ligne du haut ; plus de rangée de boutons en bas de la fenêtre.
- [ ] Pendant la détection, une ligne bleue sous la frise donne l'image en cours et se met à jour ; la même ligne défile dans le journal.
- [ ] Le journal est ouvert ; « Journal complet (fichier) », « Copier » et « Effacer » sont sur sa ligne de titre.

**À la fin**

- [ ] La frise est inchangée (quatre pastilles vertes et leurs durées). « Annuler » et la ligne sous la frise ont disparu.
- [ ] « Par où commencer » est un tableau : pastille et nom, barre pleine largeur en parts, colonnes « très probable · probable · possible · douteux », « contexte moderne », « total ». Une petite structure (18 détections) a une barre aussi lisible qu'une grande.
- [ ] La colonne « contexte moderne » porte un tiret pour les structures linéaires ; son segment est gris en bout de barre ; la somme des colonnes d'une rangée égale son total.
- [ ] Le sous-titre dit « N détections · X à examiner, Y en contexte moderne ».
- [ ] Sous le tableau : « Contexte moderne : N détections grisées, M avec une information · données de l'IGN lues le … ». Traitement fait hors ligne : la ligne dit « non vérifié » et pourquoi. Option décochée à l'étape 4 : pas de ligne, pas de colonne.
- [ ] Deux boutons côte à côte, « Ajouter au projet QGIS courant » (plein) et « Ajouter le contexte moderne » (contour bleu) ; « Ouvrir le dossier » et « Rapport » en liens à droite ; plus de bouton « Revoir les résultats ».
- [ ] « Ajouter le contexte moderne » : 31 couches dans le groupe « Contexte moderne », rangées en huit familles repliées (Routes et transports, Bâti et constructions, Hydrographie, Énergie et réseaux, Parcellaire et toponymie, IGN complément, Géorisques (BRGM), Patrimoine) ; onze cochées (ronds-points, bâtiments, réservoirs, cimetières, surfaces en eau, cours d'eau, lieux-dits, zones d'habitation, cavités souterraines, mouvements de terrain, monuments historiques), les autres présentes et décochées ; le journal le dit et rappelle le 1:25 000 ; second clic : rien en double.
- [ ] **Présentes seulement (2026-11-12)** — ⚠ révise la ligne précédente : le bouton n'ajoute que les données qui ont au moins un objet dans l'emprise du traitement (moins de 31 couches sur une petite zone ; une famille sans aucune donnée n'apparaît pas) ; le journal nomme celles qui n'ont pas été ajoutées (« Sans objet dans la zone étudiée… ») ; aucune couche ajoutée n'est vide sur la zone.
- [ ] Traitement **sans aucune structure cochée** à l'étape 3 (relief seul) : à la fin, « Ajouter le contexte moderne » est actif et ajoute les mêmes 31 couches (2026-11-12).
- [ ] **Lu dans le dossier du traitement (2026-11-13)** — ⚠ révise les trois lignes précédentes pour un traitement avec détections : `livrable/contexte/contexte_moderne.gpkg` existe (une couche par donnée qui a des objets : batiment, eau, cours_eau, habitation, rond_point ; plus de lieu_dit depuis le 2026-11-18) ; le clic est **immédiat**, réseau coupé compris, et n'ajoute que ces données (six au plus), mêmes couleurs et mêmes familles ; le journal dit « lues dans le dossier du traitement » ; second clic : rien en double. Relancer dans le même dossier avec ces couches ouvertes : le traitement se termine, le fichier est remplacé, les couches reviennent. Sans le fichier (relief seul, ancien traitement) : comportement des lignes précédentes, en direct.
- [ ] En zoomant sous le 1:25 000 : aucun message « Le téléchargement des entités … a échoué » pour les monuments historiques ; « Ronds-points » ne dessine que les anneaux, pas les autres routes.
- [ ] Sans avertissement ni erreur, le journal est replié en une ligne (« N lignes · dernière : … ») ; « ▸ Afficher » le rouvre, « ▾ Masquer » le replie. Avec un avertissement, il reste ouvert.
- [ ] Rapport : la colonne des niveaux porte « contexte moderne N » pour les structures concernées.
- [ ] Largeur : à la taille par défaut de la fenêtre, rien n'est rogné à droite, sous QGIS 3 comme sous QGIS 4.

## 79. Infobulle des détections : la structure par son nom, le contexte moderne expliqué (2026-11-18) ⭐ P1

Automatique : `dev/controle_livrable.py <dossier>` (point « infobulle et résumé nomment la structure ») sur un traitement **refait** après ce correctif, sous les deux QGIS. En séance :
- [ ] Survol d'une détection (infobulles de carte activées) : le titre est le nom de la couche (« Charbonnières », « Grandes dépressions… »), jamais un identifiant comme `charbonniere`. Même chose dans Propriétés › Métadonnées › Résumé.
- [ ] Survol d'une détection grisée « Contexte moderne » (cocher la catégorie) : une ligne « **Contexte moderne** : <motif> (<donnée>) » ; une détection simplement informée porte « À noter : … » ; une détection sans contexte n'a aucune de ces lignes.
- [ ] Préflight de l'étape 4, puis Journal des messages › Python : plus d'avertissement `scipy.ndimage.morphology`.

## 80. MNT existants : marge des indices = plus grand rayon demandé (coutures du MSTP, 2026-11-18) ⭐ P1

Automatique : `tests/unit/test_mstp_coutures.py` et le banc `D:/brouillons/mstp_coutures_2026-11-18/banc.py` (rapport jointure / intérieur ≈ 1). En séance, mode MNT existants sur 4 dalles d'1 km jointives, MSTP coché :
- [ ] **80.1** Réglage par défaut : aucune ligne droite aux jointures sur l'image MSTP (rouge = échelle large) ; le journal dit « Marge inter-dalles de 200,5 m pour les indices… 50 m gardés pour la détection ».
- [ ] **80.2** Échelle large max 1 000 m : pas de couture ; si la mémoire manque, la dalle est signalée en échec au journal (relancer avec moins de calculs simultanés).
- [ ] **80.3** Détection cochée en plus : les images de la détection (technique/png) gardent la taille dalle + 50 m.

## 81. Arbre d'une analyse : « Qualité de la donnée », « Structures », « Indices » exclusif (2026-11-18) ⭐ P1

Automatique : `python-qgis.bat dev/rendu_hors_ecran.py arbre` sous les deux QGIS (projet écrit, chargement en direct, analyse déjà chargée rangée à l'ancienne) et `tests/unit/test_arbre_analyse_qgs.py`. En séance, sur un traitement avec MNT, LD, un autre indice, la couverture et la densité :
- [ ] **81.1 Ordre** : sous le groupe de l'analyse, « Qualité de la donnée », « Structures », « Indices » — dans `livrable/projet.qgs` comme après « Ajouter au projet QGIS courant ».
- [ ] **81.2 Qualité** : zones mal couvertes en tête, cochées ; couverture et densité décochées ; plusieurs cases cochables à la fois.
- [ ] **81.3 Indices exclusif** : LD seul coché à l'ouverture ; cocher le SVF décoche le LD ; MNT dans le groupe, en dernier. Sans LD : le premier indice coché.
- [ ] **81.4 Analyse déjà chargée** : une analyse ajoutée avec la version précédente (couverture dans « Indices », zones mal couvertes en tête du groupe) puis ajoutée de nouveau → rangée dans les nouveaux groupes, aucune couche en double.
- [ ] **81.5 Analyse d'avant 0.19.0** (sans titre, rasters à plat à la racine) : chargée comme avant, pas de groupe exclusif à la racine.

## 82. Fusion des fenêtres de détection : la boîte entière l'emporte sur le morceau coupé (2026-11-19) ⭐ P1

Automatique : `tests/unit/test_fusion_fragment_fenetre.py` (cas réel de la dalle 0995_6747) et `test_binaire_a_jour` (binaire recompilé). En séance, structures ponctuelles sur la dalle 0995_6747 :
- [ ] **82.1 Charbonnière à la coupure** (vers x = 1 709–1 748 px de l'image, y ≈ 635–673) : une seule boîte, qui couvre l'objet entier (≈ 39 px de côté, confiance ≈ 0,53) au lieu de sa moitié droite (21 px, 0,64).
- [ ] **82.2 Relance dans un dossier existant** : le journal annonce la purge du cache (moteur changé) et la ré-inférence des images.

## 83. Contexte moderne, suite : emprise, linéaires, patrimoine, exclusions à calibrer (2026-11-19) ⭐ P1

Automatique : `tests/unit/test_contexte_croisement.py`, `test_contexte_moderne.py`, `test_contexte_gpkg.py` ; mesures et galerie dans `D:/brouillons/galerie_regles_2026-11-19`. En séance, sur un traitement avec des structures linéaires (talus, chemins creux, parcellaire) et des ponctuelles :
- [ ] **83.1 Emprise** : le journal dit « lecture de la BD TOPO de l'IGN … autour des détections (… ; N requêtes par donnée) » ; `livrable/contexte/contexte_moderne.gpkg` ne contient que des objets proches des détections (quelques centaines de ko sur une zone de quelques km², au lieu de dizaines de Mo).
- [ ] **83.2 Linéaires** : un chemin creux sous un chemin de l'IGN porte « longe un chemin sur N % de sa longueur » dans `contexte_info`, jamais dans `contexte_moderne` ; un parcellaire qui croise une route n'en dit rien ; « Ajouter le contexte moderne » ajoute Routes et chemins, Voies ferrées, Talus, levées et fronts de carrière, Canalisations quand ils ont servi.
- [ ] **83.3 Patrimoine** : près d'un monument historique (ou en Bretagne, dans une zone de présomption), une détection de toute structure porte « site connu à proximité : … » ou « site connu : dans la zone … » dans `contexte_info`, jamais dans `contexte_moderne` ; `contexte_source` dit « données publiques » ; en Moselle, le journal ne cite aucune zone de présomption régionale ; « Ajouter le contexte moderne » ajoute les données de patrimoine qui ont servi.
- [ ] **83.4 Réservoirs, épuration, terrains de sport, parkings** : un enclos ou une dépression posé sur un bassin de station d'épuration, un réservoir, un terrain de sport ou un parking dessiné (≥ 10 % recouverts) passe dans « Contexte moderne » (« station d'épuration recouvrant N % de la détection ») ; sous 10 %, il est seulement informé.
- [ ] **83.5 Carrés symboliques** : ajouter « Équipements de transport » (Catalogue des flux) près d'un parking dessiné en carré de 5 m ; une détection qui contient le centre du carré est grisée, « parking signalé dans la détection (emprise non dessinée par l'IGN) » ; une détection à côté (centre dehors, à moins de 15 m) n'est pas grisée et porte « parking signalé à N m … » (révisé le 2026-11-19 : le carré compte comme un point).

## 84. Catégorie « Écartées », petits enclos, enclos sans trou (2026-11-19) ⭐ P0

Automatique : `tests/unit/test_ecartees.py`, `test_enclos_sans_trou.py`, `test_min_area_exemption.py`. En séance, sur Rambouillet (dalles 0605_6843, 0605_6844, 0606_6843, 0606_6844), Enclos coché :
- [ ] **84.1 Libellé** : la catégorie grise de la légende s'appelle « Écartées » (plus « Contexte moderne »), décochée ; le bilan « Par où commencer » a une colonne « écartées » et le sous-titre dit « N à examiner, M écartées ».
- [ ] **84.2 Petits enclos** : étape 3, l'aire minimale des Enclos vaut 50 m² par défaut (« ↺ » y revient) ; à la fin, la détection de 8 m² vers (606 000 ; 6 843 000) est dans « Écartées », au survol « Écartée : surface de 8 m², sous le minimum de 50 m² » ; rien n'est supprimé du GeoPackage (`ecart_taille`).
- [ ] **84.3 Contexte moderne toujours là** : une détection sur un bâtiment ou un bassin reste dans « Écartées », avec sa raison « Contexte moderne : … ».
- [ ] **84.4 Enclos plein** : l'enclos d'entraînement vers (606 332 ; 6 843 530) n'a plus de trou (contour seul, sans anneau intérieur).
- [ ] **84.5 Ancien traitement** : un dossier sans `ecart_taille` s'ouvre comme avant, sa catégorie grise s'appelle « Écartées ».

## 85. Portage macOS / Linux et barre des dalles (2026-11-27) ⭐ P1

Automatique : `tests/unit/test_executables.py`, `test_binaire_cv_par_os.py`, `test_bibliotheques.py`, `test_preflight.py` (fournisseur pdal, bibliothèques), `test_tile_selection.py`. En séance sous Windows, puis à la prochaine installation macOS / Linux :
- [x] **85.1 Barre des dalles fermée** : étape 1, « Choisir sur la carte », fermer la barre « Sélection des dalles IGN » par sa croix, cliquer une dalle → la barre revient avec le bon compte, aucune erreur Python. — ✅ 2026-12-07 sous QGIS 3.44 par MCP (barre revenue au second clic).
- [x] **85.2 Windows inchangé** : étape 4 au vert comme avant ; nouvelles lignes « Mosaïques des rasters (gdalbuildvrt) », « MNT et densité par la boîte à outils de QGIS (pdal) » (modes LAZ), « pandas / shapely / scipy » (détection cochée), toutes ✓. — ✅ 2026-12-07 sous QGIS 3.44 par MCP.
- [ ] **85.3 macOS / Linux, ce qui s'affiche** : relever l'étape 4 entière (capture) et le bandeau. PDAL/GDAL trouvés dans le bundle QGIS ? La commande pip proposée, lancée dans un terminal, puis QGIS redémarré : les bibliothèques passent-elles au ✓ ? Linux : la ligne pdal (Processing) dit-elle pourquoi un QGIS sans PDAL ne peut pas partir d'un nuage ?
- [ ] **85.3 bis Manuel, « Installer sous macOS, pas à pas »** (2026-12-09) : suivre les six gestes du chapitre « Installer et mettre à jour » sur un Mac sans rien d'autre ; chaque geste se passe-t-il comme écrit (bandeau, commande dans le Terminal sans mot de passe, étape 4 au vert après redémarrage, « par le Python de QGIS », case de la carte grisée) ?
- [ ] **85.4 Détection sous macOS** (« MNT existants », un modèle) : le journal dit « runner externe absent » puis l'inférence interne aboutit ; couches chargées. Sous Linux, voir § 101 (binaire livré depuis le 2026-12-08).

## 86. Détection sur un indice non coché : lancement bloqué (2026-11-27) ⭐ P1

Automatique : `tests/unit/test_indice_des_detections.py` ; rendu hors écran `dev/rendu_hors_ecran.py captures` (« indice non coché »). En séance, téléchargement IGN, quelques structures sur LD cochées à l'étape 3 :
- [x] **86.1 LD décoché** : à l'étape 2, décocher LD ; l'étape 4 affiche en rouge « Étape 2 : Les détections de N modèles lisent l'indice LD, qui n'est pas coché… » avec les noms des modèles, le rail marque l'étape 2 « à corriger », **Lancer le traitement** est grisé. — ✅ 2026-12-07 sous QGIS 3.44 par MCP.
- [x] **86.2 Correction** : recocher LD (ou décocher les structures nommées à l'étape 3) → le bandeau redevient vert, le lancement est permis. — ✅ 2026-12-07 sous QGIS 3.44 par MCP.
- [x] **86.3 Indices existants** : point de départ « Indices existants », mêmes structures → aucun blocage (les indices sont fournis). — ✅ 2026-12-07 sous QGIS 3.44 par MCP.
- [ ] **86.4 Indice non produit à l'exécution** (cas résiduel : le calcul de LD échoue sur toutes les dalles, par exemple en forçant une erreur) : le journal dit une seule fois « « … », « … » n'ont pas tourné : l'indice LD n'a pas été produit », sans chemin ; puis « Aucune détection n'a tourné » (jamais « aucune zone d'intérêt détectée ») et la fin est rouge « Détection impossible : l'indice LD n'a pas été produit… », pas ✅. Le chemin du dossier reste dans le journal complet.
- [x] **86.5 Dossier de sortie inaccessible** (vu en séance : disque D: débranché) : la ligne « Dossier de sortie » est en ✗ avec « volume inaccessible (D:\) » dans la colonne (plus « trouvé ») ; le bandeau dit « Introuvable ou inaccessible : Dossier de sortie », jamais « Un outil manque ». — ✅ 2026-12-07 sous QGIS 3.44 par MCP.

## 87. Fond de carte pour choisir les dalles (2026-12-01) ⭐ P1

Automatique : `tests/unit/test_grid_view.py` ; rendu hors écran `dev/rendu_hors_ecran.py captures` (« fond de repère » : Plan IGN ajouté une fois, rendu réel France puis zone). En séance :
- [x] **87.1 Projet vide** : nouveau projet, étape 1, « Choisir sur la carte » → la France s'affiche sur le Plan IGN (groupe « Fonds de carte », coché), message « « Plan IGN » ajouté pour vous repérer » ; en zoomant, la grille apparaît par-dessus. — ✅ 2026-12-07 sous QGIS 3.44 par MCP.
- [x] **87.2 Fond déjà là** : projet avec un fond (même décoché) → rien n'est ajouté ; relancer « Choisir sur la carte » n'ajoute pas un second Plan IGN. — ✅ 2026-12-07 sous QGIS 3.44 par MCP.
- [ ] **87.3 Hors ligne** : sans réseau, message « Plan IGN indisponible (connexion ?) », le choix des dalles reste possible.
- [x] **87.4 Zéro dalle au départ** : après un premier choix validé (N dalles), rouvrir « Choisir sur la carte » → « Valider (0 dalle) », aucune dalle en surbrillance ; le bouton « Reprendre la liste (N dalles) » les ajoute (les dalles déjà cliquées restent) ; champ vide ou zone d'étude en vecteur → pas de bouton. — ✅ 2026-12-07 sous QGIS 3.44 par MCP.
- [x] **87.5 Aperçu de la couverture** : « Choisir sur la carte », vue de la France → aplat orange léger sur la métropole, zones blanches là où l'IGN n'a pas de dalles ; en zoomant sous 1:1 500 000, l'aplat disparaît et la grille se dessine ; « Valider » ou « Annuler » retire l'aperçu avec la grille. — ✅ 2026-12-07 sous QGIS 3.44 par MCP.
- [x] **87.6 Contexte moderne visible** : fin d'un traitement avec détections, « Ajouter le contexte moderne » → le groupe « Contexte moderne » est DANS le groupe de l'analyse, entre « Structures » et « Indices » ; à 1:15 000 les bâtiments et cours d'eau se dessinent sur l'indice, les détections par-dessus (vu en séance MCP le 2026-12-01, Fénétrange). — ✅ 2026-12-07 sous QGIS 3.44 par MCP.

## 88. Rendu des détections : douteux, contexte depuis l'étape 6, lissage, axes et centres (2026-12-01) ⭐ P1

Automatique : `tests/unit/test_fiabilite.py` (pointillé), `test_contexte_etape6.py`, `test_formes.py`, `test_axes_centres.py`. En séance, sur la démo de Fénétrange relancée :
- [x] **88.1 Douteux en pointillé** : cocher « douteux » dans la légende d'une couche → contours en pointillé, même couleur que les autres niveaux (plus claire) ; les autres niveaux en trait plein. — ✅ 2026-12-07 sous QGIS 3.44 par MCP.
- [ ] **88.2 Contexte depuis l'étape 6** : étape 6, un traitement ancien (avant 2026-11-13, sans `livrable/contexte`) → « Ajouter au projet QGIS courant », puis « Ajouter le contexte moderne » → message « … ajoutées au projet, rangées par famille… », groupe « Contexte moderne » dans le groupe du traitement, entre Structures et Indices ; sur un traitement récent, lues dans le dossier (immédiat) ; un second clic dit « déjà dans le projet ». *2026-12-07 : non jouable, aucun traitement français sans `livrable/contexte` sur le poste ; seul le second clic « déjà dans le projet » a été vu.*
- [x] **88.3 Linéaires lissés** : relancer Fénétrange (même dossier, détection réutilisée) → zoomer à 1:2 000 sur le parcellaire : plus de marches d'escalier, tracé arrondi au même endroit qu'avant ; charbonnières et enclos inchangés ; le journal dit « Lissage des contours : N polygones (pixel 0.5 m) » (« Lissage des linéaires » avant le 2026-12-03). — ✅ 2026-12-07 sous QGIS 3.44 par MCP : traitement r92 (dalle 0781_6350) relancé, journal « Lissage des contours : N polygones (pixel 0.5 m) ».
- [x] **88.4 Axes et centres** : après la relance de Fénétrange, sous chaque structure du groupe « Structures », une couche « … · axes » (parcellaire) ou « … · centres » (charbonnières, enclos, dépressions), décochée ; cochée, elle a la couleur de son polygone, les axes passent au milieu des rubans (branches comprises), les centres au centre des cercles et des enclos ; « douteux » en pointillé sur les axes ; le bilan et le rapport ne changent pas de compte. — ✅ 2026-12-07 sous QGIS 3.44 par MCP : au chargement neuf, axes et centres décochés, dans la couleur du polygone.
- [x] **88.5 Relance dans le même dossier** (nouveau projet) : « Ajouter au projet » un traitement, le relancer dans le même dossier, puis « Ajouter au projet QGIS courant » en fin de traitement → un seul groupe d'analyse, qui prend la nouvelle date ; polygones, axes, centres, contexte et indice ensemble, l'indice sous les détections. Un groupe renommé à la main garde son nom. — ✅ 2026-12-07 sous QGIS 3.44 par MCP, après le correctif #91 : r92 ajouté puis relancé dans son dossier, un seul groupe passé de « 14:40 » à « 15:12 », axes et centres toujours en légende par catégories (2 à 5 classes, décochés), aucune couche invalide, contexte moderne (7 données) rangé dans le même groupe, indices sous les structures. Le groupe renommé à la main n'a pas été rejoué.

## 89. Haies au contexte moderne (2026-12-01) ⭐ P2

Automatique : `tests/unit/test_contexte_croisement.py` (haie longée, facultative), `test_contexte_moderne.py`. Mesuré sur Fénétrange : 827 haies (BD TOPO, `BDTOPO_V3:haie`), 2 parcellaires sur 717 les longent. En séance :
- [ ] **89.1** Relancer un traitement en bocage avec parcellaire → l'infobulle d'un parcellaire qui suit une haie dit « longe une haie sur N % de sa longueur » ; jamais dans « Écartées ». *2026-12-07 : non concluant sur r92, aucun linéaire ne longe une haie sur cette dalle.*
- [x] **89.2** « Ajouter le contexte moderne » → famille « Végétation » avec « Haies (BD Haie) » cochée, lignes vertes. — ✅ 2026-12-07 sous QGIS 3.44 par MCP : famille « Végétation », « Haies (BD Haie) » cochée, lignes vertes #1b7837.

## 90. Un « i » par étape de « Vos données » (2026-12-01) ⭐ P2

Automatique : `tests/unit/test_info_stades.py` ; capture `aide/img/etape1-source.png` (rendu hors écran sous les deux QGIS).
- [x] **90.1** Étape 1 : un « i » dans le coin de chacune des 5 étapes de la frise ; survol → texte (ce que l'étape attend, ce qui est calculé, ce qu'il faut) ; clic sur le « i » → même texte, **sans** changer le point de départ ; le « i » ne touche pas le bandeau « POINT DE DÉPART ». — ✅ 2026-12-07 sous QGIS 3.44 par MCP.

## 91. Nuages locaux en Lambert zone ou autre système projeté (2026-12-01) ⭐ P1

Automatique : `tests/unit/test_laz_crs.py`, `test_mnt_densite_parametres.py`, `tests/integration/test_ign_runner_finalize.py` ; banc hors écran (vrai PDAL) `D:/brouillons/lambert_zone_2026-12-01/banc_lambert.py` sous les deux QGIS : Lambert II étendu, Lambert-93 aux noms IGN, sans CRS, UTM 32 → traitements ; géographique, pieds, mélange, hors 1 km → refus.
- [x] **91.1** Un dossier de LAZ réels en Lambert II étendu (EPSG:27572) : étape 4 « Système de coordonnées des nuages » = « EPSG:27572 · N nuage(s) » ; traitement → couches chargées au bon endroit sur un fond IGN (QGIS reprojette à la volée), noms `EPSG_27572_…`, rapport « EPSG:27572 ». — ✅ 2026-12-03 par MCP sous QGIS 3.44, nuages **synthétiques** du banc (à rejouer sur de vrais LAZ) : « EPSG:27572 · 2 nuage(s) », 8 couches en 27572 à l'emprise exacte, bien placées sur l'orthophoto ; un projet en 2154 fait poser à QGIS la question de transformation (prendre la première).
- [x] **91.2** Un dossier mêlant un nuage en Lambert-93 et un en zone II : refus bloquant qui nomme les deux systèmes. — ✅ 2026-12-03 par MCP (QGIS 3.44).
- [ ] **91.3** Un nuage de 2 km × 2 km : n'est plus refusé (2026-12-17). Étape 4 : « Mise en dalles de 1 km des nuages » ✓ « 1 nuage sera découpé en dalles de 1 km (au plus 4 dalles). Une copie de ces nuages (… Go) sera écrite dans le dossier des résultats, vos fichiers ne sont pas modifiés. » ; plus aucune mention de `filters.splitter`. — à rejouer (l'ancien constat ✅ 2026-12-03 portait sur le refus).
- [x] **91.4** Dalles IGN téléchargées (mode Téléchargement IGN) : rien ne change (noms `LHD_FXX_…_LAMB93`, EPSG:2154). — ✅ 2026-12-03 par MCP (QGIS 3.44) : `LHD_FXX_0781_6350_MNT_A_0M50_LAMB93_IGN69.tif`, trace EPSG:2154.

## 92. Dossier de sortie trop profond pour Windows (2026-12-02) ⭐ P1

Automatique : `tests/unit/test_chemins_longs.py` (longueurs mesurées sur le traitement du constat), `test_find_world_file.py`. En séance, sous Windows, Téléchargement IGN, structures « Grandes dépressions » cochées :
- [x] **92.1** Dossier de sortie de 131 caractères ou plus : étape 4 bloquée, « Le dossier de sortie est trop profond pour Windows … plus court d'au moins N caractères » ; pastille sur l'étape concernée. — ✅ 2026-12-03 par MCP (QGIS 3.44), après correctif du rangement sur l'étape 1.
- [x] **92.2** Dossier de sortie court (`D:\essai\sortie`) : pas de message, les cinq modèles aboutissent. — ✅ 2026-12-03 par MCP (QGIS 3.44), 1 dalle, `D:/brouillons/r92/sortie` : cinq modèles aboutis, 6 min 27 s.

## 93. Contexte moderne au Catalogue des flux, « Parcellaire ancien » (2026-12-03)

Automatique : `test_tout_le_contexte_moderne_est_au_catalogue` (règle : ce que pose « Ajouter le contexte moderne » est au catalogue, sous le même identifiant ; l'inverse n'est pas exigé), fiches, aperçus et couvertures par `test_fonds_publics.py`.
- [x] **93.1** Catalogue des flux : les haies (« Aménagements modernes »), voies ferrées, réservoirs, cimetières, constructions, plans d'eau (« Bâti, routes et eau »), talus de l'IGN, cavités, mouvements de terrain (« Relief, sous-sol et mines »), lignes électriques, RPG, sites industriels (« Aménagements modernes ») ont leur vignette, leur fiche et s'ajoutent au projet ; « Talus, levées et fronts de carrière » n'est plus marqué « à l'essai ». — ✅ 2026-12-03 par MCP (QGIS 3.44) : 25 lignes, fiche des haies complète, CASIAS et SIS dessinés à Rombas.
- [x] **93.2** Fin d'un traitement, « Ajouter le contexte moderne » : les couches gardent la couleur de leur famille et le texte au clic du catalogue (haies : « Haie · relevée sur orthophotographie »). — ✅ 2026-12-03 par MCP (QGIS 3.44) : 30 couches ajoutées sur Rombas, textes du clic du catalogue, CASIAS et SIS en EPSG:4326.
- [x] **93.3** Étape 3 : la structure s'appelle « Parcellaire ancien » ; après un traitement, la couche porte ce nom, garde sa couleur d'avant, et son dossier est `livrable/detections/parcellaire_ancien/`. — ✅ 2026-12-03 par MCP (QGIS 3.44) : couleur inchangée (alias du registre) ; relancé dans le même dossier, l'ancien `parcellaire/` est purgé comme une variante périmée (corrigé en séance).

## 95. Vérification bloquante : bouton grisé, raison au journal (2026-12-03)

Automatique : `test_le_bouton_lancer_dit_ce_qui_bloque`, `test_l_echec_des_verifications_dit_pourquoi`, `test_run_preflight_rend_les_controles_refuses`.
- [x] **95.1** Étape 4 avec un contrôle bloquant (nuage de 2 km × 2 km) : « Lancer le traitement » grisé, « Lancement impossible : 1 vérification en échec (étape 4) » à sa gauche, le contrôle nommé en infobulle ; actif pendant que la vérification tourne. — ✅ 2026-12-03 par MCP (QGIS 3.44).
- [x] **95.2** Un lancement qui échoue à ses vérifications préalables nomme au journal chaque contrôle refusé et sa raison, avec le renvoi vers l'aide « Dépannage ». — ✅ 2026-12-03 par MCP (QGIS 3.44).

## 96. Étape 1 sans défilement, blocs de hauteur fixe (2026-12-03)

Automatique : `test_etape_1_sans_defilement_et_blocs_de_hauteur_fixe` ; mesuré hors écran sous QGIS 3.44 et 4.0.3 à 1120 × 700 (quatre points de départ : aucun défilement, blocs de hauteur constante) et en séance sous QGIS 3.44.
- [x] **96.1** À l'ouverture de l'assistant, étape 1 : pas de barre de défilement ; « Cliquez sur ce que vous possédez… » est le sous-titre de l'en-tête. — ✅ 2026-12-03 par MCP (QGIS 3.44, 1120 × 700) : aucune barre de défilement.
- [x] **96.2** Cliquer tour à tour les quatre points de départ : les blocs « 1 Point de départ » et « 2 Vos fichiers » ne changent pas de hauteur (un message sous un champ prend la ligne réservée). — ✅ 2026-12-03 par MCP (QGIS 3.44) : blocs à 225 et 266 px dans les quatre points de départ.

## 94. Couleur des cratères stable d'une session à l'autre (2026-12-03)

Automatique : `test_l_alias_vers_une_classe_plus_ancienne_tient_a_la_relecture` ; relu en séance avec le registre du poste (Cratères `#b94646` rouge, Dépressions circulaires grandes `#f96a06` orange, autres structures inchangées).
- [x] **94.1** QGIS redémarré, onglet 6, un traitement avec cratères et grandes dépressions ajouté au projet : « Cratères » en rouge, « Dépressions circulaires grandes » en orange ; les autres structures gardent leur couleur habituelle. — ✅ 2026-12-03 par MCP (QGIS 3.44), plugin rechargé (registre relu comme au démarrage), traitement DDTM du 02/12 ajouté depuis l'onglet 6 : Cratères rouge (`#813131` en « très probable »), Dépressions circulaires grandes orange (`#ae4a04`), autres inchangées.

## 97. Enclos et dépressions circulaires grandes lissés (2026-12-03)

Automatique : `test_a_lisser_linéaires_enclos_et_grandes_depressions`, `test_la_conversion_lisse_les_lineaires_apres_la_fusion` ; mesuré sur les détections de Fénétrange (43 enclos, 869 dépressions) : écart d'aire médian 0,3 et 0,7 %, contour déplacé de 0,76 m au plus pour 95 % des formes (parcellaire déjà lissé : 0,6 %, 0,76 m).
- [x] **97.1** Relancer un traitement avec enclos et grandes dépressions dans le même dossier → à 1:2 000, plus de marches d'escalier sur leurs contours ; cratères et charbonnières inchangés ; le journal dit « Lissage des contours : N polygones ». — ✅ 2026-12-03, vérifié par l'utilisateur dans QGIS (relance de Fénétrange, détection réutilisée).

## 98. Aires minimales par défaut (2026-12-03)

Automatique : `test_aires_minimales.py` (valeurs du catalogue ; filtre après la fusion) ; étude `D:/brouillons/etude_aires_min/rapport.md`, valeurs ajustées par l'utilisateur.
- [x] **98.1** Étape 3, ▸ Réglages d'une structure : « Aire min » vaut 5 (dépressions circulaires grandes), 20 (charbonnières, fours, chemins creux, parcellaire ancien, talus et fossés), 30 (enclos), 40 (enclos circulaires), 0 (cratères, tranchées) ; ↺ y revient. — ✅ 2026-12-03, vérifié par l'utilisateur dans QGIS.
- [x] **98.2** Traitement avec parcellaire ancien : les fragments de moins de 20 m² sont dans « Écartées » avec « surface de N m², sous le minimum de 20 m² » au survol ; un tracé fait de morceaux recollés n'y est pas. — ✅ 2026-12-03, vérifié par l'utilisateur sur Fénétrange, après avoir retiré de la configuration « demo_fenetrange » l'aire figée à 0 m² (réglage propre au parcellaire ancien et aux dépressions circulaires grandes, enregistré avec leur seuil de confiance).

## 99. Cratères sans plancher de 10 px² (2026-12-03)

Automatique : `test_plancher_contours.py` ; étude `D:/brouillons/etude_plancher/rapport.md` (700 tuiles de test, fonction du plugin : rappel 0,34 → 0,65, précision 0,73 → 0,64) ; vérifié sur la dalle 0780_6350 de DDTM avec le code du dépôt : 2 180 polygones contre 1 025 avec l'ancien plancher.
- [x] **99.1** Relancer un traitement avec cratères dans le même dossier : la détection des cratères est refaite (clé du cache changée pour ce seul modèle ; tous les modèles le sont si le binaire de détection a été recompilé depuis, sa version faisant partie de la clé) ; environ deux fois plus de cratères, les nouveaux petits (1 à 4 m²). — ✅ 2026-12-04 par MCP (QGIS 3.44), dalle 0781_6350 : 1 400 cratères contre 734, dont 828 sous 4 m² ; les cinq modèles refaits (binaire recompilé depuis le passage précédent).
- [x] **99.2** Regarder sur le LD une dizaine de petits cratères nouveaux : vrais trous d'obus ou bruit ? (décision : garder 0 m² ou poser une aire minimale par défaut aux cratères). — ✅ 2026-12-04, décision de l'utilisateur après examen sur le LD de la dalle 0781_6350 : on garde 0 m² (pas d'aire minimale par défaut pour les cratères).
- [ ] **99.3** Regroupement de cratères : vérifier que les zones restent pertinentes avec deux fois plus de cratères (sa règle DBSCAN a été calibrée avec l'ancien plancher). — 2026-12-04 sur la dalle 0781_6350 : aucune zone avant (aucun groupe ≥ 35 cratères) ni après (3 groupes ≥ 35, écartés par conf_p90 ≤ 0,55 < 0,60) ; à rejouer sur le banc des carrières du Gard (D:/pipeline_results/detection_carrieres) pour une vraie mesure.
- [x] **99.4** « Cratères » et « Regroupement de cratères » cochés, relancés dans un dossier où « Cratères » seul avait tourné : une seule couche « Cratères » (celle du regroupement) ; le journal dit « dossier d'une relance précédente retiré … crateres/ » ; le bilan ne compte pas deux fois les cratères. — ✅ 2026-12-04 par MCP (QGIS 3.44), dalle 0781_6350 : « crateres/ » retiré, une seule couche « Cratères », bilan « Regroupement de cratères : 1 400 ».
- [x] **99.5** Le cas inverse : « Cratères » seul, relancé dans un dossier où « Cratères » et « Regroupement de cratères » avaient tourné : une seule couche « Cratères » ; le journal complet dit « dossier d'une relance précédente retiré … regroupement_de_crateres/ » ; le bilan ne compte les cratères qu'une fois. — ✅ 2026-12-07 sous QGIS 3.44 par MCP : r92 relancé avec « Cratères » seul, `regroupement_de_crateres/` retiré, une seule couche « Cratères », bilan 1 400, ligne au journal.

## 100. Étape 1 en trois blocs : désigner, puis voir ce qu'on a désigné (2026-12-04) ⭐ P1

> Refonte choisie par l'utilisateur le 2026-12-04 (proposition C de `D:/brouillons/vos_fichiers/`). Trois blocs :
> « 1 Point de départ » (la frise, sans bandeau bleu), « 2 Votre zone d'étude » (ce titre dans les quatre points de
> départ), « 3 Vos résultats ». Remplace § 96.2 (« Vos fichiers ») et révise § 62.2.

Automatique : `tests/unit/test_zone_etude.py` (phrases, états, refus tenus sur les vrais messages de l'étape 4), `test_etape_1_*` de `test_patrons_ui_ast.py` (trois blocs, hauteurs, lecture en arrière-plan, cartes sans champ de chemin), `dev/recette_auto.py` § 61.2 et § 62.2 sous QGIS 3.44 et 4.0.3. Mesuré hors écran sous les deux QGIS à 1120 × 700 par `D:/brouillons/vos_fichiers/etape1.py` : 25 états (quatre points de départ × rien choisi, lecture, rempli, erreurs, refus), défilement 0, blocs de 156, 254 et 88 px partout ; fenêtre ramenée à 980 px sans débord. Lecture mesurée (QGIS 3.44, disque local) : zone d'un polygone de 8 000 km², 0,3 s ; zone de 2 000 parcelles, 15 s ; 1 575 indices TIF, 9 s ; 1 317 MNT, 23 s à froid puis 7 s ; 201 nuages LAZ, 18 s.

- [x] **100.1 Trois blocs, pas de défilement** : à l'ouverture (1120 × 700), étape 1 : « 1 Point de départ », « 2 Votre zone d'étude », « 3 Vos résultats », sans barre de défilement ; cliquer tour à tour les quatre points de départ : aucun bloc ne change de hauteur, le titre du bloc 2 reste « Votre zone d'étude », sa première phrase change, le rail dit le même nom que la frise. — ✅ 2026-12-04 par MCP (QGIS 3.44) : trois blocs, défilement 0 à 1120 × 700 ; hauteurs identiques dans les 4 modes et 25 états mesurées hors écran sous 3.44 et 4.0.3.
- [x] **100.2 Choisir sur la carte** (en séance, canevas) : « Dalles IGN à télécharger », carte « Choisir sur la carte » (marquée « LE PLUS SIMPLE ») → l'assistant se masque, choisir quelques dalles, **Valider** → de retour, la carte de choix est marquée, l'aperçu dessine un carré par dalle et dit « N dalles · N km² · ≈ … à télécharger », « choisies sur la carte » ; aucun chemin de fichier n'est affiché, ni dans l'aperçu ni en infobulle. **Modifier** rouvre le choix sur la carte (« Reprendre la liste (N dalles) » dans la barre) ; valider une autre sélection met le compte à jour. **Effacer** revient à « Votre zone apparaîtra ici une fois choisie. ». — ✅ 2026-12-04 par MCP (QGIS 3.44) : outil ouvert, 9 dalles sélectionnées par programme puis Valider → carte marquée, aperçu « 9 dalles · 9 km² · ≈ 0,5–3,6 Go », aucun chemin interne affiché ; grille retirée et outil de déplacement rétabli.
- [x] **100.3 Couche du projet QGIS** (en séance, projet avec une couche de polygones et un groupe) : carte « Couche du projet QGIS… » → choisir la couche → « couvrent la couche « <nom> » », dalles dessinées, carte marquée ; refaire avec un groupe de couches : mêmes retours, les couches du groupe réunies. — ✅ 2026-12-04 par MCP (QGIS 3.44), couche mémoire (choix de la fenêtre simulé) : « 25 dalles … couvrent la couche « Zone test recette 100 » » ; groupe non joué.
- [x] **100.4 Fichier de zone** : carte « Fichier de zone… » → un `.shp` ou `.gpkg` de zone → « lecture en cours » puis les dalles ; survoler la ligne « couvrent <fichier> » : le chemin du fichier. Une liste de dalles `.txt` : « de la liste <fichier> ». Un fichier en pleine mer : « Aucune dalle LiDAR HD de l'IGN ne couvre cette zone. » en rouge. — ✅ 2026-12-04 par MCP : zone_300km2.gpkg → 336 dalles en 0,2 s ; fichier absent → message rouge ; liste .txt (recette 92) → carte « Fichier de zone », traitement complet lancé et terminé (46 s). Fichier de parcelles (union en une opération, 2026-12-04) : 2 000 parcelles 0,34 s (15 s avant), 20 000 parcelles 2,9 s par l'étape 1 (plus de 10 min avant), mêmes dalles.
- [x] **100.5 Dossier conforme** : « MNT existant », un dossier de MNT → pendant la lecture, « Lecture de vos fichiers en cours… N sur M fichiers », l'assistant reste utilisable (changer d'étape, de point de départ) ; puis la liste « Ce que le plugin attend · vérifié dans vos fichiers » cochée (nombre de fichiers, système de coordonnées, résolution) et l'emprise dessinée, un rectangle par fichier. Même chose pour « Nuages LiDAR » (troisième ligne : « Chaque nuage tient dans un carré de 1 km ») et « Indices de visualisation existants ». — ✅ 2026-12-04 par MCP : 621 MNT de Loire-Atlantique lus en 4,9 s avec « 114 sur 621 fichiers », interface jamais bloquée plus de 61 ms ; nuages Lambert II (2 LAZ) et indices LD cochés.
- [x] **100.6 Dossier refusé** : un dossier sans TIF → première ligne rouge « Aucun fichier TIF ou ASC dans ce dossier… » ; des TIF en EPSG:4326 → « Système en degrés… » ; deux résolutions → « Plusieurs résolutions (…) : un dossier par résolution » ; un chemin inexistant → « Ce dossier est introuvable… ». Dans chaque cas l'étape 4 dit la même chose à sa façon (elle fait foi) et la hauteur des blocs n'a pas bougé. — ✅ 2026-12-04 par MCP : dossier vide (« Aucun fichier TIF ou ASC »), mélange EPSG:27572/2154 (« Plusieurs systèmes »), Loire-Atlantique (« Plusieurs résolutions », comme l'étape 4) ; TIF en degrés non joué.
- [x] **100.7 Dossier injoignable** : taper dans le champ le chemin d'un partage réseau débranché (`\\serveurabsent\mnt`) : l'écran ne se fige pas pendant la frappe ; l'aperçu dit « lecture en cours » puis « Ce dossier est introuvable… ». *Jouée le 2026-12-05 sous QGIS 3.44 par l'utilisateur : « Rien à montrer : ce dossier est introuvable », ligne ✗ avec le conseil « Parcourir… » ; retour au dossier des 621 MNT de Loire-Atlantique : trois ✓, « Une seule résolution : 0,5 m », 621 fichiers · environ 561 km² (après le correctif `TOLERANCE_LOT`).*
- [x] **100.8 Vos résultats** : champ vide → « Choisissez un dossier à part : le plugin y range ce que vous gardez et ses fichiers de travail. » ; un dossier dans les données → message rouge ; le nom de l'analyse suit le dossier tant qu'il n'est pas saisi. — ✅ 2026-12-04 par MCP : champ vide, dossier dans les données (refus rouge), nom de l'analyse qui suit le dossier.
- [x] **100.9 Rien ne change ailleurs** : enregistrer la configuration puis la recharger, relancer depuis l'onglet 6 (« Relancer avec un seuil changé ») : la zone et son aperçu reviennent ; pendant un traitement, l'étape 1 se lit mais cartes, « Modifier », « Effacer » et « Parcourir… » sont grisés. *Jouée le 2026-12-05 sous QGIS 3.44 par MCP : configuration enregistrée, « Effacer », rechargée → même aperçu (2 dalles, 2 km², même source) ; « Relancer avec un seuil changé » ouvre l'étape 3 avec la zone et son aperçu (DDTM : 9 dalles, demo_fenetrange : 43 fichiers) ; traitement d'essai lancé : étape 1 lisible, cartes, « Modifier », « Effacer », les deux « Parcourir… » et les points de départ grisés, champ en lecture seule, tout se rouvre à l'annulation. ⚠ Défaut vu : la relance d'une analyse dont les dalles ont été choisies sur la carte relit `data/temp_zones/dalles_selection.txt`, réécrit à chaque sélection — DDTM (6 dalles traitées) revient avec les 9 dalles d'une sélection ultérieure. Corrigé le même jour : chaque sélection a son fichier (`dalles_selection_<empreinte>.txt`) et la relance reprend `technique/sources/dalles_urls.txt` ; DDTM revient avec ses 6 dalles (MCP).*
- [x] **100.10 Deux sélections, deux configurations** (2026-12-05) : choisir 2 dalles sur la carte, enregistrer la configuration « A » ; choisir 3 autres dalles, enregistrer « B » ; recharger « A » → ses 2 dalles reviennent (pas les 3 de « B ») ; « Modifier » rouvre la carte à 0 dalle et « Reprendre la liste (2 dalles) » surligne celles de « A ». *Jouée le 2026-12-05 sous QGIS 3.44 par MCP (sélection posée sur la grille, « Valider » de la barre) : deux fichiers `dalles_selection_a104b9896e.txt` / `…_e8b6ab51ca.txt`, « A » rechargée → 2 dalles · 2 km², voie carte ; « Reprendre la liste » resélectionne exactement les 2 dalles de « A » ; « Annuler » retire la grille sans toucher à la source.*

## 101. Binaire de détection Linux et carte graphique NVIDIA (2026-12-08) ⭐ P1

Automatique : `tests/unit/test_appareil.py` (cartes de `nvidia-smi`, fournisseur CUDA sans TF32, motif de refus), `test_carte_graphique.py` (binaire `onnxruntime-gpu` accepté), `test_binaire_cv_par_os.py` (CUDA du dossier du plugin dans l'environnement du binaire), `test_runner_binary_fresh.py` (binaire Linux à jour). Joué hors QGIS le 2026-12-08 dans un conteneur Debian 11 avec une RTX 4060 (banc `D:/brouillons/binaire_linux`) : binaire lancé, carte sondée et retenue, détections comparées au processeur et au binaire Windows. Reste, sur un vrai poste Linux :
- [ ] **101.1 Étape 4** : « Moteur de détection » ✓ avec le chemin du binaire (plus « par le Python de QGIS ») ; la case « Détection sur la carte graphique » est cochable.
- [ ] **101.2 Sans CUDA** (poste avec carte NVIDIA, bibliothèques non installées) : le traitement aboutit sur le processeur ; le journal dit « carte graphique écartée : … bibliothèques CUDA 12 et cuDNN 9 introuvables … » et renvoie au dépannage.
- [ ] **101.3 Avec CUDA** : lancer la commande pip du manuel (chapitre Installer, « La carte graphique sous Linux »), cliquer « Oublier » à l'étape 4, relancer → le journal dit « détection sur la carte graphique « … » : première image en … contre … sur le processeur, N détection(s) retrouvée(s) » ; au traitement suivant « (vérifiée sur ce poste) ».
- [ ] **101.4 Poste sans carte NVIDIA** : « carte graphique demandée, mais aucune carte graphique utilisable sur ce poste ; détection sur le processeur », traitement normal.
- [ ] **101.5 macOS inchangé** : case grisée, détection par le Python de QGIS.

## 102. Relief : le projet livré prêt pour la coupe et la vue 3D (2026-12-12) ⭐ P1

Prouvé hors écran sous les deux QGIS (`dev/controle_livrable.py` : élévation du MNT, terrain du projet, aucun chemin de poste, profil non vide). Reste à voir en séance :

- [ ] **102.1** Ouvrir `livrable/projet.qgs` d'un traitement neuf → Vue ▸ Profil d'élévation, tracer un trait en biais sur une détection : la courbe du terrain s'affiche, sans aucun réglage.
- [ ] **102.2** Même projet → Vue ▸ Nouvelle vue cartographique 3D : le relief est celui du MNT, l'indice coché est drapé dessus.
- [ ] **102.3** Projet courant quelconque → « Ajouter au projet QGIS courant » : le profil marche sur les couches ajoutées ; Projet ▸ Propriétés ▸ Terrain est **inchangé**.
- [ ] **102.4** Traitement en Indices existants (sans MNT) : projet ouvert sans erreur, terrain plat.
- [ ] **102.5** Relance dans le même dossier, couches chargées : après le traitement, le profil marche toujours sur le MNT rebranché.
- [ ] **102.6** Cocher « Courbes de niveau (0,25 m) » : courbes brunes par-dessus l'indice affiché, une plus épaisse tous les mètres ; changer d'indice dans le groupe exclusif ne la décoche pas ; l'affichage reste fluide en se déplaçant sur une mosaïque de plusieurs dalles.

## 103. Relief mesuré de chaque détection (2026-12-12) ⭐ P1

Prouvé par script : `tests/unit/test_relief_detections.py` (reliefs synthétiques), `dev/relief_detections.py` puis `dev/controle_livrable.py` sur deux livrables réels sous les deux QGIS (champs, formes admises, alias, infobulle). Reste à voir en séance :

- [ ] **103.1** Traitement neuf avec détection (Dalles IGN) : le journal dit « ⛰ Relief mesuré : N détections… » ; `livrable/traitement.json` porte `relief` avec la méthode.
- [ ] **103.2** Survol d'une détection : l'infobulle dit « Relief +0,71 m · bosse · diamètre 15 m · sol mesuré 100 % » ; rien pour une détection non mesurable.
- [ ] **103.3** Formulaire d'une détection : les champs relief, forme, irrégularité, diamètre (ou largeur), sol mesuré, en lecture seule, entre la fiabilité et le contexte.
- [ ] **103.4** Filtre `"forme" = 'bosse'` sur des dépressions : les objets affichés sont bien en relief à la coupe.
- [ ] **103.5** Traitement en MNT existants : champs de relief présents, pas de `sol_mesure_pct`. En Indices existants : aucun champ, aucune erreur au journal.
- [ ] **103.6** Relance dans le même dossier d'un traitement ancien : les champs apparaissent, la détection n'est pas refaite.
- [ ] **103.7** L'avis de l'archéologue : sur vingt détections regardées à la coupe, la forme écrite est-elle la bonne, et une forme vide est-elle bien un relief douteux ?

## 104. Panneau « Coupe des détections » (2026-12-12) ⭐ P1

Prouvé par script : `tests/unit/test_coupe.py`, `tests/unit/test_coupe_dock_ast.py`, et `dev/rendu_hors_ecran.py coupe --dossier <dossier de sortie>` sous les deux QGIS (une coupe mesurée par détection et par bouton de coupe, « Suivante », points sol du nuage lus sans fichier créé, verdict écrit, relu puis effacé sur une copie). Le canevas n'existe pas hors écran : reste à voir en séance.

- [ ] **104.1** Menu Extensions ▸ Archéolog'IA ▸ Coupe des détections : le panneau s'ancre en bas, sous la carte ; sans couche de détections il dit quoi faire. Même panneau par le bouton « Coupe des détections » de la fin d'un traitement.
- [ ] **104.2** Clic sur une détection avec l'outil de sélection : la coupe apparaît, le trait de coupe en tirets noirs est sur la carte, l'emprise est dans la couleur de la couche.
- [ ] **104.2 bis** Panneau ouvert : la détection sélectionnée est en contour seul sur la carte (pas de jaune plein, contour toujours visible dans la couleur de la couche) ; case « Trait de coupe » décochée : le trait en tirets quitte la carte ; la courbe n'est coloriée que dans la bande « détection » ; panneau fermé : la sélection de QGIS reprend sa couleur ; Projet ▸ Propriétés ▸ Général : la couleur de sélection du projet n'a pas changé.
- [ ] **104.3** Survol de la coupe : un rond suit sur la carte ; la lecture (distance, altitude, écart au sol, points sol) remplace la légende de l'axe.
- [ ] **104.4** « Grand axe » / « Petit axe » (ponctuelle), « Au quart » / « Au milieu » / « Aux trois quarts » (linéaire) : le trait change sur la carte et reste en travers du linéaire.
- [ ] **104.5** « Retirer la pente » décochée : altitudes et ligne de sol inclinée ; cochée : hauteurs autour de 0.
- [ ] **104.6** Traitement en dalles IGN avec `technique/` : « Points sol du nuage » ajoute les points verts en une seconde environ, rien n'apparaît dans l'arbre des couches, aucun fichier n'est créé à côté du nuage. Sans `technique/` ou en MNT existants : case grisée, l'infobulle dit pourquoi.
- [ ] **104.7** « Oui » : le champ `validation` de la détection vaut « oui » (table d'attributs), le bouton reste enfoncé ; second clic : champ vidé. Couche en session d'édition : le verdict attend l'enregistrement de la session, qui reste ouverte.
- [ ] **104.8** « Suivante » (ou Espace, le panneau ayant la main) : la carte se cadre sur la détection suivante ; un niveau décoché dans la légende est sauté ; avec « Passer les détections déjà validées », celles qui ont un verdict aussi ; au bout de la couche (3 sur 3), « Suivante » revient à la première et « Précédente », depuis la première, va à la dernière ; quand toutes ont un verdict et que la case est cochée, le panneau le dit.
- [ ] **104.9** Sélection d'un axe ou d'un centre : le panneau demande de sélectionner le contour. Traitement en Indices existants : pas de coupe, verdicts disponibles.
- [ ] **104.10** Fermer le panneau : le trait et le rond quittent la carte. Recharger l'extension : l'entrée de menu n'est pas en double, le panneau a disparu.
- [ ] **104.11** Projet dans un autre système de coordonnées que les couches : le trait de coupe reste sur la détection.
- [ ] **104.12** Thème sombre de QGIS (Préférences ▸ Options ▸ Général) : la coupe reste lisible.
- [ ] **104.13** L'avis de l'archéologue : la coupe aide-t-elle à trancher, et les deux ou trois coupes proposées sont-elles les bonnes ?


## 105. Vue 3D pilotée depuis le panneau Coupe (2026-12-12) ⭐ P1

Il n'y a pas d'affichage 3D hors écran : `dev/rendu_hors_ecran.py coupe` ne prouve que le câblage (une doublure note que la barre transmet exagération, habillage, azimut, détections, que la vue suit « Suivante » et reçoit le trait de coupe), `tests/unit/test_coupe_dock_ast.py` les interdits (jamais de vue créée ni détruite par l'extension, terrain du projet intact, rien ajouté au projet). Vu une fois en séance sous QGIS 3.44 (2026-12-12) : la vue s'ouvre, relief et indice drapé, détection au centre. **Tout le reste est à voir en séance, sous QGIS 3 et QGIS 4.**

- [ ] **105.1** Détection sélectionnée, « Voir le relief en 3D » : une vue « Relief 3D — ArcheologIA » s'ouvre, cadrée sur la détection, les couches affichées drapées sur le relief.
- [ ] **105.2** « Suivante » : la même vue se déplace sur la détection suivante, en gardant le point de vue choisi à la souris ; aucune seconde fenêtre.
- [ ] **105.3** Curseur « Hauteurs × » de 1 à 10 : le relief de la structure s'aplatit ou se dresse (et non le seul bloc de la scène), la vue reste centrée.
- [ ] **105.4** Habillage « Relief ombré » : le relief éclairé seul, sans couche ajoutée à l'arbre ; le curseur « Soleil » fait tourner la lumière. « Qualité du sol » : la Densité (sinon la Couverture) et, par-dessus, les zones mal couvertes si la couche est dans le projet ; sans elles dans le projet, le panneau le dit et revient aux couches affichées.
- [ ] **105.4 bis** La liste des habillages propose aussi chaque image calculée du traitement présente dans le projet (MNT, indices, Densité, Couverture ; pas les courbes de niveau) : en choisir une la pose seule sur le relief, sans la cocher dans l'arbre des couches ; la retirer du projet ramène aux couches affichées.
- [ ] **105.5** Case « Détections » : les contours apparaissent et disparaissent du relief. La détection montrée n'est jamais remplie du jaune de la sélection : contour seul, dans la couleur de la couche.
- [ ] **105.6** Le trait de coupe est dessiné sur le relief ; changer de coupe ou régler la coupe libre le déplace ; le survol de la coupe y pose un tiret. Le relief ne clignote-t-il pas à chaque survol ? Case « Trait de coupe » du panneau décochée : le trait quitte le relief et la carte, la coupe dessinée ne change pas.
- [ ] **105.7** Projet ▸ Propriétés ▸ Terrain : le terrain du projet n'a pas changé. Enregistrer puis rouvrir le projet avec la vue ouverte : pas d'erreur.
- [ ] **105.8** Fermer la vue 3D à la main, recliquer « Voir le relief en 3D », puis fermer QGIS : aucun plantage. Recharger l'extension vue ouverte : aucun plantage.
- [ ] **105.9** Traitement sans MNT dans le projet : message qui demande d'ajouter les couches du traitement. QGIS 3.34 à 3.40 : la barre 3D n'apparaît pas.

## 106. Coupe libre et nuage par classes (2026-12-12) ⭐ P1

Prouvé par script sous les deux QGIS : coupe libre nord-sud de 60 m mesurée, nuage lu en « points sol » (1 classe) puis « toutes les classes » (5 classes), sans fichier créé. Reste à voir en séance :

- [ ] **106.1** Bouton « Libre » : les champs direction et longueur apparaissent, partent de la coupe affichée ; le trait suit sur la carte, centré sur la détection ; le réglage est gardé à la détection suivante.
- [ ] **106.2** « Nuage : toutes les classes » sous forêt : la canopée en orange au-dessus du sol en vert ; « points sol » pour revenir au détail du sol.

## 107. Panneau Coupe : étude UI/UX, propositions P1 à P17 (2026-12-16) ⭐ P1

Prouvé par script sous les deux QGIS : bouton de coupe enfoncé (P15), verdict coché en gras et compteur (P10), verdict puis suivante (P1), cases et bouton 3D grisés sans détection (P11), titre et ligne d'état élidés (P5), alertes et faits (P4), légendes du dessin (P6), palette sombre (P12), barre 3D repliée puis montrée, bouton qui recadre (P8), sept commandes de caméra et case de souris transmises (P9, P16). Reste à voir en séance, dans QGIS de bureau :

- [ ] **107.1** (P2) Panneau ouvert, cliquer sur la carte puis taper O, P ou N : le verdict s'écrit ; Entrée passe à la suivante, Maj+Entrée revient ; Espace déplace toujours la carte. Avec un outil de numérisation actif, les lettres ne gênent pas.
- [ ] **107.2** (P3) Taper deux fois O : le verdict reste « oui » ; Suppr l'efface ; une touche maintenue n'écrit qu'une fois.
- [ ] **107.3** (P1) Case « Passer à la suivante après le verdict » cochée : le bouton s'enfonce, puis la détection suivante arrive ; la case est retrouvée cochée après un redémarrage de QGIS.
- [ ] **107.4** (P14) Touches 1, 2, 3 et L : la coupe change et son bouton s'enfonce ; Maj+Espace revient à la précédente.
- [ ] **107.5** (P12) Trait de coupe noir sur liseré blanc sur la carte, lisible sur un indice sombre ; décocher « Trait de coupe » retire les deux.
- [ ] **107.6** (P8) Fermer la vue 3D par sa croix : en une seconde la rangée de réglages se replie et le bouton redevient « Voir le relief en 3D ». « Recadrer la vue 3D » remet la détection au centre, de trois quarts, nord en haut.
- [ ] **107.7** (P9) Boutons ↺ ↻ ▲ ▼ − + et « Dessus », puis touches ← → ↑ ↓ − + 0 panneau ayant la main : la vue tourne autour de la détection dans le sens annoncé par l'infobulle.
- [ ] **107.8** (P16) Dans la vue 3D : glisser tourne autour de la détection (le relief suit la souris), la molette approche, le clic droit glissé déplace ; O, P, N et Entrée tapés dans la vue donnent le verdict et passent à la suivante. Décocher « Souris : tourner autour de la détection » : les commandes de QGIS reviennent. Fermer la vue, puis recharger l'extension vue ouverte : QGIS ne tombe pas. **Sous les deux QGIS.**
- [ ] **107.9** (P17) Icône dans la barre d'outils : elle ouvre et cache le panneau, et reste cochée tant qu'il est visible (fermé par sa croix : décochée).
- [ ] **107.10** (P7) Manuel ▸ « La coupe du terrain » : l'image s'affiche, le tableau des touches tient dans la largeur.
- [ ] **107.11** Choisir une autre structure dans la liste du panneau → sa première détection à valider s'affiche et la carte s'y cadre, sans clic sur « Suivante » ; une couche qui a déjà une détection sélectionnée garde la sienne.
- [ ] **107.16** Panneau fermé, cliquer son icône → une détection est montrée aussitôt (celle déjà sélectionnée, sinon la première à valider) et la carte s'y cadre. Structure déjà visitée rechoisie dans la liste → la carte s'y cadre aussi.
- [ ] **107.12** QGIS 4, vue 3D ouverte : cocher et décocher une couche du panneau Couches → la détection montrée reste en contour seul (pas de jaune plein), le trait de coupe reste. La vue 3D ouverte pour la première fois fait au moins 1000 × 760 px.
- [ ] **107.13** Compléments du verdict : touche `V` sur une détection sans verdict → « ✓ Non » et la liste montre « végétation (V) » ; la table d'attributs porte une colonne `validation_raison` (créée à ce moment) ; touche `O` ensuite → la raison est vidée, la liste revient à « Raison du « non » (facultatif) ». Avec « Passer à la suivante après le verdict », `V` enchaîne comme `N`.
- [ ] **107.14** « Autre nature » : choisir une structure → `corr_pred` la porte dans la table d'attributs et dans le formulaire ; « Autre nature (facultatif) » rechoisi → champ vidé.
- [ ] **107.15** Note : taper un texte, puis Entrée → la détection suivante s'affiche avec une case vide, et la note est dans `validation_note` de la détection **précédente** ; y revenir par « Précédente » la remontre. Taper O, P, N ou Espace dans la case écrit des lettres, sans donner de verdict.

## 108. QGIS sombre : l'assistant reste clair (2026-12-16) ⭐ P1

Automatique : `tests/unit/test_theme_sombre.py` (palette claire, feuille d'isolement posée en sombre seulement, chaque fenêtre et chaque menu passés par le thème, liens). Rendu hors écran sous les deux QGIS : `dev/rendu_hors_ecran.py captures|manuel|profil|journal --sombre palette` (palette de Qt 6 sous un Windows sombre) et `--sombre night` (thème « Night Mapping »), à comparer à `--theme-par-fenetre` (clair, thème posé comme dans QGIS). Reste, dans QGIS de bureau (le rendu hors écran ne voit ni les boîtes de fichiers de Windows ni la barre de titre) :
- [ ] **108.1 QGIS 4, Windows en mode sombre, style « fusion »** : ouvrir l'assistant, parcourir les six étapes et l'onglet « Catalogue des flux » → fonds clairs partout, aucun texte foncé sur fond noir ; champs numériques, listes déroulantes et ascenseurs clairs.
- [ ] **108.2 Fenêtres filles** : une fiche ⓘ d'image et de structure, « Aide » (F1) et le menu Extensions › Manuel, « Configuration ▾ » et « Gérer les configurations… », une infobulle, un message de confirmation → clairs et lisibles ; les liens du manuel sont bleu foncé.
- [ ] **108.3 Thème « Night Mapping »** (Préférences › Options › Général, redémarrer) sous QGIS 3.44 et 4 : mêmes écrans, onglets « Traitement / Catalogue des flux » lisibles, sommaire du manuel lisible.
- [ ] **108.4 Bascule fenêtre ouverte** (QGIS 4) : assistant ouvert, passer Windows de clair à sombre puis l'inverse → l'assistant reste clair, sans zone noire.
- [ ] **108.5 Clair inchangé** : Windows clair, thème par défaut → l'assistant est celui d'avant.
- [ ] **108.6 Barrette et image du profil** : assistant réduit pendant un traitement → la barrette « Rouvrir » est lisible ; clic droit sur un profil des scores › « Copier l'image » → fond clair une fois collée.

## 109. Grands fichiers traités en dalles (2026-12-17) ⭐ P1

Automatique : `tests/unit/test_decoupe.py` (plan pur), `test_existing_mnt_decoupe.py` et `test_existing_rvt_decoupe.py` sous le Python des deux QGIS (identité avec les dalles fournies, marge prise à la source, dalle vide sautée, relance, bord partiel, dalles de 500 m, résolution fine, `.vrt`, annulation). Banc réel `D:/brouillons/grand_mnt/banc` : MNT fusionné de 2 × 2 km contre ses quatre dalles, 0 pixel différent sur dix produits. Recette rejouable : `dev/controle_mise_en_dalles.py interface|traitement` (§§ 109 et 110).

- [x] **109.1 Étape 1** : MNT existant, dossier contenant un seul MNT fusionné de plusieurs kilomètres → le résumé se termine par « · traité en dalles de 1 km », sans ligne de plus ni changement de hauteur du bloc 2 ; un dossier de dalles de 1 km de l'IGN ne montre pas la mention. — ✅ 2026-12-28 par script (`controle_mise_en_dalles`, deux QGIS) : mention présente pour le grand MNT, absente pour les dalles de 1 km, hauteurs des blocs et largeur de la fenêtre identiques dans tous les cas.
- [x] **109.2 Étape 4** : même dossier → ligne verte « Traitement en dalles », détail « 1 fichier de N × M km traité en K dalles de 1 km, celles sans donnée sont sautées » ; le bandeau reste « Prêt à lancer ». — ✅ 2026-12-28 par script (`controle_mise_en_dalles`, deux QGIS).
- [x] **109.3 Traitement** : le journal porte la ligne « ✂ … », la progression compte des dalles, la fin dit « Dalles traitées » ; dans QGIS les mosaïques sont continues, sans trait aux kilomètres (zoomer sur un joint en SVF et en MSTP). — ✅ 2026-12-28 par vrai traitement (deux QGIS) : MNT, SVF, LD et MSTP du grand fichier identiques au pixel à ceux des quatre dalles fournies ; aux deux joints, l'écart entre pixels voisins reste dans celui des cent lignes d'à côté ; journal « Dalle n/4 », fin « 4 dalles traitées ».
- [x] **109.4 Fichier à trous** : MNT fusionné dont une partie du rectangle est sans donnée → aucune image pour ces dalles, aucune erreur, le compte des dalles traitées les exclut. — ✅ 2026-12-28 par vrai traitement (deux QGIS) : « 1 dalle sans donnée sautée », 3 dalles, 3 images par produit, aucune erreur ; MNT inchangé, et les indices ne changent qu'à moins de leur rayon du trou.
- [x] **109.5 Relance** : relancer dans le même dossier → rien n'est recalculé ; relancer dans un dossier traité d'un seul tenant par la version précédente → message « Les images du traitement précédent … sont remplacées par les dalles », plus de doublon dans la mosaïque. — ✅ 2026-12-28 par vrai traitement : relance, 36 images aux dates inchangées (QGIS 4) — un défaut trouvé et corrigé en la jouant : avec une marge de plus de 50 m (MSTP), la première relance refaisait les rognages et les publications (`test_relance_ne_refait_ni_rognage_ni_publication…`) ; dossier d'un seul tenant (QGIS 3) : message affiché, ancienne image retirée des produits relancés, résultat identique aux dalles. Rejoué dans QGIS 3 de bureau par l'utilisateur le même jour : 3 min 31 puis 2 s, 48 images intactes.
- [x] **109.6 Dalles de 500 m ou de 2 km jointives** : traitées en dalles de 1 km, étape 4 « N fichiers jointifs traités comme un seul relief ». — ✅ 2026-12-28 par script (`controle_mise_en_dalles`, deux QGIS) pour l'étape 4 ; vrai traitement des dalles de 500 m identique au pixel à celui des dalles de 1 km (deux QGIS).
- [x] **109.7 Indices existants** : un grand indice fusionné, détection activée → « analysé en N dalles de 1 km », le fichier est publié entier, pas de détection en double ni coupée aux kilomètres. — ✅ 2026-12-28 par vrai traitement (deux QGIS, deux modèles) : « analysé en 4 dalles de 1 km » à l'étape 4 et au journal complet, fichier publié à l'octet, 37 et 69 objets identiques un à un à ceux des dalles fournies. Rejoué dans QGIS 3 de bureau, mêmes résultats.
- [x] **109.8 Mosaïque virtuelle** : dossier contenant un seul `.vrt` de dalles rangées ailleurs → traité comme le grand fichier ; `.vrt` posé avec ses dalles → ignoré, même compte de fichiers qu'avant. — ✅ 2026-12-28 par script (`controle_mise_en_dalles`, deux QGIS) ; vrai traitement du `.vrt` seul identique au pixel aux dalles fournies (QGIS 3).
- [x] **109.9 Résolution fine** : MNT à 0,10 m → étape 1 « traité en dalles de 250 m », traitement sans saturation de la mémoire. — ✅ 2026-12-28 : étape 1 par script (`controle_mise_en_dalles`, deux QGIS) ; vrai traitement (QGIS 3) d'un MNT de 6000 × 6000 px en 16 dalles, mémoire au plus haut 0,9 Go, MNT rendu à 1 cm près.
- [x] **109.10 Manuel** : Étape 1 ▸ « Grand fichier traité en dalles » s'affiche, le lien depuis l'étape 4 y mène. — ✅ 2026-12-28 : section et lien rendus hors écran (`rendu_hors_ecran.py manuel`, deux QGIS), `test_aide` vert.

## 110. Nuages LiDAR : mise en dalles automatique (2026-12-17) ⭐ P1

Jeux : `D:/brouillons/grand_mnt/essais_nuages/jeux/` (`grand_2x2/`, `morceaux_500m/`, `a_cheval/`, `sans_crs/`, `dalles_origine/`).

- [x] **110.1 Étape 1, grand nuage** : dossier `grand_2x2` → aperçu sans rouge, troisième ligne ✓ « 1 nuage sera découpé en dalles de 1 km », fait « 1 nuage · environ 4 km² · au plus 4 dalles », infobulle = la phrase de l'étape 4. Hauteur du bloc 2 et largeur de la fenêtre inchangées (hors écran : `rendu_hors_ecran.py captures`, contrôle « nuages à mettre en dalles », sous les deux QGIS). — ✅ 2026-12-28 par script (`controle_mise_en_dalles`, deux QGIS), infobulle comprise.
- [x] **110.2 Étape 1, morceaux** : dossier `morceaux_500m` → « 16 nuages seront réunis en dalles de 1 km », « au plus 4 dalles ». — ✅ 2026-12-28 par script (`controle_mise_en_dalles`, deux QGIS).
- [x] **110.3 Étape 4** : ligne « Mise en dalles de 1 km des nuages » ✓ avec la taille de la copie ; dossier des résultats sur un disque presque plein → ⚠ « Place sur le disque pour la mise en dalles », le bouton reste actif ; deux nuages qui se recouvrent → ⚠ « Recouvrement des nuages ». — ✅ 2026-12-28 par script (`controle_mise_en_dalles`, deux QGIS) : disque presque plein simulé, nuages qui se recouvrent fabriqués.
- [x] **110.4 Traitement** : `grand_2x2` → journal « ✂️ Mise en dalles de 1 km : 1 nuage sera découpé… », ligne réécrite « Nuage 1/1 découpé », « ✓ 4 dalles de 1 km prêtes », « 📂 4 dalles locales trouvées », puis la fusion ; pastille « Produits » active pendant la mise en dalles ; couches au bon endroit, aucune couture aux joints entre dalles découpées ; `technique/sources/dalles_decoupees/` contient 4 `.laz` et leurs `.sources.json`, rien dans le dossier des nuages. — ✅ 2026-12-28 par l'assistant, vrai traitement (deux QGIS) : journal conforme, MNT, densité et SVF identiques au pixel à ceux des dalles d'origine, 4 `.laz` et leurs `.sources.json`, dossier des nuages intact ; projet relu par `controle_livrable`, 0 KO. Rejoué dans QGIS 3 de bureau, mêmes résultats.
- [x] **110.5 Relance** : même dossier → « (dont 4 reprises du lancement précédent) », aucune dalle réécrite (dates intactes), sorties inchangées. — ✅ 2026-12-28 par l'assistant (deux QGIS) : « dont 4 reprises du lancement précédent », dates des `.laz` inchangées.
- [x] **110.6 Annulation** : annuler pendant « Mise en dalles » → la frise et le journal disent « annulé » (pas « échec »), aucun `.laz` sous `dalles_decoupees/` hors d'un dossier `_travail` ; relancer → le traitement aboutit. — ✅ 2026-12-28 par l'assistant (deux QGIS) : « Annulé », aucun `.laz` sous `dalles_decoupees/` ; la reprise aboutit, identique au pixel aux dalles d'origine.
- [x] **110.7 Dossier déjà en dalles** : `dalles_origine` → aucune ligne de mise en dalles à l'étape 4, pas de dossier `dalles_decoupees/`, mêmes noms de fichiers qu'avant. — ✅ 2026-12-28 par l'assistant (deux QGIS).
- [x] **110.8 Sans système de coordonnées** : `sans_crs` → ⚠ « EPSG:2154 supposé », 4 dalles, traitement abouti. — ✅ 2026-12-28 par l'assistant, vrai traitement (deux QGIS).
- [x] **110.9 Rapport** : `rapport.html` › sources : « Mise en dalles : 1 nuage a été découpé en dalles de 1 km par le plugin. Le traitement a porté sur 4 dalles de 1 km. » ; `traitement.json` porte `mise_en_dalles`. — ✅ 2026-12-28 : phrase et `mise_en_dalles` lues dans les dossiers produits ; rien pour un dossier déjà en dalles.
- [x] **110.10 Manuel** : Étape 1 › Nuages LiDAR décrit la mise en dalles (plus de « redécoupez ») ; Dépannage › « Un nuage est ignoré à la mise en dalles » ; un ⚠ « Mise en dalles — … » du journal y renvoie. — ✅ 2026-12-28 : sections rendues hors écran (deux QGIS), renvoi du journal tenu par `test_aide`.

## 111. Panneau Coupe : vue 3D recliquée, export, marques (2026-12-18) ⭐ P1

L'écriture des trois fichiers est vérifiée hors écran sous QGIS 3.44 et 4.0.3 (PNG, SVG vectoriel, PDF à texte sélectionnable) ; restent le geste et la fenêtre d'enregistrement, et le plantage, qui ne se reproduit qu'avec une vraie vue 3D.

- [ ] **111.1** Clic droit sur la coupe d'une détection : « Exporter la coupe en image PNG… », « … en SVG… », « … en PDF… », « Copier l'image de la coupe ». Nom proposé `coupe_<structure>_<n°>_<coupe>.<ext>`, dans le dossier du traitement la première fois, puis dans le dernier dossier choisi. La ligne d'état dit « Coupe exportée : … ».
- [ ] **111.2** Ouvrir chaque fichier : la coupe telle qu'à l'écran, sans le fil du survol, sous la ligne « structure · fiabilité · mesures — coupe · sens ». Le SVG s'ouvre dans un navigateur ou Inkscape, le PDF à la taille de la coupe. Coupe libre : « Libre » dans le nom et l'en-tête.
- [ ] **111.1 bis** Bouton « Garder ▾ » (ex « Exporter ▾ ») en haut à droite du panneau : il ouvre le même menu ; le titre se raccourcit pour lui laisser la place, le panneau ne s'élargit pas.
- [ ] **111.3** Sans coupe (rien de sélectionné, traitement sans MNT) : le clic droit n'ouvre aucun menu et « Garder ▾ » est grisé.
- [ ] **111.5 Marques** : sur la coupe, le curseur devient une croix ; un clic pose « 1 », un second « 2 » : la cote « … m · Δh … m » (pente retirée) ou « Δz » (décochée) s'inscrit entre eux, la ligne d'état détaille les deux marques et leur pente. Un clic sur une marque la retire ; une septième est refusée en le disant ; clic droit › « Effacer les marques (n) ».
- [ ] **111.6** Les marques restent en cochant ou décochant « Retirer la pente » et en changeant « Nuage » ; elles partent avec une autre coupe (1, 2, 3, L) ou « Suivante ». Une coupe exportée les montre.
- [ ] **111.4** Plantage du 2026-12-18 (QGIS 3.44, `setLayers`) : vue 3D ouverte, recliquer « Voir le relief en 3D » plusieurs fois, sur la même détection puis sur une autre, avec l'habillage « Couches » puis « Relief ombré » ; changer de traitement ; décharger l'extension vue ouverte puis bouger la carte → aucun plantage.

## 112. Nuages non classés : message clair au lieu de « fichier non créé » (2026-12-18) ⭐ P1

Rapport d'un collègue (QGIS 3.44.16, v0.23.1, LiDAR local, six nuages `Semis_2026_…_LA93_IGN69.laz`) : fusion réussie, puis chaque dalle « Échec création MNT: fichier non créé » et un renvoi à « Erreur PDAL ou mémoire ». Cause : aucun point ne passe le filtre des points, PDAL se termine « avec succès » sans écrire le MNT.

- [ ] **112.1** LiDAR local sur un nuage non classé (ou filtre des points de l'étape 2 réduit à `Classification = 99`) : chaque dalle dit « Dalle … en échec, ignorée : aucun point ne passe le filtre des points (« … ») sur la dalle … » en quelques instants, sans tentative de repli ; le résumé dit « ⚠️ N dalle(s) sur N : aucun point ne passe le filtre des points de l'étape 2 … » ; le renvoi mène à Manuel › Dépannage › « Aucun point ne passe le filtre des points ».
- [ ] **112.2** Le même traitement avec le filtre par défaut sur des dalles IGN : rien ne change (MNT et densité calculés, aucun message nouveau).

## 113. Coupe ouverte : trait tracé, vos couches, mesures, planches (2026-12-19) ⭐ P1

Le panneau s'appelle « Coupe ». Contrôles hors écran, sous les deux QGIS : `dev/controle_coupe_ouverte.py` (données fabriquées, 358 verdicts, comparaison et parcours compris), `dev/controle_coupe_reel.py` (vrais traitements, copiés) et `dev/controle_terrains_choisis.py` (terrains rangés autrement).

- [x] **113.1 Tracer un trait** : bouton « Tracer une coupe », deux clics puis clic droit → la coupe s'affiche, la liste dit « Trait tracé sur la carte », le trait reste sur la carte ; le survol de la coupe montre le point sur la carte. Trois clics et plus : « Trait de N m en 2 tronçons ». Échap pendant le tracé rend l'outil précédent de QGIS ; fermer le panneau pendant le tracé aussi. — ✅ 2026-12-23 par MCP : deux clics puis clic droit au canevas, coupe de la longueur cliquée, Échap rend l'outil ; trait brisé, survol et fermeture par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.2 Trait hors de tout traitement** : le panneau dit qu'aucun modèle de terrain ne couvre l'endroit, sans erreur. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.3 Vos couches** : une couche de polygones, de lignes ou de points du projet (y compris dans un autre système de coordonnées) figure dans la liste sous les détections ; sélectionner un objet → sa coupe et ses mesures de relief ; les boutons de verdict ont disparu, « Voir le relief en 3D » reste offert ; O, P, N n'écrivent rien (vérifier la table d'attributs). Revenir à une détection : les verdicts reviennent. — ✅ 2026-12-23 par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS), polygones, points et lignes en degrés, table relue.
- [x] **113.4 Point et ligne** : « Affichage ▾ › Couches de points et de lignes » change le rayon du disque et la largeur du ruban, la coupe suit. — ✅ 2026-12-23 par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS).
- [x] **113.5 Grande couche** : la grille IGN chargée dans le projet et choisie dans la liste → « couche trop grande pour le parcours », sans attente ; un objet sélectionné à la main se coupe. — ✅ 2026-12-23 par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS), grille IGN.
- [x] **113.6 Terrain** : « Affichage ▾ › Modèle de terrain » liste « le plus récent qui couvre l'objet », chaque traitement du projet et les couches d'altitude à une bande ; en choisir une hors traitement → coupe sans bande « sol », nuage grisé. Deux traitements qui se recouvrent : le plus récent est pris, l'autre se choisit. — ✅ 2026-12-23 par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS), deux traitements qui se recouvrent ; couche hors traitement, nuage grisé par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.8 Mesurer ▾** (revu le 2026-12-23) : onze mesures, une seule liste, dans le même ordre pour toutes les structures ; en choisir une → elle s'écrit dans le bandeau et se dessine sur la coupe, rien ne bouge ; choisie à nouveau, elle s'en va ; passer à l'objet suivant : elle reste demandée. « Garder ▾ › Dans le projet » → couche « Coupes gardées » avec toutes les mesures et leur origine. — ✅ 2026-12-23 par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS), 2 079 mesures : une valeur ou une raison.
- [x] **113.9 Profil type** : « Mesurer ▾ › Comparer au profil type » avec moins de cinq « oui » le refuse en disant combien il y en a ; « Retirer le profil type ». Comparer des coupes : 113.21. — ✅ 2026-12-23 par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS) ; dessin et retrait par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.10 Affichage ▾** : « Hauteurs × 5 » → l'axe dit « hauteurs × 5 », un relief fort sort du cadre sans déborder ; « Coupe en bande de 5 m » → voile et « moyenne de la bande » ; « Carte sous la coupe » → bande de l'image alignée, A à gauche ; « Nuage : distance au trait » change le nombre de points annoncé. — ✅ 2026-12-23 par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS) pour le nuage ; le reste par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.11 Linéaire** : sur un talus, boutons « Empilées » et « En long » ; empilées : faisceau de coupes et médiane, « N coupes · relief médian … » ; en long : le terrain d'un bout à l'autre ; « Retirer la pente » grisée dans les deux. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.12 Parcours ▾** : « Du plus douteux au plus sûr » puis « Suivante » commence par les douteux ; « Ne parcourir que… › Les « douteux » » → le compteur change ; un lot vide le dit. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.13 Garder ▾** : CSV ouvert dans un tableur (virgule décimale, une ligne par point) ; DXF ouvert dans un logiciel de dessin (calques TERRAIN, SOL, EMPRISE) ; PNG, SVG, PDF portent deux barres d'échelle ; « Planche de cette structure » → une page (carte, coupes, mesures, verdict) ; « Planches de toutes les validées « oui » » → une page par détection, la détection montrée revient ensuite. — ✅ 2026-12-23 par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS), fichiers relus : CSV par lignes, DXF par GDAL (calques TERRAIN, SOL, EMPRISE, NOTE) ; pas ouvert dans un logiciel de dessin.
- [x] **113.14 Largeur** : sous QGIS 3 et QGIS 4, panneau à sa largeur minimale : aucune rangée ne déborde, les boutons à menu restent entiers. — ✅ 2026-12-23 par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS).
- [x] **113.15 Pas d'ajout de structure** (retiré le 2026-12-19) : aucun geste du panneau ne crée de structure ; une couche « Ajouts de l'archéologue » faite avant ce retrait reste une couche ordinaire du projet. — ✅ 2026-12-23 par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS).
- [x] **113.16 Réglages de la coupe réunis** (2026-12-19) : sur un talus, « Le long du tracé » (glissière et « à N m ») est sous la coupe, après « Parcours ▾ » ; la bouger déplace la coupe en travers, le trait suit sur la carte, les boutons du haut ne bougent pas ; pile sur le quart, le milieu ou les trois quarts, le bouton correspondant se coche. « Libre » : « direction » et « longueur » apparaissent à sa droite, la glissière déplace le centre de la coupe libre. Structure compacte : seuls « direction » et « longueur » en « Libre ». « Empilées » et « En long » : rien. « Trait de coupe » est dans « Affichage ▾ » (remplace la case de 107.5). — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.17 Retirer la pente d'un trait tracé** (2026-12-19, revu le 2026-12-23) : trait tracé en travers d'une butte sur un versant ; « Retirer la pente » est active, l'axe dit « pente d'ensemble retirée » (sans texte au bout des tirets). Après une mesure et ses deux pieds (113.33) : bande « structure », relief plus fort qu'avec la pente d'ensemble. « Oublier les limites de la structure », ou un nouveau trait : retour à la pente d'ensemble. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.18 Cadrage de la carte** (2026-12-22) : choisir une structure dans la liste, puis « Suivante » → la carte se centre sur l'objet montré, large de quatre fois sa taille (120 m au moins) ; un talus de 140 m occupe environ un quart de la largeur de la carte, il n'est plus perdu dans une carte de 2 km. Couche de points en degrés (« Sites connus ») : la carte reste à l'échelle de l'objet, elle ne part plus à l'échelle du globe. — ✅ 2026-12-23 par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS).
- [x] **113.19 Lettres sur la carte** (2026-12-22) : le trait de coupe porte « A » et « B » à ses deux bouts, juste au-delà, et ils suivent zoom et déplacement ; A est le bout qui est à gauche de la coupe (direction 0° : au nord ; 5° : au sud). Un trait tracé en quatre clics porte A, B, C, D sur la carte ; la coupe va de « A » à « D », avec un fil et la lettre de B et de C. Coupes empilées : A et B sur la première coupe du peigne. « Affichage ▾ › Trait de coupe sur la carte » décoché : plus de lettres. — ✅ 2026-12-23 par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS).
- [x] **113.20 Rechargement de l'extension** (2026-12-22) : panneau Coupe ouvert, recharger l'extension (ou la mettre à jour), puis ouvrir un autre projet → aucun bandeau « Erreur Python », rien au journal des erreurs Python (avant : « wrapped C/C++ object of type QComboBox has been deleted », une fois par rechargement). Rouvrir le panneau : il liste les couches du nouveau projet. — ✅ 2026-12-23 par MCP : deux rechargements panneau ouvert, aucune erreur Python au journal ; autre projet par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.21 Comparer plusieurs coupes** (2026-12-22) : « + Comparer » sur trois coupes d'un talus (glissière), une autre détection et un trait tracé → barre sous le dessin, numéros et couleurs identiques sur la courbe et la carte ; survol : toutes les valeurs, et un point sur chaque trait. Clic sur une étiquette : masquée ; ✕ : retirée, les autres gardent leur couleur. Une septième est refusée. « Alignées », « Côte à côte », « Tableau » (copie collée dans un tableur). « Retirer la pente » décochée : altitudes. Exports : image avec légende, classeur Excel à deux feuilles ouvert dans Excel, traits en couche. Fermer le panneau : plus rien sur la carte ; le rouvrir : la comparaison revient ; ouvrir un autre projet : elle est vide. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS), tableau copié par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS).
- [x] **113.22 A du même côté d'un tracé** (2026-12-22) : sur un talus qui tourne, bouger « Le long du tracé » d'un bout à l'autre → A reste du même côté du talus sur la carte ; « Libre » de 0° à 175° et « Empilées » aussi. Une structure ronde se lit toujours d'ouest en est. — ✅ 2026-12-23 par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS).
- [x] **113.23 Nuage des coupes comparées** (2026-12-22) : trois coupes comparées, « Nuage : points sol » → des points autour de chacune, dans sa couleur, superposées et côte à côte ; masquer une coupe masque ses points. Trait à cheval sur deux dalles : des points d'un bout à l'autre ; « Points du nuage : distance au trait » de 1 à 2 m : deux fois plus de points. Une coupe sans nuage est nommée sous le dessin. — ✅ 2026-12-23 par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS).
- [x] **113.24 Choisir les objets sur la carte** (2026-12-22) : flèche de « + Comparer » › « Choisir les objets sur la carte… » → l'objet survolé se surligne en jaune ; cliquer trois objets de couches différentes → trois coupes, numéros sur la carte ; recliquer l'un le retire ; clic dans le vide : c'est dit ; la septième coupe est refusée ; clic droit ou Échap rend l'outil précédent. « Son petit axe » puis « toutes ses coupes » : ce qui s'ajoute change. Sélection de trois objets à la main › « Ajouter les 3 objets sélectionnés ». — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS), geste remplacé par 113.49.
- [x] **113.25 Montrer la première coupe** (2026-12-22) : désélectionner tout → sous « Sélectionnez une détection… », le bouton « Montrer la première coupe » ; un clic montre la coupe et cadre la carte, le bouton disparaît. Même chose sur une couche à vous et sur la grille IGN (trop grande pour « Suivante »). Pas de bouton sans modèle de terrain ni pour le trait tracé. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.26 QGIS réduit puis rouvert** (2026-12-22) : choisir une autre structure dans la liste, « Petit axe », poser deux marques, réduire la fenêtre de QGIS puis la rouvrir → même objet, même coupe, mêmes marques, sélection gardée. Sélectionner un objet panneau fermé, puis ouvrir le panneau : c'est cet objet qui se montre. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.27 Sélection en contour seul** (2026-12-23) : panneau « Coupe » ouvert, ouvrir un autre projet, choisir une structure → la détection montrée est en contour, jamais remplie de jaune ; fermer le panneau : le jaune de QGIS revient. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.28 Carte sous la coupe et coupe en bande** (2026-12-23) : « Carte sous la coupe » cochée, passer de la ligne à 2, 5 puis 10 m → la largeur écrite à gauche suit (5, 2, 5, 10 m), l'image montre plus de terrain, la courbe ne bouge pas de place ; le rectangle dessiné sur la carte et l'image montrent le même terrain. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.29 Légende changée pendant la revue** (2026-12-23) : charbonnières, « douteux » et « possible » décochés, avancer de quelques détections, puis cocher ces deux niveaux → le compteur augmente aussitôt et « Suivante » passe aussi par elles ; les décocher : elles sortent de la revue. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.30 Le trait du niveau reste** (2026-12-23) : montrer une charbonnière « douteuse » → son contour reste en pointillé, à la même épaisseur que les autres ; sélectionner trois objets à la main : ils se distinguent ; fermer le panneau : la sélection de QGIS revient. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.31 Lots du parcours** (2026-12-23) : donner trois « peut-être », puis « Parcours ▾ › Ne parcourir que… › Les « peut-être », à revoir », « Passer… » cochée → la première se montre aussitôt, « Suivante » passe les trois ; en trancher une : elle sort de la revue ; toutes tranchées : c'est dit. « Les « douteux » » montre aussi la première. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.32 Tous les lots** (2026-12-23) : « Parcours ▾ › Ne parcourir que… » → trois titres (Votre verdict, La détection, La carte), un nombre par lot, les lots vides grisés ; « Celles visibles sur la carte » sur un secteur, puis « Suivante » jusqu'au bout → seulement ce secteur ; déplacer la carte et le choisir à nouveau : l'autre secteur. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.33 Mesurer un trait tracé** (2026-12-23) : trait en travers d'une butte, « Mesurer ▾ › Hauteur ou profondeur » sans marque → le dessin demande « Cliquez un pied de la structure », puis « Cliquez l'autre pied » ; au second clic, le bandeau se remplit et deux poignées paraissent. Autre trait, deux marques posées d'abord → mesuré aussitôt. Deux marques au bout du trait → le dessin dit pourquoi et redemande un pied. Un export ne porte ni consigne ni poignée. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.34 Tirer un pied** (2026-12-23) : charbonnière, tirer la poignée de gauche → curseur « ↔ », les mesures changent pendant le geste, aucune marque ne se pose, le bandeau dit « mesuré à vos pieds » ; passer à « Petit axe » puis revenir : le pied est resté ; « Mesurer ▾ › Revenir au contour » ; coupe comparée : sa mesure suit dans « Tableau ». — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.35 Deux hauteurs, deux noms** (2026-12-23) : le titre dit « relief de la surface » ; sur une charbonnière en pente où titre et coupe se contredisent, le bandeau porte « ⚠ signe contraire au relief de la surface ». Un relief très faible : « dans le bruit ». — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS) ; le signe contraire par `test_coupe_releve`.
- [x] **113.36 Le terrain voisin** (2026-12-23) : tumulus net, « Mesurer ▾ › Comparer au terrain voisin… » → un plan des emplacements numérotés, deux séries de barres et une phrase ; survoler une barre allume son emplacement ; les contours sont aussi sur la carte et la quittent avec la fenêtre ou en changeant d'objet ; sur un talus ou un trait : le panneau dit que cela vaut pour une structure compacte. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS) et par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS).
- [x] **113.37 Menus par intention** (2026-12-23) : « Garder ▾ » (projet, image, tableau ou dessin, planche), « Affichage ▾ » (Le dessin, Le terrain lu), flèche de « + Comparer » avec la case « Forme habituelle des « oui » » ; moins de cinq « oui » : le panneau le dit et la case se décoche. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS) et par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS).
- [x] **113.38 Rien ne se perd** (2026-12-23) : sur un talus, glissière au tiers et deux marques, « Garder ▾ › Planche de cette structure » → la même coupe et les mêmes marques reviennent ; trait tracé, « Hauteur ou profondeur » deux fois → la consigne paraît puis s'en va ; ouvrir un autre projet → ni trait ni profil type de l'ancien. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS) et par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS).
- [x] **113.39 Revenir au contour, d'un bouton** (2026-12-23) : tirer un bout de la flèche bleue sous la courbe → la zone colorée ne bouge pas, le fil et la largeur suivent, la flèche ne passe jamais sur la courbe (essayer une dépression), « ↺ Revenir au contour » paraît en haut à droite sans rien déplacer ; un clic → les poignées reviennent et le bouton s'en va. Avec des marques, les deux boutons côte à côte. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [ ] **113.40 Les pieds sur la carte et en 3D** (2026-12-23) : vue 3D ouverte, tirer un bout de la flèche → un trait bleu à deux tirets suit la souris sur la carte et sur le relief, sans attendre qu'elle s'arrête ; « Revenir au contour » → il disparaît des deux. — Carte : ✅ 2026-12-23 par MCP ; la vue 3D n'a été jouée que hors écran, sur une vue simulée.
- [x] **113.41 Aucune étiquette sur la courbe** (2026-12-23) : « Pente des flancs », « Largeur à mi-hauteur », puis deux marques, sur un tumulus et sur un talus, pente retirée ou non, panneau large puis étroit → la valeur se pose à côté de la courbe, jamais dessus, et « tirets : ligne de sol » aussi. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.42 Supprimer la coupe tracée** (2026-12-23) : « Supprimer » est grisé sur une détection ; tracer un trait → il s'active sans que rien ne bouge ; clic → le trait quitte la carte, la liste reste sur « Trait tracé sur la carte » et le dessin vide invite à tracer ; aucune détection ne se montre. « Trait tracé sur la carte » est dans la liste même sans trait (détection montrée, projet sans couche). Même geste au clic droit sur la coupe. Une coupe gardée dans le projet reste. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [ ] **113.43 La vue 3D sur un trait tracé** (2026-12-23) : sans trait, « Voir le relief en 3D » est grisé et l'infobulle le dit ; trait tracé (droit, puis brisé) → la vue s'ouvre centrée sur lui, avec tous ses tronçons, le point survolé et la ligne de cote ; un autre trait → la vue le suit ; « Supprimer » → il quitte le relief. De même sur un objet de vos couches. — Joué hors écran sur une vue 3D simulée (2026-12-23) : reste la vraie vue.
- [x] **113.44 La coche de « Mesurer ▾ »** (2026-12-23) : trait tracé, « Hauteur ou profondeur », deux pieds, puis « Oublier les limites de la structure » → la mesure n'est plus cochée ; un clic la relance (« Cliquez un pied… »). Un nouveau trait n'a aucune coche ; revenir à une détection rend la sienne. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.45 Aucun réglage muet** (2026-12-23) : trait brisé, « Une bande de 5 m » et « Carte sous la coupe » cochées → la ligne du bas dit qu'elles ne valent que sur une coupe droite ; carte cochée sans image affichée → c'est dit ; sur une détection, « Affichage ▾ › Modèle de terrain » est grisé et dit pourquoi ; terrain imposé puis retiré du projet → le choix automatique est coché. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [ ] **113.46 Les marques sur la carte et en 3D** (2026-12-23) : vue 3D ouverte, trois clics sur la coupe → rien de plus sur la carte ni en 3D ; « Affichage ▾ › Marques 1, 2, 3 sur la carte et en 3D » cochée → 1, 2, 3 au même endroit sur la carte et sur le relief ; en retirer une → les autres sont renumérotées partout ; « Effacer les marques », une autre coupe ou « Supprimer » → elles partent partout ; « Trait de coupe » décoché les cache. — Joué hors écran, vue 3D simulée (2026-12-23) : reste la vraie vue.
- [x] **113.47 Le nom d'un objet de vos couches** (2026-12-23) : « Sites connus (points) » → le titre commence par « grand tertre » ; « + Comparer » → la puce le nomme ; changer le nom d'affichage de la couche dans QGIS (Propriétés › Affichage) le change ici. Une détection garde son numéro seul. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS) et par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS).
- [x] **113.48 Supprimer un trait pendant une comparaison** (2026-12-23) : deux traits comparés, un troisième tracé, « Supprimer » → les deux courbes restent dessinées, l'invite « Tracez un trait… » passe au-dessus, le survol montre le point sur chaque trait, un clic ne pose pas de marque et le dit ; les deux masquées → dessin vide. Sur la carte, tous les traits ont les mêmes pointillés, seule la couleur change. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.49 Choisir sur la carte, la bonne coupe** (2026-12-23, remplace le geste de 113.24) : une charbonnière affichée, « + Comparer » puis « Sur la carte » → bandeau « 1 coupe sur 6 » ; survoler une autre charbonnière → ses deux coupes, la jaune est celle du clic ; clic dans l'objet → grand axe ; clic sur l'autre trait, loin du croisement → petit axe ; survoler un objet pris → « Retirer » en rouge ; double-clic → ajouté une fois ; glisser → la carte bouge, rien n'est pris ; parcellaire → la coupe la plus proche du clic ; « Terminer », clic droit, Échap, ou l'outil main de QGIS → bandeau et bouton s'éteignent. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.50 Retirer la coupe affichée** (2026-12-23) : deux coupes comparées, la croix de celle qui est affichée (étiquette en gras) → sa courbe et son trait disparaissent, l'autre est affichée ; clic sur l'étiquette en gras (masquer) → de même. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.51 Un axe libre pendant le choix** (2026-12-23) : « Sur la carte », clic sur une charbonnière, « Libre », changer la direction → la coupe ajoutée tourne, même numéro, même couleur, aucune coupe en plus ; Entrée dans le champ → on reste sur l'objet ; clic sur une autre charbonnière → elle s'ajoute, la précédente garde son angle ; Entrée sur la carte ou « Terminer » → le choix est fini, « Libre » ne change plus la comparaison. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.52 La pente, avec une coupe trop courte** (2026-12-23) : trois coupes comparées, la dernière « Libre » à 30 m sur un objet de 29 m → « Retirer la pente » reste active, les courbes sont ramenées à 0, la ligne d'état dit que la pente d'ensemble est retirée à la coupe courte et la longueur qu'il faudrait ; décocher → altitudes. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.53 Les mesures de plusieurs coupes** (2026-12-23) : trois coupes comparées, « Tableau » cliqué trois fois → une seule fenêtre ; « Mesurer ▾ › Dénivelé de la marche » → colonne en gras pour les trois ; double-clic sur la ligne 2 → coupe 2 affichée, pastille « 2 » dans le bandeau ; tirer un pied → la ligne 2 suit ; ✕ sur une étiquette → sa ligne part ; « Tout retirer » → la fenêtre se ferme. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.54 La planche de la comparaison** (2026-12-23) : « Garder ▾ › En planche PDF › Planche de la comparaison » → une page avec toutes les coupes (carte, légende, mesures, superposées, côte à côte) ; grisée sans comparaison ; « Planche de cette structure » avec « Libre » affichée → la coupe libre y est. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS) et par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS).
- [x] **113.60 Verdicts et retours** (2026-12-23) : double-clic sur « Oui » → le verdict reste donné ; « Passer à la suivante après le verdict » cochée, « Oui » puis aussitôt « Précédente » → on reste sur la précédente ; en session d'édition, « Oui » puis Ctrl+Z → le bouton se décoche ; verdict changé dans la table → le bouton suit ; contour redessiné ou détection supprimée → la coupe et le compteur suivent. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.61 La planche montre ce qui est réglé** (2026-12-23) : talus, glissière à 18 m, deux marques, « Planche de cette structure » → « En travers à 18 m » en tête avec ses marques, son trait sur la carte, les mesures sous le nom de chaque coupe ; pieds tirés sur « Petit axe » d'un tumulus → « mesuré à vos pieds » pour elle seule, volume « pris au contour » ; trait tracé → longueur et position des bouts ; QGIS en thème sombre → page blanche. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.62 Ce que disent les fichiers exportés** (2026-12-23) : PNG, SVG et PDF d'un tumulus → « Tumulus n° 1 · … — Grand axe · ouest → est », sur deux lignes si le panneau est étroit ; les deux barres d'échelle sont lisibles, jamais sur la courbe ; « Copier l'image » → la ligne d'état le confirme ; DXF avec hauteurs × 10 et pente retirée → le message et le calque NOTE le disent. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.63 Ce qu'on retrouve en revenant** (2026-12-23) : « Grand axe », un talus, puis un autre tumulus → toujours « Grand axe » ; trait tracé, deux marques, panneau rangé puis rouvert → trait sur la carte et marques en place ; coupe en bande → marques en place ; autre trait → plus de marques ni de lecture ; lot « douteux » puis une couche qui n'en a pas → le dessin le dit, son bouton revient à toutes. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.64 Flancs et largeurs justes** (2026-12-23) : structure à sommet ou fond plat (plateforme, fossé à fond plat) → deux pentes voisines, dessinées sur les seuls flancs ; coupe qui traverse un trou de donnée sur un flanc → « Largeur à mi-hauteur : — (la coupe s'arrête ou s'interrompt avant) ». — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.65 Aucun réglage muet, aucune touche avalée** (2026-12-23) : « Grand axe » de 35 m puis « Libre » → même direction, 35 m ; champ « direction » cliqué, puis O → le verdict est donné, les chiffres restent au champ ; devant une détection, « Rayon des points » → la ligne d'état dit pour quoi il vaut ; terrain imposé qui ne couvre pas un site → la ligne d'état le dit ; plus de deux cents « oui » → le message donne le nombre restant ; traitement sans modèle de terrain → le titre reste. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.66 Un panneau lisible partout** (2026-12-23) : coupe choisie parmi « Grand axe / Petit axe / Libre » → son bouton est en gras, les autres ne bougent pas ; panneau étroit avec un trait tracé et « Libre » → tous les boutons restent entiers, le titre se raccourcit ; nuage « toutes les classes » → la légende est sous le mot « détection », pas dessus ; image exportée d'un terrain accidenté → les barres d'échelle ne touchent aucune courbe, ni le fil d'une marque ; QGIS sombre, vue 3D au premier plan → la flèche des pieds et la mesure restent colorées, la courbe d'une couche bleu foncé se lit. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.67 Un trait en partie hors du traitement** (2026-12-23) : tracer un trait qui sort du traitement → la ligne d'état dit une seule fois que le modèle de terrain ne couvre qu'une partie de ce trait, et « Sol touché sur les … m où il y a une donnée », jamais « tout au long du trait ». — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.80 Remontrer une coupe comparée** (2026-12-23) : comparer d'un même talus une coupe glissée, « Empilées », « En long », « Libre » et une bande de 5 m, puis un trait ; tracer un autre trait ; « Tableau », double-clic sur chaque ligne → chaque coupe revient telle quelle (bouton, glissière, angle, bande cochée), le premier trait revient sur la carte ; ✕ sur la coupe affichée → la précédente prend sa place, telle quelle. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.81 Un trait comparé qu'on mesure** (2026-12-23) : trait ajouté sans limites, tableau ouvert, « Mesurer ▾ › Hauteur », deux clics → sa ligne du tableau se remplit aussitôt ; le masquer puis le remontrer → ses poignées sont toujours là. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.82 Les fichiers d'une comparaison** (2026-12-23) : trois coupes comparées et un trait sans limites, une masquée, « Mesurer ▾ › Dénivelé de la marche » → l'image proposée s'appelle `comparaison_de_coupes.png`, sa légende dit « (coupe affichée) » ; le classeur a la colonne « Dénivelé de la marche » du tableau, et la ligne d'état dit qu'une coupe masquée n'y est pas ; la planche a une barre d'échelle sur son plan et dit l'alignement ; trait supprimé (aucune coupe affichée) → « Exporter les valeurs de la coupe affichée » est grisé. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.83 Ce que la vue ne montre pas** (2026-12-23) : deux coupes comparées, « Côte à côte », « Suivante » → le bas du dessin dit que la coupe affichée n'y est pas ; « Mesurer ▾ › Largeur au pied » → la ligne d'état renvoie à « Superposées » ; devant un trait sans limites, la même mesure ramène d'elle-même à « Superposées » et demande les deux pieds. « Empilées » comparée puis « Retirer la pente » décochée → la ligne d'état dit qu'elle n'est pas dessinée. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.84 Plus de place** (2026-12-23) : cinq coupes comparées, « Ajouter toutes les coupes de l'objet affiché » → une seule entre, et elle est nommée ; pendant « Sur la carte », Échap tapé dans le panneau → le choix se termine. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.85 Le nuage d'une comparaison** (2026-12-23, demande des dalles) : une coupe avec nuage comparée, puis une coupe d'un traitement sans dalles affichée → la liste « Nuage » reste active et les points de la première restent dessinés. — ✅ 2026-12-23 par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS).
- [x] **113.86 Panneau rangé puis rouvert** (2026-12-23) : deux coupes comparées, tableau ouvert, on ferme le panneau → tableau, traits et numéros disparaissent ; on le rouvre → tout revient. « Sur la carte » en cours, puis l'outil de déplacement de QGIS → la consigne s'efface. Double-clic d'une ligne du tableau pour une coupe hors de la carte → la carte s'y déplace ; si elle est déjà visible, la carte ne bouge pas. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.87 Reconnaître chaque coupe** (2026-12-23) : comparer le n° 1 de trois couches → sur un panneau étroit, chaque étiquette commence par le numéro et le nom de sa couche (« 1 · n° 1 Tumulus… ») ; deux coupes d'un même objet → la coupe vient avant (« 2 · n° 1 · Au milieu… »). Côte à côte, même règle pour les titres. Une hauteur en gris dans le tableau est en gris sur la planche, avec sa note. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.88 Le tableau dans un QGIS sombre** (2026-12-23) : thème « Night Mapping », trois coupes comparées, « Tableau » → chaque numéro est dans la couleur de sa coupe. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS).
- [x] **113.89 La barre de titre** (2026-12-23) : panneau ouvert → icône, « Coupe », pastille à la couleur de la couche, « Charbonnières n° 51 » et ses mesures sans points de suspension ; « Aide » ouvre le manuel au chapitre « La coupe du terrain » ; tirer la barre ou la double-cliquer détache le panneau ; la croix le ferme. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS) et par script sur de vrais traitements (`controle_coupe_reel`, deux QGIS).
- [x] **113.90 Des mesures exactes** (2026-12-23) : ajouter au projet une couche d'altitude en Web Mercator ou en degrés, tracer un trait, « Affichage ▾ › Modèle de terrain » → elle y est grisée, avec la raison ; un talus, glissière poussée à fond → « à 1 m », jamais « à 0 m » ; un trait sans limites, deux marques → la ligne du bas dit « par rapport à la pente d'ensemble » ; plateforme de charbonnière taillée dans la pente, « Volume » → les deux volumes quand les deux sortent de leur marge ; « Forme habituelle des « oui » », « Retirer la pente » décochée → la forme suit le versant. — ✅ 2026-12-23 par script (`controle_terrains_choisis` et `controle_coupe_ouverte`, deux QGIS) et `test_exactitude_mesures`.
- [x] **113.91 Supprimer un trait mesuré** (2026-12-23) : trait tracé, une mesure et ses deux pieds → ligne bleue sur la carte ; « Supprimer » → elle disparaît avec le trait, sans attendre un autre clic. — ✅ 2026-12-23 par script (`controle_coupe_ouverte`, deux QGIS) et par MCP.

## 114. Une configuration importée s'annonce (2026-12-28)

- [x] **114.1 Importer, charger, remettre par défaut** : « Configuration ▾ › Importer un fichier… » depuis l'étape 3 → retour à l'étape 1, message en bas « Configuration « … » importée » avec le point de départ, le nombre de produits et les structures à chercher ; source absente du poste → le message le dit ; un `.json` quelconque → refus, réglages et étape inchangés. Même message pour « Charger : … » et « Tout remettre aux valeurs par défaut… ». — ✅ 2026-12-28 par script pour l'import (`recette_auto`, deux QGIS) ; chargement et remise par défaut tenus par `test_config_annonce`.
- [x] **114.2 Enregistrer, renommer, supprimer** : « Enregistrer sous… » → « Configuration « … » enregistrée », ou « remplacée » si le nom existait ; « Gérer les configurations… » › « Renommer… » et « Supprimer » → un message dans cette fenêtre ; deux gestes rapprochés ne superposent pas leurs messages. — ✅ 2026-12-28 par script (`recette_auto`, deux QGIS).
