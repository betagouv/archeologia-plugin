"""Ce que le panneau « Coupe » écrit hors des détections (2026-12-19) : les coupes gardées et les structures
ajoutées par l'archéologue.

Un fichier à part sous ``livrable/`` du traitement (``mesures/`` et ``ajouts/``) : une relance ne réécrit que
``detections/``, et les comptes de détections restent ceux du modèle. Sans traitement (terrain = une couche
d'altitude quelconque), une couche temporaire du projet, que l'utilisateur enregistre s'il veut la garder.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Mapping, Optional, Sequence, Tuple

from ..app.services import coupe_sources as cs

logger = logging.getLogger("archeologia_pipeline")

GROUPE = "Mesures et ajouts"


def _champ(nom: str, sorte: str):
    from qgis.core import QgsField

    try:                                            # QGIS 3.38 et suivants, QGIS 4
        from qgis.PyQt.QtCore import QMetaType

        return QgsField(nom, QMetaType.Type.QString if sorte == "texte" else QMetaType.Type.Double)
    except (TypeError, AttributeError, ImportError):    # QGIS 3.34
        from qgis.PyQt.QtCore import QVariant

        return QgsField(nom, QVariant.Type.String if sorte == "texte" else QVariant.Type.Double)


def _meme_fichier(source: str, chemin: Path, table: str) -> bool:
    fichier, _sep, reste = str(source).partition("|")
    try:
        return Path(fichier).resolve() == chemin.resolve() and (f"layername={table}" in reste or not reste)
    except OSError:
        return False


def couche(projet, chemin: Optional[Path], table: str, nom: str, champs: Sequence[Tuple[str, str]], geometrie: str, crs):
    """La couche où écrire, déjà dans le projet ou ajoutée à lui (groupe « Mesures et ajouts ») : le GeoPackage
    ``chemin`` (créé s'il manque), ou une couche temporaire quand ``chemin`` est ``None``. ``geometrie`` :
    « LineString » ou « Polygon ». ``None`` si elle ne peut pas être créée."""
    from qgis.core import QgsVectorFileWriter, QgsVectorLayer

    for existante in projet.mapLayers().values():
        if not isinstance(existante, QgsVectorLayer):
            continue
        if chemin is not None and _meme_fichier(existante.source(), chemin, table):
            return existante
        if chemin is None and existante.providerType() == "memory" and existante.name() == nom \
                and existante.crs() == crs:
            return existante
    code = crs.authid() or crs.toWkt()
    modele = QgsVectorLayer(f"{geometrie}?crs={code}", nom if chemin is None else table, "memory")
    modele.dataProvider().addAttributes([_champ(n, s) for n, s in champs])
    modele.updateFields()
    if chemin is None:
        nouvelle = modele
    else:
        if not chemin.is_file():
            try:
                chemin.parent.mkdir(parents=True, exist_ok=True)
                options = QgsVectorFileWriter.SaveVectorOptions()
                options.driverName, options.layerName = "GPKG", table
                resultat = QgsVectorFileWriter.writeAsVectorFormatV3(modele, str(chemin), projet.transformContext(), options)
                if resultat[0] != QgsVectorFileWriter.WriterError.NoError:
                    logger.warning(f"Coupe : {chemin.name} non créé ({resultat[1]})")
                    return None
            except Exception as e:  # noqa: BLE001
                logger.warning(f"Coupe : {chemin.name} non créé ({e})")
                return None
        nouvelle = QgsVectorLayer(f"{chemin}|layername={table}", nom, "ogr")
        if not nouvelle.isValid():
            return None
    projet.addMapLayer(nouvelle, False)
    racine = projet.layerTreeRoot()
    groupe = racine.findGroup(GROUPE) or racine.insertGroup(0, GROUPE)
    groupe.insertLayer(0, nouvelle)
    return nouvelle


def ajouter(couche_cible, geometrie, valeurs: Mapping[str, object]) -> Optional[int]:
    """Écrit un objet (géométrie QGIS dans le CRS de la couche) et rend son identifiant ; ``None`` en cas
    d'échec. Les champs absents de la couche sont ignorés."""
    from qgis.core import QgsFeature

    try:
        entite = QgsFeature(couche_cible.fields())
        entite.setGeometry(geometrie)
        for nom, valeur in valeurs.items():
            if couche_cible.fields().indexFromName(nom) >= 0 and valeur is not None:
                entite[nom] = valeur
        ok, ecrites = couche_cible.dataProvider().addFeatures([entite])
        if not ok or not ecrites:
            return None
        couche_cible.updateExtents()
        couche_cible.triggerRepaint()
        return ecrites[0].id()
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Coupe : objet non écrit ({e})")
        return None


def couche_des_mesures(projet, dossier, crs):
    chemin = cs.chemin_des_mesures(dossier) if dossier is not None else None
    return couche(projet, chemin, cs.COUCHE_MESURES, cs.NOM_COUCHE_MESURES, cs.CHAMPS_MESURES, "LineString", crs)


def couche_des_ajouts(projet, dossier, crs):
    chemin = cs.chemin_des_ajouts(dossier) if dossier is not None else None
    return couche(projet, chemin, cs.COUCHE_AJOUTS, cs.NOM_COUCHE_AJOUTS, cs.CHAMPS_AJOUTS, "Polygon", crs)
