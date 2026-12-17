"""``livrable/projet.qgs`` se transmet (relance de_sh, 2026-11-02) : il porte le titre de l'analyse et plus le nom de
l'utilisateur Windows — QGIS 3.44 et 4.0.3 écrivent ``saveUser``/``saveUserFull`` sur la racine et l'auteur des
métadonnées du projet, même mis à vide avant l'écriture (vérifié sous les deux) : retirés après l'écriture."""
from __future__ import annotations

from pathlib import Path

from app.services.finalize_service import anonymiser_projet_qgs

QGS = """<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis saveDateTime="2026-11-02T12:01:12" projectname="de_sh — 02/11/2026 12:01" saveUser="valen" saveUserFull="Valentin VIEUX" version="3.44.1-Solothurn">
  <title>de_sh — 02/11/2026 12:01</title>
  <maplayer><resourceMetadata><author>IGN</author></resourceMetadata></maplayer>
  <projectMetadata>
    <title>de_sh — 02/11/2026 12:01</title>
    <author>Valentin VIEUX</author>
    <creation>2026-11-02T12:01:11</creation>
  </projectMetadata>
</qgis>
"""


def test_nom_utilisateur_retire_du_qgs(tmp_path):
    qgs = tmp_path / "projet.qgs"
    qgs.write_bytes(QGS.replace("\n", "\r\n").encode("utf-8"))
    anonymiser_projet_qgs(qgs)
    texte = qgs.read_bytes().decode("utf-8")
    assert "valen" not in texte and "VIEUX" not in texte
    assert '<qgis saveDateTime="2026-11-02T12:01:12" projectname="de_sh — 02/11/2026 12:01" ' \
           'version="3.44.1-Solothurn">' in texte
    assert "<author></author>" in texte and "<author>IGN</author>" in texte    # seul l'auteur du projet
    assert texte.count("\r\n") == QGS.count("\n")                             # rien d'autre ne bouge
    anonymiser_projet_qgs(qgs)
    assert qgs.read_bytes().decode("utf-8") == texte                           # idempotent


def test_qgs_writer_titre_et_anonymise():
    code = (Path(__file__).resolve().parents[2] / "src" / "ui" / "qgs_writer.py").read_text(encoding="utf-8")
    assert "proj.setTitle(titre_analyse)" in code
    assert code.index("proj.write()") < code.index("anonymiser_projet_qgs(qgs_path)")


TERRAIN = """<qgis version="3.44.1-Solothurn">
  <maplayer><datasource>./indices/MNT/tif/index_MNT.vrt</datasource></maplayer>
  <elevation-shading-renderer/>
  <terrainProvider type="raster">
    <TerrainProvider layerSource="D:\\travail\\zone\\livrable\\indices\\MNT\\tif\\index_MNT.vrt" layer="MNT_a6df" layerName="Modèle numérique de terrain" scale="1" offset="0" layerProvider="gdal"/>
  </terrainProvider>
</qgis>
"""


def test_terrain_du_projet_sans_chemin_de_poste(tmp_path):
    """Le terrain du projet écrit le chemin ABSOLU du MNT (contre-étude 3D, 2026-12-11) ; QGIS retrouve la couche
    par son identifiant, l'attribut vidé (essayé sous 3.44 et 4.0.3) : le livrable reste transmissible."""
    qgs = tmp_path / "projet.qgs"
    qgs.write_bytes(TERRAIN.encode("utf-8"))
    anonymiser_projet_qgs(qgs)
    texte = qgs.read_bytes().decode("utf-8")
    assert "D:" not in texte and "travail" not in texte
    assert '<TerrainProvider layerSource="" layer="MNT_a6df" layerName="Modèle numérique de terrain" ' \
           'scale="1" offset="0" layerProvider="gdal"/>' in texte
    assert "<datasource>./indices/MNT/tif/index_MNT.vrt</datasource>" in texte
    anonymiser_projet_qgs(qgs)
    assert qgs.read_bytes().decode("utf-8") == texte


def test_terrain_attribut_en_fin_de_balise(tmp_path):
    """QGIS 4 range les attributs par ordre alphabétique : ``layerSource`` n'est plus le premier."""
    qgs = tmp_path / "projet.qgs"
    qgs.write_bytes(b'<qgis><TerrainProvider layer="MNT_1" layerProvider="gdal" layerSource="C:/Users/x/a.vrt" offset="0"/></qgis>')
    anonymiser_projet_qgs(qgs)
    assert qgs.read_bytes() == b'<qgis><TerrainProvider layer="MNT_1" layerProvider="gdal" layerSource="" offset="0"/></qgis>'


def _src(nom):
    return (Path(__file__).resolve().parents[2] / "src" / "ui" / nom).read_text(encoding="utf-8")


def test_elevation_du_mnt_posee_aux_deux_chargements():
    """Le MNT sert au profil d'élévation et de relief à une vue 3D, dans le projet livré comme au chargement."""
    assert _src("layer_loader.py").count("activer_elevation(") >= 3      # définition, couche neuve, couche réutilisée
    assert "activer_elevation(" in _src("qgs_writer.py")


def test_set_mode_sous_garde_3_34():
    """``setMode`` et ``Qgis.RasterElevationMode`` datent de QGIS 3.38 ; le minimum du plugin est 3.34."""
    import ast

    arbre = ast.parse(_src("layer_loader.py"))
    fn = next(n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == "activer_elevation")
    gardes = [n for n in ast.walk(fn) if isinstance(n, ast.If) and "hasattr" in ast.unparse(n.test)]
    appels = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and ast.unparse(n.func).endswith(".setMode")]
    assert appels and all(any(a in ast.walk(g) for g in gardes) for a in appels)


def test_terrain_du_projet_de_l_utilisateur_jamais_touche():
    """Le terrain est un réglage global du projet : posé dans le projet livré, jamais dans le projet courant."""
    assert "setTerrainProvider" not in _src("layer_loader.py")
    assert "setTerrainProvider" in _src("qgs_writer.py")
