# Étape 5 · Traitement

**Lancer le traitement**, à l'[étape 4](etape-4-verifications.md), ouvre cette étape. Elle est consultable avant même le lancement et montre alors ce qui a été choisi : la ligne du haut résume le point de départ, les produits et les modèles, et la frise annonce les phases du point de départ, Téléchargement, Visualisation du relief, Structures, Finalisation.

## Pendant le traitement

- la **frise** porte l'état : la phase en cours est encadrée, avec son compteur mesuré (dalles, images) et son chronomètre ; le fil qui la suit se remplit à proportion de ce compteur, et passe au vert quand la phase est faite. Le chronomètre total est à droite de la ligne du haut, avec le bouton **Annuler** à côté. Pendant la détection, une ligne sous la frise donne l'image en cours (« Image 31/43 · fenêtre d'analyse 10/16 ») ;
- le **journal** : un message par événement, dans le vocabulaire de cette aide. Les pastilles **⚠** et **✗** comptent les avertissements et les erreurs et filtrent l'affichage ; **Copier** et **Effacer** agissent sur le texte affiché. À la fin d'un traitement sans avertissement ni erreur, le journal se replie en une ligne (nombre de lignes, dernière phrase) pour laisser la place au bilan : **▸ Afficher** le rouvre, **▾ Masquer** le replie. S'il y a un avertissement ou une erreur, il reste ouvert.

Rien n'est estimé : une phase sans compteur montre son chronomètre, pas un pourcentage.

[![La vue d'exécution pendant une détection : la frise porte l'état, le journal raconte](img/run-journal.png)](img/run-journal.png)

Pendant le traitement, les étapes 1 à 4 restent consultables mais en lecture seule, signalé par une pastille dans l'en-tête. Le bouton **réduire** de la barre de titre masque la fenêtre sans rien arrêter : le traitement continue. Une barrette « Archéolog'IA » reste posée en haut à droite de QGIS et donne l'état, « Traitement en cours » suivi du temps écoulé ; un clic sur elle, ou sur l'icône du plugin, rouvre la fenêtre à la même taille et à la même place. **Annuler** arrête au prochain point de contrôle, en quelques secondes (le journal dit « Annulation demandée… patientez quelques secondes »), y compris pendant un téléchargement qui n'avance plus ; ce qui est déjà écrit est gardé.

### Lire le journal

- **▶ Démarrage**, puis les vérifications préalables.
- **Téléchargement** : les dalles identifiées, puis chaque dalle téléchargée, ou « déjà présente (vérifiée) » si un lancement précédent l'a laissée sur le disque après l'avoir lue en entier : elle n'est alors pas relue.
- **Fusion des dalles avec leurs voisines** : la marge est constituée.
- **Visualisation du relief** : une ligne par dalle, puis par modèle de terrain.
- **Détection** : une ligne par modèle, nommé comme à l'étape 3, juste dessous l'appareil qui détecte quand la carte graphique est demandée (« ⚡ détection sur la carte graphique … », ou un ⚠ qui dit pourquoi le processeur est employé), puis une seule ligne d'image qui se met à jour sur place : « Image 9/9 : … (16 fenêtres d'analyse) », les fenêtres étant les morceaux que le modèle découpe dans l'image et analyse un à un ; à la fin de chaque modèle, le nombre d'images et la durée mesurée ; à la fin de la détection, le nombre de détections gardées dans les couches, après dédoublonnage entre dalles, seuil et aire minimale. Sans structure cochée, en point de départ Indices de visualisation existants, une seule ligne « Publication des indices ».
- **Assemblage** : mosaïques, GeoPackages, puis le projet QGIS, écrit dans `livrable/projet.qgs` ; le nombre de couches ajoutées ne s'affiche qu'au clic sur **Ajouter au projet QGIS courant**.

Un **⚠** signale quelque chose qui n'arrête pas le traitement mais mérite d'être lu : un raster trop petit pour le rayon d'un indice, une dalle écartée. Un **✗** est une erreur ; si le traitement s'interrompt, le message en donne la cause et nomme le journal complet (`technique/journaux/pipeline_log_<date>.txt`), qui porte le détail technique ; les lignes dites avant son ouverture (avertissements de la configuration, lancement) y sont reportées. Quand ce manuel a une rubrique pour le message, la ligne se termine par « voir Aide › Dépannage › … » : un clic l'ouvre directement.

## À la fin

La ligne du haut devient la synthèse : « Terminé en 32min 15s · aucun avertissement », en vert ; en gris pour une annulation, en rouge pour un échec avec le nombre d'avertissements et d'erreurs. Quand le moteur de détection s'arrête en cours de route, la ligne dit en rouge « ✗ Détection impossible » avec sa cause : les images sont calculés, mais pas les détections du modèle en cause (quand deux modèles sont comparés, l'autre a détecté normalement et la ligne nomme celui qui a échoué) ; le rapport et la trace du traitement le disent aussi. Voir [La détection est impossible](depannage.md#la-detection-est-impossible). Chaque phase de la frise garde sa durée mesurée.

Sous la frise, le cadre **Par où commencer** est un tableau, une rangée par structure : sa pastille de couleur et son nom, une barre, puis une colonne de chiffres par niveau (très probable, probable, possible, douteux), la colonne **écartées** (contexte moderne ou sous l'aire minimale) et le total. La barre montre la **répartition** par niveau, du plus sûr au plus douteux, dans la couleur de la couche : elle occupe toute sa largeur quelle que soit la taille de la structure, et le volume se lit dans la colonne « total ». C'est la réponse à « par où commencer ? » : les **très probables** d'abord. Le même bilan est dans le journal, dans le rapport et dans la trace du traitement.

Une détection écartée, par le contexte moderne ou par l'aire minimale, sort de son niveau : la colonne **écartées** la compte à part et un segment gris termine la barre ; un tiret marque les structures qui n'en ont pas. Sous le tableau, une ligne dit ce que le croisement a fait (« 67 détections grisées, 148 avec une information · données de l'IGN lues le 12/11/2026 ») ou pourquoi il n'a pas pu se faire, par exemple sans connexion à internet.

[![La fin d'un traitement : la synthèse en vert, chaque phase avec sa durée, le cadre « Par où commencer » et ses boutons](img/run-fin.png)](img/run-fin.png)

Les couches **ne sont pas chargées dans QGIS automatiquement**. **Ajouter au projet QGIS courant** charge les mosaïques et les couches de détections, stylées, dans votre projet ouvert, une seule fois, sous un groupe au nom de l'analyse suivi de la date et de l'heure du traitement (voir [Le projet de validation](resultats.md#le-projet-de-validation)). Le projet `livrable/projet.qgs` est écrit dans tous les cas : il s'ouvre comme tout projet QGIS, depuis le menu Projet ou par « Ouvrir le dossier », plus tard ou sur un autre poste.

À côté, **Ajouter le contexte moderne** ajoute au projet, dans le groupe **Contexte moderne** de l'analyse (sous les structures et au-dessus des indices, pour rester visible sur le relief), les données qui ont servi à griser ou informer les détections : bâtiments, surfaces en eau, cours d'eau, zones d'habitation et ronds-points, et, quand le traitement a des structures linéaires, routes et chemins, voies ferrées, talus relevés par l'IGN, haies et canalisations, et le patrimoine connu (monuments historiques, archéologie des plans d'urbanisme, zones de présomption régionales) : celles que nomme l'attribut `contexte_source`. Elles sont lues dans le dossier du traitement (`livrable/contexte/contexte_moderne.gpkg`), où le croisement les a enregistrées : l'ajout est immédiat, ne demande pas de connexion à internet, et montre les objets tels qu'ils étaient le jour du traitement. Seules les données qui ont au moins un objet près des détections y figurent. Elles ne se dessinent qu'à partir du 1:25 000 : zoomez sur une détection pour les voir. Un second clic n'ajoute rien deux fois. Les autres données du contexte moderne (réseaux, risques) s'ajoutent depuis le Catalogue des flux.

Quand ce fichier n'existe pas (traitement sans structure à détecter, sans détection, ou fait avec une version antérieure), le bouton reste disponible et lit les données en direct : elles arrivent alors rangées par famille (routes et transports, bâti et constructions, hydrographie, végétation, relief recensé par l'IGN, énergie et réseaux, parcellaire et toponymie, compléments de l'IGN, Géorisques (BRGM), patrimoine), les plus utiles cochées, et seules celles qui ont au moins un objet dans la zone du traitement sont ajoutées ; le journal nomme les autres.

Un **rapport** du traitement (`rapport.html`) est écrit dans `livrable/` et s'ouvre dans le navigateur avec le bouton **Rapport** du même cadre. Son titre est le nom de l'analyse choisi à l'[étape 1](etape-1-source.md#nom-de-l-analyse) ; on y trouve une mise en garde d'usage, le point de départ, la surface couverte, le nombre de dalles et le système de coordonnées des couches, les images avec leurs réglages en mots, chaque modèle sous son nom avec le seuil appliqué (un par classe quand le modèle en fixe un pour chacune, les linéaires par exemple),
 le nombre d'images analysées et la durée mesurée, le bilan de fiabilité en barres dans les couleurs des couches comme dans QGIS, avec les mêmes libellés qu'à l'écran, ce que garantit chaque niveau et la densité de détections au km², les durées par étape, les avertissements du journal avec leur renvoi au manuel, les sources des données et des outils, et une vignette de la zone ; quand les sites traités sont dispersés (moins d'un quart de l'emprise couverte), la vignette est une planche des fenêtres les plus grandes, côte à côte, sans leur position relative. La surface couverte est celle des emprises réunies : deux fenêtres qui se recouvrent ne comptent qu'une fois. Il ne situe pas la zone : aucun nom de dalle, aucune coordonnée, aucun chemin de votre poste, et les avertissements sont débarrassés de leurs chemins ; seul son titre, le nom de l'analyse, dit ce que vous y avez écrit. Il se lit hors ligne et s'imprime : c'est le document à joindre au dossier de prospection.

**Ouvrir le dossier** et **Rapport**, à droite du même cadre, ouvrent le dossier de sortie dans l'explorateur de fichiers et le rapport dans le navigateur. Sur la ligne du journal, **Journal complet (fichier)** ouvre le journal détaillé.

Le journal reste là : revenir sur une autre étape puis sur l'étape 5 le retrouve tel quel, jusqu'au lancement suivant. **Lancer le traitement**, en bas de l'étape 4 comme de celle-ci, relance avec les réglages en cours ; depuis les étapes 1 à 3, après un premier traitement, **Relancer maintenant** dans la barre du bas fait de même sans repasser par l'étape 4, et y ramène si un point reste à corriger.

Ce que contient le dossier et comment lire les couches : [Vos résultats dans QGIS](resultats.md).

## Relancer dans le même dossier

Vous pouvez relancer un traitement dans un dossier de sortie déjà utilisé, par exemple pour ajouter un produit ou une structure :

- un produit déjà calculé avec les mêmes réglages n'est pas recalculé ;
- un produit relancé avec d'autres réglages va dans un dossier distinct, dont le nom porte les réglages ;
- une détection relancée avec un autre modèle, un autre seuil ou après une mise à jour du moteur de détection est refaite ; à réglages identiques, les images déjà analysées ne le sont pas de nouveau ;
- les mosaïques sont régénérées. Les couches de ce dossier déjà ouvertes dans QGIS **restent dans le projet** : elles sont mises en attente le temps du calcul (QGIS les marque indisponibles, sans quoi leurs fichiers seraient verrouillés), puis rebranchées à la fin, à leur place et avec leur style, sur les fichiers à jour. Vos autres couches ne sont pas touchées ;
- une structure relancée repart de zéro : son GeoPackage est remplacé, verdicts compris, voir [Valider les détections](resultats.md#valider-les-detections) ; les structures qui ne font pas partie de la relance gardent le leur ;
- une exception : « Cratères » et « Regroupement de cratères » partagent les mêmes cratères. Relancer l'un sans l'autre retire le dossier de celui qui n'est plus coché, pour que les cratères n'apparaissent pas deux fois ; le journal complet le dit ;
- un dossier calculé par une version précédente du plugin, ou des réglages de fusion ou de MNT changés depuis, refont une fois la fusion, le MNT et les indices : le journal le dit par « ⚠️ Méthode de calcul mise à jour » ou « ⚠️ Paramètres de traitement modifiés », voir [Méthode de calcul mise à jour](depannage.md#methode-de-calcul-mise-a-jour).

Les sorties intermédiaires ne sont jamais supprimées par le plugin : vous pouvez les effacer vous-même une fois satisfait, voir [Faire de la place](resultats.md#faire-de-la-place).

Un dossier de sortie écrit par une version précédente du plugin est réorganisé en `livrable/` et `technique/` au lancement, après votre accord : voir [Vos résultats dans QGIS](resultats.md).
