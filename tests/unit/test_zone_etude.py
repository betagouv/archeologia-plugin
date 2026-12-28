"""Étape 1, bloc « Votre zone d'étude » (refonte du 2026-12-04) : ce que l'aperçu dit et dessine, dans les
quatre points de départ et les quatre états (rien choisi, lecture en cours, rempli, erreur)."""
import re

import pytest

from app.services import zone_etude as ze
from app.services.source_modes import ordered_modes

DOSSIERS = ("local_laz", "existing_mnt", "existing_rvt")
CARRE = (371000.0, 6388000.0, 372000.0, 6389000.0)


def _textes(a):
    return [a.titre, a.message, a.fait, a.detail] + [ligne.texte for ligne in a.lignes]


# ------------------------------------------------------------------------------------------ états
@pytest.mark.parametrize("mode", ordered_modes())
def test_rien_choisi_et_lecture_en_cours(mode):
    vide, lecture = ze.apercu_vide(mode), ze.apercu_lecture(mode, 12, 205)
    assert vide.etat == "vide" and "apparaîtra ici" in vide.message
    assert lecture.etat == "lecture" and "en cours" in lecture.message
    if mode == "ign_laz":
        assert not vide.lignes and vide.titre == "Votre zone"
    else:   # la liste « Ce que le plugin attend » est là avant toute lecture, rien de coché
        assert [ligne.etat for ligne in vide.lignes] == ["attente"] * 3 == [ligne.etat for ligne in lecture.lignes]
        assert "12 sur 205 fichiers" in lecture.message


def test_ni_duree_ni_nom_de_fichier_interne_ni_sigle():
    """Jamais de durée, jamais le fichier de travail du plugin, pas de « CRS » : des mots simples."""
    apercus = [ze.apercu_vide(m) for m in ordered_modes()] + [ze.apercu_lecture(m, 1, 2) for m in ordered_modes()]
    apercus += [ze.erreur_zone(r, v, f"C:/p/data/temp_zones/{ze.NOM_LISTE_CARTE}")
                for r in ("introuvable", "aucune", "illisible", "grille") for v in ("carte", "couche")]
    apercus += [ze.erreur_dossier(m, r) for m in DOSSIERS for r in ("introuvable", "aucun")]
    apercus += [ze.apercu_dalles(["LHD_FXX_0371_6389_PTS_O_LAMB93_IGN69.copc.laz"], "carte",
                                 f"C:/p/data/temp_zones/{ze.NOM_LISTE_CARTE}")]
    for a in apercus:
        for t in _textes(a) + [a.infobulle]:
            assert not re.search(r"\b(min|minutes?|secondes?|heures?)\b", t), t
            assert "temp_zones" not in t and ze.NOM_LISTE_CARTE not in t and "CRS" not in t, t


# -------------------------------------------------------------------------------------------- IGN
def test_carre_d_une_dalle_lu_dans_son_nom():
    assert ze.carre_du_nom("LHD_FXX_0371_6389_PTS_O_LAMB93_IGN69.copc.laz") == CARRE
    assert ze.carre_du_nom("chantier_nord.laz") is None


@pytest.mark.parametrize("chemin, voie", [
    ("", ""), ("C:/plugin/data/temp_zones/dalles_selection.txt", "carte"),
    ("C:/plugin/data/temp_zones/dalles_selection_3f9a0c1e7b.txt", "carte"),
    ("C:/plugin/data/temp_zones/zone_Foret_de_Chaux.gpkg", "couche"),
    ("D:/sig/dalles.txt", "liste"), ("D:/sig/zone_foret.shp", "fichier"), ("D:/sig/zone_foret.gpkg", "fichier"),
])
def test_le_geste_se_reconnait_au_chemin(chemin, voie):
    assert ze.voie_de(chemin) == voie


def test_chaque_selection_sur_la_carte_a_son_propre_fichier():
    """Recette 100.9 (2026-12-05) : une seule liste réécrite à chaque sélection faisait relire à une configuration
    enregistrée les dalles d'une sélection ultérieure. Le nom dépend du contenu : une autre sélection, un autre
    fichier ; la même sélection, le même fichier."""
    a, b = "# 2\nA,https://x/a\nB,https://x/b\n", "# 1\nC,https://x/c\n"
    assert ze.nom_liste_carte(a) == ze.nom_liste_carte(a) != ze.nom_liste_carte(b)
    assert ze.voie_de(f"C:/p/data/temp_zones/{ze.nom_liste_carte(a)}") == "carte"


def test_dalles_retenues_nombre_surface_volume():
    noms = [f"LHD_FXX_{x:04d}_6389_PTS_O_LAMB93_IGN69.copc.laz" for x in range(371, 383)]
    a = ze.apercu_dalles(noms, "carte", "C:/plugin/data/temp_zones/dalles_selection.txt")
    assert a.etat == "ok" and a.fait == "12 dalles · 12 km² · ≈ 0,6–4,8 Go à télécharger"
    assert a.detail == "choisies sur la carte" and a.infobulle == ""       # jamais le chemin du plugin
    assert len(a.carres) == 12 and a.carres[0] == CARRE
    f = ze.apercu_dalles(noms[:1], "fichier", "D:/sig/zone_foret.shp")
    assert f.fait.startswith("1 dalle · 1 km²") and f.detail == "couvrent zone_foret.shp"
    assert f.infobulle == "D:/sig/zone_foret.shp"                          # le chemin de l'utilisateur, en infobulle
    assert ze.apercu_dalles(noms, "couche", "x/temp_zones/zone_a.gpkg", "Forêt de Chaux").detail == \
        "couvrent la couche « Forêt de Chaux »"
    assert ze.apercu_dalles(noms, "liste", "D:/sig/dalles.txt").detail == "de la liste dalles.txt"


def test_erreurs_de_zone_en_mots_simples():
    assert ze.erreur_zone("introuvable", "fichier", "D:/sig/zone_v2.shp").message == (
        "Le fichier zone_v2.shp est introuvable : choisissez-le à nouveau, ou choisissez les dalles sur la carte.")
    assert "n'est plus enregistré" in ze.erreur_zone("introuvable", "carte", "x/temp_zones/dalles_selection.txt").message
    assert ze.apercu_dalles([], "fichier", "D:/sig/mer.shp").message == "Aucune dalle LiDAR HD de l'IGN ne couvre cette zone."
    assert ze.apercu_dalles([], "liste", "D:/sig/vide.txt").message == "Cette liste ne contient aucune dalle."
    assert "type reconnu" in ze.erreur_zone("type", "fichier", "D:/sig/zone.kml").message
    assert all(ze.erreur_zone(r, "fichier", "D:/z.shp").etat == "erreur" for r in ("introuvable", "type", "aucune", "illisible"))


def test_lire_une_liste_de_dalles(tmp_path):
    liste = tmp_path / "dalles.txt"
    liste.write_text("# 2 dalle(s)\nLHD_FXX_0371_6389_PTS.copc.laz,https://x/LHD_FXX_0371_6389_PTS.copc.laz\n"
                     "https://x/LHD_FXX_0372_6389_PTS.copc.laz\n", encoding="utf-8")
    a = ze.lire("ign_laz", str(liste), tmp_path)
    assert a.etat == "ok" and a.fait.startswith("2 dalles · 2 km²") and len(a.carres) == 2
    assert ze.lire("ign_laz", str(tmp_path / "absent.shp"), tmp_path).etat == "erreur"
    kml = tmp_path / "zone.kml"
    kml.write_text("", encoding="utf-8")
    assert "type reconnu" in ze.lire("ign_laz", str(kml), tmp_path).message
    assert ze.lire("ign_laz", "  ", tmp_path).etat == "vide"


def test_l_en_tete_de_la_liste_de_la_carte_n_est_pas_une_dalle(tmp_path):
    """« 26 dalles choisies » pour 25 (constat du 2026-11-10) : l'en-tête « # N dalle(s)… » n'est pas comptée."""
    from app.services.tile_selection import format_dalles_urls
    travail = tmp_path / ze.DOSSIER_TRAVAIL
    travail.mkdir()
    liste = travail / ze.NOM_LISTE_CARTE
    liste.write_text(format_dalles_urls([("A", "https://x/LHD_FXX_0371_6389_A.copc.laz"),
                                         ("B", "https://x/LHD_FXX_0372_6389_B.copc.laz")]), encoding="utf-8")
    a = ze.lire("ign_laz", str(liste), tmp_path)
    assert a.fait.startswith("2 dalles") and a.detail == "choisies sur la carte" and len(a.carres) == 2


# --------------------------------------------------------------------------------------- dossiers
@pytest.mark.parametrize("mode", DOSSIERS)
def test_dossier_introuvable_ou_sans_fichier_attendu(mode, tmp_path):
    absent = ze.lire(mode, str(tmp_path / "absent"), tmp_path)
    assert absent.etat == "erreur" and absent.lignes[0].etat == "ko" and "introuvable" in absent.lignes[0].texte
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    sans = ze.lire(mode, str(tmp_path), tmp_path)
    assert sans.etat == "erreur" and sans.lignes[0].texte.startswith("Aucun fichier ")
    assert [ligne.etat for ligne in sans.lignes[1:]] == ["attente", "attente"]      # la liste garde ses trois lignes


def test_rasters_conformes_la_liste_se_coche():
    a = ze.apercu_rasters("existing_mnt", "D:/lidar/mnt", 205, 205, "EPSG:2154", resolutions=[(0.5, 205)],
                          bornes=[CARRE] * 205)
    assert a.etat == "ok" and [ligne.etat for ligne in a.lignes] == ["ok", "ok", "ok"]
    assert [ligne.texte for ligne in a.lignes] == [
        "205 fichiers TIF ou ASC", "Système de coordonnées : Lambert-93 (EPSG:2154), en mètres",
        "Une seule résolution : 0,5 m"]
    assert a.fait == "205 fichiers · environ 205 km²" and a.detail == "lidar/mnt" and a.infobulle == "D:/lidar/mnt" and len(a.carres) == 205
    utm = ze.apercu_rasters("existing_rvt", "D:/de", 2, 2, "EPSG:25832", resolutions=[(1.0, 2)])
    assert utm.lignes[1].texte == "Système de coordonnées : EPSG:25832, en mètres"


def test_rasters_refuses():
    mele = ze.apercu_rasters("existing_mnt", "D:/m", 205, 205, "EPSG:2154", resolutions=[(0.5, 200), (1.0, 5)])
    assert mele.etat == "erreur" and not mele.carres
    assert mele.lignes[2] == ze.Ligne("ko", "Plusieurs résolutions (200 fichiers à 0,5 m, 5 fichiers à 1 m) : "
                                            "un dossier par résolution")
    # vu sur 1 317 MNT réels : onze groupes de résolution ; la ligne n'en nomme que trois
    onze = ze.apercu_rasters("existing_mnt", "D:/m", 66, 66, "EPSG:2154", resolutions=[(0.49 + i / 1000, i + 1) for i in range(11)])
    assert onze.lignes[2].texte.count(" à ") == 3 and ", …)" in onze.lignes[2].texte
    sans = ze.apercu_rasters("existing_mnt", "D:/m", 3, 3, "EPSG:2154", sans_crs=2, resolutions=[(0.5, 3)])
    assert sans.etat == "ok" and sans.lignes[1].etat == "warn" and "Lambert-93 supposé" in sans.lignes[1].texte
    illisibles = ze.apercu_rasters("existing_mnt", "D:/m", 3, 0)
    assert illisibles.etat == "erreur" and illisibles.lignes[0].etat == "ko"
    partiel = ze.apercu_rasters("existing_mnt", "D:/m", 3, 2, "EPSG:2154", resolutions=[(0.5, 2)])
    assert partiel.lignes[0] == ze.Ligne("warn", "3 fichiers TIF ou ASC, dont 1 illisible")


def test_les_refus_des_verifications_se_disent_sans_sigle():
    """Le lien avec les vrais messages de l'étape 4 : si leur formulation change, ce test le dit."""
    from pipeline.ingest_plan import IngestValidationError, plan_from_specs
    from pipeline.laz_crs import InfoLaz, analyser
    from pipeline.tilespec import TileSpec

    def spec(nom, crs):
        return TileSpec.from_values(source_path=nom, bounds=CARRE, pixel_size_x=0.5, pixel_size_y=-0.5,
                                    width_px=2000, height_px=2000, crs=crs,
                                    geotransform=(371000.0, 0.5, 0.0, 6389000.0, 0.0, -0.5))

    with pytest.raises(IngestValidationError) as melange:
        plan_from_specs([spec("a.tif", "EPSG:2154"), spec("b.tif", "EPSG:25832")])
    ligne = ze.apercu_rasters("existing_mnt", "D:/m", 2, 2, refus=str(melange.value)).lignes[1]
    assert ligne.etat == "ko" and ligne.texte == "Plusieurs systèmes de coordonnées (EPSG:2154, EPSG:25832) : un seul par dossier"
    assert ligne.detail == str(melange.value)                       # le message complet reste en infobulle

    a = analyser([InfoLaz("a.laz", "EPSG:4326", geographique=True, metrique=False),
                  InfoLaz("b.laz", "EPSG:2154", bornes=(0.0, 0.0, 2500.0, 900.0))])
    n = ze.apercu_nuages("D:/laz", 2, a.lus, a.crs, refus=a.refus, avertissements=a.avertissements,
                         hors_km=len(a.hors_km))
    assert n.etat == "erreur" and n.lignes[1].texte.startswith("Système en degrés")
    # un nuage plus grand que 1 km n'est plus un refus (2026-12-17) : la ligne l'annonce, sans rouge
    assert (n.lignes[2].etat, n.lignes[2].texte) == ("ok", "1 nuage sera découpé en dalles de 1 km")
    assert ze.refus_en_clair("le système de a.laz n'est pas en mètres (foot)").startswith("Système qui n'est pas en mètres")


def test_nuages_conformes_et_nuages_non_lus():
    a = ze.apercu_nuages("D:/lidar/nuages", 205, 205, "EPSG:2154", bornes=[CARRE] * 205)
    assert [ligne.texte for ligne in a.lignes] == [
        "205 fichiers LAZ ou LAS", "Système de coordonnées : Lambert-93 (EPSG:2154), en mètres",
        "Chaque nuage tient dans un carré de 1 km"]
    assert a.fait == "205 nuages · environ 205 km²"
    # PDAL absent : rien n'est affirmé, l'étape 4 reste l'autorité
    non_lus = ze.apercu_nuages("D:/lidar/nuages", 205, 0)
    assert non_lus.etat == "ok" and [ligne.etat for ligne in non_lus.lignes] == ["ok", "attente", "attente"]
    assert all("Prêt à lancer" in ligne.texte for ligne in non_lus.lignes[1:])


def test_nuages_a_decouper_ou_a_reunir_sont_annonces_sans_refus():
    """2026-12-17 : un nuage plus grand que 1 km, à cheval, ou plusieurs nuages dans un carré ne mettent plus
    l'aperçu en erreur ; la troisième ligne dit ce que le plugin fera, « au plus N dalles » s'ajoute au fait."""
    grand = (605000.0, 6842000.0, 606999.99, 6843999.99)
    a = ze.apercu_nuages("D:/lidar/grand", 1, 1, "EPSG:2154", hors_km=1, dalles_max=4, bornes=[grand],
                         annonce="1 nuage sera découpé en dalles de 1 km (au plus 4 dalles). Une copie…")
    assert a.etat == "ok" and [ligne.etat for ligne in a.lignes] == ["ok", "ok", "ok"]
    assert a.lignes[2].texte == "1 nuage sera découpé en dalles de 1 km"
    assert a.lignes[2].detail.startswith("1 nuage sera découpé")           # le détail de l'étape 4, en infobulle
    assert a.fait == "1 nuage · environ 4 km² · au plus 4 dalles"
    b = ze.apercu_nuages("D:/lidar/morceaux", 16, 16, "EPSG:2154", a_reunir=16, dalles_max=4, bornes=[CARRE] * 16)
    assert b.etat == "ok" and b.lignes[2].texte == "16 nuages seront réunis en dalles de 1 km"
    assert b.fait.endswith(" · au plus 4 dalles")
    c = ze.apercu_nuages("D:/lidar/tout", 5, 5, "EPSG:2154", hors_km=2, a_reunir=3, dalles_max=9, recouvrements=2)
    assert c.lignes[2].etat == "warn"                                      # recouvrement : ⚠, jamais un refus
    assert c.lignes[2].texte == "2 nuages à découper et 3 à réunir en dalles de 1 km · 2 se recouvrent"
    assert c.etat == "ok"
    # un dossier déjà en dalles : rien ne change
    d = ze.apercu_nuages("D:/lidar/nuages", 4, 4, "EPSG:2154", bornes=[CARRE] * 4, dalles_max=4)
    assert d.lignes[2].texte == "Chaque nuage tient dans un carré de 1 km" and "au plus" not in d.fait
    assert ze.lignes_attendues("local_laz")[2].texte == "En dalles de 1 km, ou découpés par le plugin"


def test_la_phrase_du_bloc_2():
    assert "Grille IGN du 19 novembre 2026." in ze.intro("ign_laz", "Grille IGN du 19 novembre 2026.")
    assert ze.intro("existing_mnt", "Grille IGN du 19 novembre 2026.").startswith("Vous fournissez un MNT")


# ------------------------------------------------------------------------- grands fichiers en dalles
class _Tuile:
    def __init__(self, nom, x0, y0, x1, y1, pas=0.5):
        from pathlib import Path
        self.source_path, self.bounds = Path(nom), (x0, y0, x1, y1)
        self.pixel_size_x, self.pixel_size_y = pas, -pas
        self.width_px, self.height_px = int((x1 - x0) / pas), int((y1 - y0) / pas)


def test_un_grand_fichier_est_dit_traite_en_dalles():
    grand = [_Tuile("departement.tif", 600000.0, 6800000.0, 682000.0, 6895000.0, 1.0)]
    assert ze.mention_dalles("existing_mnt", grand) == "traité en dalles de 1 km"
    assert ze.mention_dalles("existing_rvt", grand) == "analysé par dalle de 1 km"
    a = ze.apercu_rasters("existing_mnt", "D:/mnt", 1, 1, "EPSG:2154", resolutions=[(1.0, 1)],
                          bornes=[grand[0].bounds], en_dalles=ze.mention_dalles("existing_mnt", grand))
    assert a.etat == "ok" and a.fait.startswith("1 fichier · environ") and a.fait.endswith("· traité en dalles de 1 km")
    assert len(a.lignes) == 3                                   # aucune ligne de plus : les hauteurs sont fixes


def test_une_dalle_de_1_km_ou_un_petit_fichier_ne_change_pas_l_apercu():
    assert ze.mention_dalles("existing_mnt", [_Tuile("d.tif", *CARRE)]) == ""
    assert ze.mention_dalles("existing_mnt", [_Tuile("site.tif", 371100.0, 6388100.0, 371400.0, 6388400.0)]) == ""
    a = ze.apercu_rasters("existing_mnt", "D:/mnt", 1, 1, "EPSG:2154", resolutions=[(0.5, 1)], bornes=[CARRE])
    assert "dalles" not in a.fait


def test_la_mention_s_accorde_avec_le_nombre_de_fichiers():
    demi = [_Tuile(f"d{i}.tif", 371000.0 + 500 * i, 6388000.0, 371500.0 + 500 * i, 6388500.0) for i in range(2)]
    assert ze.mention_dalles("existing_mnt", demi) == "traités en dalles de 1 km"
    assert ze.mention_dalles("existing_rvt", demi) == "analysés par dalle de 1 km"


def test_un_mnt_tres_fin_est_dit_traite_en_dalles_plus_petites():
    fin = [_Tuile("drone.tif", 371000.0, 6388000.0, 371600.0, 6388600.0, 0.1)]
    assert ze.mention_dalles("existing_mnt", fin) == "traité en dalles de 250 m"
    assert ze.mention_dalles("existing_rvt", fin) == "analysé par dalle de 1 km"
