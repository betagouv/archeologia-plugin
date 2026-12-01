"""Aperçu de la couverture des dalles quand la grille est masquée (demande du 2026-12-01).

Trop dézoomé, la grille (525 000 dalles) n'est pas dessinée : un aplat léger dit où il y a des dalles.
"""
import struct

from app.services.apercu_dalles import bandes, cellules, noms_du_dbf


def test_cellules_de_10_km_depuis_les_noms():
    noms = ["LHD_FXX_0371_6389_PTS_LAMB93_IGN69", "LHD_FXX_0379_6381_PTS_LAMB93_IGN69",   # même cellule
            "LHD_FXX_0380_6389_PTS_LAMB93_IGN69", "LHD_REU_0350_7650_PTS_RGR92UTM40S", "autre"]
    # Le nom porte le coin haut-gauche en km : 0371_6389 couvre y de 6388 à 6389 → cellule (37, 638).
    assert cellules(noms) == {(37, 638), (38, 638)}


def test_bandes_fusionnent_les_cellules_voisines_d_une_rangee():
    assert bandes({(1, 5), (2, 5), (3, 5), (7, 5), (2, 6)}) == [
        (10_000, 50_000, 40_000, 60_000), (70_000, 50_000, 80_000, 60_000), (20_000, 60_000, 30_000, 70_000)]


def test_lecture_du_dbf(tmp_path):
    noms = [b"LHD_FXX_0371_6389_PTS", b"LHD_FXX_0400_6500_PTS"]
    rl = 1 + 80
    entete = struct.pack("<B3BIHH20x", 3, 26, 12, 1, len(noms), 32 + 32 + 1, rl)
    champ = b"nom_pkk".ljust(11, b"\0") + b"C" + b"\0" * 4 + bytes([80, 0]) + b"\0" * 14
    corps = b"".join(b" " + n.ljust(80) for n in noms)
    f = tmp_path / "g.dbf"
    f.write_bytes(entete + champ + b"\r" + corps + b"\x1a")
    assert noms_du_dbf(f) == ["LHD_FXX_0371_6389_PTS", "LHD_FXX_0400_6500_PTS"]


def test_l_apercu_suit_la_grille():
    """Chargé avec la grille au choix des dalles, visible seulement au-delà de l'échelle de la grille, retiré
    avec elle."""
    from pathlib import Path

    racine = Path(__file__).resolve().parents[2] / "src" / "ui"
    etape1 = (racine / "steps" / "step_1_source.py").read_text(encoding="utf-8")
    grille = (racine / "map_tools" / "grid_layer.py").read_text(encoding="utf-8")
    assert "charger_apercu(layer)" in etape1
    assert "couche.setMaximumScale(_MIN_VISIBLE_SCALE)" in grille
    assert "project.mapLayersByName(APERCU_LAYER_NAME):\n        project.removeMapLayer" in grille or \
        "mapLayersByName(GRID_LAYER_NAME) + project.mapLayersByName(APERCU_LAYER_NAME)" in grille
