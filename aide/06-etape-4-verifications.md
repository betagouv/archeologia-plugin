# Étape 4 · Prêt à lancer

Avant de lancer, cette étape vérifie que tout est prêt et reprend vos choix. **Lancer le traitement**, en bas à droite, démarre le traitement et ouvre l'[étape 5](etape-5-traitement.md), où il se suit.

## Le bandeau

Le bandeau du haut dit où vous en êtes, en quatre états :

- **Lancement impossible** (rouge) : il manque un choix. Les points à corriger sont rangés par étape (« Étape 1 : Indiquez le dossier de sortie ») et le rail de gauche marque l'étape « à corriger ». Le bouton **Lancer le traitement** est grisé, et à sa gauche une ligne dit pourquoi : « Lancement impossible : 2 points à corriger (étapes 1, 2) ». Un réglage d'image hors des bornes de l'algorithme (une configuration modifiée à la main, par exemple) en fait partie, avec le nom du champ : lancé tel quel, il ferait échouer chaque dalle après le téléchargement et le MNT. De même quand une structure cochée à l'étape 3 est cherchée sur un indice que vous avez décoché à l'étape 2 : « Étape 2 : Les détections de 4 modèles lisent l'indice LD, qui n'est pas coché… » nomme l'indice et les modèles concernés. Cochez l'indice, ou décochez ces structures ; sans quoi le calcul irait à son terme et aucune détection ne tournerait. Sous Windows, un dossier de sortie trop profond est refusé de la même façon, sur l'étape 1 (voir [Impossible de lancer, corrigez](depannage.md#impossible-de-lancer-corrigez)).
- **Vérification de l'environnement** (gris) : les contrôles du poste tournent, quelques secondes.
- **Un outil manque** (rouge) : un contrôle indispensable a échoué ; le bandeau le nomme et un lien ouvre l'aide sur [Dépannage](depannage.md#les-verifications-prealables-ont-echoue). Le bouton **Lancer le traitement** est grisé, et à sa gauche « Lancement impossible : 1 vérification en échec (étape 4) » ; son infobulle nomme le contrôle. Une vérification encore en cours ne bloque pas : si un contrôle échoue au lancement, le journal le nomme avec sa raison. Quand ce sont les **données** qui sont refusées (système de coordonnées, résolution des rasters fournis), le bandeau dit « Les données fournies ne peuvent pas être traitées en l'état » et le nomme ; le détail est sur la ligne du contrôle et dans son infobulle. Quand c'est un **dossier ou un fichier** de l'étape 1 qui ne répond pas (disque débranché, partage réseau démonté), il dit « Introuvable ou inaccessible : Dossier de sortie », et la ligne du contrôle donne la raison (« volume inaccessible »).
- **Prêt à lancer** (vert), ou **Prêt à lancer, avec un avertissement** (orange) quand un contrôle non indispensable a échoué, en le nommant, ou quand vos choix méritent une remarque sans empêcher le lancement : un rayon d'indice réduit à un ou deux pixels par des données grossières, une analyse sans structure cochée… Chaque avertissement est listé ; ils sont repris dans le journal et le rapport de traitement.

[![Étape 4 avec un point à corriger : le bandeau rouge rangé par étape et, à gauche du bouton grisé, le nombre de points et leurs étapes](img/etape4-a-corriger.png)](img/etape4-a-corriger.png)

## Environnement

Le panneau vérifie en tâche de fond ce dont le traitement a besoin, chaque contrôle sous son nom en français :

- le lecteur de nuages de points (pdal), le calcul du MNT et de la densité par la boîte à outils de QGIS, la reprojection, la conversion, les aperçus et les mosaïques des rasters (les outils gdalwarp, gdal_translate, gdaladdo et gdalbuildvrt) ;
- la boîte à outils de QGIS et le calcul des indices de visualisation par le moteur intégré (la bibliothèque Relief Visualization Toolbox livrée avec le plugin) ;
- si la détection est activée, le moteur de détection et ses bibliothèques ;
- le dossier de sortie, avec les Go libres du disque, l'entrée du point de départ (liste de dalles, dossier des nuages, des MNT ou des indices) et le système de coordonnées des rasters en MNT ou Indices de visualisation existants.

La ligne du système de coordonnées nomme celui des rasters et leur nombre, par exemple « EPSG:25832 · 205 dalle(s) » : tout système projeté en mètres est accepté, et les résultats sont écrits dans ce système. Elle refuse un système géographique (en degrés), un système qui n'est pas en mètres et un mélange de systèmes dans le dossier (voir [Système de coordonnées des rasters fournis](etape-1-source.md#systeme-de-coordonnees-des-rasters-fournis)). Un raster sans système de coordonnées dans ses métadonnées est traité en Lambert-93 (EPSG:2154) : la ligne passe en avertissement pour le dire, le lancement reste possible. En point de départ Nuages LiDAR, la ligne « Système de coordonnées des nuages » applique la même règle aux fichiers `.laz`/`.las`, et « Mise en dalles de 1 km des nuages » annonce, sans rien refuser, les nuages plus grands que 1 km ou à cheval qui seront découpés, ceux d'un même carré qui seront réunis, et la taille de la copie écrite dans le dossier des résultats ; « Place sur le disque pour la mise en dalles » avertit quand ce disque a moins de place libre que cette taille, « Recouvrement des nuages » quand des emprises se recouvrent (voir [Nuages LiDAR](etape-1-source.md#nuages-lidar)). Une ligne « Système de coordonnées du dossier de sortie » avertit quand le dossier de sortie a déjà été calculé dans un autre système que les rasters : choisissez alors un nouveau dossier.

Chaque ligne porte son état et un mot : **trouvé**, **manquant**, **non requis**, une version. Le chemin trouvé ou le message d'erreur complet est en infobulle, sur ce mot ; le nom technique du contrôle est en infobulle sur son libellé. Le bouton **Revérifier** relance les contrôles, après avoir installé un outil par exemple.

## Récapitulatif

Le récapitulatif reprend vos choix : point de départ, produits, structures et modèles, dossier de sortie. Chaque section porte un lien **modifier** qui ramène à son étape ; **Suivant** revient ensuite ici. **Ce qui sera produit** liste ce que le traitement écrira dans le dossier de sortie : le projet QGIS, le rapport, la trace du traitement, un dossier par image cochée (son nom porte les réglages, pour que deux traitements aux réglages différents cohabitent) et un dossier par structure cochée. Voir [Vos résultats dans QGIS](resultats.md).

[![Étape 4 : prêt à lancer, environnement au vert, récapitulatif avec ses liens « modifier » et ce qui sera produit](img/etape4-verifications.png)](img/etape4-verifications.png)

## Réglages du poste

**Dalles traitées en parallèle** : le nombre de dalles téléchargées, fusionnées avec leurs voisines et préparées pour la détection en même temps. Le MNT et les indices, eux, sont calculés une dalle après l'autre. Plus de dalles en parallèle accélère ces étapes sur une machine à plusieurs cœurs mais consomme plus de mémoire : si une dalle échoue dans PDAL, voir [Erreur PDAL ou mémoire](depannage.md#erreur-pdal-ou-memoire).

**Détection sur la carte graphique** (Windows, et Linux avec une carte NVIDIA ; cochée par défaut) : la détection est de loin l'étape la plus longue d'un traitement, et une carte graphique l'exécute plusieurs fois plus vite que le processeur. Cochée, l'option fait vérifier la carte par le moteur de détection au premier usage de chaque modèle sur votre poste : la première image est analysée sur le processeur, puis rejouée sur chaque carte de la machine. Une carte n'est gardée que si elle est nettement plus rapide et donne les mêmes détections que le processeur, à une bascule près pour les objets proches du seuil (à moins de 0,10 au-dessus). Le journal dit ce qui a été décidé, avec les durées mesurées ; la décision est mémorisée pour ce poste, ce modèle et cette version du moteur, et un refus est réessayé après sept jours. Si la carte échoue en cours de traitement, la détection continue sur le processeur et le journal le dit : aucune image n'est perdue. Le rapport et `traitement.json` notent l'appareil employé. Une carte intégrée au processeur est souvent plus lente que lui et sera écartée ; une session de bureau à distance aussi. Voir [Dépannage](depannage.md#la-carte-graphique-n-est-pas-utilisee).

**Signaler le contexte moderne** (cochée par défaut) : à la fin du traitement, chaque détection est comparée aux bâtiments, aux surfaces en eau, aux zones d'habitation, aux ronds-points et aux cours d'eau de l'IGN. Une détection posée sur un hangar, un bassin ou un rond-point passe dans la catégorie grise « Écartées » de la légende, décochée à l'ouverture ; rien n'est supprimé. L'option demande une connexion à internet ; sans elle, le journal le dit et le traitement se termine normalement. Voir [Le contexte moderne](resultats.md#le-contexte-moderne).

Sous la case, l'étape montre la **décision mémorisée pour ce poste** (la carte retenue ou le processeur, avec sa date et le motif) et le bouton **Oublier**, qui l'efface : au prochain traitement, la carte est de nouveau comparée au processeur. Sans décision mémorisée, rien ne s'affiche.

## Pendant un traitement

L'étape reste consultable pendant un traitement, en lecture seule comme les étapes 1 à 3 : la pastille de l'en-tête le signale, et les réglages du poste du traitement en cours ne se changent plus ; **Revérifier** et les liens **modifier** restent utilisables. Le bouton du bas devient **Suivant** et ramène au suivi, à l'étape 5.
