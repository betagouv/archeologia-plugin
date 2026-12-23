# Vos résultats dans QGIS

## Le dossier de sortie

Deux dossiers, une règle : `livrable/` se garde et se transmet, `technique/` se supprime. Le [schéma de la chaîne](premier-traitement.md#ce-que-fait-le-plugin) montre quelle phase écrit chaque dossier.

```
dossier_de_sortie/
├── livrable/                          ce que vous gardez et transmettez
│   ├── projet.qgs                     le projet QGIS stylé : le point d'entrée
│   ├── rapport.html                   le rapport, à ouvrir dans le navigateur
│   ├── traitement.json                résumé du traitement, sans chemin de votre poste
│   ├── indices/
│   │   ├── MNT/tif/                   le modèle de terrain, dalle par dalle
│   │   │   └── index_MNT.vrt          la mosaïque, chargée dans QGIS
│   │   └── SVF_R10_D16_V1_N0/tif/     un produit, avec ses réglages dans le nom
│   │       └── index_SVF.vrt
│   ├── detections/
│   │   ├── crateres/crateres.gpkg     un GeoPackage par structure
│   │   ├── crateres/fiabilite.json    les coupures de fiabilité de cette couche
│   │   └── crateres/_axes_centres/    centres (ou axes des linéaires), chargés décochés
│   └── contexte/
│       └── contexte_moderne.gpkg      les données qui ont grisé ou informé les détections
└── technique/                         ce que vous pouvez supprimer
    ├── sources/dalles/                dalles LiDAR, re-téléchargeables ; à côté :
    │                                  une note « .verifie.json » (lue en entier)
    │                                  et « .partial » après une coupure
    ├── intermediaires/                fichiers de calcul par dalle
    ├── png/                           images préparées pour la détection
    ├── detection/<modèle>/            sorties brutes et images annotées
    └── journaux/                      un journal et une trace complète par lancement
```

Copier `livrable/` suffit à transmettre un traitement : le projet QGIS y retrouve ses couches par des chemins relatifs. Supprimer `technique/` libère la place ; un traitement relancé re-télécharge ou recalcule ce qui manque.

### Le nom d'un dossier de produit

Le dossier d'un produit porte ses réglages : `SVF_R10_D16_V1_N0` est un facteur de vue du ciel à rayon 10 pixels, 16 directions, exagération 1, sans suppression de bruit ; `LD_A15_Rmin10_Rmax20_H1p7_V1` une dominance locale avec ses rayons et sa hauteur d'observation. Les rayons du nom sont les **pixels** que le calcul a reçus, à la résolution du MNT : le réglage par défaut de 5 m donne `R10` à 0,5 m et `R5` à 1 m, et le rapport de traitement donne les deux, mètres et pixels. Une sortie flottante (« Sauver en 8 bits » décoché) ajoute `_F32` au nom : `SVF_R10_D16_V1_N0_F32`. Relancer avec d'autres réglages, ou en passant du 8 bits au flottant, crée un autre dossier au lieu d'écraser le premier. Le MNT, la densité et la couverture rangent leurs fichiers dans un dossier au nom seul ; le nom de chaque MNT porte sa résolution (`…_MNT_A_0M50_…` à 0,5 m, `…_MNT_A_1M00_…` à 1 m), celle du MNT fourni en point de départ MNT existant. Relancer à une autre résolution dans le même dossier remplace le MNT de chaque dalle : la mosaïque ne mélange jamais deux résolutions. En point de départ Indices de visualisation existants, tout va sous `livrable/indices/RVT/`.

Dans chaque dossier `tif/`, la mosaïque `index_<PRODUIT>.vrt` assemble toutes les dalles : c'est elle que QGIS charge, sous le nom du produit comme à l'étape 2, les réglages du dossier à la suite : « MNT · Relief nu », « SVF · Creux & dépressions · R10_D16_V1_N0 ». Chargée à la main, elle garde son nom de fichier, reconnaissable.

## Le projet de validation

`livrable/projet.qgs` est écrit à la fin de chaque traitement et constitue le point d'entrée pour valider les détections. Tout y est réuni dans un groupe au [nom de l'analyse](etape-1-source.md#nom-de-l-analyse), suivi de la date et de l'heure du traitement : « be_vl · indices — 01/11/2026 14:05 ». Le projet porte ce même titre (menu Projet ▸ Propriétés) ; il ne garde pas le nom de l'utilisateur du poste qui l'a écrit, pour être transmis tel quel. Dans ce groupe, de haut en bas : un groupe **Qualité de la donnée** quand elle a été mesurée (la couche des zones mal couvertes en tête, puis la couverture et la densité, décochées : cochez-les pour les voir), un groupe **Structures**, la couche des [courbes de niveau](#coupes-et-relief), décochée, puis un groupe **Indices** avec les mosaïques des produits, nommées comme à l'étape 2, le modèle de terrain en dernier. Une seule mosaïque d'**Indices** s'affiche à la fois : cocher l'une décoche l'autre, et le LD est coché à l'ouverture (à défaut, la première de la liste). Le groupe **Structures** a une couche de détections stylée par structure, nommée comme elle : « Cratères », « Parcellaire ancien ». Une structure détectée en plusieurs classes a une couche par classe, « Talus et fossés · talus » ; un regroupement forme un sous-groupe avec ses zones et les détections qui les composent ; deux modèles comparés sur une même structure donnent deux couches, « Parcellaire ancien — Modèle A » et « Parcellaire ancien — Modèle B », dans un sous-groupe marqué « comparaison ». La couleur d'une couche est celle de sa structure, la même à l'étape 3, dans la légende et dans le rapport, et elle ne change pas d'un traitement à l'autre.

Les mêmes couches, dans le même groupe, sont chargées dans votre projet QGIS courant quand vous cliquez **Ajouter au projet QGIS courant** à la fin du traitement, une seule fois. Rien ne se charge sans ce clic ; le fichier `livrable/projet.qgs` s'ouvre comme tout projet QGIS, depuis le menu Projet ou l'explorateur de fichiers.

Chaque traitement ajouté a son groupe, en haut du panneau des couches : deux analyses chargées côte à côte ne se mélangent pas. Ajouter de nouveau le même traitement, depuis l'étape **Résultats**, ne duplique rien : ses couches et son groupe sont repris, même si vous avez renommé le groupe. Au lancement d'un nouveau traitement dans le même dossier de sortie, les couches du précédent restent dans le projet : elles sont mises en attente le temps du calcul, puis rebranchées sur les nouveaux fichiers (voir [Relancer dans le même dossier](etape-5-traitement.md#relancer-dans-le-meme-dossier)) ; vos propres groupes ne sont jamais touchés.

## Coupes et relief

Dans le projet livré, le modèle de terrain est déclaré comme relief : les outils de QGIS le lisent sans réglage.

- **Une coupe** : menu Vue ▸ Profil d'élévation, puis tracez un trait sur la carte avec l'outil « Capturer une courbe ». Le profil du terrain s'affiche sous la carte ; le survol donne l'altitude, et l'outil de mesure du panneau la distance et le dénivelé entre deux points. Une coupe en travers d'une détection dit ce que l'image ne dit pas : si c'est une bosse ou un creux, et de combien.
- **Une vue en relief** : menu Vue ▸ Vues cartographiques 3D ▸ Nouvelle vue cartographique 3D. Le terrain y prend la forme du modèle de terrain, et l'indice coché s'y drape. L'exagération verticale se règle dans la configuration de la vue.

- **Des courbes de niveau** : la couche « Courbes de niveau (0,25 m) », décochée à l'ouverture, se trouve juste au-dessus du groupe **Indices**. Cochez-la : elle se superpose à l'indice affiché, une courbe tous les 25 cm et une plus épaisse tous les mètres. Elle est tracée à la volée sur le modèle de terrain, sans fichier de plus dans le livrable. Pour un modèle de terrain à 1 m, l'équidistance est de 50 cm : la moitié de la résolution quand elle dépasse 25 cm. Une bosse s'y lit en courbes fermées ; un talus, en courbes resserrées.

Ajoutées à votre projet courant par **Ajouter au projet QGIS courant**, les couches permettent la coupe de la même façon. Le terrain de votre projet, lui, n'est jamais modifié : c'est un réglage global qui vous appartient. Pour une vue 3D dans votre propre projet, choisissez le modèle de terrain de l'analyse dans Projet ▸ Propriétés ▸ Terrain.

Pour la coupe d'une détection, toute prête et avec ses mesures, voir [Valider avec la coupe](resultats.md#valider-avec-la-coupe).

Un traitement sans modèle de terrain dans son livrable (point de départ Indices de visualisation existants, ou produit MNT décoché à l'étape 2) n'a ni coupe ni relief : son projet garde un terrain plat. Voir aussi [Le profil d'élévation est vide](depannage.md#le-profil-d-elevation-est-vide).

## Revoir un résultat

La sixième étape de l'assistant, **Résultats**, liste les traitements lancés depuis ce poste, du plus récent au plus ancien : la date, le point de départ, le dossier, les produits, les structures et le nombre de détections. Pour chacun, **Ajouter au projet QGIS courant** charge ses couches, stylées, dans le projet ouvert ; **Ajouter le contexte moderne** y ajoute les données de l'IGN qui ont servi à griser ou informer les détections, rangées dans le groupe du traitement sous ses détections (pour un traitement ancien, sans ce fichier, elles sont lues en direct sur la zone traitée : ajoutez d'abord ses couches) ; **Rapport** ouvre son rapport ; **Relancer avec un seuil changé** recharge ses réglages dans l'assistant et l'ouvre à l'étape 3, pour modifier un seuil et relancer dans le même dossier ; des dalles choisies sur la carte reviennent telles que le traitement les a téléchargées, même si vous en avez sélectionné d'autres depuis. Un dossier déplacé ou supprimé disparaît de la liste ; un traitement d'une version précédente, sans trace complète, se consulte mais ne se relance pas d'ici.

[![Étape 6 : les traitements lancés depuis ce poste, chacun avec ses quatre gestes](img/etape6-resultats.png)](img/etape6-resultats.png)

## La légende de fiabilité

Chaque couche de détections est catégorisée en quatre niveaux : **douteux**, **possible**, **probable**, **très probable**. Un niveau est défini par la part de vrais objets mesurée à l'évaluation du modèle dans la bande de scores correspondante : au moins 35 % pour possible, 60 % pour probable, 85 % pour très probable. Le mot veut donc dire la même chose pour tous les modèles ; seuls les scores de coupure changent.

Le dessin : contour seul, sans remplissage, pour laisser lire la structure détectée dessous ; une couleur par classe, déclinée du plus foncé (très probable) au plus clair (douteux) ; **douteux** se dessine en pointillé, pour se reconnaître d'un coup d'œil. L'infobulle de la couche et son résumé, dans les propriétés, donnent la part mesurée pour chaque niveau et le nombre de détections sur lequel elle a été mesurée.

À l'ouverture, seuls **très probable** et **probable** sont cochés dans la légende ; **possible** et **douteux** y sont, décochés. Pour le parcellaire, **possible** est coché d'emblée. Commencez par ce qui est sûr, puis cochez les deux autres niveaux d'un clic dans le panneau des couches pour élargir : toutes les détections sont dans le GeoPackage, dans le bilan de fin de traitement et dans le rapport. L'état des cases est enregistré dans le projet ; une couche chargée depuis le bouton « Ajouter au projet QGIS courant » s'ouvre de la même façon.

Quand vous avez baissé le seuil d'une structure sous celui du modèle, les détections ajoutées forment le niveau **douteux · sous le seuil du modèle** : la part de vrais y est celle mesurée pour cet intervalle quand le modèle la fournit, sinon « non mesurée » ; les autres niveaux gardent leurs coupures. Ces détections sont fusionnées entre elles, jamais avec celles qui passaient déjà le seuil : un bon polygone n'est pas tiré vers le bas par un fragment faible accolé. L'infobulle d'une détection dit, pour un polygone fusionné, de combien de fragments il est fait et le score du plus sûr.

[![Dans QGIS : une couche par structure, quatre niveaux de fiabilité, contours sur l'image](img/resultats-legende-fiabilite.jpg)](img/resultats-legende-fiabilite.jpg)

Pour voir d'où viennent les coupures d'une classe, ouvrez sa fiche à l'étape 3 : le **profil des scores** range les détections de l'évaluation par score, vraies en couleur et fausses en gris, et trace les coupures. Sous le seuil, presque tout est faux ; au-dessus de la dernière coupure, presque tout est vrai.

Une couche issue d'un modèle sans fiabilité mesurée est catégorisée par tranches de score.

## Le contexte moderne

Quand l'option « Signaler le contexte moderne » de l'étape 4 est cochée, chaque détection est comparée, à la fin du traitement, à des données de la BD TOPO de l'IGN : les bâtiments et les surfaces en eau pour toutes les structures, pour les structures ponctuelles (charbonnières, fours, cratères, dépressions, enclos), les zones d'habitation, les ronds-points et les cours d'eau, et, pour les structures linéaires (talus, fossés, chemins creux, parcellaires, tranchées), les routes et chemins, les voies ferrées, les cours d'eau, les talus et levées relevés par l'IGN et les canalisations. Les zones de regroupement de cratères ne sont pas comparées. Si le service de l'IGN ne répond pas, chaque page est redemandée deux fois avant d'y renoncer. Rien n'est supprimé : une détection posée sur un objet moderne change seulement de catégorie dans la légende.

Une catégorie grise s'ajoute aux niveaux de fiabilité : **Écartées**, contour gris en pointillés, **décochée** à l'ouverture comme possible et douteux. Rien n'y est supprimé : elle range les détections que le plugin vous propose de laisser de côté, pour deux raisons.

**La taille.** Une détection plus petite que l'aire minimale de sa structure (étape 3, réglages de la structure) y va, avec sa raison au survol : « surface de 22 m², sous le minimum de 30 m² ». Chaque structure a son aire minimale par défaut, sauf les cratères et les tranchées : 30 m² pour les enclos, 40 m² pour les enclos circulaires, par exemple ; ce ne sont que des miettes, aucun objet d'entraînement n'est aussi petit. Les valeurs sont données à l'étape 3 (voir [Réglages par structure](etape-3-detection.md#reglages-par-structure)).

**Le contexte moderne.** Elle reçoit aussi les détections dont les bâtiments recouvrent ensemble au moins 10 % de la surface, celles dont un plan d'eau aménagé (retenue, réservoir, bassin, canal, plan d'eau de gravière) recouvre au moins 10 %, et, pour les structures ponctuelles, celles dont un rond-point, un réservoir ou un château d'eau, une station d'épuration ou une déchèterie, un terrain de sport ou un parking recouvre au moins 10 %. Ces objets dessinent des cercles, des cuvettes et des enclos parfaits : bassins de décantation, cuves, terrains bordés de talus, parkings. Cochez-la pour les revoir. Au survol d'une détection grisée, l'infobulle dit pourquoi (« plan d'eau de gravière recouvrant 35 % de la détection ») et d'après quelle donnée ; une simple information, sans effet sur la légende, y apparaît aussi, précédée de « À noter ».

La règle dépend de la structure détectée :

| Structure | Ce qui la grise |
|---|---|
| Enclos, enclos circulaires | des bâtiments qui recouvrent au moins 10 % de la détection, un plan d'eau aménagé qui en recouvre au moins 10 %, un rond-point qui en recouvre au moins 10 %, un réservoir, une station d'épuration ou une déchèterie, un terrain de sport, un parking qui en recouvre au moins 10 % |
| Grandes dépressions | des bâtiments qui recouvrent au moins 10 % de la détection, un rond-point, un réservoir, une station d'épuration ou une déchèterie, un terrain de sport, un parking qui en recouvre au moins 10 %. Un étang ne fait qu'informer : la cuvette peut l'avoir précédé |
| Charbonnières, fours, cratères | des bâtiments qui recouvrent au moins 10 % de la détection, un plan d'eau aménagé qui en recouvre au moins 10 %, un rond-point qui en recouvre au moins 10 %, un réservoir, une station d'épuration ou une déchèterie, un terrain de sport, un parking qui en recouvre au moins 10 % |
| Talus, fossés, chemins creux, parcellaires, tranchées | **rien** : une structure linéaire longe et traverse le bâti, l'eau et les routes sans en être un leurre. Elles ne passent dans « Écartées » que par l'aire minimale (20 m² par défaut, 70 m² pour le parcellaire ancien, mesurée après la fusion des fragments ; aucune pour les tranchées) ; ce qu'elles longent se lit dans `contexte_info` |

Leur niveau de fiabilité ne change pas : il reste dans le champ `fiabilite`, dans le bilan et dans le rapport.

Certains objets informent sans griser la détection, parce qu'ils ne disent pas qu'elle est un leurre :

- un **bâtiment** à moins de 5 m, ou des bâtiments qui recouvrent moins de 10 % de la détection ; de même un **plan d'eau aménagé** qui en recouvre moins de 10 % : à côté, il ne dit pas qu'elle est un leurre ;
- une **zone d'habitation** qui touche ou contient la détection : c'est le bâtiment qui grise, jamais la zone ;
- une **mare** à moins de 15 m : sous une dépression, ce peut être une mardelle ;
- une **retenue** sous un talus ou un fossé : une digue d'étang est un vrai talus, parfois ancien ;
- un bâtiment **en ruine**, une **église**, une **chapelle**, un **château**, une **tour** : c'est du patrimoine, pas du contexte moderne ;
- une surface en eau d'**origine naturelle** ;
- un **cours d'eau** qui traverse la détection ou passe à moins de 15 m ;
- des **ruines**, un **moulin** ou un **château** nommés par l'IGN parmi les zones d'habitation ;
- un rond-point qui recouvre moins de 10 % de la détection ;
- un **réservoir** ou un château d'eau, une **station d'épuration** ou une **déchèterie**, un **terrain de sport**, un **parking** qui recouvre moins de 10 % de la détection ;
- un parking, une station d'épuration, une déchèterie ou un terrain de sport dont l'IGN n'a pas dessiné l'emprise, à moins de 15 m : la BD TOPO le pose alors en **carré de 5 m** à son emplacement, qui ne dit rien de sa forme. Le plugin le compte comme un point, le centre du carré : à côté de la détection, il informe (« parking signalé à 6 m (emprise non dessinée par l'IGN) ») ; s'il tombe dans la détection, il l'écarte (« parking signalé dans la détection »).

Les zones d'habitation et ces cinq dernières lignes ne concernent que les structures ponctuelles.

Une structure linéaire reçoit une information quand elle **longe** une route ou un chemin, une voie ferrée, un cours d'eau, un talus, une levée ou un front de carrière relevé par l'IGN, une canalisation, ou une **haie** (BD Haie du Dispositif de suivi des bocages, IGN et OFB : un parcellaire qui longe une haie actuelle en est souvent le talus, ou la trace d'une haie plus longue), sur au moins 30 % de sa longueur : « longe un chemin sur 80 % de sa longueur ». La part est mesurée dans une bande de 6 m de part et d'autre de la ligne de l'IGN, tous les tronçons d'une même donnée réunis ; une détection qui ne fait que croiser une route n'en reçoit pas. C'est une information, jamais une exclusion : un chemin creux encore parcouru par un chemin reste un chemin creux, mais vous savez qu'il est connu.

Toutes les structures reçoivent aussi le **patrimoine connu** à moins de 50 m : monuments historiques, sites et zones archéologiques des plans d'urbanisme, et zones de présomption de prescription archéologique là où la région les publie (Bretagne, Auvergne-Rhône-Alpes, Centre-Val de Loire). Ce n'est jamais une exclusion, c'est un indice favorable : « site connu à proximité : monument historique « Château de … » à 30 m », « site connu : dans la zone de présomption de prescription archéologique (Rennes, zone 12) ». Ces données ne couvrent pas toute la France : leur absence ne veut pas dire qu'il n'y a rien. Elles viennent d'autres services que la BD TOPO : `contexte_source` dit alors « données publiques ». Si le service des routes, des voies ferrées, des talus ou des canalisations ne répond pas, le journal le dit et le reste du croisement est fait.

L'information se lit dans les attributs de la détection, en une phrase : « mare à 6 m (origine naturelle) ». Quand plusieurs données ont quelque chose à dire, chacune donne sa phrase, la plus proche d'abord, séparées par un point-virgule : « dans la zone d'habitation « Hameau du Ruisseau » ; bâtiment résidentiel à 3 m ». La phrase donne le nom courant de l'objet, puis le mot de l'IGN entre parenthèses quand il diffère : l'IGN appelle « retenue » tout plan d'eau artificiel retenu par une digue, étangs compris. Le journal de fin de traitement donne le nombre de détections grisées et informées. Sans connexion à internet, ou hors de France, le croisement n'est pas fait et le journal le dit ; le traitement n'échoue jamais pour cela.

Pour voir l'objet qui a grisé ou informé une détection, lisez son attribut `contexte_source` : il nomme la donnée telle qu'elle s'appelle dans le Catalogue des flux, section « Données vectorielles » (Bâtiments, Zones d'habitation, Surfaces en eau et mares, Cours d'eau, Ronds-points, Routes et chemins, Voies ferrées, Talus, levées et fronts de carrière, Canalisations, Haies…) : tout ce que pose le bouton **Ajouter le contexte moderne** y figure, avec sa fiche. Ajoutez-la au projet : ses contours se posent sur le relief. Plus direct : le bouton **Ajouter le contexte moderne** de la fin du traitement ajoute d'un coup ces données, telles qu'elles ont été lues pour le croisement. Elles sont enregistrées dans `livrable/contexte/contexte_moderne.gpkg` : le dossier transmis à un collègue montre les mêmes objets, sans connexion à internet.

## Le lissage des contours

Le contour d'une détection vient de l'image analysée, pixel par pixel : il suit des marches d'escalier. Pour les structures linéaires (talus, fossés, chemins creux, parcellaire ancien, tranchées), les enclos et les dépressions circulaires grandes, le plugin retire ces marches et arrondit le tracé, sans déplacer la forme (moins d'un mètre d'écart, surface inchangée à quelques pour cent près). Les autres structures gardent leur contour d'origine. Un traitement antérieur garde ses contours : relancez-le dans le même dossier pour les lisser (la détection déjà faite est réutilisée).

## Axes des linéaires et centres des ponctuelles

En plus des polygones, chaque structure a une couche de lignes ou de points, rangée sous elle dans le groupe « Structures » et **décochée** à l'ouverture : cochez-la pour l'afficher.

- **« … · axes »**, pour les structures linéaires : une ligne qui passe par le milieu de chaque détection, ramifiée quand le tracé l'est (parcellaire en T).
- **« … · centres »**, pour les autres structures (charbonnières, fours, enclos, cratères…) : un point au centre de chaque détection ; pour un enclos, au milieu de l'enclos.

Elles ont la couleur, la légende de fiabilité et les attributs de leur polygone : cocher un niveau dans l'une ne le coche pas dans l'autre. Elles sont rangées à part, dans `livrable/detections/<structure>/_axes_centres/`, et ne comptent jamais deux fois dans le bilan ni dans le rapport. Elles se recalculent à chaque traitement.

## Les attributs d'une détection

| Attribut | Contenu |
|---|---|
| `model_pred` | la classe prédite par le modèle |
| `confidence` | le score du modèle, entre 0 et 1 |
| `fiabilite` | le niveau de fiabilité affiché dans la légende |
| `fiabilite_pct` | la part de vrais objets mesurée pour ce niveau, en pour cent |
| `conf_bin` | la tranche de score, pour les modèles sans fiabilité mesurée |
| `n_membres` | le nombre de fragments fusionnés dans ce polygone (1 : détection isolée) |
| `conf_max` | le score du fragment le plus sûr ; `confidence` est la moyenne pondérée par l'aire |
| `longueur_m` | la longueur du polygone, en mètres (celle d'un rectangle de même aire et de même périmètre : la longueur d'un tracé, sans sens particulier pour une forme trapue) |
| `model_name` | le modèle qui a produit la détection |
| `cluster_id` | le regroupement auquel la détection appartient, le cas échéant |
| `contexte_moderne` | ce qui grise la détection : « bâtiment agricole recouvrant 25 % de la détection », « étang (retenue) recouvrant 80 % de la détection », « rond-point recouvrant 60 % de la détection » ; plusieurs motifs séparés par un point-virgule ; vide sinon |
| `contexte_info` | ce qui informe sans griser : « mare à 6 m (origine naturelle) », « bâtiment résidentiel à 3 m », « dans la zone d'habitation « … » », « cours d'eau traversant la détection », « longe un chemin sur 80 % de sa longueur », « site connu à proximité : monument historique « … » à 30 m » ; plusieurs motifs séparés par un point-virgule ; vide sinon |
| `contexte_dist_m` | la distance, en mètres, à l'objet du premier motif (celui qui grise, sinon celui qui informe) |
| `contexte_part` | la part de la détection que cet objet recouvre, en pour cent |
| `contexte_source` | les données citées, sous leur nom dans le Catalogue des flux (« Bâtiments · Cours d'eau »), leur base et leur date de lecture ; remplie même quand rien n'a été trouvé, avec les données consultées |
| `aussi_vu_comme` | l'autre structure sous laquelle le même objet a été détecté, avec son niveau de fiabilité : « Charbonnières (probable, 68 %) » ; vide quand l'objet n'est vu qu'une fois |
| `relief_m` | l'écart le plus fort de la détection au terrain qui l'entoure, en mètres : positif au-dessus, négatif au-dessous ; vide quand il n'est pas mesurable |
| `forme` | **bosse**, **creux**, ou **bosse et creux** quand les deux ressortent (un cratère et son bourrelet, un fossé et son talus) ; vide quand le relief est trop faible pour trancher |
| `relief_bruit_m` | l'irrégularité du terrain autour de la détection, en mètres : ce en dessous de quoi un relief ne se distingue pas du sol voisin |
| `diametre_m` | le diamètre du disque de même surface, en mètres ; structures ponctuelles |
| `largeur_m` | la largeur médiane, en mètres, mesurée en travers du tracé ; structures linéaires |
| `sol_mesure_pct` | la part de la détection où le laser a réellement touché le sol, en pour cent ; présent quand le traitement a calculé la densité de points |
| `corr_pred`, `validation` | deux champs vides, à votre usage pour corriger la classe et noter votre verdict |
| `validation_raison`, `validation_note` | la raison d'un « non » et votre note ; ces deux champs n'existent qu'une fois remplis depuis le panneau de coupe (voir [Valider avec la coupe](resultats.md#valider-avec-la-coupe)) |

Deux modèles peuvent détecter le même objet sous deux structures différentes : une charbonnière se retrouve aussi parmi les dépressions circulaires grandes. Les deux détections sont gardées, et chacune nomme l'autre dans `aussi_vu_comme`. Aucune n'est écartée d'office : la plus fiable des deux n'est pas toujours la bonne. Pour les revoir ensemble, filtrez la couche par l'expression `"aussi_vu_comme" IS NOT NULL`.

Les zones issues d'un regroupement portent en plus le nombre de détections qu'elles contiennent, leur surface en mètres carrés, leur densité par hectare, le score que dépassent les 10 % de détections les mieux notées (`conf_p90`) et l'élongation médiane des détections (`elong_med`).

## Le relief d'une détection

Une image d'indice montre une forme, pas son sens : sur certains indices, une bosse et un creux se ressemblent. À la fin du traitement, le plugin mesure donc chaque détection sur le modèle de terrain et écrit le résultat dans ses attributs. L'infobulle d'une détection le résume : « Relief +0,71 m · bosse · diamètre 15 m · sol mesuré 100 % ».

**Structures ponctuelles** (tumulus, charbonnières, fours, cratères, enclos, dépressions). Le plugin ajuste un plan sur une couronne de terrain autour de la détection, de 2 à 8 m de son bord : c'est le sol tel qu'il serait sans elle, pente comprise. Le relief est l'écart le plus fort de la détection à ce plan.

**Structures linéaires** (talus, fossés, chemins creux, parcellaires, tranchées). Le plugin trace une coupe en travers tous les 5 m le long du tracé, compare chaque coupe au sol de part et d'autre, et garde la valeur médiane. Il faut au moins trois coupes : un tracé trop court pour les porter n'est pas mesuré.

**La forme n'est écrite que si elle est nette** : le relief doit dépasser 10 cm et trois fois l'irrégularité du terrain voisin (`relief_bruit_m`) ; pour un linéaire, quatre coupes sur cinq doivent aller dans le même sens. En dessous, le champ `forme` reste vide. Une forme vide ne dit pas « pas de structure » : elle dit « relief trop faible pour trancher ». C'est le cas de la plupart des charbonnières, plateformes presque planes dont le relief tient en une vingtaine de centimètres.

Ce que ces mesures ne sont pas :

- **pas un tri** : aucune détection n'est écartée ni déclassée d'après son relief, et le niveau de fiabilité n'en dépend pas. Une dépression qui ressort en bosse mérite un coup d'œil, c'est tout ;
- **pas une hauteur de fouille** : c'est le relief d'aujourd'hui, sur un modèle de terrain, d'une emprise dessinée par un modèle. Un tumulus arasé ou un fossé comblé mesurent peu ;
- **pas une preuve** : une butte naturelle et un tumulus ont le même relief.

Quand rien n'est écrit :

- **le traitement n'a pas de modèle de terrain** (point de départ Indices de visualisation existants) : les champs n'existent pas ;
- **la détection est au bord de la zone, ou sur une zone sans donnée** : le relief reste vide, les autres détections sont mesurées ;
- **les zones de regroupement** ne sont pas mesurées : ce sont des ensembles, pas des objets.

**Sol mesuré.** Sous un couvert dense, le laser n'atteint pas toujours le sol : le modèle de terrain y est alors calculé entre les points voisins, pas mesuré. `sol_mesure_pct` donne la part de la détection où le sol a vraiment été touché. En dessous de 50 %, l'infobulle ajoute « relief en partie interpolé » : la forme existe peut-être, mais le chiffre est fragile. Le champ n'existe que si le produit Densité a été calculé (points de départ Dalles IGN et Nuages LiDAR) ; sinon, la qualité n'est pas mesurée, et le plugin ne l'invente pas.

Pour retrouver les détections qui contredisent leur structure, filtrez la couche : `"forme" = 'bosse'` sur des dépressions, `"forme" = 'creux'` sur des tumulus. Les axes et les centres portent les mêmes valeurs que leur polygone. Un traitement fait avant cette mesure ne la porte pas : relancez-le dans le même dossier (la détection déjà faite est réutilisée).

## Valider les détections

Ouvrez le projet de validation, parcourez une couche de détections avec l'indice sur lequel le modèle a travaillé en dessous, et renseignez `validation` au fil de l'eau avec l'un des trois verdicts du formulaire : **oui** (vrai objet), **non** (fausse détection), **peut-être** (à revoir). Si la classe réelle est une autre, notez-la dans `corr_pred`. Ces verdicts servent ensuite : la fiche d'une classe (étape 3) affiche, à côté de la part de vrais objets mesurée au banc, la part observée **chez vous**, niveau par niveau, sur les traitements lancés depuis ce poste. Les détections **douteux** valent le coup d'œil mais rarement plus : en prospection, une fausse détection s'écarte en quelques secondes, une structure manquée ne se rattrape pas, c'est pourquoi le seuil par défaut laisse passer cette catégorie.

Le panneau **Coupe** fait ce parcours pour vous, détection après détection : voir [Valider avec la coupe](resultats.md#valider-avec-la-coupe).

Pour une dalle, les détections de toutes les structures se superposent sans doublon aux bords : chaque dalle ne rapporte que les objets dont le centre est chez elle.

## Valider avec la coupe

Le panneau **Coupe** s'ouvre par son icône dans la barre d'outils, par le menu Extensions ▸ Archéolog'IA, ou par le bouton de fin de traitement. Il s'ancre sous la carte et montre, pour la détection sélectionnée, ce que l'image d'un indice ne dit pas : le terrain en travers d'elle. Sa barre de titre dit ce que vous regardez : l'objet, à la couleur de sa couche, sa fiabilité et ses mesures ; **Aide** ouvre cette page, les deux boutons suivants détachent le panneau et le ferment.

[![Le panneau Coupe : la coupe du terrain sous une dépression, deux marques et leur cote, les trois verdicts et le bouton Exporter](img/coupe-detections.png)](img/coupe-detections.png)

**Lire la coupe.** La coupe se lit comme la carte : A, à gauche, est à l'ouest (au nord pour un trait nord-sud). Pour un tracé (talus, fossé, chemin creux), A reste du même côté d'un bout à l'autre, même s'il tourne : les flancs A et B se comparent d'une coupe à l'autre ; c'est la coupe du milieu qui se lit d'ouest en est. Sur la carte, les lettres A et B sont écrites aux deux bouts du trait de coupe ; un trait tracé en plusieurs clics nomme chacun de ses points (A, B, C…), sur la carte comme dans la coupe. La bande de couleur marque l'emprise de la détection, et la courbe y prend la couleur de la couche. Les tirets sont la ligne de sol : le terrain tel qu'il serait sans la structure. « Retirer la pente », cochée, montre les hauteurs par rapport à cette ligne plutôt que les altitudes : sur un versant, un relief de quelques décimètres redevient lisible. Sous la coupe, la bande « sol » donne le nombre de points sol par mètre carré, du plus clair au plus foncé ; un tronçon rouge surmonté d'un trait n'a aucun point sol : le terrain y est calculé entre les points voisins, pas mesuré. Le survol de la coupe donne la distance, l'altitude et l'écart au sol, et montre le point sur la carte.

Le titre reprend le niveau de fiabilité et les mesures de la détection (voir [Le relief d'une détection](resultats.md#le-relief-d-une-detection)). La ligne sous la coupe ne porte que ce qui compte pour cette détection : une alerte, précédée de ⚠ (relief en partie interpolé, trait en partie sans donnée), puis les faits (longueur du trait sans point sol, nombre de points du nuage).

**Choisir la coupe.** Deux coupes sont proposées pour une structure compacte (grand axe, petit axe), trois pour un linéaire (au quart, au milieu, aux trois quarts) ; « Libre » en trace une dans la direction et de la longueur de votre choix, centrée sur la détection : ces deux réglages apparaissent sous la coupe et partent de la coupe que vous regardiez. **Affichage ▾ › Trait de coupe sur la carte**, décoché, retire le trait de la carte quand il gêne la lecture. Si les dalles du nuage sont encore dans le dossier technique, la liste « Nuage » pose sur la coupe les points situés à moins d'un mètre du trait.

**Mesurer sur la coupe.** Un clic sur la coupe pose une marque sur le point le plus proche : son numéro s'inscrit au-dessus du tracé (**Affichage ▾ › Marques 1, 2, 3 sur la carte et en 3D** l'y reporte aussi), et sa valeur près du point (l'altitude, ou la hauteur au-dessus de la ligne de sol quand « Retirer la pente » est cochée). Entre deux marques voisines, le dessin donne la distance et la différence : « 15,0 m · Δz +0,42 m » sur les altitudes, « Δh » sur les hauteurs au-dessus de la ligne de sol. La ligne sous la coupe détaille chaque marque (distance depuis A, altitude, écart au sol) et la pente entre deux marques voisines, calculée sur les altitudes. Six marques au plus ; un clic sur une marque la retire. Dès qu'il y en a une, le bouton **✕ Effacer les marques** apparaît en haut à droite de la coupe et les retire toutes, comme le clic droit › **Effacer les marques**. Elles restent quand on coche ou décoche « Retirer la pente » ou qu'on change le nuage, et s'effacent avec une autre coupe ou une autre détection. Exportée, la coupe garde ses marques.

**Garder la coupe.** Le bouton **Garder ▾**, en haut à droite du panneau, ou un clic droit sur la coupe : **dans le projet** (couche « Coupes gardées »), **en image** (PNG, SVG, PDF, ou copie à coller ailleurs), **en tableau ou en dessin**, **en planche PDF** ; sans coupe affichée, le bouton est grisé. « Dans le projet » écrit le trait, ses marques et toutes ses mesures (groupe « Mesures » du projet ; dossier `livrable/mesures/` du traitement, à part des détections, ou couche temporaire sans traitement). L'image montre la coupe telle qu'à l'écran, sans le survol, sous une ligne qui dit de quoi il s'agit : la structure et le numéro de la détection, le niveau de fiabilité et les mesures, puis la coupe et son sens (« Grand axe · ouest → est »). Le nom proposé reprend la structure, le numéro de la détection et la coupe : `coupe_crateres_12_grand_axe.svg`. Le SVG et le PDF sont vectoriels : ils se retouchent dans un logiciel de dessin et s'impriment sans perte.

**Donner un verdict.** Les boutons **Oui**, **Peut-être** et **Non** écrivent le champ `validation` de la détection, le même que le formulaire ; le verdict donné est coché et en gras, un second clic l'efface (un double-clic, non). Un verdict changé ailleurs (table, formulaire, Ctrl+Z dans une session d'édition) se voit aussitôt sur ces boutons. Le panneau n'écrit que ce verdict et ses trois compléments ci-dessous. « Suivante » et « Précédente » parcourent les détections affichées par la légende, cadrent la carte sur chacune et rebouclent au bout de la couche ; ouvrir le panneau, ou choisir une autre structure dans sa liste, montre aussitôt une détection et cadre la carte dessus ; quand rien n'est sélectionné, le bouton **Montrer la première coupe**, au milieu du dessin vide, fait de même ; le compteur dit où vous en êtes et combien ont déjà un verdict. « Passer les détections déjà validées » saute celles qui en ont un (s'il n'en reste qu'une sans verdict, « Suivante » y reste et le panneau le dit : décochez la case pour revoir les autres) ; « Passer à la suivante après le verdict » enchaîne d'elle-même, sauf si vous cliquez entre-temps « Précédente » ou effacez le verdict.

Au clavier (le « ⓘ » à côté des verdicts rappelle ces touches) :

| Touche | Geste |
|---|---|
| O, P, N | Oui, Peut-être, Non (une touche ne retire jamais un verdict) |
| M, V, A, R, X | Non, avec sa raison : aménagement moderne, végétation, artefact de l'image, relief naturel, autre |
| Suppr | Efface le verdict |
| Espace, Entrée | Détection suivante (dans un champ de nombre, Entrée valide le nombre et les lettres gardent leur rôle ; pendant un choix sur la carte, elle le termine) |
| Maj+Espace, Maj+Entrée | Détection précédente |
| 1, 2, 3, L | Les coupes proposées, la coupe libre |

O, P, N et Entrée marchent aussi quand vous venez de cliquer sur la carte ou dans la vue 3D ; sur la carte, Espace reste le déplacement de QGIS. À la souris, un clic sur la coupe pose une marque pour mesurer, et un clic droit l'exporte (voir plus haut).

**Préciser le verdict.** Trois compléments, tous facultatifs, sous les trois boutons :

- **La raison d'un « non »** : aménagement moderne (chemin, fossé, terrassement ou bâti récent), végétation (chablis, souche, haie), artefact de l'image (bord de dalle, sol interpolé), relief naturel, autre. Choisir une raison donne aussi le verdict « non » ; au clavier, une seule touche fait les deux. Un verdict qui n'est plus « non » efface la raison. Elle s'écrit dans le champ `validation_raison`.
- **Autre nature** : c'est un vrai objet, mais pas celui que la couche annonce. La liste propose les structures du traitement et écrit le champ `corr_pred`, celui du formulaire. La détection compte alors comme fausse pour la structure détectée, y compris avec le verdict « oui ».
- **Une note** libre, sur une ligne, écrite dans le champ `validation_note` quand vous quittez la case ou passez à la détection suivante.

Les champs `validation_raison` et `validation_note` sont ajoutés à la couche la première fois que vous en remplissez un : un traitement plus ancien les reçoit de la même façon.

**Voir le relief en 3D.** Le bouton ouvre une vue 3D de QGIS autour de ce que montre la coupe (une détection, un objet de vos couches ou un trait tracé), sur le même modèle de terrain ; elle suit ensuite le panneau, et le même bouton la recadre. Une rangée de réglages apparaît alors sous la coupe : l'exagération des hauteurs, ce qui est posé sur le relief (les couches affichées, le relief ombré et la direction de son soleil, la qualité du sol, ou l'une des images calculées), les contours des détections. Dans la vue, glisser tourne autour de la détection, la molette approche et le clic droit glissé déplace ; les boutons ↺ ↻ ▲ ▼ − + et « Dessus », au bout de la ligne sous la coupe, font de même depuis le panneau (touches ← → ↑ ↓ − + et 0). Décochez « Souris : tourner autour de la détection » pour retrouver les commandes de souris de QGIS. Le terrain de votre projet n'est pas modifié, et rien n'est ajouté à vos couches.

La vue 3D demande que ce modèle de terrain soit dans le projet ; sans lui, ou sans rien à montrer, le bouton est grisé et son infobulle le dit. Un traitement sans modèle de terrain n'a pas de coupe, mais les verdicts et le parcours restent.

## Couper ailleurs que sur les détections

Le panneau **Coupe** ne sert pas qu'à valider : il coupe le terrain partout où un modèle de terrain est chargé dans le projet. La liste en haut à gauche dit ce qu'il montre : une couche de détections, une autre couche du projet, ou **Trait tracé sur la carte**. Cette dernière entrée est toujours là : sans trait, le dessin est vide et rappelle comment en tracer un.

**Tracer un trait.** Le bouton **Tracer une coupe** prend la main sur la carte : cliquez les points du trait, puis clic droit (ou Entrée) pour terminer ; Retour arrière retire le dernier point, Échap abandonne. Deux points donnent une coupe droite ; davantage, une coupe le long d'un trait brisé. La coupe s'affiche aussitôt, avec les marques, « Mesurer ▾ » et « Garder ▾ ». **Supprimer**, à côté (ou au clic droit sur la coupe), retire le trait de la carte et vide le dessin, prêt pour un autre trait (les coupes que vous comparez y restent) ; ce que vous avez gardé dans le projet reste. Un trait n'a pas d'emprise : « Retirer la pente » y retire la **pente d'ensemble du trait**, ajustée sur tout le trait, et le dessin l'écrit (« pente d'ensemble retirée »). Une structure qui occupe une bonne part du trait tire cette pente vers elle, et son relief est sous-estimé. Pour une vraie ligne de sol, choisissez une mesure dans **Mesurer ▾** : le dessin vous demande de cliquer un pied de la structure, puis l'autre. Au-delà de ces deux points, le terrain est pris pour le sol naturel : la ligne de sol s'y ajuste, comme pour une détection, et les mesures s'affichent. Si deux marques sont déjà posées, elles servent de limites aussitôt. Laissez du terrain de chaque côté : trop près du bout du trait, il n'y a plus de sol à ajuster. **Oublier les limites de la structure** revient à la pente d'ensemble ; un nouveau trait les oublie aussi.

**Vos couches.** Toute couche de polygones, de lignes ou de points du projet figure dans la liste, sous les couches de détections : sites connus, relevés de terrain, polygones dessinés. Choisissez la couche dans la liste : son premier objet se montre aussitôt et la carte s'y cadre ; « Suivante » parcourt les autres, et un objet sélectionné sur la carte prend la main. Le panneau le coupe comme une détection et affiche les mêmes mesures de relief, calculées à l'instant. Un point devient un disque et une ligne un ruban, dont le rayon et la largeur se règlent dans **Affichage ▾ › Couches de points et de lignes** ; une ligne, ou un polygone au moins cinq fois plus long que large, se coupe en travers comme un talus. Devant ces couches, les boutons de verdict disparaissent : **le panneau n'écrit rien dans vos couches**, il mesure. Une couche de plus de vingt mille objets ne se parcourt pas par « Suivante » : sélectionnez sur la carte, ou commencez par **Montrer la première coupe**.

**Le nom de l'objet.** Le titre d'un objet de vos couches commence par son nom, repris aussi dans la comparaison et les coupes gardées. C'est le nom d'affichage de la couche dans QGIS (Propriétés de la couche ▸ Affichage) ; sans lui, seul le numéro est donné.

**Le terrain lu.** Une détection se lit toujours sur le terrain de son traitement. Pour un objet de vos couches ou un trait, le panneau prend le modèle de terrain du traitement le plus récent du projet qui couvre tout l'objet ; s'il n'en couvre qu'une partie, la ligne sous la coupe le dit. **Affichage ▾ › Modèle de terrain** permet d'en imposer un autre : un traitement précis, ou n'importe quelle couche d'altitude du projet à une seule bande et en mètres, jamais prise d'office. S'il ne couvre pas l'objet montré, la coupe en lit un autre et la ligne sous la coupe le dit. Avec une telle couche, il n'y a ni bande « sol », ni nuage, ni vue 3D : ces informations viennent d'un traitement.

## Mesurer, comparer et documenter

**Mesurer ▾**, sous la coupe :

- choisissez une mesure : elle s'écrit dans le **bandeau** sous la coupe et se dessine sur la coupe ; choisie à nouveau, elle s'en va. Elle reste demandée quand vous passez à l'objet suivant.
- le bandeau donne toujours la hauteur, la largeur à mi-hauteur et la pente des flancs, puis la mesure demandée, et dit à droite d'où elles viennent : du contour, ou de vos pieds. Une mesure impossible dit pourquoi, y compris une largeur dont un côté tombe dans une zone sans donnée ou au-delà du bout de la coupe.

| Mesure | Ce qu'elle dit |
|---|---|
| Hauteur ou profondeur | L'écart le plus fort à la ligne de sol, avec sa marge (l'irrégularité du terrain autour). « Dans le bruit » : moins de 10 cm, ou de trois fois cette irrégularité |
| Largeur à mi-hauteur | La largeur à la moitié de la hauteur : peu sensible à la place des pieds |
| Pente des flancs | La pente moyenne de chaque côté, entre un dixième et neuf dixièmes de la hauteur : le plat d'un sommet ou d'un fond n'y compte pas |
| Volume | Au-dessus ou au-dessous du sol, sur toute la surface du contour (voir plus bas) |
| Profondeur entre les bords | L'écart à une droite tendue d'un pied à l'autre, comme un cordeau |
| Largeur au pied | La largeur là où la structure rejoint le sol |
| Aire de la section | La terre au-dessus et au-dessous du sol, en m² : le volume par mètre de talus, de fossé ou de chemin |
| Bosse et creux | Le plus haut et le plus bas, et la distance entre eux : un talus et son fossé, une butte et le sien |
| Replat | La plus longue partie au moins deux fois moins pentue que le versant, par exemple une plateforme de charbonnière. « Retirer la pente » cochée, il se dessine incliné, puisque c'est le versant qui est remis à plat ; décochez pour le voir presque horizontal. À éprouver sur vos propres validations avant de s'y fier |
| Dénivelé de la marche | La différence de niveau entre les terrains des deux côtés (terrasse, rideau) ; elle bouge vite avec les pieds |
| Espacement des sillons | La distance d'un billon au suivant, si le relief se répète |

Le menu ne dit pas quelle mesure convient : une hauteur mesurée sur une plateforme dans un versant est un chiffre exact, mais pas la hauteur d'une butte.

**Déplacer les pieds.** Sous la courbe, une flèche double va d'un bord à l'autre de la structure et porte sa largeur. Le contour détecté n'est pas toujours le pied : tirez un bout de la flèche jusqu'au vrai pied, la ligne de sol et toutes les mesures suivent. La zone colorée, elle, reste sur la détection ; un fil monte de chaque bout de la flèche jusqu'au terrain. Pendant que vous tirez, la même flèche se déplace en bleu sur la carte, et sur la vue 3D si elle est ouverte. Vos pieds sont retenus pour cette coupe tant que le panneau est ouvert ; le bouton **↺ Revenir au contour**, qui paraît en haut à droite de la coupe (et dans **Mesurer ▾**), les remet aux bords de la détection. Sur un trait tracé, une mesure attend que vous cliquiez les deux pieds : choisissez-la une seconde fois pour y renoncer. Le volume, lui, prend le contour mis à l'échelle de vos pieds.

**Deux hauteurs, deux noms.** Le titre donne le **relief de la surface**, mesuré sur toute la détection contre un plan ; le bandeau donne la hauteur **le long de cette coupe**. Elles diffèrent souvent. Quand l'une dit bosse et l'autre creux, le bandeau l'écrit : « signe contraire au relief de la surface ». C'est fréquent sur une plateforme taillée dans une pente.

**Comparer au terrain voisin** (menu **Mesurer ▾**, structures compactes) refait la même mesure sur huit emplacements autour, là où rien n'est détecté, et les montre en barres. Un plan montre les surfaces comparées : la structure en bleu, son contour glissé autour d'elle en noir, avec les numéros des barres, et en gris les emplacements écartés. Survolez une barre pour allumer son emplacement ; les mêmes contours sont sur la carte tant que la fenêtre est ouverte. Si le terrain vide donne presque autant, la mesure ne prouve rien.

**Comparer plusieurs coupes.** Le bouton **+ Comparer**, à côté de « Garder », ajoute la coupe affichée à la comparaison. Montrez ensuite une autre détection, un objet de vos couches ou un autre trait, et ajoutez-le de même : six coupes au plus, de toutes sortes. Rien n'y entre sans ce bouton. Une barre apparaît sous le dessin, avec une étiquette par coupe : un clic la masque ou la montre, sa croix la retire. Si c'est la coupe affichée, la dernière des autres prend sa place, telle que vous l'aviez ajoutée : même angle, même endroit du tracé, même bande, mêmes pieds. Sur la carte, tous les traits de coupe ont les mêmes pointillés : seule la couleur change. Chaque coupe garde son numéro et sa couleur partout : sur la courbe, sur la carte (le numéro est au bout A de son trait) et dans les fichiers exportés. Le survol donne la valeur de toutes les coupes au même endroit et montre ce point sur chaque trait de la carte.

La flèche du bouton **+ Comparer** évite de chercher les objets un par un :

- **Choisir les objets sur la carte** (ou le bouton **Sur la carte** de la barre) : la coupe affichée devient la première, et un bandeau en haut de la carte donne le compte et le bouton **Terminer** (clic droit, Entrée et Échap terminent aussi, sur la carte comme dans le panneau). Survolez un objet : ses coupes proposées apparaissent, celle que prendrait le clic en jaune, et une étiquette dit ce qu'il fera. Cliquez l'objet pour prendre sa coupe habituelle, ou le trait d'une autre de ses coupes pour prendre celle-là ; sur un tracé, c'est la coupe la plus proche de l'endroit cliqué. Recliquez pour retirer. Glisser déplace la carte. Toutes les couches affichées répondent, détections comme couches à vous.
- **Ajouter les objets sélectionnés** : ceux que vous avez sélectionnés dans la couche affichée par le panneau.
- **Ajouter toutes les coupes de l'objet affiché** : grand et petit axe, ou les trois coupes d'un tracé. Si la place manque (six coupes au plus), la ligne sous la coupe nomme celles qui sont entrées.
- Dessous, la coupe habituelle de chaque objet : son grand axe, son petit axe, ou toutes ses coupes. Tant que le choix sur la carte n'est pas terminé, la coupe que vous venez de prendre suit les réglages du panneau : cliquez **Libre** et changez la direction, elle garde son numéro et sa couleur.
- **Forme habituelle des « oui »** (profil type) : cochée, dessine en tirets-points, derrière la coupe, la médiane des coupes des détections que vous avez validées « oui » dans la couche ; il en faut cinq au moins. Elle reste affichée quand vous passez à une autre couche ou à un trait : sa légende nomme la couche d'où elle vient.

Une fois la comparaison faite :

- **Alignées** dit ce qui est mis en face : le milieu de la **structure**, le **point A**, ou le **sommet ou fond**. Sans choix de votre part, c'est la structure si toutes les coupes en ont une, sinon le point A.
- **Superposées** dessine les coupes par-dessus celle affichée ; **Côte à côte** donne un cadre à chacune, toutes aux mêmes échelles. Seules les coupes comparées y sont : si la coupe affichée n'en fait pas partie, le bas du dessin le rappelle, et la mesure dessinée, la carte ou la forme habituelle se voient en « Superposées ».
- La liste « Nuage » vaut aussi pour toutes, même si la coupe affichée n'a pas de points : chaque coupe montre ses points dans sa couleur. La ligne sous la coupe nomme celles qui n'en ont pas (dalles supprimées, trait brisé).
- « Retirer la pente » vaut pour toutes : cochée, on compare des formes ; décochée, des altitudes (des coupes empilées n'en ont pas : la ligne sous la coupe dit qu'elles ne sont pas dessinées). Une coupe trop courte pour avoir une ligne de sol perd à la place sa pente d'ensemble, et la ligne sous la coupe donne la longueur qu'il lui faudrait.
- **Les mesures** écrites sous la coupe, et dessinées dessus, sont celles de la **coupe affichée** : une pastille porte son numéro et sa couleur (un point si elle n'est pas dans la comparaison). Les pieds se tirent aussi sur elle seule.
- **Tableau** donne les mesures de **toutes** les coupes (hauteur, largeurs, section, volume et marges, prises au contour ou à vos pieds), à lire ou à copier dans un tableur. Un double-clic sur une ligne montre cette coupe, et la carte s'y déplace si elle n'y est pas visible. Le tableau se ferme avec le panneau et revient avec lui. Sans coupe affichée, une mesure choisie dans **Mesurer ▾** l'ouvre. Une hauteur en gris ne sort pas de l'irrégularité du terrain : la planche l'écrit aussi en gris, la copie et les fichiers disent « hauteur dans le bruit ». La mesure cochée y est en gras, dans une colonne ajoutée au besoin. Ouvert, il suit la comparaison ; **double-cliquez une ligne** pour afficher sa coupe et régler ses pieds ; un trait remplacé ou supprimé depuis revient aussi sur la carte. En gris : une hauteur qui ne sort pas de l'irrégularité du terrain.
- **Garder ▾ › En planche PDF › Planche de la comparaison** met toutes les coupes comparées sur une page : la carte et leurs traits, la légende, les mesures, les courbes superposées (avec leur alignement) puis côte à côte. **Tout retirer** vide la comparaison ; ouvrir un autre projet aussi.

Un trait tracé dont vous n'avez pas donné les limites a un relief sous-estimé, et le panneau le dit en l'ajoutant : choisissez une mesure dans **Mesurer ▾** et donnez ses deux pieds ; la comparaison, le tableau et les fichiers suivent.

**Affichage ▾** règle le dessin (l'exagération, le trait, la carte) et le terrain qu'il lit :

- **Exagération des hauteurs** : ajustées au dessin, sans exagération, ou exagérées deux, cinq, dix ou vingt fois. L'exagération en cours est toujours écrite sous la coupe (« hauteurs × 5 »).
- **Largeur moyennée autour du trait** (coupe en bande) : le terrain est moyenné sur 2, 5 ou 10 m autour du trait, et un voile montre le plus bas et le plus haut de la bande. Un relief de quelques décimètres ressort du bruit. Sur la carte, la bande se dessine autour du trait, à sa largeur réelle.
- **Carte sous la coupe** : une bande de la carte le long du trait, alignée sur la coupe, pour relier ce que montre l'image au relief mesuré. Elle montre exactement la largeur de la coupe en bande (2, 5 ou 10 m), ou 5 m sans bande ; cette largeur est écrite à gauche, et le tireté du milieu est la ligne de coupe. Sa hauteur ne change pas : en travers du trait l'image est resserrée ou étirée, une forme ronde peut donc y paraître aplatie, mais chaque tache reste à sa place sous la courbe.
- **Points du nuage : distance au trait** : jusqu'où les points du nuage sont pris de part et d'autre du trait ; tous sont dessinés, y compris quand le trait passe d'une dalle à l'autre. Avec toutes les classes, la ligne sous la coupe donne la hauteur de la végétation.

**Un tracé : déplacer la coupe, coupes empilées et profil en long.** Pour un linéaire (talus, fossé, chemin creux, ou une ligne de vos couches), la glissière **Le long du tracé** apparaît sous la coupe : elle déplace la coupe en travers d'un bout à l'autre du tracé, et sa lecture dit où elle passe (« à 34 m »). Le trait suit sur la carte. « Au quart », « Au milieu » et « Aux trois quarts » en sont trois positions. Pour la coupe « Libre », les trois réglages sont côte à côte : la glissière déplace son centre le long du tracé, puis viennent sa direction et sa longueur. Avec le nuage affiché, la coupe ne se retrace qu'au relâcher. Deux boutons s'ajoutent aux coupes proposées. **Empilées** lit le tracé en travers : toutes les coupes en travers, une tous les 5 m, chacune ramenée à sa ligne de sol, sont superposées ; le trait épais est leur médiane, et la ligne sous la coupe dit entre quelles valeurs le relief varie d'une coupe à l'autre. On y voit la forme du talus ou du fossé, et si elle est la même d'un bout à l'autre. **En long** lit le tracé dans sa longueur : le terrain le long de l'axe, d'un bout à l'autre, avec sa pente, ses ruptures et ses interruptions. La carte montre ce qui est coupé : le peigne des coupes en travers pour « Empilées », l'axe pour « En long ».

**Le volume.** Pour une structure compacte, **Mesurer ▾ › Volume** donne le volume entre le terrain et le plan de sol ajusté autour d'elle, avec sa marge : « Volume ≈ 96 m³ au-dessus du sol (± 12) ». La marge vient de l'irrégularité du terrain voisin ; quand le relief n'en sort pas, le panneau l'écrit au lieu d'un chiffre. Un bourrelet de labour au pied d'un tertre fausse le plan : lisez ce volume comme un ordre de grandeur.

**Choisir le parcours.** **Parcours ▾**, sous la coupe, règle l'ordre de « Suivante » (celui de la couche, du plus douteux au plus sûr, du relief le plus fort au plus faible, de proche en proche sur la carte) et, sous **Ne parcourir que…**, le lot parcouru. L'entrée du menu rappelle le lot en cours ; chaque lot dit combien de détections il compte, et un lot vide est grisé :

- **Votre verdict** : les « oui » ou les « non » à relire, les « peut-être » à revoir, celles avec une note.
- **La détection** : les « douteux » ; celles sans relief net, dont le terrain ne dit ni bosse ni creux (faux positifs, ou structures très érodées) ; celles vues aussi comme une autre structure ; celles proches d'un élément connu (cours d'eau, bâtiment, site connu…).
- **La carte** : celles visibles sur la carte au moment où vous choisissez ce lot. « Suivante » recadre ensuite la carte sans changer le lot ; pour un autre secteur, déplacez la carte et choisissez-le à nouveau.

Choisir un lot montre aussitôt sa première détection. Le lot reste choisi quand vous changez de couche ; s'il est vide dans la nouvelle, le dessin le dit et un bouton revient à toutes les détections. Dans un lot fait de verdicts ou de notes, « Suivante » les passe toutes, même si « Passer les détections déjà validées » est cochée ; une détection dont vous changez le verdict sort du lot.

**Exporter une comparaison.** Une image, un SVG ou un PDF exportés pendant une comparaison s'appellent `comparaison_de_coupes` et portent la légende de chaque courbe ; elle dit laquelle est la **coupe affichée**, celle des mesures dessinées et de la zone colorée. Le menu **Garder ▾ › En tableau ou en dessin** écrit aussi les coupes visibles en **classeur Excel** (une feuille de mesures, avec la mesure cochée dans **Mesurer ▾** ; une feuille de valeurs avec deux colonnes par coupe : écart au sol et altitude — pour un trait sans limites, l'écart à sa pente d'ensemble), en **tableau CSV** (les valeurs seules), et leurs traits en **couche** GeoPackage avec leurs mesures. Une coupe masquée n'est dans aucun fichier : la ligne sous la coupe le rappelle.

**Exporter les valeurs et les planches.** Le menu **Garder ▾** écrit aussi la coupe affichée, elle seule, en tableau CSV (une ligne par point : distance, position, altitude, ligne de sol, écart au sol, points sol), qui s'ouvre tel quel dans un tableur, et en dessin DXF (terrain, ligne de sol et limites de l'emprise sur trois calques). Le DXF reprend l'exagération choisie dans **Affichage ▾** et la pente retirée si elle l'est ; un quatrième calque, NOTE, et la ligne sous la coupe le disent. Pour un dessin à l'échelle vraie, choisissez « Sans exagération » (ou « ajustées au dessin ») et décochez « Retirer la pente ». Une image, un SVG ou un PDF exportés portent deux barres d'échelle, l'une pour les distances, l'autre pour les hauteurs, dès qu'il y a une place libre pour elles ; sur un terrain très accidenté elles rapetissent, ou s'effacent plutôt que de couvrir la courbe. **Planche de cette structure** écrit une page PDF pour la structure affichée, seule : un extrait de carte avec les traits de ses coupes, la coupe que vous avez réglée si c'est elle que vous regardez (libre, glissée le long d'un tracé, empilées, en long), chaque coupe proposée, le verdict et la note. Chaque coupe y porte ses propres mesures, la mesure demandée dans **Mesurer ▾** comprise, et dit si elles sont prises au contour ou à vos pieds ; vos marques sont sur la coupe affichée. Pour un trait tracé, la page donne sa longueur et la position de ses deux bouts. La page est toujours sur fond blanc et ne dépend pas de la taille du panneau ; **Planches de toutes les validées « oui »** en écrit une par détection validée de la couche, deux cents au plus ; le message dit combien il en reste.

## Les traces d'un traitement

`livrable/traitement.json` résume le dernier traitement : version du plugin, date, nombre de dalles, système de coordonnées de toutes les couches (celui des données d'entrée, jamais reprojeté), version de PDAL qui a calculé le MNT et méthode de fusion des nuages, produits et leurs réglages, modèles lancés avec l'appareil qui a détecté (processeur ou carte graphique, et son nom), structures produites avec le chemin de leur GeoPackage, le bilan de fiabilité par structure, le nombre de détections dont le relief a été mesuré et la méthode de mesure, le moteur de détection employé ou, si la détection a été impossible, sa cause. Il ne porte aucun chemin de votre poste et se transmet avec le livrable.

`technique/journaux/` garde, pour chaque lancement, le journal détaillé `pipeline_log_<date>.txt` et la trace complète `metadata_<date>.json`, avec la configuration entière de l'assistant, chemins de votre poste compris. C'est ce qu'il faut joindre à une demande d'aide.

## Un MNT reproductible

La fusion de chaque dalle avec ses voisines lit les points toujours dans le même ordre : deux traitements des mêmes dalles avec la même version de PDAL, celle que note `livrable/traitement.json`, donnent le même MNT au bit près. Un dossier calculé par une version précédente du plugin voit donc son MNT, et tout ce qui en découle (images, détections), recalculé une dernière fois à la relance : le journal le signale par « Méthode de calcul mise à jour ». L'écart avec l'ancien MNT est de l'ordre de celui qu'il y avait déjà entre deux traitements identiques.

Dans les points de départ LiDAR (Dalles IGN à télécharger, Nuages LiDAR), la grille du MNT, de la densité et de la couverture est calée sur celle des dalles IGN (bords des pixels sur les multiples de la résolution) : chaque pixel publié est un pixel calculé, recadré sans rééchantillonnage, au même endroit d'un traitement à l'autre. Les MNT et densités calculés par une version précédente pouvaient être décalés d'un demi-pixel (25 cm pour un MNT à 0,5 m), dans un sens qui variait d'une dalle et d'une relance à l'autre ; la relance d'un tel dossier refait une fois sa fusion, ses MNT, sa densité et ses images (« Méthode de calcul mise à jour »). Le calage ne concerne pas un MNT fourni (point de départ MNT existant) : s'il n'est pas déjà sur les multiples de sa résolution, son recadrage au kilomètre le rééchantillonne.

## Faire de la place

Une fois le traitement validé, supprimez `technique/` : rien du livrable n'en dépend. Si vous voulez garder les nuages de points téléchargés, déplacez d'abord `technique/sources/`. Un traitement relancé dans le même dossier re-télécharge ou recalcule ce qui manque.

Sur Windows, un dossier de sortie très profond ferait dépasser à certains fichiers la longueur de chemin admise : l'étape 4 le refuse avant de lancer et dit de combien de caractères raccourcir (voir [Impossible de lancer, corrigez](depannage.md#impossible-de-lancer-corrigez)).

## Un dossier d'une version précédente

Un dossier de sortie écrit avant cette organisation garde ses anciens dossiers à la racine : `indices/`, `detections/`, `intermediaires/`, `sources/`, les journaux et `metadata.json`. Au lancement d'un traitement dans ce dossier, le plugin propose de le réorganiser et attend votre accord : il montre ce qui sera déplacé, déplace sans copier, et retire du projet QGIS les couches chargées depuis les anciens emplacements, rechargées en fin de traitement. Ce qu'il ne reconnaît pas, par exemple un dossier que vous avez posé vous-même, ne bouge pas et vous est indiqué. Le fichier ou le dossier que vous avez désigné comme source du traitement ne bouge jamais non plus, même s'il porte un nom d'ancien fichier. Refusez, et le traitement n'est pas lancé : choisissez alors un autre dossier de sortie.

Certains dossiers de produits d'une version précédente ne sont plus ceux que le plugin écrit : une sortie flottante sans `_F32` dans son nom, une pente « Pourcentage » sous `SLO_U1…` (qui donnait des radians), un MSTP à l'échelle large de rvt (`…_B223-2023…`), un M-HS 8 bits avec un autre nombre de directions que 16 dans son nom. Le plugin les laisse en place et écrit le nouveau dossier à côté ; le projet QGIS du traitement charge le nouveau. Supprimez les anciens à la main si vous n'en avez plus l'usage.
