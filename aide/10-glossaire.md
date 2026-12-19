# Glossaire

| Terme | Définition |
|---|---|
| Analyse | Le passage d'un modèle sur un indice de visualisation, pour une ou plusieurs structures ; la carte « Ce qui sera analysé » de l'étape 3 les liste |
| Carte graphique | Processeur graphique de l'ordinateur, que l'étape 4 peut faire servir à la détection (par DirectML sous Windows, par CUDA sous Linux avec une carte NVIDIA) après vérification contre le processeur |
| Cible dérivée | Résultat d'un regroupement présenté comme une structure cochable à part entière, par exemple le Regroupement de cratères |
| Coupe en bande | Coupe où le terrain est moyenné sur quelques mètres autour du trait, pour faire ressortir un relief faible. Voir [Mesurer, comparer et documenter](resultats.md#mesurer-comparer-et-documenter). |
| Coupes empilées | Toutes les coupes en travers d'un tracé, superposées autour de leur médiane. Voir [Mesurer, comparer et documenter](resultats.md#mesurer-comparer-et-documenter). |
| Couverture | Part des cellules du MNT réellement appuyées sur des points sol, par opposition aux cellules interpolées ; un indicateur de qualité de la donnée |
| Critère de l'axe | Règle d'évaluation des classes linéaires : une détection est vraie si son axe longe un tracé annoté à quelques mètres près (5 m), quelle que soit sa largeur ; la fiabilité des linéaires est mesurée ainsi, par polygone fusionné |
| Dalle | Un carré d'un kilomètre de côté de la grille LiDAR HD de l'IGN, unité de téléchargement et de calcul |
| Dalles en parallèle | Nombre de dalles téléchargées, fusionnées et préparées pour la détection en même temps, réglé à l'étape 4 |
| Densité | Nombre de points LiDAR sol par cellule |
| Détection | Un polygone produit par un modèle, avec sa classe, son score et sa fiabilité |
| Fenêtre d'analyse | Portion d'image sur laquelle un modèle travaille ; une dalle est découpée en fenêtres qui se recouvrent |
| Fiabilité | Niveau affiché dans la légende, douteux à très probable, défini par la part de vrais objets mesurée à l'évaluation du modèle dans la bande de scores |
| Fiche | Page d'explication d'un produit, d'une structure détectable ou d'un modèle, ouverte par le bouton ⓘ dans une fenêtre à part, une par sorte de fiche |
| GeoPackage | Format vectoriel des couches de détections, un fichier par structure |
| Indice de visualisation | Produit calculé depuis le MNT par la Relief Visualization Toolbox, qui rend lisible une propriété du relief (ombrage, pente, facteur de vue du ciel…) : SVF, LD, M-HS, VAT… ; nommé par son sigle et ce qu'il montre (« LD · Structures en relief ») ; c'est l'un d'eux qu'un modèle lit |
| Lambert-93 | La projection de référence de la France métropolitaine (EPSG:2154), celle du LiDAR HD de l'IGN ; supposée pour un raster fourni sans système de coordonnées. Les nuages, MNT et indices fournis peuvent être dans tout autre système projeté en mètres, les anciennes zones Lambert comprises |
| LAZ, LAS | Formats de nuages de points LiDAR ; LAZ est la forme compressée |
| Ligne de sol | Sur une coupe, le terrain tel qu'il serait sans la structure : une droite ajustée sur le terrain de part et d'autre de la détection, tracée en tirets dans le panneau Coupe |
| LiDAR HD | Programme de l'IGN de couverture de la France par télémétrie laser aéroportée à haute densité |
| Livrable, technique | Les deux racines du dossier de sortie : `livrable/` se garde et se transmet (projet, rapport, mosaïques, détections), `technique/` se supprime (sources, intermédiaires, images, journaux) |
| Marge | Bande ajoutée autour d'une dalle, prise sur ses voisines, pour que les images se raccordent et que les objets en bordure soient vus entiers |
| Marque (coupe) | Point posé d'un clic sur la coupe d'une détection, pour lire une position ; entre deux marques voisines, la coupe donne la distance et la différence de hauteur : Δz sur les altitudes, Δh sur les hauteurs au-dessus de la ligne de sol quand « Retirer la pente » est cochée |
| MNT | Modèle numérique de terrain : raster de l'altitude du sol nu ; « Relief nu » à l'étape 2 |
| Modèle | Réseau de neurones entraîné à reconnaître une ou plusieurs classes sur un indice de visualisation donné |
| Morphologie | Famille de formes qui groupe les structures : circulaires, linéaires, zones |
| Mosaïque | Fichier `index_<PRODUIT>.vrt` qui assemble toutes les dalles d'un produit en une seule couche QGIS, nommée comme le produit à l'étape 2 |
| PDAL | Bibliothèque de traitement des nuages de points, fournie avec QGIS par OSGeo4W |
| Planche | Page PDF d'une structure : extrait de carte, coupes, mesures, verdict. Écrite depuis le panneau Coupe. |
| Point de départ | Ce que vous possédez déjà, choisi sur la frise de l'étape 1 : des dalles IGN à télécharger, des nuages LiDAR, un MNT existant ou des indices de visualisation existants ; le traitement part de là et les étapes précédentes sont ignorées |
| Produit | Ce qui se coche à l'étape 2, Visualisation du relief : le relief nu (MNT), les cartes de qualité de la donnée (densité, couverture) et les indices de visualisation (SVF, LD…) ; chaque produit a sa fiche, ses réglages et sa mosaïque |
| Regroupement | Agrégation de détections proches en zones, par densité |
| Relief (d'une détection) | Écart le plus fort entre une détection et le terrain qui l'entoure, mesuré sur le modèle de terrain à la fin du traitement : positif pour une bosse, négatif pour un creux ; voir « Le relief d'une détection » |
| Relief Visualization Toolbox | Bibliothèque de calcul des indices de visualisation, du ZRC SAZU et de l'Université de Ljubljana (UL FGG) ; le plugin en intègre une copie, sous licence Apache 2.0 |
| Score | Valeur entre 0 et 1 donnée par un modèle à une détection ; ce n'est pas une probabilité et son échelle change d'un modèle à l'autre |
| Seuil de confiance | Score en dessous duquel une détection est écartée, fixé par structure |
| Sol mesuré | Part d'une détection où le laser a réellement touché le sol ; ailleurs, le modèle de terrain est calculé entre les points voisins |
| Structure | Ce qui se coche à l'étape 3 : une catégorie archéologique (parcellaire, cratères…) que le plugin résout en modèle et en indice de visualisation ; le modèle l'apprend sous le nom d'une classe |
| Traitement | Un lancement de l'assistant, du point de départ à la fin : téléchargement ou lecture des données, MNT, produits, structures, assemblage ; il a son dossier de sortie, son journal et son rapport |
| Vérifications préalables | Les contrôles de l'étape 4, dans le panneau Environnement : outils, moteurs de calcul et de détection, projection des rasters, dossiers |
| Verdict | Votre jugement sur une détection, saisi dans QGIS : oui, non ou peut-être ; la fiche de la classe en tire la part de vrais objets « chez vous » |
