---
paths:
  - "dev/**"
  - "aide/**"
  - "src/ui/**"
---

# Rendu hors écran d'une fenêtre

Déplacé tel quel de `CLAUDE.md` (2026-12-22) : chargé seulement quand un fichier concerné est ouvert.

**Vérifier une fenêtre sans QGIS de bureau.** `dev/rendu_hors_ecran.py` (à lancer avec le Python de QGIS : `C:/OSGeo4W/bin/python-qgis.bat dev/rendu_hors_ecran.py <commande>`) monte un `QgsApplication` en `QT_QPA_PLATFORM=offscreen`, applique le thème QSS et rend l'assistant, le manuel ou les fiches en PNG. Ce qu'il faut savoir : l'écran virtuel fait 800×600, donc `resize()` après `show()` ; `QT_SCALE_FACTOR=2` **avant** la création de l'application donne des captures en double résolution ; le `.bat` avale stdout, écrire les contrôles dans un fichier ; la faute de segmentation à la sortie (`exitQgis`) est bénigne ; le préflight de l'étape 4 n'est vert hors QGIS que si Processing et le fournisseur de rvt-qgis sont chargés : `captures` le fait (`_processing_hors_ecran`) et remplace le dossier personnel dans les détails ; `captures` rend aussi l'onglet « Catalogue des flux » (`fonds-de-carte.png`, `objets-cliquables.png`, `fiche-fond.png`) : l'onglet et son chapitre du manuel sont montrés à tous depuis le 2026-11-18 (`VISUALISATION_TAB_ENABLED` vrai dans `app/services/visu_catalogue.py`, confirmé par l'utilisateur le 2026-12-07), avec la seule page « Fonds de carte » ; la page « Relief par zone » n'apparaît que sur un poste où `demo_catalogue/` ou `local_catalogue/` est installé (`relief_par_zone_installe` ; aucun n'est dans le ZIP) et le manuel ne la décrit pas. C'est ce qui a permis de vérifier le manuel (défilement, liens, largeur des images à 100 % et 150 %) et le profil des scores sans mobiliser l'utilisateur.
