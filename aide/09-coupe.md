# La coupe du terrain

Le panneau **Coupe** montre ce que l'image d'un indice ne dit pas : le terrain en travers d'une structure, sa hauteur et sa forme. Il sert à valider les détections, à mesurer, à comparer et à documenter.

[![Le panneau Coupe : la coupe du terrain sous une dépression, deux marques et leur cote, les trois verdicts et le bouton Garder](img/coupe-detections.png)](img/coupe-detections.png)

## Ouvrir le panneau

Par son icône dans la barre d'outils, par le menu Extensions ▸ Archéolog'IA, ou par le bouton de fin de traitement. Il s'ancre sous la carte et montre aussitôt une détection.

- **La barre de titre** dit ce que vous regardez : l'objet, à la couleur de sa couche, sa fiabilité et ses mesures. **Aide** ouvre ce chapitre, les deux boutons suivants détachent le panneau et le ferment.
- **La liste** en haut à gauche choisit ce qu'on coupe : une couche de détections, une de vos couches, ou un trait tracé sur la carte.
- Un objet sélectionné sur la carte se montre dans le panneau. Quand rien n'est sélectionné, **Montrer la première coupe**, au milieu du dessin vide, en montre un.

En trois gestes : choisissez une structure dans la liste, regardez la coupe, cliquez **Oui**, **Peut-être** ou **Non**, puis **Suivante**. Tout le reste est facultatif.

## Lire une coupe

- **A et B.** La coupe se lit comme la carte : A, à gauche, est à l'ouest (au nord pour un trait nord-sud). Les deux lettres sont écrites sur la carte, aux bouts du trait de coupe. Pour un tracé (talus, fossé, chemin creux), A reste du même côté d'un bout à l'autre, même s'il tourne : les flancs A et B se comparent d'une coupe à l'autre.
- **La zone colorée** « détection » marque l'emprise de la détection.
- **Les tirets** sont la ligne de sol : le terrain tel qu'il serait sans la structure, ajusté de part et d'autre d'elle.
- **Retirer la pente**, cochée, montre les hauteurs par rapport à cette ligne plutôt que les altitudes : sur un versant, un relief de quelques décimètres redevient lisible.
- **La bande « sol »** donne le nombre de points sol par mètre carré, du plus clair au plus foncé. Un tronçon rouge surmonté d'un trait n'en a aucun : le terrain y est calculé entre les points voisins, pas mesuré.
- **Les hauteurs sont exagérées** par rapport aux distances ; le rapport est toujours écrit sous la coupe (« hauteurs × 5 »).
- **Le survol** donne la distance, l'altitude et l'écart au sol, et montre le point sur la carte.
- **La ligne tout en bas** ne porte que ce qui compte pour cet objet : une alerte précédée de ⚠ (relief en partie interpolé, trait en partie sans donnée), puis les faits (longueur sans point sol, nombre de points du nuage).

## Choisir où passe la coupe

- **Structure compacte** : son grand axe ou son petit axe.
- **Tracé** : « Au quart », « Au milieu » ou « Aux trois quarts ». La glissière **Le long du tracé**, sous la coupe, la déplace d'un bout à l'autre ; elle dit où la coupe passe (« à 34 m »).
- **Libre** : la direction et la longueur de votre choix. Ces deux réglages apparaissent sous la coupe et partent de celle que vous regardiez. Sur un tracé, la glissière déplace son centre.

Un tracé a deux lectures de plus :

- **Empilées** : toutes les coupes en travers, une tous les 5 m, chacune ramenée à sa ligne de sol et superposées. Le trait épais est leur médiane ; la ligne du bas donne le relief médian et ses valeurs extrêmes, chaque coupe étant prise à son point le plus fort. On y voit la forme du talus ou du fossé, et si elle est la même d'un bout à l'autre.
- **En long** : le terrain le long de l'axe, avec sa pente, ses ruptures et ses interruptions.

La carte montre toujours ce qui est coupé : le trait, le peigne des coupes empilées, ou l'axe.

## Donner un verdict

**Oui**, **Peut-être** et **Non** écrivent le champ `validation` de la détection, le même que le formulaire. Le verdict donné est coché et en gras ; un second clic l'efface (un double-clic, non). Un verdict changé ailleurs, dans la table ou par Ctrl+Z, se voit aussitôt sur ces boutons.

Trois compléments, tous facultatifs :

- **La raison d'un « non »** : aménagement moderne (chemin, fossé, terrassement ou bâti récent), végétation (chablis, souche, haie), artefact de l'image (bord de dalle, sol interpolé), relief naturel, autre. La choisir donne aussi le verdict « non ». Elle s'écrit dans `validation_raison`.
- **Autre nature** : c'est un vrai objet, mais pas celui que la couche annonce. La liste propose les structures du traitement et écrit le champ `corr_pred`. La détection compte alors comme fausse pour la structure détectée, même avec le verdict « oui ».
- **Une note** libre, écrite dans `validation_note` quand vous quittez la case ou passez à la suivante.

Le panneau n'écrit que ces champs. `validation_raison` et `validation_note` sont ajoutés à la couche la première fois que vous en remplissez un.

## Parcourir les détections

**Suivante** et **Précédente** parcourent les détections affichées par la légende, cadrent la carte sur chacune et rebouclent au bout de la couche. Le compteur dit où vous en êtes et combien ont déjà un verdict.

- **Passer les détections déjà validées** saute celles qui en ont un. S'il n'en reste qu'une sans verdict, « Suivante » y reste et le panneau le dit.
- **Passer à la suivante après le verdict** enchaîne d'elle-même, sauf si vous cliquez entre-temps « Précédente » ou effacez le verdict.

**Parcours ▾** règle l'ordre (celui de la couche, du plus douteux au plus sûr, du relief le plus fort au plus faible, de proche en proche sur la carte) et, sous **Ne parcourir que…**, le lot parcouru. Chaque lot dit combien de détections il compte ; un lot vide est grisé :

- **Votre verdict** : les « oui » ou les « non » à relire, les « peut-être » à revoir, celles avec une note. « Suivante » les passe toutes, même si « Passer les détections déjà validées » est cochée ; une détection dont vous changez le verdict sort du lot.
- **La détection** : les « douteux » ; celles sans relief net, dont le terrain ne dit ni bosse ni creux (fausses détections, ou structures très érodées) ; celles vues aussi comme une autre structure ; celles proches d'un élément connu (cours d'eau, bâtiment, site connu…).
- **La carte** : celles visibles sur la carte au moment où vous choisissez ce lot. Pour un autre secteur, déplacez la carte et choisissez-le à nouveau.

Le lot reste choisi quand vous changez de couche ; s'il y est vide, le dessin le dit et un bouton revient à toutes les détections.

## Raccourcis clavier

Le « ⓘ » à côté des verdicts rappelle ces touches.

| Touche | Geste |
|---|---|
| O, P, N | Oui, Peut-être, Non (une touche ne retire jamais un verdict) |
| M, V, A, R, X | Non, avec sa raison : aménagement moderne, végétation, artefact de l'image, relief naturel, autre |
| Suppr | Efface le verdict |
| Espace, Entrée | Détection suivante (dans un champ de nombre, Entrée valide le nombre ; pendant un choix sur la carte, elle le termine) |
| Maj+Espace, Maj+Entrée | Détection précédente |
| 1, 2, 3, L | Les coupes proposées, la coupe libre |

O, P, N et Entrée marchent aussi quand vous venez de cliquer sur la carte ou dans la vue 3D ; sur la carte, Espace reste le déplacement de QGIS.

## Mesurer une structure

Sous la coupe, un **bandeau** donne toujours la hauteur, la largeur à mi-hauteur et la pente des flancs, et dit à droite d'où elles viennent : du contour, ou de vos pieds. **Mesurer ▾** en ajoute une autre, écrite dans le bandeau et dessinée sur la coupe ; choisie à nouveau, elle s'en va. Elle reste demandée quand vous passez à l'objet suivant. Une mesure impossible dit pourquoi.

| Mesure | Ce qu'elle dit |
|---|---|
| Hauteur ou profondeur | L'écart le plus fort à la ligne de sol, avec sa marge (l'irrégularité du terrain autour). « Dans le bruit » : moins de 10 cm, ou de trois fois cette irrégularité |
| Largeur à mi-hauteur | La largeur à la moitié de la hauteur : peu sensible à la place des pieds |
| Pente des flancs | La pente moyenne de chaque côté, entre un dixième et neuf dixièmes de la hauteur : le plat d'un sommet ou d'un fond n'y compte pas. Un talus de moins de 2 m de large est un peu adouci par le terrain lui-même, qui n'a qu'un point tous les 50 cm |
| Volume | Au-dessus ou au-dessous du sol, sur toute la surface du contour (voir plus bas) |
| Profondeur entre les bords | L'écart à une droite tendue d'un pied à l'autre, comme un cordeau |
| Largeur au pied | La largeur là où la structure rejoint le sol, prise à un dixième de sa hauteur |
| Aire de la section | La terre au-dessus et au-dessous du sol, en m² : le volume par mètre de talus, de fossé ou de chemin |
| Bosse et creux | Le plus haut et le plus bas, et la distance entre eux : un talus et son fossé, une butte et le sien |
| Replat | La plus longue partie au moins deux fois moins pentue que le versant (3 m au moins, à 15 cm près d'une ligne droite), par exemple une plateforme de charbonnière. Demande un versant d'au moins 7 %. À éprouver sur vos propres validations avant de s'y fier |
| Dénivelé de la marche | La différence de niveau entre les terrains des deux côtés, lus sur 13 m et prolongés jusqu'au milieu (terrasse, rideau) ; elle bouge vite avec les pieds |
| Espacement des sillons | La distance d'un billon au suivant, si le relief se répète |

Le menu ne dit pas quelle mesure convient : une hauteur mesurée sur une plateforme dans un versant est un chiffre exact, mais pas la hauteur d'une butte. « Retirer la pente » cochée, un replat se dessine incliné, puisque c'est le versant qui est remis à plat.

**Déplacer les pieds.** Le contour détecté n'est pas toujours le pied de la structure. Sous la courbe, une flèche double porte sa largeur : tirez un bout jusqu'au vrai pied, la ligne de sol et toutes les mesures suivent. La zone colorée, elle, reste sur la détection. Pendant le geste, la même flèche se déplace en bleu sur la carte et sur la vue 3D. Vos pieds sont retenus pour cette coupe tant que le panneau est ouvert ; **↺ Revenir au contour**, qui paraît en haut à droite de la coupe, les remet aux bords de la détection.

**Que veut dire « ± » ?** « +0,42 m ± 0,05 » : le terrain autour de la structure s'écarte d'habitude de 5 cm de la ligne de sol. C'est l'irrégularité du terrain, à comparer à la hauteur, et non l'erreur commise sur elle.

**Deux hauteurs, deux noms.** Le titre donne le **relief de la surface**, mesuré sur toute la détection contre un plan ; le bandeau donne la hauteur **le long de cette coupe**. Elles diffèrent souvent. Quand l'une dit bosse et l'autre creux, le bandeau l'écrit : « signe contraire au relief de la surface ». C'est fréquent sur une plateforme taillée dans une pente.

**Le volume.** Pour une structure compacte, c'est le volume entre le terrain et le plan de sol ajusté autour d'elle, avec sa marge : « Volume ≈ 96 m³ au-dessus du sol (± 12) ». Quand le relief ne sort pas de l'irrégularité du terrain voisin, le panneau l'écrit au lieu d'un chiffre. Quand la terre manque d'un côté et s'ajoute de l'autre (une plateforme taillée dans la pente), les deux volumes sont donnés. S'il manque du terrain dans le contour, le panneau dit quelle part ; au-delà d'un cinquième, il ne donne plus de volume. Un bourrelet de labour au pied d'un tertre fausse le plan : lisez ce volume comme un ordre de grandeur. Pieds déplacés, il prend le contour mis à leur échelle.

**Comparer au terrain voisin** (en bas du menu, structures compactes) refait la même mesure sur huit emplacements autour, là où rien n'est détecté, et les montre en barres et sur un plan. Survolez une barre pour allumer son emplacement. Si le terrain vide donne presque autant, la mesure ne prouve rien.

## Poser des marques

Un clic sur la coupe pose une marque sur le point le plus proche, avec son numéro et sa valeur : l'altitude, ou la hauteur au-dessus de la ligne de sol quand « Retirer la pente » est cochée. Entre deux marques voisines, le dessin donne la distance et la différence : « 15,0 m · Δz +0,42 m » sur les altitudes, « Δh » sur les hauteurs. La ligne du bas détaille chaque marque et la pente entre deux voisines, calculée sur les altitudes.

Six marques au plus ; un clic sur une marque la retire, **✕ Effacer les marques** les retire toutes. Elles s'effacent avec une autre coupe ou une autre détection. **Affichage ▾ › Marques 1, 2, 3 sur la carte et en 3D** les y reporte.

## Tracer une coupe sur la carte

**Tracer une coupe** prend la main sur la carte : cliquez les points du trait, puis clic droit (ou Entrée) pour terminer ; Retour arrière retire le dernier point, Échap abandonne. Deux points donnent une coupe droite ; davantage, une coupe le long d'un trait brisé, dont chaque point porte sa lettre (A, B, C…).

- **Mesurer la structure traversée.** Un trait n'a pas d'emprise : choisissez une mesure dans **Mesurer ▾**, le dessin vous demande de cliquer un pied de la structure, puis l'autre (deux marques déjà posées servent aussitôt de limites). Au-delà de ces deux points, le terrain est pris pour le sol naturel. Laissez du terrain de chaque côté : trop près du bout du trait, il n'y a plus de sol à ajuster. Choisir la mesure une seconde fois y renonce ; **Oublier les limites de la structure** les retire.
- **Sans ces limites**, « Retirer la pente » retire la pente d'ensemble du trait. Une structure qui en occupe une bonne part tire cette pente vers elle, et son relief est sous-estimé.
- **Supprimer** retire le trait de la carte et vide le dessin, prêt pour un autre. Les coupes que vous comparez et celles gardées dans le projet restent.

## Couper vos propres couches

Toute couche de polygones, de lignes ou de points du projet figure dans la liste, sous les détections : sites connus, relevés de terrain, polygones dessinés. Son premier objet se montre aussitôt, « Suivante » parcourt les autres. Le panneau les mesure comme une détection, mais **n'écrit rien dans vos couches** : les boutons de verdict disparaissent.

- **Points et lignes** : un point devient un disque, une ligne un ruban, dont le rayon et la largeur se règlent dans **Affichage ▾ › Couches de points et de lignes**. Une ligne, ou un polygone au moins cinq fois plus long que large, se coupe en travers comme un talus.
- **Le nom de l'objet**, en tête des mesures, est le nom d'affichage de la couche dans QGIS (Propriétés de la couche ▸ Affichage) ; sans lui, seul le numéro est donné.
- **Une couche de plus de vingt mille objets** ne se parcourt pas par « Suivante » : sélectionnez sur la carte, ou commencez par **Montrer la première coupe**.

**Le terrain lu.** Une détection se lit toujours sur le terrain de son traitement. Pour vos objets et vos traits, c'est le traitement le plus récent du projet qui les couvre ; s'il n'en couvre qu'une partie, la ligne du bas le dit. **Affichage ▾ › Modèle de terrain** permet d'en imposer un autre : un traitement précis, ou une couche d'altitude du projet à une seule bande et en mètres. Une couche dont l'unité n'est pas un vrai mètre (degrés, pieds, Web Mercator) y paraît grisée, avec la raison : ses mesures seraient fausses. Avec une couche d'altitude, il n'y a ni bande « sol », ni nuage, ni vue 3D.

## Comparer plusieurs coupes

**+ Comparer** ajoute la coupe affichée à la comparaison ; montrez-en une autre et ajoutez-la de même, six au plus, de toutes sortes. Chaque coupe garde son numéro et sa couleur sur la courbe, sur la carte et dans les fichiers. Une barre apparaît sous le dessin, avec une étiquette par coupe : un clic la masque ou la montre, sa croix la retire, **Tout retirer** vide la comparaison.

[![Trois charbonnières comparées : une courbe par coupe, la troisième affichée et mesurée dans le bandeau, une étiquette par coupe](img/coupe-comparaison.png)](img/coupe-comparaison.png)

La flèche du bouton évite de chercher les objets un par un :

- **Choisir les objets sur la carte** (ou **Sur la carte** dans la barre) : survolez un objet, ses coupes apparaissent, celle que prendrait le clic en jaune. Cliquez l'objet pour sa coupe habituelle, ou le trait d'une autre pour prendre celle-là ; recliquez pour retirer. Glisser déplace la carte. **Terminer**, clic droit, Entrée ou Échap finit le choix. D'ici là, la coupe que vous venez de prendre suit les réglages du panneau : cliquez **Libre** et changez sa direction, elle garde son numéro.
- **Ajouter les objets sélectionnés** dans la couche affichée.
- **Ajouter toutes les coupes de l'objet affiché**.
- La coupe habituelle de chaque objet : son grand axe, son petit axe, ou toutes.
- **Forme habituelle des « oui »** (profil type) : dessine derrière la coupe, en tirets-points, la médiane des coupes que vous avez validées « oui » dans la couche ; il en faut cinq au moins.

La barre règle la lecture :

- **Alignées** dit ce qui est mis en face : le milieu de la **structure**, le **point A**, ou le **sommet ou fond**.
- **Superposées** dessine les coupes l'une sur l'autre ; **Côte à côte** donne un cadre à chacune, aux mêmes échelles. Seules les coupes comparées y sont ; les mesures se dessinent en « Superposées ».
- **Tableau** donne les mesures de **toutes** les coupes, à lire ou à copier dans un tableur ; il suit la comparaison tant qu'il est ouvert. Un double-clic sur une ligne montre sa coupe, telle que vous l'aviez ajoutée. Une hauteur en gris ne sort pas de l'irrégularité du terrain.

« Retirer la pente » et « Nuage » valent pour toutes les coupes : pente retirée, on compare des formes ; sinon, des altitudes. Le **bandeau**, lui, mesure la seule coupe affichée : une pastille porte son numéro et sa couleur. Une coupe trop courte pour avoir une ligne de sol perd à la place sa pente d'ensemble, et la ligne du bas donne la longueur qu'il lui faudrait.

## Régler l'affichage

**Affichage ▾** règle le dessin et le terrain qu'il lit :

- **Exagération des hauteurs** : ajustées au dessin, sans exagération, ou de deux à vingt fois.
- **Trait de coupe sur la carte** : à décocher quand il gêne la lecture.
- **Carte sous la coupe** : une bande de la carte le long du trait, alignée sur la coupe, large de 5 m ou de la bande choisie ci-dessous. En travers du trait l'image est resserrée ou étirée : une forme ronde peut y paraître aplatie, mais chaque tache reste à sa place sous la courbe.
- **Largeur moyennée autour du trait** (coupe en bande) : le terrain est moyenné sur 2, 5 ou 10 m, autant d'un côté du trait que de l'autre, et un voile montre le plus bas et le plus haut. Un relief de quelques décimètres ressort du bruit.
- **Points du nuage : distance au trait** : jusqu'où les points sont pris de part et d'autre.

La liste **Nuage** pose sur la coupe les points du LiDAR proches du trait : ceux du sol, ou toutes les classes ; la ligne du bas donne alors la hauteur de la végétation. Elle demande que les dalles du nuage soient encore dans le dossier technique.

## Garder et exporter

**Garder ▾**, en haut à droite, ou un clic droit sur la coupe :

- **Dans le projet** : le trait, ses marques et toutes ses mesures, dans la couche « Coupes gardées » (dossier `livrable/mesures/` du traitement, ou couche temporaire sans traitement).
- **En image** : PNG, ou SVG et PDF vectoriels, qui se retouchent et s'impriment sans perte ; ou une copie à coller ailleurs. Une ligne en tête dit de quoi il s'agit, deux barres d'échelle donnent les distances et les hauteurs.
- **En tableau** : un CSV qui s'ouvre tel quel dans un tableur, une ligne par point (distance, position, altitude, ligne de sol, écart au sol, points sol).
- **En dessin** : un DXF, terrain, ligne de sol et limites de l'emprise sur trois calques. Il reprend l'exagération et la pente retirée ; un calque NOTE le dit. Pour un dessin à l'échelle vraie, choisissez « Sans exagération » et décochez « Retirer la pente ».
- **En planche PDF** : une page par structure, avec un extrait de carte, la coupe que vous avez réglée et celles proposées, chacune avec ses mesures, le verdict et la note. **Planche de cette structure** écrit celle affichée ; **Planches de toutes les validées « oui »**, une page par détection, deux cents au plus.

Pendant une comparaison, s'y ajoutent :

- **L'image** porte la légende de chaque courbe et dit laquelle est la coupe affichée, celle des mesures dessinées et de la zone colorée.
- **Le classeur Excel** a une feuille de mesures et une feuille de valeurs, à deux colonnes par coupe : écart au sol et altitude (pour un trait sans limites, l'écart à sa pente d'ensemble). **Le CSV** n'a que les valeurs, **la couche** GeoPackage a les traits et leurs mesures.
- **Planche de la comparaison** : la carte et les traits, la légende, les mesures, les courbes superposées puis côte à côte.

Une coupe masquée n'est dans aucun fichier : la ligne du bas le rappelle.

## Voir le relief en 3D

**Voir le relief en 3D** ouvre une vue 3D de QGIS autour de ce que montre la coupe, sur le même modèle de terrain ; elle suit ensuite le panneau, et le même bouton, devenu **Recadrer la vue 3D**, la recentre. Une rangée de réglages apparaît : l'exagération des hauteurs, ce qui est posé sur le relief (couches affichées, relief ombré et direction de son soleil, qualité du sol, ou l'une des images calculées), les contours des détections.

Glisser tourne autour de l'objet, la molette approche, le clic droit glissé déplace ; les boutons ↺ ↻ ▲ ▼ − + et « Dessus » font de même (touches ← → ↑ ↓ − + et 0). Décochez « Souris : tourner autour de la détection » pour retrouver les commandes de QGIS. Le terrain de votre projet n'est pas modifié.

La vue demande que le modèle de terrain soit dans le projet ; sans lui, le bouton est grisé et son infobulle le dit. Un traitement sans modèle de terrain n'a pas de coupe, mais les verdicts et le parcours restent.
