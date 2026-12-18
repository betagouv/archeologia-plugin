# Dépannage

Les situations rencontrées, par ordre d'apparition dans un traitement. Quand le journal de l'étape 5 affiche un message, cherchez-le ici.

## Le dépôt ne s'affiche pas connecté

- Vérifiez le nom d'utilisateur et le mot de passe communiqués, en particulier les espaces en début ou en fin après un copier-coller.
- Vérifiez que la configuration d'authentification est bien de type **Basic authentication** et qu'elle est sélectionnée pour ce dépôt ; rouvrez le dépôt et resélectionnez-la au besoin.
- Sur un réseau d'entreprise, l'accès au dépôt passe aussi par le proxy : configurez-le d'abord, voir [le proxy](installer.md#reseau-d-entreprise-le-proxy).
- QGIS vous demande un **mot de passe principal** : c'est celui du coffre local de QGIS, pas celui du dépôt. Si vous l'avez oublié, le gestionnaire d'authentification de QGIS permet d'effacer le coffre et de recommencer.

## Le plugin n'apparaît pas dans la liste

- L'adresse du dépôt est exacte et le dépôt est connecté.
- L'onglet **Tout** ou **Non installées** est sélectionné, pas **Installées**.

## Alerte antivirus à l'installation

Certains antivirus signalent ou mettent en quarantaine `cv_runner_onnx.exe`, le moteur de détection, dans `data\third_party\cv_runner_onnx\windows`. C'est un faux positif : ce programme est un composant du plugin, compilé par l'équipe, qui ne fait que lire des images et écrire des détections. Restaurez le fichier depuis la quarantaine et ajoutez une exclusion pour le dossier du plugin. Sans lui, la détection est impossible : voir [La détection est impossible](#la-detection-est-impossible).

## Le plugin ne se lance pas

- Si le gestionnaire d'extensions affiche une erreur au chargement, notez le message complet et transmettez-le avec la version de QGIS.

## QGIS est en thème sombre

L'assistant, ses fiches et ce manuel restent **clairs** quand QGIS est sombre (thème « Night Mapping », ou QGIS 4 sous un Windows réglé en sombre) : leurs couleurs sont fixées pour être lues sur fond clair, et la carte de QGIS garde, elle, le thème que vous avez choisi. Si une zone de l'assistant apparaît tout de même noire ou illisible, signalez-la avec une capture et la version de QGIS.

## Les vérifications préalables ont échoué

Le panneau **Environnement** de l'étape 4 nomme ce qui manque :

- **PDAL** ou **GDAL** introuvables : le plugin les cherche dans le chemin du système puis dans les dossiers de QGIS. Sous Windows, installez QGIS par OSGeo4W, qui les fournit ; sous macOS et Linux, voir [macOS et Linux](installer.md#macos-et-linux).
- **MNT et densité par la boîte à outils de QGIS (pdal)** en ✗ : ce QGIS a été construit sans PDAL, le traitement d'un nuage de points ne peut pas partir. Installez un QGIS qui l'inclut, ou partez de MNT existants.
- **Bibliothèque** manquante (geopandas, pandas, shapely, scipy, opencv…) : le bandeau affiche une commande à lancer dans un terminal, qui l'installe dans un dossier réservé au plugin ; redémarrez ensuite QGIS. Elle figure aussi dans le journal du traitement.
- **Calcul des indices de visualisation (moteur intégré)** indisponible : une bibliothèque livrée avec QGIS (numpy, scipy ou matplotlib) manque ou ne se charge pas ; le détail la nomme. Sous Windows, réinstallez QGIS par OSGeo4W ; sous macOS et Linux, lancez la commande du bandeau.
- **Algorithmes RVT** absents : n'apparaît que si l'ancien calcul par l'extension a été forcé pour un diagnostic (variable d'environnement `ARCHEO_INDICES_MOTEUR=processing`) ; installez alors Relief Visualization Toolbox, puis relancez QGIS. Ce mode de secours garde les comportements de l'extension : pente « Pourcentage » étirée de 0 à 51 % en 8 bits, nombre de directions du M-HS limité à 64 même en 8 bits ; ses images sont réutilisées d'une relance à l'autre tant qu'on y reste, et recalculées une fois au retour du calcul intégré.
- « Moteur de détection » en ✗, puis « Bibliothèque de détection (onnxruntime) » signalée : le moteur de détection manque, voir l'alerte antivirus ci-dessus.
- « Place sur le disque pour la mise en dalles » en avertissement : des nuages plus grands que 1 km, à cheval ou à plusieurs par carré seront recopiés en dalles de 1 km dans le dossier des résultats, et ce disque a moins de place libre que leur taille. Libérez de la place ou choisissez un dossier des résultats sur un autre disque ; le lancement reste possible (la copie d'un `.las` est plus petite que lui, et une relance reprend les dalles déjà écrites).
- « Recouvrement des nuages » en avertissement : les emprises de plusieurs nuages se recouvrent. Leurs points communs sont comptés deux fois, ce qui surévalue la densité et la couverture à ces endroits ; le relief n'en dépend pas. Pour l'éviter, fournissez des nuages sans débord.
- « Système de coordonnées des rasters » ou « Système de coordonnées des nuages » refusé : le message dit pourquoi — système géographique (en degrés), système projeté qui n'est pas en mètres, ou plusieurs systèmes différents dans le même dossier. Reprojetez les rasters dans un seul système projeté en mètres (Lambert-93 en France, UTM, British National Grid…) ; ils n'ont pas besoin d'être en Lambert-93.
- « Résolution des rasters » refusée : le dossier mêle des rasters de résolutions différentes, par exemple « 25 dalle(s) à 1 m, 5 dalle(s) à 0,5 m ». Les rayons des indices et les fenêtres de détection ne se convertissent qu'à une résolution par traitement : rangez les rasters dans un dossier par résolution et lancez un traitement par dossier, avec un dossier de sortie distinct pour chacun.
- **Dossier** introuvable, vide ou inaccessible : le chemin, l'extension des fichiers attendue par le point de départ, ou un disque externe ou un partage réseau qui n'est plus branché (« volume inaccessible ») ; rebranchez-le ou choisissez un autre dossier à l'étape 1.

## Impossible de lancer, corrigez

Le bandeau de l'étape 4 liste les points bloquants et le rail pose une pastille sur l'étape concernée : une source manquante, un dossier de sortie absent, aucun produit coché, ou un indice décoché à l'étape 2 alors que des structures cochées à l'étape 3 sont cherchées dessus (« Les détections … lisent l'indice LD, qui n'est pas coché »).

« Le dossier de sortie est trop profond pour Windows » : Windows refuse les chemins de plus de 259 caractères, et les fichiers du traitement ajoutent leurs propres dossiers et des noms longs à celui que vous avez choisi. Le message donne le nombre de caractères à gagner : choisissez un dossier de sortie plus court, près de la racine d'un disque, ou raccourcissez les noms des dossiers qui y mènent.

## Le téléchargement échoue

- **Délai dépassé vers data.geopf.fr** : votre réseau impose un proxy que QGIS ne connaît pas. Voir [le proxy](installer.md#reseau-d-entreprise-le-proxy). Si le proxy exige une authentification Windows automatique, demandez une exception réseau.
- Une dalle refusée ou absente du serveur est signalée dans le journal et le traitement continue avec les autres.
- **Une dalle qui n'avance plus** : il arrive que le serveur de l'IGN garde une connexion ouverte sans plus rien envoyer, ou presque. Le plugin surveille chaque téléchargement : après deux minutes sans un seul bloc reçu, il coupe la connexion (« aucun octet reçu depuis 120 s, connexion coupée »), puis reprend là où il s'était arrêté, sans retélécharger ce qui est déjà sur le disque (« Reprise de … à l'octet … »), jusqu'à trois tentatives. Annuler pendant un tel blocage rend la main en une seconde ou deux. Si la reprise est refusée par le serveur, le téléchargement repart de zéro ; si les trois tentatives échouent, la dalle est abandonnée et le traitement continue avec les autres.

## Zoomez davantage pour afficher les dalles

La grille des dalles ne se dessine qu'à une échelle assez fine, pour rester fluide. Zoomez sur votre secteur : la barre de messages indique l'échelle requise, et un aplat orange léger montre en attendant où il y a des dalles. Sans fond de carte, rien ne permet de savoir où zoomer : le plugin ajoute le Plan IGN quand le projet n'en a aucun. S'il est annoncé « indisponible », la connexion à la Géoplateforme a échoué (voir [Le téléchargement échoue](#le-telechargement-echoue)) ; ajoutez alors un autre fond, par exemple un fichier raster de votre poste.

## Méthode de calcul mise à jour

Le journal dit « ⚠️ Méthode de calcul mise à jour » ou « ⚠️ Paramètres de traitement modifiés » au début du traitement. Ce n'est pas une erreur : le dossier de sortie a été calculé par une version précédente du plugin, ou les réglages de fusion ou de MNT ont changé depuis, et la fusion, le MNT et les images de chaque dalle sont refaits une fois, puis réutilisés aux lancements suivants. Rien n'est supprimé, les détections sont refaites sur les nouvelles images. Voir [Un MNT reproductible](resultats.md#un-mnt-reproductible).

## Le noyau atteint N pixels

Le rayon d'un indice dépasse la marge entre dalles, ou la taille d'un raster en MNT existant ; le message donne le rayon en mètres et en pixels. Au-delà, l'algorithme reconstruit le voisinage par symétrie : les dalles ne se raccordent plus, ou l'indice n'est pas fiable sur une partie de l'emprise. Réduisez le rayon nommé, ou augmentez la marge à l'étape 2. Sur un lot de rasters, ne réduisez le rayon que si la plupart ont cette taille : le réglage vaut pour tous. Voir [Marge entre dalles](etape-2-produits.md#marge-entre-dalles).

## Une couture entre deux dalles

Sur un indice à grand rayon, une ligne droite visible à la frontière de deux dalles vient d'une marge insuffisante : même cause et même remède que ci-dessus. En MNT existant, des dalles d'un kilomètre jointives reçoivent de leurs voisines autant de terrain que le plus grand rayon demandé et ne cousent plus ; une couture reste possible entre des rasters plus petits ou non alignés sur le kilomètre, calculés seuls : fournissez alors une mosaïque plutôt que des morceaux.

## Une dalle est abandonnée

Si le calcul d'un modèle de terrain ne rend pas la main après deux heures, la dalle est abandonnée avec un message qui nomme la cause, pour ne pas bloquer le lot. Un fichier LiDAR laissé incomplet par un traitement interrompu n'est jamais pris pour un fichier valide : il est retéléchargé ou recalculé.

## Un nuage est ignoré à la mise en dalles

En point de départ Nuages LiDAR, le plugin met d'abord vos nuages en dalles de 1 km (voir [Nuages LiDAR](etape-1-source.md#nuages-lidar)). Le journal signale alors par « ⚠️ Mise en dalles — … » ce qu'il n'a pas pu faire :

- « découpage impossible, nuage ignoré » : le nuage nommé est illisible ou tronqué (copie interrompue, fichier encore en cours d'écriture), ou le disque des résultats est plein. Les dalles de 1 km que ce nuage touche sont laissées de côté, y compris celles qu'un autre nuage remplit en partie : une dalle à moitié vide sans le dire serait pire qu'une dalle absente. Recopiez le nuage ou libérez de la place, puis relancez dans le même dossier : seules ces dalles sont refaites.
- « nuage(s) illisible(s), ignoré(s) » : l'en-tête du fichier ne se lit pas ; vérifiez qu'il s'ouvre dans QGIS.
- « réunion impossible » : la dalle nommée n'a pas pu être écrite ; relancez, les morceaux déjà découpés sont repris.

Un traitement annulé pendant la mise en dalles ne laisse aucune dalle incomplète : relancez-le dans le même dossier, les dalles déjà écrites sont reprises.

## Erreur PDAL ou mémoire

Le journal dit « N dalle(s) non fusionnée(s) », « Dalle … en échec, ignorée », « N dalle(s) sur M en échec », « MNT … en échec, ignoré » ou « MNT de la dalle … calculé sans interpolation », et le journal complet donne l'erreur de PDAL. Une erreur de PDAL pendant la fusion d'une dalle avec ses voisines, ou le calcul du MNT, en particulier avec un code de violation d'accès, vient presque toujours d'un manque de mémoire : plusieurs dalles traitées en parallèle sur un poste qui ne peut pas les tenir. Réduisez les **dalles en parallèle** à 1 ou 2 à l'étape 4 et relancez dans le même dossier : les dalles déjà calculées sont conservées.

Quand le calcul du MNT d'une dalle plante deux fois de suite, le plugin le calcule sans interpolation entre les points sol : la dalle peut garder quelques pixels vides là où le sol n'a pas été touché par le laser, et ses indices en héritent. Le journal le dit par « MNT de la dalle … calculé sans interpolation ». Relancez dans le même dossier, de préférence avec moins de programmes ouverts : ce MNT est recalculé, les autres sont réutilisés.

## Aucun point ne passe le filtre des points

Le journal dit « Dalle … en échec, ignorée : aucun point ne passe le filtre des points » pour chaque dalle, juste après une fusion réussie, et aucun produit n'est calculé. Le filtre des points de l'étape 2 (réglages du MNT) ne garde que certaines classes de points, le sol (classe 2) en tête : le nuage fusionné de la dalle est vide. Presque toujours, vos nuages ne sont pas classés, ou le sont avec d'autres numéros de classes : c'est le cas de certains semis de points régionaux ou d'acquisitions brutes, alors que les nuages LiDAR HD de l'IGN le sont tous.

Pour voir les classes d'un nuage, ouvrez-le dans QGIS, puis **Propriétés de la couche › Statistiques** : la liste des classes et leur nombre de points s'y affichent. S'il n'y a qu'une classe 0 ou 1 (non classé), le sol doit d'abord être classé dans un autre logiciel ; si le sol porte un autre numéro, écrivez-le dans le filtre des points de l'étape 2, puis relancez dans le même dossier.

## Le filtre des points n'est pas reconnu

Le journal dit « Filtre des points non reconnu … : fusion sans filtre » ou « Filtre des points refusé par PDAL … : fusion sans filtre ». Dans le premier cas, le filtre de l'étape 2 est écrit dans une syntaxe que le plugin ne sait pas traduire pour ne garder que ces points dès la fusion des dalles : comparaisons d'une dimension à un nombre (`Classification = 2`, `Z >= 10`), reliées par `AND`, `OR`, `NOT` et des parenthèses. Dans le second, la syntaxe est bonne mais l'outil de fusion la refuse, le plus souvent pour une dimension mal orthographiée ; la fin du message cite sa raison. Le traitement n'est pas en cause : le nuage fusionné garde tous les points, et le MNT comme la densité appliquent le filtre eux-mêmes, comme dans les versions précédentes, en plus lent. Ramenez le filtre à cette syntaxe, ou au défaut par le bouton ↺ des réglages de la carte, pour retrouver la fusion filtrée.

## La carte graphique n'est pas utilisée

L'option **Détection sur la carte graphique** de l'étape 4 n'impose rien : au premier usage sur votre poste, le moteur compare la carte au processeur sur la première image et ne la garde que si elle est plus rapide et donne les mêmes détections. La décision vaut ensuite pour tous les modèles et toutes les versions du plugin, tant que la carte, son pilote et la version du moteur ne changent pas ; « Oublier » à l'étape 4 la remet en jeu. Le journal dit pourquoi elle a été écartée :

- « pas plus rapide que le processeur » : c'est le cas d'une carte intégrée au processeur, d'une session de bureau à distance ou d'une carte déjà occupée par un autre programme. Rien à corriger ; la détection se fait sur le processeur, comme sans l'option.
- « résultats différents du processeur » : le pilote de la carte calcule autrement. Mettez-le à jour, puis relancez ; la décision est réessayée d'elle-même après sept jours, ou tout de suite si le pilote, le modèle ou le moteur de détection ont changé.
- « session impossible » ou « carte inutilisable par le moteur » (Windows) : la carte ou son pilote ne prend pas en charge DirectX 12, ou la mémoire de la carte ne suffit pas pour ce modèle.
- « bibliothèques CUDA 12 et cuDNN 9 introuvables sur ce poste, ou pilote NVIDIA trop ancien » (Linux) : le moteur voit la carte mais ne peut pas l'ouvrir. Installez les bibliothèques comme le dit [macOS et Linux](installer.md#macos-et-linux), mettez à jour le pilote NVIDIA si elles y sont déjà, puis cliquez « Oublier » à l'étape 4.
- « erreur à l'image N … ; suite de la détection sur le processeur » : la carte a échoué en cours de traitement ; l'image en cause et les suivantes ont été analysées sur le processeur, rien n'est perdu, et la carte est écartée pour sept jours. Si cela se répète, mettez le pilote à jour.
- « indisponible aujourd'hui » : la carte retenue sur ce poste n'a pas pu être ouverte cette fois (occupée, pilote en cours de mise à jour, session distante) ; rien n'est mémorisé, le prochain traitement la réessaie.
- « parité non vérifiable ici » : la première image n'avait aucune détection, la carte a été gardée pour ce traitement parce qu'elle est plus rapide, et sera comparée de nouveau au traitement suivant.
- « non vérifiée » : aucune image n'a abouti sur le processeur dans ce traitement, la sonde n'a pas pu avoir lieu.
- « le moteur de détection livré ne la prend pas en charge » : l'extension installée n'a pas le moteur compilé pour la carte graphique ; réinstallez-la depuis le dépôt.

Pour forcer une nouvelle vérification avant les sept jours, supprimez le fichier `archeologia/carte_graphique.json` du profil QGIS (menu **Préférences › Profils utilisateurs › Ouvrir le dossier du profil actif**). Sous macOS, l'option est grisée ; sous Linux, seules les cartes NVIDIA sont prises en charge.

## La détection est impossible

Le moteur de détection est un programme livré avec l'extension. S'il manque, le panneau Environnement de l'étape 4 le signale en rouge et le bouton **Lancer le traitement** est grisé ; si la vérification n'était pas finie au moment du lancement, le traitement s'arrête aussitôt et le journal nomme le contrôle refusé. S'il s'arrête en cours de traitement, par exemple mis en quarantaine par un antivirus à sa première exécution, la fin du traitement le dit en rouge, avec la cause, et le rapport aussi. Les produits, eux, sont calculés ; seules manquent les détections du modèle en cause. Quand deux modèles sont comparés sur une même structure, l'autre détecte normalement et la ligne de fin nomme celui qui a échoué.

- Un antivirus l'a mis en quarantaine : voir [Alerte antivirus à l'installation](#alerte-antivirus-a-l-installation).
- Le fichier est endommagé, ou une mise à jour a été interrompue : réinstallez l'extension depuis le dépôt.

Relancez ensuite dans le même dossier : les produits déjà calculés sont conservés, seule la détection est refaite.

## Un modèle n'a pas tourné

Le journal dit « « Cratères d'obus (LD) » n'a pas tourné : l'indice LD n'a pas été produit », une fois par indice, avec les modèles concernés. Le calcul de cet indice a échoué sur toutes les dalles : l'erreur est écrite plus haut dans le journal (voir [Erreur PDAL ou mémoire](#erreur-pdal-ou-memoire) ou [Une dalle est abandonnée](#une-dalle-est-abandonnee)). La fin du traitement le dit en rouge et le rapport aussi ; les autres produits sont calculés.

Quand aucun modèle n'a pu tourner, le journal écrit « Aucune détection n'a tourné », et non « aucune zone d'intérêt détectée » : l'absence de détection ne dit alors rien de la zone. Corrigez la cause, puis relancez dans le même dossier : ce qui est déjà calculé est conservé.

## Rien à analyser, ou aucune détection

- Au moins une structure est cochée et couverte par un modèle : la carte **Ce qui sera analysé** le dit.
- L'indice requis par le modèle est coché à l'étape 2 : le sigle sur la carte de structure est orange sinon.
- Le seuil de confiance de la structure n'est pas trop haut : baissez-le pour diagnostiquer.
- Une structure dont toutes les détections sont sous le seuil de confiance ne produit pas de couche : ce n'est pas une erreur. Celles sous l'aire minimale restent, dans la catégorie **Écartées**, décochée : cochez-la.

## Les couches ne se chargent pas dans QGIS

Les couches ne se chargent plus d'elles-mêmes : à la fin du traitement, cliquez **Ajouter au projet QGIS courant** dans le cadre « Par où commencer » ; il n'agit qu'une fois. S'il est grisé, le traitement n'a pas abouti ou le bouton a déjà servi : tout est dans le dossier de sortie, ouvrez `livrable/projet.qgs`, ou ajoutez les mosaïques `index_<PRODUIT>.vrt` et les GeoPackages à la main.

## Le profil d'élévation est vide

Le profil d'élévation de QGIS (menu Vue ▸ Profil d'élévation) ne trace rien dans trois cas.

- **Le traitement n'a pas de modèle de terrain** : en point de départ Indices de visualisation existants, ou quand le produit MNT était décoché à l'étape 2. Relancez avec le MNT coché.
- **Le trait est hors du modèle de terrain**, ou dans une zone sans donnée : tracez-le sur la zone traitée.
- **Le trait est exactement horizontal ou vertical et tombe pile sur la limite entre deux pixels** du modèle de terrain : QGIS ne rend alors aucun point. Tracez-le légèrement en biais, ou décalez-le de quelques centimètres.

Pour un projet ouvert avant cette préparation du relief, cochez vous-même la case : propriétés de la couche du modèle de terrain ▸ Élévation ▸ « Représente une surface d'élévation ».

## Le traitement s'est interrompu

Le dernier message du journal donne la cause. **Journal complet (fichier)** ouvre le journal détaillé du dossier de sortie, dans lequel les erreurs sont préfixées. Relancer dans le même dossier reprend ce qui est déjà calculé.

## Le traitement est très long

La durée dépend du nombre de dalles, des produits cochés, des modèles et de votre machine. Leviers, dans l'ordre : décocher les produits que vous ne regarderez pas ; baisser la résolution du MNT ; augmenter les dalles en parallèle si la mémoire le permet ; traiter une grande zone en plusieurs lots. Le nombre de fenêtres d'analyse affiché à l'étape 3 permet de comparer le coût de deux modèles avant de lancer.

## Signaler un problème

Joignez le journal complet du dossier de sortie et la trace `metadata_<date>.json` du même lancement, tous deux dans `technique/journaux/` (voir [Les traces d'un traitement](resultats.md#les-traces-d-un-traitement)), la version du plugin (dans le titre de la fenêtre) et celle de QGIS. Les anomalies se signalent sur le suivi public du projet : https://github.com/betagouv/archeologia-plugin/issues
