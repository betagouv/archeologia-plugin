# Étape 1 · Vos données

L'écran tient en trois blocs, dans l'ordre où vous les remplissez : **1 Point de départ** (ce que vous possédez déjà), **2 Votre zone d'étude** (où travailler : vous la désignez à gauche, vous la voyez à droite), **3 Vos résultats** (où les ranger, et sous quel nom).

La frise du premier bloc représente la chaîne de traitement (le [schéma complet](premier-traitement.md#ce-que-fait-le-plugin) est au chapitre Premier traitement). Cliquez sur ce que vous possédez déjà : c'est le **point de départ** du traitement, marqué d'un badge. Les étapes qui le précèdent sont ignorées et disent « sautée » : le traitement ne passe pas par là. Le bloc **Votre zone d'étude** s'adapte, et sa première phrase dit ce que le plugin fera à partir de là. Il n'y a pas de liste déroulante ; au clavier, la touche Tab passe d'un point de départ à l'autre et Espace le choisit.

[![Étape 1 : la frise des points de départ, la zone d'étude avec ses trois façons de la désigner et son aperçu, puis le dossier des résultats et le nom de l'analyse](img/etape1-source.png)](img/etape1-source.png)

## Les quatre points de départ

Chaque étape de la frise porte un **i** dans son coin : survolez-le ou cliquez-le pour lire ce qu'elle attend de vous, ce que le plugin calcule à partir de là et ce dont il a besoin, sans avoir à la choisir.

| Point de départ | Vous fournissez | Internet |
|---|---|---|
| Dalles IGN à télécharger | une zone d'étude, une liste de dalles, ou des dalles choisies sur la carte | oui |
| Nuages LiDAR | un dossier de fichiers `.laz` ou `.las` | non |
| MNT existant | un dossier de modèles de terrain `.tif`, `.tiff`, `.asc` ou `.vrt`, dans un système de coordonnées projeté en mètres | non |
| Indices de visualisation existants | un dossier d'indices (SVF, LD…) `.tif`, dans un système de coordonnées projeté en mètres | non |

Les deux premiers points de départ exécutent toute la chaîne. Depuis un MNT existant, le traitement commence aux indices de visualisation. Depuis des indices de visualisation existants, il ne calcule aucun produit : avec une structure cochée, il les analyse ; sans détection, il se contente de les publier en mosaïque dans `livrable/indices/RVT/`.

## Votre zone d'étude

À gauche, vous désignez ; à droite, l'**aperçu** montre ce qui est retenu. Tant que rien n'est choisi, il le dit. Pendant que le plugin lit votre zone ou vos fichiers, il affiche « lecture en cours » : vous pouvez continuer à régler le reste, l'écran ne se fige pas. Ensuite :

- pour les **dalles de l'IGN**, l'aperçu dessine les dalles retenues, un carré par dalle d'un kilomètre, et donne leur nombre, la surface et le volume à télécharger, par exemple « 12 dalles · 12 km² · ≈ 0,6–4,8 Go à télécharger ». Dessous, d'où elles viennent (« choisies sur la carte », « couvrent zone_foret.shp »), puis **Modifier** pour refaire le geste et **Effacer** pour repartir de rien ;
- pour un **dossier** (nuages, MNT, indices), l'aperçu dessine l'emprise des fichiers, un rectangle par fichier, avec leur nombre et la surface couverte. À gauche, sous le champ, la liste **Ce que le plugin attend** se coche à la lecture des fichiers : le nombre de fichiers du bon type, leur système de coordonnées, puis la résolution (MNT et indices) ou le découpage en dalles d'un kilomètre (nuages).

Une ligne de la liste passe au rouge quand vos fichiers ne conviennent pas, avec la raison en mots simples : « Aucun fichier TIF ou ASC dans ce dossier », « Système en degrés : le plugin attend un système en mètres », « Plusieurs systèmes de coordonnées : un seul par dossier », « Plusieurs résolutions : un dossier par résolution ». Survolez la ligne pour lire le détail. Un fichier ou un dossier introuvable est dit de la même façon, dans l'aperçu. Ces contrôles sont ceux de l'étape 4, montrés plus tôt : c'est [la vérification de l'étape 4](etape-4-verifications.md) qui fait foi avant le lancement, et rien ne vous empêche d'avancer d'ici là. Le rail de gauche marque « à corriger » l'étape qui porte encore un problème.

## Vos résultats

Indiquez le **dossier des résultats**, de préférence vide ou nouveau, et toujours **à part de vos données** : un dossier placé dans le dossier de vos fichiers est refusé, en rouge, « Ce dossier est dans le dossier de vos données : choisissez un dossier à part ». Le plugin y range ce que vous gardez et ses fichiers de travail (voir [Vos résultats dans QGIS](resultats.md)). Relancer dans le même dossier est possible : voir [Relancer dans le même dossier](etape-5-traitement.md#relancer-dans-le-meme-dossier).

## Nom de l'analyse

À droite du dossier des résultats, le **nom de l'analyse** est proposé d'après lui : le dossier qui le contient, puis le dossier des résultats, « be_vl · indices » pour un dossier `…\be_vl\indices`. Il suit le dossier des résultats tant que vous ne l'avez pas écrit vous-même ; une fois saisi, il ne bouge plus. Videz le champ pour revenir à la proposition.

Ce nom, suivi de la date et de l'heure du traitement, « be_vl · indices — 01/11/2026 14:05 », est celui du groupe qui réunit les couches du traitement dans QGIS (voir [Le projet de validation](resultats.md#le-projet-de-validation)) ; il titre aussi le rapport et figure dans la trace `traitement.json`. Il est enregistré avec la configuration et revient avec elle, comme avec **Relancer avec un seuil changé** ; une configuration enregistrée avant ce champ reprend la proposition.

## Dalles IGN à télécharger

Le plugin identifie les dalles LiDAR HD de l'IGN qui couvrent votre zone, les télécharge depuis la Géoplateforme, puis traite. Trois cartes de choix proposent trois façons de désigner la zone ; celle qui a servi reste marquée :

- **Choisir sur la carte**, le plus simple : la grille nationale s'affiche sur le canevas de QGIS. Elle n'apparaît qu'à une échelle assez fine : zoomez sur votre secteur jusqu'à ce que les dalles soient dessinées (la barre de messages indique l'échelle requise). D'ici là, un aplat orange léger montre où il y a des dalles : les zones blanches n'en ont pas encore. Si votre projet n'a encore aucun fond de carte, le plugin ajoute le **Plan IGN** pour vous repérer, dans le groupe « Fonds de carte » de l'arbre des couches, où il reste ensuite ; un fond déjà présent, même décoché, est respecté. Cliquez une dalle pour la prendre ou la retirer, encadrez à la souris pour en ajouter plusieurs, **Ctrl** + encadrer pour en retirer, **Échap** pour abandonner. **Valider** enregistre le choix, avec une estimation du volume à télécharger. Le choix part toujours de zéro dalle. Si des dalles sont déjà retenues (un choix précédent sur la carte, ou une liste fournie), le bouton **Reprendre la liste (N dalles)** de la barre les ajoute à la sélection, pour la compléter ou en retirer ; **Tout effacer** repart de zéro. Pendant le choix, l'assistant est masqué pour dégager la carte, sans changer de taille : une barrette « Archéolog'IA · Choix des dalles sur la carte » reste en haut à droite de QGIS, et la fenêtre revient telle quelle quand vous validez ou abandonnez.
- **Fichier de zone…** : un fichier qui dessine votre zone (`.shp`, `.gpkg`, `.geojson`), en polygones, lignes ou points, dans n'importe quelle projection. Toutes les dalles qui touchent l'emprise sont retenues ; le plugin les compte et les dessine dès que le fichier est choisi. Le même bouton accepte une **liste de dalles** : un fichier `.txt`, une dalle par ligne au format `nom,url`, tel que le fournit le site de téléchargement de l'IGN.
- **Couche du projet QGIS…** : une couche ou un groupe de couches déjà ouvert dans QGIS, choisi dans une liste. Les couches d'un groupe sont réunies.

Il n'y a pas de chemin à saisir : la réponse est l'aperçu. Quand la zone vient d'un de vos fichiers, son emplacement se lit en survolant la ligne sous le dessin.

[![La grille des dalles sur le canevas de QGIS, avec la barre de messages de la sélection](img/etape1-selection-dalles.jpg)](img/etape1-selection-dalles.jpg)

La grille des dalles est livrée avec le plugin et remise à jour à chaque version. La première phrase du bloc **Votre zone d'étude** indique sa date et son nombre de dalles : les dalles publiées par l'IGN depuis cette date n'y figurent pas encore.

Chaque dalle couvre un kilomètre carré. Les dalles voisines sont fusionnées avant le calcul des produits, avec une marge, pour que les produits se raccordent sans couture : voir [Marge entre dalles](etape-2-produits.md#marge-entre-dalles).

## Nuages LiDAR

Vous avez déjà les fichiers `.laz` ou `.las`. Le plugin lit le dossier, situe chaque dalle par ses coordonnées (pas par son nom : `chantier_nord.laz` convient), fusionne les voisines et applique le même traitement que le point de départ Dalles IGN à télécharger.

Les nuages peuvent être dans **n'importe quel système projeté en mètres** : Lambert-93, mais aussi les anciennes zones Lambert (I à IV, II étendu : EPSG:27571 à 27574, 27572), UTM… Même règle que pour les rasters fournis, ci-dessous : pas de reprojection, toutes les sorties dans le système des nuages, et la vérification refuse un système géographique, un système qui n'est pas en mètres et un mélange de systèmes. Un nuage sans système de coordonnées est traité en Lambert-93, avec un avertissement. Les fichiers d'un autre système que Lambert-93 sont nommés `EPSG_<code>_<x>_<y>_…` (par exemple `EPSG_27572_0650_1860_MNT…`), x et y en kilomètres dans ce système.

Le plugin travaille par **dalle de 1 km alignée sur le kilomètre**, comme les dalles de l'IGN : la fusion avec les voisines et le découpage final raisonnent par carré. Vos nuages n'ont pas besoin d'être livrés ainsi :

- un nuage **plus grand que 1 km**, ou **à cheval** sur plusieurs carrés, est découpé en dalles de 1 km ;
- **plusieurs nuages dans un même carré** (dalles de 500 m, morceaux d'une même dalle) sont réunis en une dalle ;
- un nuage qui tient déjà dans son carré, seul, est utilisé tel quel.

L'aperçu de l'étape 1 l'annonce (« 2 nuages seront découpés en dalles de 1 km », « au plus 14 dalles » : une emprise n'est pas toujours pleine, le nombre exact n'est connu qu'après la découpe), et la vérification de l'étape 4 donne la taille des nuages concernés. Vos fichiers ne sont jamais modifiés : le plugin écrit une copie des nuages découpés ou réunis dans `technique/sources/dalles_decoupees/` du dossier des résultats, ce qui demande une place équivalente sur ce disque. Le traitement commence par cette mise en dalles, qui relit chaque nuage concerné en entier ; à une relance dans le même dossier, les dalles déjà écrites sont reprises tant que les nuages n'ont pas changé.

Deux nuages dont les emprises **se recouvrent** (dalles livrées avec un débord, bandes de vol) gardent tous leurs points : là où ils se superposent, les points sont comptés deux fois, et la densité comme la couverture y sont surévaluées. La vérification le signale sans bloquer. Voir aussi [Un nuage est ignoré à la mise en dalles](depannage.md#un-nuage-est-ignore-a-la-mise-en-dalles).

## MNT existant

Vous fournissez un dossier de modèles de terrain. Le plugin calcule les produits cochés à l'étape 2 puis, si elle est activée, la détection. Le relief nu et la qualité de la donnée ne sont pas proposés à l'étape 2 : le MNT existe déjà. Pour le système de coordonnées accepté, voir [Système de coordonnées des rasters fournis](etape-1-source.md#systeme-de-coordonnees-des-rasters-fournis).

Le plugin inspecte l'emprise de chaque raster :

- **dalle** : exactement un carré d'un kilomètre de la grille, chaque bord à moins d'un demi-pixel du kilomètre (comme les dalles de l'IGN) : traitement habituel, publiée à son kilomètre sans perdre ni ajouter de pixel ;
- **petit raster** : moins d'un kilomètre, ou d'environ un kilomètre mais hors de la grille (une fenêtre de 1 010 m décalée de 20 m) : l'emprise est conservée telle quelle, sans rognage ;
- **grand raster** (au-delà d'environ 1,4 km de côté à 0,5 m, 2,8 km à 1 m), par exemple le MNT fusionné d'un département : il est **traité en dalles de 1 km** de la grille, voir [Grand fichier traité en dalles](etape-1-source.md#grand-fichier-traite-en-dalles) ;
- **raster intermédiaire**, plus d'un kilomètre mais sous ce seuil : calculé d'un seul tenant, à son emprise.

**Une seule résolution par dossier.** Les rayons des indices et les fenêtres de détection sont réglés en mètres et convertis en pixels à la résolution des rasters, une fois par traitement. Un dossier qui mêle des rasters à 1 m et à 0,5 m est signalé dès l'étape 1 et refusé par la vérification de l'étape 4 (« Résolution des rasters »), qui compte les rasters de chaque résolution : rangez-les dans un dossier par résolution et lancez un traitement par dossier, chacun avec son dossier de sortie. Des pas qui diffèrent de moins de 5 % comptent pour une seule résolution : arrondis de géoréférencement (0,999993 m et 1 m ; 0,498 m, 0,499 m, 0,501 m et 0,5 m) ou dalles de bord incomplètes, rééchantillonnées (0,4934 m parmi des dalles à 0,5 m). Même règle pour les indices existants.

**Dalles jointives.** Une dalle d'un kilomètre dont les voisines sont dans le dossier est calculée avec le terrain de ces voisines sur une largeur égale au plus grand rayon des indices demandés (au moins 50 m : 200 m pour le MSTP par défaut), puis recoupée à son kilomètre : les indices se raccordent d'une dalle à l'autre, sans couture au joint. Des dalles d'un kilomètre jointives mais décalées de la grille du kilomètre (même de quelques mètres) sont lues comme un seul relief et traitées en dalles de la grille, sans perte de terrain ; une dalle décalée et isolée reste traitée seule, à son emprise entière. La marge n'est prise que du côté où une voisine existe ; une dalle isolée ou un petit raster sont calculés seuls, comme avant. Les mêmes images, ramenées à 50 m de marge, servent à la détection, pour que les objets à cheval sur deux dalles soient vus entiers. Par rapport à la version précédente, les indices d'un lot de dalles jointives changent sur les 10 premiers mètres de part et d'autre des joints (France comprise) ; le MNT publié ne change pas.

Un petit raster ou un raster isolé reste calculé sans voisin : face à un indice à grand rayon, la carte **Marge entre dalles** de l'étape 2 signale quand le rayon dépasse ce que le raster peut fournir.

## Grand fichier traité en dalles

Vous n'avez pas à redécouper vos fichiers. Un grand MNT est traité dalle par dalle : chaque dalle de 1 km de la grille est lue dans votre fichier avec le terrain qui l'entoure (sur la largeur du plus grand rayon des indices demandés), calculée, puis recoupée à son kilomètre. Le résultat est le même, au pixel près, que si vous aviez fourni les dalles de 1 km : mêmes noms de fichiers, aucun raccord visible entre deux dalles, et le traitement n'a jamais besoin de tenir tout le fichier en mémoire.

- **Bords.** Une dalle du bord de votre fichier garde son emprise réelle : rien n'est inventé au-delà de vos données. Une bande de moins de 50 m est rattachée à la dalle voisine.
- **Zones sans donnée.** Une dalle entièrement sans donnée (l'extérieur d'un département dans son rectangle) est sautée, sans calcul ni fichier. Cela suppose que votre fichier déclare sa valeur « sans donnée » ; sinon ces dalles sont calculées comme du terrain.
- **Fichiers jointifs qui ne sont pas des dalles de 1 km** (dalles de 500 m, de 2 km, de 5 km, dalles de 1 km décalées de la grille) : ils sont lus comme un seul relief et traités de la même façon, en dalles de 1 km de la grille, sans couture à leurs joints. Des dalles de 1 km déjà calées sur la grille gardent le traitement habituel.
- **Résolution très fine** (pas inférieur à 0,25 m, MNT de drone) : les dalles de calcul sont plus petites (500 m, puis 250 m), pour borner la mémoire ; la détection reste faite par kilomètre.
- **Mosaïque virtuelle.** Un fichier `.vrt` qui assemble vos dalles est lu comme un grand raster. Posé dans le même dossier que les dalles qu'il assemble, il est ignoré : elles seraient lues deux fois.

L'étape 1 le dit en fin de résumé (« traité en dalles de 1 km »), la vérification de l'étape 4 par la ligne « Traitement en dalles » (nombre de fichiers et de dalles), et le journal par une ligne « ✂ ». Relancé dans un dossier de résultats où ce fichier avait été traité d'un seul tenant par une version précédente, le traitement remplace ces anciennes images par les dalles.

## Indices de visualisation existants

Vous avez déjà les indices de visualisation (SVF, LD, M-HS…), par exemple produits par un traitement précédent ou par un autre outil. Le dossier est lu tel quel, les indices sont préparés pour les modèles et la détection s'exécute. Même règle de système de coordonnées que pour un MNT, ci-dessous : projeté, en mètres, un seul pour le dossier. Les résultats sont rangés sous `livrable/indices/RVT/`, le plugin ne connaissant pas les réglages qui ont produit ces images.

Pour que les objets à cheval sur deux dalles soient vus entiers, le plugin fabrique une marge à partir des dalles voisines présentes dans le dossier. Une dalle isolée n'en a pas.

Un grand indice (le SVF fusionné d'un département), ou des fichiers jointifs qui ne sont pas des dalles de 1 km de la grille, sont **analysés par dalle de 1 km** : chaque image de détection est une dalle et sa marge, lue dans vos fichiers ; les dalles sans donnée sont sautées. Votre fichier est publié entier, tel quel, dans `livrable/indices/RVT/` ; fourni en `.vrt`, il y est écrit en GeoTIFF.

## Système de coordonnées des rasters fournis

Les rasters fournis (MNT ou indices) peuvent être dans **n'importe quel système de coordonnées projeté en mètres** : Lambert-93 (EPSG:2154) en France, UTM en Allemagne ou en Norvège (EPSG:25832, 25833), British National Grid au Royaume-Uni (EPSG:27700), Irish Transverse Mercator (EPSG:2157), RD New aux Pays-Bas (EPSG:28992)… Ils ne sont **pas reprojetés** : une reprojection vers Lambert-93 déformerait les distances hors de France. Toutes les sorties sont écrites dans le système des rasters fournis : images, mosaïques, détections, projet QGIS ; la trace du traitement et le rapport le nomment.

La vérification de l'étape 4 affiche le système retenu, par exemple « EPSG:25832 · 205 fichier(s) », et refuse, avec un message qui le nomme :

- un système **géographique**, en degrés (EPSG:4326 par exemple) : les rayons des indices et les surfaces n'y ont pas de sens ;
- un système projeté qui n'est **pas en mètres** (en pieds par exemple) ;
- un **mélange** de systèmes entre les rasters d'un même dossier.

Dans ces trois cas, reprojetez les rasters dans un système projeté en mètres, le même pour tout le dossier, avant de relancer. Un raster **sans** système de coordonnées dans ses métadonnées est traité en Lambert-93 : la vérification le dit par un avertissement, le lancement reste possible.

Relancer dans un dossier de sortie déjà calculé dans un **autre** système (un premier traitement en Lambert-93, puis des MNT allemands) : la vérification l'avertit. Les indices du premier traitement restent dans le dossier et la mosaïque ne pourrait pas les assembler avec les nouveaux : choisissez un nouveau dossier de sortie.

## Enregistrer et recharger une configuration

Dans l'en-tête de l'assistant, le menu **Configuration ▾** réunit tout ce qui touche à vos réglages : **Enregistrer sous…** garde l'ensemble de vos choix sous un nom ; les configurations enregistrées se chargent d'un clic ; **Gérer les configurations…** les renomme ou les supprime ; **Importer un fichier…** lit une configuration reçue d'un collègue ; **Tout remettre aux valeurs par défaut…** revient aux réglages d'origine après confirmation. Un court message confirme chaque geste. Après un import, un chargement ou une remise par défaut, l'assistant revient à l'étape 1 et un message résume ce qui vient d'être posé : le point de départ, le nombre de produits, les structures à chercher. Il le dit aussi quand la source n'existe pas sur votre poste, ce qui est courant avec la configuration d'un collègue : indiquez alors la vôtre à l'étape 1. Un fichier qui n'est pas une configuration est refusé, et vos réglages ne changent pas. Ces configurations vivent dans votre profil QGIS, pas dans le dossier du plugin : elles survivent aux mises à jour. Pendant un traitement, charger, importer et tout remettre sont grisés ; enregistrer reste possible.
