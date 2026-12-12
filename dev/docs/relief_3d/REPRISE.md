# Reprise — branche `feat/relief-3d`

Note de passage d'un poste à l'autre (2026-12-12). **À supprimer avant la fusion dans `dev`**, avec ce dossier.

## Où on en est

Branche `feat/relief-3d`, partie de `dev`, poussée, **sans PR, sans changement de version**. Neuf commits :

1. projet livré prêt pour la coupe et la 3D (MNT déclaré comme relief, terrain du seul projet livré) ;
2. courbes de niveau à la volée, décochées, au-dessus des indices ;
3. et 4. mesure du relief de chaque détection (relief, forme, diamètre ou largeur, sol mesuré), écrite à la finalisation ;
5. panneau « Coupe des détections » (coupe, ligne de sol, pente retirée, bande de densité, verdicts, navigation) ;
6. et 7. deux correctifs (couche sans détection affichée ; vue 3D dans un projet sans système de coordonnées) ;
8. vue 3D pilotée depuis le panneau (une seule vue qui suit la détection, exagération, habillage, soleil, détections, trait de coupe reporté), coupe libre, nuage par classes.

Derniers contrôles : `python run_tests.py -q` → 3632 passed, 29 skipped ; `ruff check src/ dev/` → All checks passed ; `dev/rendu_hors_ecran.py coupe --dossier <dossier de sortie>` → OK sous QGIS 3.44 et 4.0.3.

## Reprendre sur un autre poste

```bash
git fetch origin
git worktree add C:/projets/Archeologia/worktrees/relief-3d feat/relief-3d   # hors du dossier plugins/
git config core.hooksPath .githooks
```

Pour tester dans QGIS : dans le dossier du plugin que QGIS charge, `git switch --detach origin/feat/relief-3d`, recharger l'extension ; retour par `git switch dev`.

Ce qui **ne suit pas** par git et reste sur l'ancien poste : les modèles, la grille IGN et le binaire de détection (gitignorés), l'étude et la contre-étude, les sept échantillons de test, la mémoire de l'assistant. Un échantillon se refait à partir de n'importe quel dossier de sortie **copié** :

```bash
C:/OSGeo4W/bin/python-qgis.bat dev/relief_detections.py <copie du dossier de sortie> --projet
```

À lancer avec **QGIS 3** : un `projet.qgs` écrit par QGIS 4 s'ouvre dans QGIS 3.44 sans système de coordonnées de projet (constaté le 2026-12-12 ; vaut aussi pour un vrai livrable produit sous QGIS 4, non traité ici).

## Ce qui reste à faire

- **Voir la vue 3D tourner.** Il n'y a pas d'affichage 3D hors écran : seul le câblage du dernier commit est prouvé (une doublure de la vue). Vu une fois en séance, avant ce commit : la vue s'ouvre, relief et indice drapé, détection au centre. Jamais vus : la vue qui suit « Suivante », le curseur d'exagération, le relief ombré et son soleil, le trait de coupe sur le relief. Points d'incertitude, dans l'ordre :
  - les couches gardées hors du projet (relief ombré, trait de coupe) sont-elles bien dessinées par la vue ?
  - le report du point survolé fait-il clignoter le relief ? Si oui, le retirer (`CoupePanel._survol`, `_minuteur_3d`) ;
  - la détection sélectionnée est remplie en jaune par la sélection de QGIS : essayer `Qgs3DMapSettings.setSelectionColor` avec la couleur de la couche, peu opaque ;
  - comportement sous QGIS 4 (rien n'y a été vu en 3D).
- **Recettes en séance** : `tests/TESTS_MANUELS_QGIS.md` § 102 à § 106.
- **Manuel** : la mise à jour pour le panneau Coupe et la vue 3D a été suspendue à la demande de l'utilisateur. Le texte préparé pour le panneau est dans `manuel_en_attente.patch` (à appliquer par `git apply`, image `coupe-panneau.png` à placer dans `aide/img/`) ; il ne décrit ni la coupe libre, ni le nuage par classes, ni la barre 3D, écrits après. Les chapitres « Coupes et relief » et « Le relief d'une détection » sont déjà dans la branche.
- **Jamais tourné** : la mesure du relief dans un vrai traitement lancé par le plugin (prouvée par tests et par `dev/relief_detections.py` sur des dossiers existants) ; QGIS 3.34 à 3.42.
- **Écarts à la démonstration de l'étude** : pas de clic sur le relief pour y centrer la coupe (la coupe libre se règle par direction et longueur, centrée sur la détection) ; pas de nuage de points dans la vue 3D (il se lit sur la coupe) ; pas de scène 3D dans le rapport (écartée par la contre-étude).
- **Avant la PR** : supprimer ce dossier `dev/docs/relief_3d/`, proposer le changement de version (nouvelle fonctionnalité : mineure), compléter le manuel si l'utilisateur lève la suspension.

## Repères dans le code

| Sujet | Fichier |
|---|---|
| Mesure du relief (pur) | `src/app/services/relief_detections.py` |
| Coupe : profil, ligne de sol, densité, coupe libre, classes du nuage (pur) | `src/app/services/coupe.py` |
| Vue 3D : disponibilité, habillages, bornes (pur) | `src/app/services/vue_3d.py` |
| Panneau (dessin, verdicts, navigation, barre 3D) | `src/ui/coupe_dock.py` |
| Contrôleur de la vue 3D | `src/ui/vue_3d.py` |
| Élévation, courbes, terrain du projet livré | `src/ui/layer_loader.py`, `src/ui/qgs_writer.py` |
| Règles à ne pas défaire | `docs/contrats.md` § Mesures de relief, § Panneau « Coupe des détections » |
| Contrôles hors écran | `dev/rendu_hors_ecran.py coupe`, `dev/controle_livrable.py --reecrire`, `dev/relief_detections.py` |
