"""La coupe d'une détection (``app/services/coupe``, 2026-12-12) : profil, emprise, ligne de sol, bande de
densité, textes. Module pur : ni QGIS ni GDAL."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import Point

from app.services import coupe
from app.services import relief_detections as rd


def _mnt(calotte=1.0, trou=False, resolution=0.5):
    n = int(120 / resolution)
    x = (np.arange(n) + 0.5) * resolution
    X, Y = np.meshgrid(x, 120 - x)
    d2 = ((X - 60) ** 2 + (Y - 60) ** 2) / 64
    z = 100 + 0.10 * X + np.where(d2 < 1, calotte * (1 - d2), 0.0)
    if trou:
        z[:, X[0] > 75] = np.nan
    return rd.Raster.depuis_tableau(z, 0.0, 120.0, resolution)


EMPRISE = Point(60, 60).buffer(8)
TRAIT = ((40.0, 60.2), (80.0, 60.2))


def test_profil_d_une_bosse_sur_une_pente():
    p = coupe.profil(_mnt(), TRAIT, EMPRISE)
    assert p.longueur == pytest.approx(40.0) and len(p.distances) == 81 and p.mesure and not p.partie_sans_donnee
    assert p.emprise() == pytest.approx((12.0, 28.0), abs=0.5)                  # l'emprise le long du trait
    i = len(p.distances) // 2
    assert p.ecart_au_sol(i) == pytest.approx(1.0, abs=0.05)                     # la calotte au-dessus de la ligne de sol
    assert p.ecart_au_sol(2) == pytest.approx(0.0, abs=0.02)                     # hors emprise : sur la ligne de sol
    assert p.sol[-1] - p.sol[0] == pytest.approx(4.0, abs=0.05)                  # la pente de 10 % est dans le sol
    assert p.orientation == "ouest → est"


def test_profil_interrompu_par_le_sans_donnee():
    p = coupe.profil(_mnt(trou=True), TRAIT, EMPRISE)
    assert p.partie_sans_donnee and math.isnan(p.altitudes[-1]) and p.altitudes[0] == p.altitudes[0]
    assert p.ecart_au_sol(len(p.distances) - 1) is None
    dehors = coupe.profil(_mnt(), ((500.0, 500.2), (540.0, 500.2)), EMPRISE)     # hors du MNT
    assert not dehors.mesure and dehors.plage() is None and dehors.emprise() is None and dehors.sol is None


def test_ligne_de_sol_absente_quand_le_trait_ne_sort_pas_de_l_emprise():
    p = coupe.profil(_mnt(), ((56.0, 60.2), (64.0, 60.2)), EMPRISE)
    assert p.sol is None and p.ecart_au_sol(3) is None


def test_orientation_et_sens_de_lecture():
    assert coupe.orientation(((0, 0), (10, 10))) == "sud-ouest → nord-est"
    assert coupe.orientation(((0, 10), (0, 0))) == "nord → sud"
    assert coupe.orientation(((0, 0), (0, 0))) == ""
    assert coupe.de_gauche_a_droite(((10, 0), (0, 5))) == ((0, 5), (10, 0))      # toujours de l'ouest vers l'est
    assert coupe.de_gauche_a_droite(((0, 0), (0, 9))) == ((0, 9), (0, 0))        # nord-sud : le nord à gauche
    assert coupe.de_gauche_a_droite(((0, 5), (10, 0))) == ((0, 5), (10, 0))


def test_bande_de_densite_par_metre_carre():
    d = np.full((60, 60), 12.0)                                                  # cellules de 2 m : 12 points = 3 par m²
    d[:, 30:] = 0
    d[:, 35:] = np.nan
    p = coupe.profil(_mnt(), TRAIT, EMPRISE, rd.Raster.depuis_tableau(d, 0.0, 120.0, 2.0))
    assert [(round(de), round(a), v) for de, a, v in p.densite] == [(0, 20, 3.0), (20, 30, 0.0), (30, 40, None)]
    assert coupe.resume_densite(p) == "10 m sur 30 sans point sol"
    assert [coupe.classe_densite(v) for v in (None, 0.0, 0.5, 2.0, 3.9, 8.0, 40.0)] == [None, 0, 1, 2, 2, 4, 5]
    plein = coupe.profil(_mnt(), TRAIT, EMPRISE, rd.Raster.depuis_tableau(np.full((60, 60), 8.0), 0.0, 120.0, 2.0))
    assert coupe.resume_densite(plein) == "sol touché tout au long du trait"
    assert coupe.resume_densite(coupe.profil(_mnt(), TRAIT, EMPRISE)) == ""       # sans Densité : rien
    d[:, 30:35] = 12.0                                                           # le bout du trait sort de la Densité
    p = coupe.profil(_mnt(), TRAIT, EMPRISE, rd.Raster.depuis_tableau(d, 0.0, 120.0, 2.0))
    assert coupe.resume_densite(p) == "sol touché sur les 30 m où il y a une donnée"


def test_graduations_rondes():
    assert coupe.graduations(170.34, 171.58) == [170.5, 171.0, 171.5]
    assert coupe.graduations(0, 40) == [0, 10, 20, 30, 40]
    assert coupe.graduations(5, 5) == [5]


def test_exageration_jamais_une_montagne_d_un_terrain_plat():
    plat = coupe.Profil([0.0, 40.0], [100.0, 100.02], [False, False])
    bas, haut, ex = coupe.exageration(plat, 800, 120)
    assert haut - bas == pytest.approx(0.65) and ex == pytest.approx((120 / 0.65) / (800 / 40))
    assert coupe.exageration(coupe.Profil([], [], []), 800, 120) == (0.0, 1.0, 1.0)


def test_titre_et_mention_d_interpolation():
    a = {"fiabilite": "possible", "relief_m": 0.71, "forme": "bosse", "diametre_m": 15.2, "sol_mesure_pct": 100}
    assert coupe.titre("Tumulus", a) == "Tumulus · possible · relief de la surface +0,71 m · bosse · diamètre 15 m · sol mesuré 100 %"
    assert coupe.titre("Tumulus", {"fiabilite": None, "relief_m": None}) == "Tumulus"
    # Dans le panneau (2026-12-16) : sans le nom de la structure, écrit dans la liste voisine, et « sol mesuré »
    # avant le diamètre ou la largeur — un titre coupé perd d'abord la mesure la moins utile.
    assert coupe.titre("", a, sol_d_abord=True) == "Possible · relief de la surface +0,71 m · bosse · sol mesuré 100 % · diamètre 15 m"
    assert coupe.titre("", {"fiabilite": None}, sol_d_abord=True) == ""
    assert coupe.sol_en_partie_interpole({"sol_mesure_pct": 40}) and not coupe.sol_en_partie_interpole({"sol_mesure_pct": 50})
    assert not coupe.sol_en_partie_interpole({}) and not coupe.sol_en_partie_interpole({"sol_mesure_pct": None})


def test_noms_des_coupes():
    assert [coupe.nom_de_coupe(i, 2, False) for i in range(2)] == ["Grand axe", "Petit axe"]
    assert [coupe.nom_de_coupe(i, 3, True) for i in range(3)] == ["Au quart", "Au milieu", "Aux trois quarts"]
    assert coupe.nom_de_coupe(0, 1, True) == "Coupe 1"


def test_dossier_du_traitement_et_couches_derivees(tmp_path):
    s = "D:/zone/sortie/livrable/detections/tumulus/tumulus.gpkg|layername=Tumulus"
    assert coupe.dossier_du_traitement(s) == Path("D:/zone/sortie")
    assert coupe.dossier_du_traitement("D:/autre/couche.gpkg") is None
    assert coupe.dossier_du_traitement("D:/x/detections/a.gpkg") is None          # pas un livrable du plugin
    assert coupe.est_derivee("D:/z/livrable/detections/tumulus/_axes_centres/tumulus.gpkg|layername=Tumulus · centres")
    assert not coupe.est_derivee(s)


def test_dalle_du_nuage_par_ses_kilometres(tmp_path):
    dalles = tmp_path / "technique" / "sources" / "dalles"
    dalles.mkdir(parents=True)
    (dalles / "LHD_FXX_0605_6843_PTS_LAMB93_IGN69.copc.laz").write_bytes(b"")
    (dalles / "LHD_FXX_0606_6843_PTS_LAMB93_IGN69.copc.laz").write_bytes(b"")
    (dalles / "nuage_local.laz").write_bytes(b"")
    assert coupe.dalle_du_nuage(tmp_path, 605400.0, 6842300.0).name == "LHD_FXX_0605_6843_PTS_LAMB93_IGN69.copc.laz"
    assert coupe.dalle_du_nuage(tmp_path, 606001.0, 6842999.0).name == "LHD_FXX_0606_6843_PTS_LAMB93_IGN69.copc.laz"
    assert coupe.dalle_du_nuage(tmp_path, 700000.0, 6842300.0) is None
    assert coupe.dalle_du_nuage(tmp_path / "ailleurs", 605400.0, 6842300.0) is None


def test_dalles_du_trait_toutes_celles_qu_il_traverse(tmp_path):
    """Un trait à cheval sur deux dalles n'avait de points que dans celle de son milieu (2026-12-23)."""
    dalles = tmp_path / "technique" / "sources" / "dalles"
    dalles.mkdir(parents=True)
    for x, y in ((605, 6843), (606, 6843), (606, 6844)):
        (dalles / f"LHD_FXX_0{x}_{y}_PTS_LAMB93_IGN69.copc.laz").write_bytes(b"")

    def noms(a, b):
        return [p.name[8:17] for p in coupe.dalles_du_trait(tmp_path, a, b)]

    assert noms((605970.0, 6842300.0), (606020.0, 6842300.0)) == ["0605_6843", "0606_6843"]
    assert noms((606020.0, 6842300.0), (605970.0, 6842300.0)) == ["0606_6843", "0605_6843"]
    assert noms((605990.0, 6842980.0), (606030.0, 6843020.0)) == ["0605_6843", "0606_6843", "0606_6844"]
    assert noms((605400.0, 6842300.0), (605400.0, 6842340.0)) == ["0605_6843"]
    assert noms((606100.0, 6842990.0), (607100.0, 6842990.0)) == ["0606_6843"]      # la suivante n'est plus là
    assert noms((605400.0, 6842300.0), (605400.0, 6842300.0)) == ["0605_6843"]


def test_suivante_et_precedente():
    assert coupe.suivante([3, 5, 9], None) == 3 and coupe.suivante([3, 5, 9], None, -1) == 9
    assert coupe.suivante([3, 5, 9], 5) == 9 and coupe.suivante([3, 5, 9], 5, -1) == 3
    assert coupe.suivante([3, 5, 9], 9) is None and coupe.suivante([3, 5, 9], 3, -1) is None
    assert coupe.suivante([3, 5, 9], 4) == 3 and coupe.suivante([], 1) is None


def test_suivante_reboucle_au_bout_de_la_couche():
    """Au bout de la couche (3 sur 3), « Suivante » revient à la première, « Précédente » à la dernière
    (demande de l'utilisateur, 2026-12-16)."""
    assert coupe.suivante([3, 5, 9], 9, boucle=True) == 3 and coupe.suivante([3, 5, 9], 3, -1, boucle=True) == 9
    assert coupe.suivante([3, 5, 9], 5, boucle=True) == 9 and coupe.suivante([7], 7, boucle=True) == 7
    assert coupe.suivante([], 1, boucle=True) is None


def test_verdicts_du_formulaire():
    """Les trois verdicts du panneau sont ceux du formulaire de validation (``qgs_writer``), à la lettre."""
    code = (Path(__file__).resolve().parents[2] / "src" / "ui" / "qgs_writer.py").read_text(encoding="utf-8")
    for v in coupe.VERDICTS:
        assert f'{{"{v}": "{v}"}}' in code


def test_pente_retiree_le_sol_devient_zero_et_la_bosse_reste():
    p = coupe.Profil(distances=[0, 1, 2, 3], altitudes=[10.0, 11.5, float("nan"), 13.0], dedans=[False, True, True, False],
                     sol=[10.0, 11.0, 12.0, 13.0])
    r = coupe.redresse(p)
    assert r.sol == [0.0] * 4 and r.altitudes[:2] == [0.0, 0.5] and r.altitudes[2] != r.altitudes[2] and r.altitudes[3] == 0.0
    assert r.emprise() == p.emprise()
    sans_sol = coupe.Profil(distances=[0, 1], altitudes=[1.0, 2.0], dedans=[False, False])
    assert coupe.redresse(sans_sol) is sans_sol


def test_coupe_libre_direction_depuis_le_nord_et_longueur():
    (x0, y0), (x1, y1) = coupe.coupe_libre((100.3, 200.3), 90, 80, 0.5)
    assert (round(x0, 6), round(x1, 6)) == (60.3, 140.3) and y0 == y1 == pytest.approx(200.3)
    (x0, y0), (x1, y1) = coupe.coupe_libre((100.3, 200.3), 0, 40, 0.5)        # nord-sud : le nord à gauche
    assert x0 == x1 == pytest.approx(100.3) and (round(y0, 6), round(y1, 6)) == (220.3, 180.3)
    assert coupe.orientation(coupe.coupe_libre((0.2, 0.2), 45, 10, 0.5)) == "sud-ouest → nord-est"
    # Pile sur une limite de pixel, un trait horizontal est écarté d'un quart de pixel (profil vide sinon).
    (_x0, y0), (_x1, y1) = coupe.coupe_libre((100.0, 200.0), 90, 80, 0.5)
    assert y0 == y1 == pytest.approx(200.125)


def test_classes_du_nuage_selon_le_choix():
    assert coupe.classes_du_nuage("") == ()
    assert [c[0] for c in coupe.classes_du_nuage("sol")] == [2]
    assert [c[0] for c in coupe.classes_du_nuage("tout")] == [2, 3, 4, 5, 1]
    assert [cle for cle, _l in coupe.NUAGES] == ["", "sol", "tout"]


def test_ligne_d_etat_erreurs_alertes_puis_faits():
    """La ligne d'état ne mélange plus le mode d'emploi et ce qui compte (étude UI/UX du 2026-12-16, P4) :
    le message du dernier geste, les alertes de la détection, ses faits — le niveau est le plus grave présent."""
    assert coupe.ligne_d_etat(None, [], []) == ("info", "")
    assert coupe.ligne_d_etat(None, [], ["Sol touché tout au long du trait"]) == ("info", "Sol touché tout au long du trait")
    assert coupe.ligne_d_etat(None, [coupe.PARTIE_SANS_DONNEE], ["3 m sur 42 sans point sol"]) == (
        "alerte", "⚠ Une partie du trait est sans donnée.  ·  3 m sur 42 sans point sol")
    assert coupe.ligne_d_etat(("erreur", "Le verdict n'a pas pu être enregistré"), ["a"], ["f"]) == (
        "erreur", "⚠ Le verdict n'a pas pu être enregistré  ·  ⚠ a  ·  f")
    assert coupe.ligne_d_etat(("info", "Plus de détection à valider dans cette couche."), [], []) == (
        "info", "Plus de détection à valider dans cette couche.")
    assert coupe.ligne_d_etat(("info", "m"), ["a"], []) == ("alerte", "m  ·  ⚠ a")


def test_contraste_de_deux_couleurs():
    """Le rapport de contraste WCAG décide du liseré sous la courbe coloriée (étude UI/UX du 2026-12-16, P12)."""
    assert coupe.contraste((0, 0, 0), (255, 255, 255)) == pytest.approx(21.0)
    assert coupe.contraste((255, 255, 255), (255, 255, 255)) == pytest.approx(1.0)
    assert coupe.contraste((255, 255, 0), (255, 255, 255)) < coupe.CONTRASTE_MINIMAL     # jaune sur blanc : liseré
    assert coupe.contraste((30, 60, 160), (255, 255, 255)) > coupe.CONTRASTE_MINIMAL     # bleu foncé : sans liseré
    assert coupe.contraste((10, 20, 30), (200, 210, 220)) == pytest.approx(coupe.contraste((200, 210, 220), (10, 20, 30)))


def test_la_coupe_libre_depasse_la_detection():
    """Vu en séance le 2026-12-16 : une coupe libre de 50 m, gardée de la détection précédente, tombait tout
    entière dans un enclos de 75 m — ni terrain autour, ni ligne de sol. Devant une nouvelle détection, sa
    longueur est au moins l'étendue de la détection dans la direction choisie, plus 10 m de chaque côté."""
    from shapely.geometry import box

    enclos = box(0, 0, 75, 40)                                    # 75 m d'ouest en est, 40 m du nord au sud
    centre = (37.5, 20.0)
    assert coupe.longueur_libre_minimale(enclos, centre, 90) == 100      # 75 + 2 × 10, à la dizaine au-dessus
    assert coupe.longueur_libre_minimale(enclos, centre, 0) == 60        # 40 + 2 × 10
    assert coupe.longueur_libre_minimale(box(0, 0, 6, 6), (3, 3), 45) == 30
    assert coupe.longueur_libre_minimale(box(0, 0, 5000, 10), (2500, 5), 90) == coupe.LONGUEURS_LIBRES[1]
    assert coupe.longueur_libre_minimale(box(0, 0, 5000, 10), (2500, 5), 0) == 30


def test_complements_du_verdict_raison_nature_note():
    """Décision de l'utilisateur (2026-12-16) : une raison pour un « non », une autre nature, une note — tous
    facultatifs. Le vocabulaire des verdicts ne bouge pas, la nature corrigée reste ``corr_pred``."""
    assert coupe.VERDICTS == ("oui", "peut-être", "non") and coupe.CHAMP_NATURE == "corr_pred"
    touches = [t for t, _v, _e in coupe.RAISONS]
    assert len(set(touches)) == len(touches) and not set(touches) & set("OPNL0123456789")   # touches libres
    assert len({v for _t, v, _e in coupe.RAISONS}) == len(coupe.RAISONS)
    assert coupe.libelle_raison("V", "végétation") == "végétation (V)"
    assert coupe.classes_de_la_liste({"map": [{"talus": "talus"}, {"fosse": "fosse"}]}) == ["talus", "fosse"]
    assert coupe.classes_de_la_liste({"map": {"talus": "talus"}}) == ["talus"]
    assert coupe.classes_de_la_liste(None) == [] and coupe.classes_de_la_liste({}) == []
    assert coupe.natures_proposees(["talus", "fosse"], ["x"]) == ["talus", "fosse"]
    assert coupe.natures_proposees([], ["fosse", "talus", "fosse", None, "NULL"]) == ["fosse", "talus"]
    assert coupe.natures_proposees(["talus"], [], "tumulus") == ["talus", "tumulus"]
    assert coupe.note_propre("  vu sur\n la coupe  ") == "vu sur la coupe"
    assert coupe.note_propre("   ") is None and coupe.note_propre(None) is None
    assert len(coupe.note_propre("x" * 900)) == coupe.NOTE_MAX
    assert any("M · V · A · R · X" == t for t, _g in coupe.RACCOURCIS)
    assert [t for t, _v, _e in coupe.RAISONS] == ["M", "V", "A", "R", "X"]      # l'ordre des touches du panneau


# ── Exporter la coupe (2026-12-18) ──────────────────────────────────────────────────────────────────────
def test_exporter_la_coupe_en_image_svg_et_pdf():
    from src.app.services import coupe

    assert [e for e, _l, _f in coupe.FORMATS_EXPORT] == ["png", "svg", "pdf"]
    assert all(f"*.{e}" in f for e, _l, f in coupe.FORMATS_EXPORT)
    assert coupe.nom_d_export("Cratères", 12, "Grand axe", "svg") == "coupe_crateres_12_grand_axe.svg"
    assert coupe.nom_d_export("Talus et fossés · talus", None, "Libre", ".PDF") == "coupe_talus_et_fosses_talus_libre.pdf"
    assert coupe.avec_extension("C:/x/ma coupe", "png") == "C:/x/ma coupe.png"
    assert coupe.avec_extension("C:/x/ma coupe.SVG", "svg") == "C:/x/ma coupe.SVG"
    assert coupe.entete_d_export("Cratères · probable", "Grand axe", "ouest → est") == \
        "Cratères · probable — Grand axe · ouest → est"
    assert coupe.entete_d_export("Cratères", "", "") == "Cratères"


# ── Marques sur la coupe (2026-12-18) ───────────────────────────────────────────────────────────────────
def _profil_marques():
    from src.app.services import coupe

    return coupe.Profil(distances=[0.0, 5.0, 10.0, 15.0, 20.0], altitudes=[100.0, 100.5, float("nan"), 101.0, 100.0],
                        dedans=[False, True, True, True, False], sol=[100.0] * 5, orientation="ouest → est")


def test_poser_et_retirer_une_marque():
    from src.app.services import coupe

    m, msg = coupe.basculer_marque([], 3)
    m, msg = coupe.basculer_marque(m, 1)
    assert m == [1, 3] and msg is None                  # rangées de A à B, quel que soit l'ordre des clics
    assert coupe.basculer_marque(m, 3) == ([1], None)   # un clic sur une marque la retire
    pleines = list(range(coupe.MARQUES_MAX))
    assert coupe.basculer_marque(pleines, 9) == (pleines, coupe.MARQUES_PLEINES)


def test_mesures_entre_deux_marques():
    from src.app.services import coupe

    p = _profil_marques()
    dd, dz, pente = coupe.ecart_entre(p, 1, 3)
    assert dd == 10.0 and abs(dz - 0.5) < 1e-9 and abs(pente - 5.0) < 1e-9
    assert coupe.ecart_entre(p, 1, 2) == (5.0, None, None)          # une marque sans donnée : distance seule
    assert coupe.cote_entre(p, 1, 3) == "10,0 m · Δz +0,50 m"
    assert coupe.cote_entre(p, 3, 4) == "5,0 m · Δz −1,00 m"
    # Pente retirée : la cote se lit sur les hauteurs dessinées, au-dessus d'une ligne de sol en pente.
    pente = coupe.Profil(distances=[0.0, 10.0, 20.0], altitudes=[100.0, 101.5, 101.0], dedans=[False, True, False],
                         sol=[100.0, 100.5, 101.0])
    assert coupe.cote_entre(coupe.redresse(pente), 0, 1, ecarts=True) == "10,0 m · Δh +1,00 m"
    assert coupe.cote_entre(pente, 0, 1) == "10,0 m · Δz +1,50 m"
    assert coupe.lecture_marque(p, 1) == "à 5,0 m de A · altitude 100,50 m · +0,50 m par rapport au sol"
    assert coupe.lecture_marque(p, 2) == "à 10,0 m de A · sans donnée"
    texte = coupe.texte_des_marques(p, [1, 3])
    assert texte.startswith("Marque 1 à 5,0 m de A") and "1 → 2 : 10,0 m, Δz +0,50 m, pente +5,0 %" in texte
    assert coupe.texte_des_marques(p, []) == ""


def test_les_marques_suivent_la_meme_coupe_seulement():
    from src.app.services import coupe

    p = _profil_marques()
    assert coupe.marques_gardees([1, 3], p, _profil_marques()) == [1, 3]
    autre = coupe.Profil(distances=[0.0, 5.0, 10.0], altitudes=[1.0, 2.0, 3.0], dedans=[False] * 3)
    assert coupe.marques_gardees([1, 3], p, autre) == []
    assert coupe.marques_gardees([1], None, p) == []


def test_couleur_de_couche_lisible_sur_un_fond_sombre():
    """Un bleu foncé sur le fond d'un QGIS sombre s'éclaircit ; sur un fond clair, la couleur reste celle de la carte."""
    bleu, sombre, blanc = (20, 30, 90), (30, 30, 30), (255, 255, 255)
    assert coupe.contraste(coupe.teinte_lisible(bleu, sombre), sombre) >= coupe.CONTRASTE_MINIMAL
    assert coupe.teinte_lisible((230, 140, 40), sombre) == (230, 140, 40)
    assert coupe.teinte_lisible((255, 255, 0), blanc) == (255, 255, 0)
