# Installer et mettre à jour

Le plugin se distribue par un dépôt d'extensions QGIS privé. Vous l'ajoutez une seule fois ; QGIS vous propose ensuite chaque nouvelle version. Ce chapitre est aussi disponible séparément, avec l'adresse du dépôt, dans le message qui vous a été envoyé : on ne lit pas l'aide intégrée avant d'avoir installé.

## Ce qu'il faut

| Logiciel | Version | Remarque |
|---|---|---|
| QGIS | 3.34 ou plus récent, QGIS 4 compris | Installation OSGeo4W recommandée : elle apporte PDAL, utilisé pour lire les nuages de points |
| Système | Windows ; macOS et Linux à l'essai | Voir [macOS et Linux](#macos-et-linux) |
| Accès au dépôt | adresse et identifiants | Communiqués par l'équipe, jamais écrits dans cette aide |
| Carte graphique | facultative ; Windows, ou Linux avec une carte NVIDIA | Accélère la détection une fois vérifiée contre le processeur, à l'étape 4 |
| Disque | de la place dans le dossier de sortie | L'étape 4 affiche les Go libres du disque de sortie |

Une bonne connexion est utile : le plugin est volumineux, car il embarque les modèles de détection et la grille des dalles LiDAR HD de l'IGN.

## Ajouter le dépôt

1. Dans QGIS : **Extensions → Installer/Gérer les extensions…**, onglet **Paramètres**.
2. Section **Dépôts de plugins** → **Ajouter…**. Nom : `Archéolog'IA`, URL : l'adresse communiquée.

3. Zone **Authentification** : bouton **+** (nouvelle configuration), méthode **Basic authentication**, puis le nom d'utilisateur et le mot de passe communiqués. **Enregistrer**.
   - À la première utilisation, QGIS demande de créer un **mot de passe principal**. C'est un coffre local à votre ordinateur qui protège les identifiants enregistrés ; choisissez-en un et conservez-le, il n'a aucun rapport avec celui du dépôt. En QGIS 4, le coffre s'ouvre tout seul à la session suivante ; en QGIS 3, il peut vous le redemander.
4. **OK** : le dépôt doit afficher **connecté**.

[![Détail du dépôt : nom, adresse et authentification](img/installer-depot.png)](img/installer-depot.png)

[![Configuration d'authentification de type Basic authentication](img/installer-authentification.png)](img/installer-authentification.png)

Si le dépôt refuse les identifiants ou reste muet, voir [Dépannage](depannage.md#le-depot-ne-s-affiche-pas-connecte).

## Installer le plugin

1. Onglet **Tout** (ou **Non installées**), recherche `Arché`.
2. **Archéolog'IA** → **Installer le plugin**. Le téléchargement est long ; la barre peut sembler figée, c'est normal.
3. Aucune autre extension n'est nécessaire : les indices de visualisation sont calculés par le plugin avec la bibliothèque Relief Visualization Toolbox, intégrée (ZRC SAZU et Université de Ljubljana, licence Apache 2.0).

Le plugin apparaît dans le menu **Extensions → Archéolog'IA** et dans la barre d'outils. Le même menu contient **Aide**, qui ouvre cette aide.

### Repli : installation depuis un fichier ZIP

Si le dépôt n'est pas utilisable sur votre poste :

1. Téléchargez `archeologia.<version>.zip` depuis l'adresse du dépôt, dans un navigateur, avec les mêmes identifiants.
2. **Extensions → Installer/Gérer les extensions… → Installer depuis un ZIP**, choisissez le fichier, **Installer l'extension**.

[![Installer depuis un ZIP](img/installer-zip.png)](img/installer-zip.png)

Une installation par ZIP ne reçoit pas les mises à jour automatiques : il faut recommencer à chaque version.

Le dossier des extensions, si vous devez y aller à la main : **Préférences → Profils utilisateurs → Ouvrir le dossier du profil actif**, puis `python\plugins`. C'est le bon dossier quelle que soit la version de QGIS.

## Réseau d'entreprise : le proxy

Si votre poste accède à Internet par un proxy (ministère, collectivité…), QGIS doit le connaître. Sans cela, l'ajout du dépôt, l'installation et le téléchargement des dalles IGN échouent, avec un message du type « délai dépassé vers data.geopf.fr ».

1. **Préférences → Options…**, onglet **Réseau**.
2. Cochez **Utiliser un proxy pour l'accès Internet**.
3. Type **HttpProxy**, hôte et port fournis par votre service informatique (les mêmes que dans votre navigateur), identifiants si le proxy en demande.
4. **OK**.

[![Préférences → Options → Réseau : proxy de type HttpProxy](img/installer-proxy.png)](img/installer-proxy.png)

Le plugin lit cette configuration pour télécharger les dalles. À défaut, il essaie aussi les variables d'environnement `HTTP_PROXY` et `HTTPS_PROXY`.

> Limite : l'authentification automatique Windows (NTLM ou Kerberos) n'est pas prise en charge. Si votre proxy l'exige, demandez à votre service informatique une exception réseau vers `data.geopf.fr` ou un proxy acceptant l'authentification basique.

## Vérifier l'installation

Rien à faire de particulier : à l'étape 4 de l'assistant, le panneau **Environnement** vérifie en tâche de fond les outils (PDAL, GDAL), QGIS Processing et le moteur intégré de calcul des indices, le moteur de détection, et vos dossiers d'entrée et de sortie. Un élément manquant est nommé en rouge, et le bouton **Lancer le traitement** est grisé, avec la raison à sa gauche. Voir [Étape 4 · Vérifications](etape-4-verifications.md#environnement).

## macOS et Linux

Le plugin a été conçu sous Windows ; sous macOS et Linux il est à l'essai. Cinq différences :

- **Les bibliothèques Python.** QGIS a son propre Python : ce qui est installé sur le système ne lui sert pas. Quand une bibliothèque manque (scipy, geopandas, opencv, onnxruntime…), le bandeau de l'étape 4 affiche la commande toute prête qui l'installe dans un dossier réservé au plugin, dans votre profil QGIS ; copiez-la dans un terminal, lancez-la, puis redémarrez QGIS. Ni le Python du système ni celui de QGIS ne sont modifiés.
- **PDAL** n'est pas une bibliothèque Python : il vient avec QGIS. Sans lui, seuls les points de départ « MNT existants » et « Indices existants » fonctionnent. Sous Ubuntu, le traitement des nuages de points demande un QGIS compilé avec PDAL : ajoutez d'abord le dépôt ubuntugis-unstable (https://trac.osgeo.org/ubuntugis/wiki/UbuntuGISRepository), puis installez la version LTR de QGIS selon le guide officiel (https://qgis.org/resources/installation-guide/) ; Ubuntu 24.04 est la dernière version pour laquelle ce QGIS existe tout compilé. L'installeur officiel de macOS inclut PDAL.
- **Sous Ubuntu**, une bibliothèque présente dans les paquets du système s'installe aussi par `apt`, par exemple `sudo apt install python3-geopandas` : le Python de QGIS est celui du système.
- **La détection.** Sous Linux, elle est faite par le moteur livré avec l'extension, comme sous Windows. Sous macOS, elle tourne dans le Python de QGIS, sur le processeur : elle demande onnxruntime et opencv, que la commande de l'étape 4 installe, et « Moteur de détection » indique alors « par le Python de QGIS » : c'est normal.
- **La carte graphique sous Linux** (cartes NVIDIA seulement) : le moteur de détection a besoin des bibliothèques CUDA 12 et cuDNN 9, qu'il n'embarque pas (environ 3 Go). Si elles ne sont pas déjà installées sur le système, posez-les dans le dossier de bibliothèques du plugin, le même que celui de la commande de l'étape 4 (`archeologia/bibliotheques` dans le profil QGIS) : `python3 -m pip install --target <dossier> nvidia-cudnn-cu12 nvidia-cublas-cu12 nvidia-cuda-runtime-cu12 nvidia-cuda-nvrtc-cu12 nvidia-cufft-cu12 nvidia-curand-cu12 nvidia-nvjitlink-cu12`. Aucun droit d'administrateur n'est demandé. Sans elles, la détection se fait sur le processeur et le journal le dit ; après les avoir installées, cliquez **Oublier** à l'étape 4 pour que la carte soit vérifiée de nouveau. Voir [Dépannage](depannage.md#la-carte-graphique-n-est-pas-utilisee).

### Installer sous Linux, pas à pas

Par rapport à Windows, trois gestes s'ajoutent, une fois par poste : un QGIS qui contient PDAL, les bibliothèques Python, et, si vous voulez la carte graphique, ses bibliothèques.

1. **Installez un QGIS avec PDAL.** Sous Ubuntu, ajoutez le dépôt ubuntugis-unstable puis installez la version LTR de QGIS, comme indiqué plus haut. Pour vérifier : dans QGIS, **Traitement → Boîte à outils**, cherchez `pdal` ; des outils doivent apparaître.
2. **Ajoutez le dépôt et installez le plugin**, comme sous Windows : [Ajouter le dépôt](#ajouter-le-depot), puis [Installer le plugin](#installer-le-plugin).
3. **Ouvrez l'assistant jusqu'à l'étape 4.** Si des bibliothèques Python manquent, un bandeau affiche la commande qui les installe. Copiez-la dans un terminal, lancez-la, puis redémarrez QGIS.
4. **Revenez à l'étape 4** : le panneau **Environnement** doit être au vert, et « Moteur de détection » doit montrer le chemin du moteur livré avec l'extension.
5. **Carte graphique NVIDIA (facultatif).** Dans un terminal, `nvidia-smi` doit afficher votre carte ; sinon, installez d'abord le pilote NVIDIA de votre distribution. Installez ensuite les bibliothèques CUDA 12 et cuDNN 9 avec la commande donnée plus haut, en remplaçant `<dossier>` par le dossier `archeologia/bibliotheques` du profil QGIS (**Préférences → Profils utilisateurs → Ouvrir le dossier du profil actif**).
6. **Lancez un premier traitement** avec « Détection sur la carte graphique » cochée à l'étape 4. Le journal dit si la carte a été retenue, avec les durées mesurées sur la première image, ou pourquoi elle a été écartée.

Sans le geste 5, tout fonctionne : la détection se fait sur le processeur. Une mise à jour du plugin ne demande de refaire aucun de ces gestes.

### Installer sous macOS, pas à pas

Par rapport à Windows, un seul geste s'ajoute, une fois par poste : installer les bibliothèques Python que le QGIS de macOS n'apporte pas.

Pourquoi ce geste, absent sous Windows :

- **scipy et matplotlib** servent au calcul des indices de visualisation. Le QGIS de Windows les fournit ; celui de macOS ne les contient pas.
- **onnxruntime et opencv** servent à la détection. Sous Windows et Linux, ils sont enfermés dans le moteur de détection livré avec l'extension. Il n'existe pas de moteur livré pour macOS : la détection tourne dans le Python de QGIS, qui doit donc les avoir lui-même. Ils ne sont demandés que si la détection est activée.

Le plugin ne peut pas les livrer tout faits : ces bibliothèques sont compilées, et diffèrent selon le processeur du Mac (Intel ou Apple) et la version de QGIS. La commande de l'étape 4 choisit celles qui conviennent à votre poste.

1. **Installez QGIS avec l'installeur officiel** de https://qgis.org : il contient PDAL, nécessaire pour partir d'un nuage de points. Pour vérifier : dans QGIS, **Traitement → Boîte à outils**, cherchez `pdal` ; des outils doivent apparaître.
2. **Ajoutez le dépôt et installez le plugin**, comme sous Windows : [Ajouter le dépôt](#ajouter-le-depot), puis [Installer le plugin](#installer-le-plugin).
3. **Ouvrez l'assistant jusqu'à l'étape 4.** Un bandeau affiche la commande qui installe les bibliothèques manquantes (scipy et matplotlib pour les indices ; onnxruntime et opencv pour la détection). Sélectionnez-la et copiez-la.
4. **Lancez la commande dans le Terminal** (dossier **Applications → Utilitaires**), attendez qu'elle se termine, puis quittez et rouvrez QGIS. Elle utilise le Python de QGIS et n'écrit que dans un dossier réservé au plugin, dans votre profil QGIS : aucun mot de passe d'administrateur n'est demandé.
5. **Revenez à l'étape 4** : le panneau **Environnement** doit être au vert. « Moteur de détection » indique « par le Python de QGIS » : c'est normal sous macOS.
6. **Lancez un premier traitement.** La détection se fait sur le processeur ; la case « Détection sur la carte graphique » est grisée.

Si le bandeau réapparaît après le redémarrage, relancez la commande qu'il affiche : elle ne nomme que ce qui manque encore. Une mise à jour du plugin ne demande pas de refaire ce geste.

## Mettre à jour

Avec le dépôt, rien à réinstaller : quand une version est publiée, le gestionnaire d'extensions affiche une pastille. **Extensions → Installer/Gérer les extensions… → Mises à jour → Tout mettre à jour**. Le chapitre [Nouveautés](nouveautes.md) de cette aide dit ce qui a changé.

Vos configurations enregistrées et vos réglages ne sont pas dans le dossier du plugin : ils sont conservés dans votre profil QGIS et survivent aux mises à jour.
