"""Mesures et sorties de la coupe, sur un terrain synthétique : un versant régulier portant une butte ronde de
1 m et un talus rectiligne de 0,5 m. Chaque mesure doit retrouver ce qui a été posé."""
from __future__ import annotations

import math

import pytest

np = pytest.importorskip("numpy")
shapely = pytest.importorskip("shapely")
from shapely.geometry import LineString, Point  # noqa: E402

from app.services import coupe as cp  # noqa: E402
from app.services import coupe_mesures as cm  # noqa: E402
from app.services import relief_detections as rd  # noqa: E402

RES = 0.5
CENTRE = (100.0, 100.0)


@pytest.fixture(scope="module")
def mnt():
    """200 × 200 m, pente de 5 % vers l'est ; butte de 1 m (gaussienne, écart-type 4 m) au centre ; talus de
    0,5 m (écart-type 1,5 m) le long de y = 40, de x = 20 à 180."""
    n = int(200 / RES)
    X, Y = np.meshgrid((np.arange(n) + 0.5) * RES, 200.0 - (np.arange(n) + 0.5) * RES)
    z = 50.0 + 0.05 * X
    z += 1.0 * np.exp(-((X - CENTRE[0]) ** 2 + (Y - CENTRE[1]) ** 2) / (2 * 4.0 ** 2))
    z += 0.5 * np.exp(-((Y - 40.0) ** 2) / (2 * 1.5 ** 2)) * ((X > 20) & (X < 180))
    return rd.Raster.depuis_tableau(z, 0.0, 200.0, RES)


@pytest.fixture(scope="module")
def butte():
    return Point(*CENTRE).buffer(10.0)


def _coupe(mnt, butte):
    return cp.profil(mnt, ((70.0, 100.1), (130.0, 100.1)), butte)


# ── mesures automatiques ─────────────────────────────────────────────────────────────────────────────

def test_mesures_auto_retrouvent_la_butte(mnt, butte):
    m = cm.mesures_auto(_coupe(mnt, butte))
    assert m is not None
    assert m.hauteur == pytest.approx(1.0, abs=0.06)
    # Largeur à mi-hauteur d'une gaussienne : 2,355 × écart-type = 9,4 m.
    assert m.largeur_mi_hauteur == pytest.approx(9.4, abs=0.3)
    assert m.pente_gauche_pct == pytest.approx(m.pente_droite_pct, rel=0.25)
    assert m.marques() == sorted(m.marques()) and len(m.marques()) == 3
    assert m.texte().startswith("Hauteur max +") and "largeur à mi-hauteur 9," in m.texte()


def test_mesures_auto_d_un_creux_parlent_de_profondeur(mnt):
    z = np.full((200, 200), 10.0)
    X, Y = np.meshgrid((np.arange(200) + 0.5) * RES, 100.0 - (np.arange(200) + 0.5) * RES)
    z -= 0.8 * np.exp(-((X - 50) ** 2 + (Y - 50) ** 2) / (2 * 3.0 ** 2))
    p = cp.profil(rd.Raster.depuis_tableau(z, 0.0, 100.0, RES), ((25.0, 50.1), (75.0, 50.1)), Point(50, 50).buffer(8))
    m = cm.mesures_auto(p)
    assert m.hauteur == pytest.approx(-0.8, abs=0.05) and m.texte().startswith("Profondeur max −0,")


def test_pas_de_mesure_auto_sans_ligne_de_sol(mnt):
    assert cm.mesures_auto(cp.profil(mnt, ((70.0, 100.1), (130.0, 100.1)), None)) is None


# ── coupe en bande ───────────────────────────────────────────────────────────────────────────────────

def test_la_bande_moyenne_le_bruit(butte):
    alea = np.random.default_rng(1)
    n = 400
    X, Y = np.meshgrid((np.arange(n) + 0.5) * RES, 200.0 - (np.arange(n) + 0.5) * RES)
    bruit = alea.normal(0.0, 0.10, (n, n))
    z = 50.0 + 0.2 * np.exp(-((X - 100) ** 2 + (Y - 100) ** 2) / (2 * 6.0 ** 2)) + bruit
    terrain = rd.Raster.depuis_tableau(z, 0.0, 200.0, RES)
    segment = ((70.0, 100.1), (130.0, 100.1))
    simple, bande = cp.profil(terrain, segment, butte), cm.profil_en_bande(terrain, segment, butte, 10.0)

    def rugosite(p):
        hors = [z_ - s for z_, s, d in zip(p.altitudes, p.sol, p.dedans) if not d]
        return float(np.std(hors))

    assert rugosite(bande) < rugosite(simple) / 2
    assert bande.enveloppe is not None and len(bande.enveloppe[0]) == len(bande.altitudes)
    assert all(b <= m <= h for b, m, h in zip(bande.enveloppe[0], bande.altitudes, bande.enveloppe[1]))
    assert cm.profil_en_bande(terrain, segment, butte, 0).enveloppe is None      # largeur nulle : la ligne seule


def test_redresse_garde_l_enveloppe_et_les_positions(mnt, butte):
    p = cp.redresse(cm.profil_en_bande(mnt, ((70.0, 100.1), (130.0, 100.1)), butte, 5.0))
    assert p.enveloppe is not None and p.xy is not None
    assert max(p.enveloppe[1]) == pytest.approx(1.0, abs=0.1)


# ── trait brisé, profil en long ──────────────────────────────────────────────────────────────────────

def test_profil_le_long_d_un_trait_brise(mnt):
    p = cm.profil_le_long(mnt, [(20.0, 20.0), (60.0, 20.0), (60.0, 60.0)])
    assert p.longueur == pytest.approx(80.0)
    assert len(p.xy) == len(p.distances) and p.xy[-1] == (60.0, 60.0)
    assert p.sol is None and not any(p.dedans)
    assert p.point(40.0) == pytest.approx((60.0, 20.0), abs=RES)
    assert p.altitudes[0] == pytest.approx(51.0, abs=0.05)                      # 50 + 5 % × 20 m


def test_deux_points_rendent_le_profil_simple(mnt, butte):
    a, b = (70.0, 100.1), (130.0, 100.1)
    assert cm.profil_le_long(mnt, [a, b], butte).altitudes == cp.profil(mnt, (a, b), butte).altitudes


# ── coupes empilées ──────────────────────────────────────────────────────────────────────────────────

def test_coupes_empilees_d_un_talus(mnt):
    axe = LineString([(30.0, 40.0), (170.0, 40.0)])
    emprise = axe.buffer(3.0, cap_style=2)
    p = cm.coupes_empilees(mnt, emprise, axe)
    assert p is not None and p.en_ecarts and len(p.empilees) >= 20
    assert max(p.altitudes) == pytest.approx(0.5, abs=0.06)                     # la médiane retrouve le talus
    assert p.sol == [0.0] * len(p.distances)
    # Le trait de chaque coupe, pour la carte : autant que de coupes, tous en travers de l'axe (ici nord-sud).
    assert len(p.traits) == len(p.empilees)
    assert all(abs(a[0] - b[0]) < 1e-6 and abs(a[1] - b[1]) > 20 for a, b in p.traits)
    assert cp.redresse(p).traits == p.traits
    assert "relief médian +0,5" in cm.constance(p).replace("+0,49", "+0,5").replace("+0,50", "+0,5")


def test_tout_le_faisceau_et_le_voile_tiennent_dans_la_plage(mnt, butte):
    """2026-12-19 : sur un talus variable, les coupes plus hautes que la médiane sortaient du cadre."""
    p = cp.Profil(distances=[0.0, 1.0, 2.0], altitudes=[0.0, 0.4, 0.0], dedans=[False, True, False], sol=[0.0, 0.0, 0.0],
                  empilees=[[0.0, 0.1, 0.0], [-0.05, 0.71, 0.0]])
    assert p.plage() == (-0.05, 0.71)
    bande = cm.profil_en_bande(mnt, ((70.0, 95.1), (130.0, 95.1)), butte, 10.0)
    bas, haut = bande.plage()
    assert bas <= min(bande.enveloppe[0]) and haut >= max(bande.enveloppe[1]) > max(bande.altitudes)


def test_coupes_empilees_refusees_sur_un_trace_trop_court(mnt):
    axe = LineString([(30.0, 40.0), (38.0, 40.0)])
    assert cm.coupes_empilees(mnt, axe.buffer(3.0, cap_style=2), axe) is None


# ── volume ───────────────────────────────────────────────────────────────────────────────────────────

def test_volume_de_la_butte(mnt, butte):
    v = cm.volume(mnt, butte)
    # Volume d'une gaussienne : 2π × hauteur × écart-type² = 100,5 m³ ; 95 % dans un rayon de 10 m.
    assert v.remblai_m3 == pytest.approx(2 * math.pi * 1.0 * 16.0 * 0.956, rel=0.12)
    assert v.deblai_m3 < 3.0
    assert "au-dessus du sol" in v.texte() and "±" in v.texte()


def test_volume_dans_le_bruit_n_est_pas_chiffre():
    assert "non mesurable" in cm.Volume(2.0, 1.0, 5.0).texte()


def test_volume_jamais_sans_marge():
    assert cm.Volume(96.0, 0.0, 0.2).texte() == "Volume ≈ 96 m³ au-dessus du sol (± moins de 1)"
    assert cm.Volume(96.0, 0.0, 12.0).texte() == "Volume ≈ 96 m³ au-dessus du sol (± 12)"
    assert cm.Volume(0.0, 4.2, 0.6).texte() == "Volume ≈ 4,2 m³ au-dessous du sol (± 0,6)"


# ── parcours ─────────────────────────────────────────────────────────────────────────────────────────

FICHES = [cm.Fiche(1, 0, 0, "probable", 0.7, 0.2, "", "bosse"), cm.Fiche(2, 100, 0, "douteux", 0.15, 1.2, "peut-être", ""),
          cm.Fiche(3, 5, 0, "douteux", 0.10, None, "", "creux"), cm.Fiche(4, 95, 0, "possible", 0.3, -0.9, "oui", "")]


def test_parcours_par_doute_relief_et_proximite():
    assert cm.parcours(FICHES) == [1, 2, 3, 4]
    assert cm.parcours(FICHES, "douteux") == [3, 2, 4, 1]
    assert cm.parcours(FICHES, "relief") == [2, 4, 1, 3]                         # sans relief : à la fin
    assert cm.parcours(FICHES, "proche") == [1, 3, 4, 2]


def test_parcours_par_lot():
    assert cm.parcours(FICHES, lot="douteux") == [2, 3]
    assert cm.parcours(FICHES, lot="peut-etre") == [2]
    assert cm.parcours(FICHES, "relief", "sans-forme") == [2, 4]
    assert {cle for cle, _l in cm.ORDRES} == {"couche", "douteux", "relief", "proche"}


# ── comparer, profil type ────────────────────────────────────────────────────────────────────────────

def test_fantome_centre_sur_l_emprise(mnt, butte):
    d, v, legende = cm.fantome(_coupe(mnt, butte), "détection 12")
    k = max(range(len(v)), key=lambda i: v[i])
    assert abs(d[k]) < 1.0 and v[k] == pytest.approx(1.0, abs=0.06) and legende == "détection 12"


def test_profil_type_demande_cinq_coupes(mnt, butte):
    p = _coupe(mnt, butte)
    assert cm.profil_type([p] * 4) is None
    d, v, legende = cm.profil_type([p] * 6)
    assert max(v) == pytest.approx(1.0, abs=0.06) and "6 validées" in legende and d[0] == -d[-1]


# ── échelle ──────────────────────────────────────────────────────────────────────────────────────────

def test_plage_a_exageration_fixe(mnt, butte):
    p = cp.redresse(_coupe(mnt, butte))
    bas, haut = cm.plage_a_exageration(p, 600.0, 200.0, 5)
    assert haut - bas == pytest.approx(200.0 / (5 * 600.0 / 60.0))              # 4 m de haut pour 60 m de long
    assert cm.plage_a_exageration(p, 600.0, 200.0, 0) is None


@pytest.mark.parametrize("etendue, attendu", [(60.0, 10.0), (240.0, 50.0), (4.0, 1.0), (0.9, 0.2)])
def test_barre_d_echelle_ronde(etendue, attendu):
    assert cm.barre(etendue) == pytest.approx(attendu)


def test_libelles_d_echelle():
    assert cm.libelle_barre(10.0) == "10 m" and cm.libelle_barre(0.2) == "20 cm"
    assert cm.libelle_exageration(0).endswith("ajustées au dessin") and cm.libelle_exageration(5) == "Hauteurs × 5"


# ── exports ──────────────────────────────────────────────────────────────────────────────────────────

def test_csv_une_ligne_par_echantillon(mnt, butte):
    p = _coupe(mnt, butte)
    lignes = cm.csv_du_profil(p).strip().split("\n")
    assert lignes[0].split(";") == list(cm.COLONNES_CSV) and len(lignes) == len(p.distances) + 1
    milieu = lignes[len(lignes) // 2].split(";")
    assert milieu[6] == "oui" and "," in milieu[3] and "." not in milieu[3]
    assert lignes[1].split(";")[6] == "non"


def test_csv_des_coupes_empilees_sans_altitude(mnt):
    axe = LineString([(30.0, 40.0), (170.0, 40.0)])
    ligne = cm.csv_du_profil(cm.coupes_empilees(mnt, axe.buffer(3.0, cap_style=2), axe)).split("\n")[1].split(";")
    assert ligne[3] == "" and ligne[5] != ""


def test_dxf_porte_les_trois_calques(mnt, butte):
    dxf = cm.dxf_du_profil(_coupe(mnt, butte))
    assert dxf.startswith("0\nSECTION\n2\nENTITIES") and dxf.rstrip().endswith("EOF")
    for calque in ("TERRAIN", "SOL", "EMPRISE"):
        assert f"8\n{calque}\n" in dxf
    assert dxf.count("POLYLINE") == dxf.count("SEQEND") == 4


def test_dxf_dit_ce_que_sont_ses_hauteurs(mnt, butte):
    """Un dessin exagéré ou redressé passait pour le vrai profil : rien, dans le fichier, ne le disait."""
    dxf = cm.dxf_du_profil(_coupe(mnt, butte), 10, "Tumulus n° 1 · Grand axe", retiree=True)
    assert dxf.isascii() and "\necarts a la ligne de sol, hauteurs x 10\n" in dxf and "\nTumulus no 1 - Grand axe\n" in dxf
    assert "\naltitudes\n" in cm.dxf_du_profil(_coupe(mnt, butte))


# ── nuage, planche ───────────────────────────────────────────────────────────────────────────────────

def test_hauteur_de_vegetation_au_dessus_du_terrain(mnt, butte):
    p = _coupe(mnt, butte)
    terrain = p.altitudes[10]
    points = [(p.distances[10], terrain + 12.4, "#ef6c00"), (p.distances[10], terrain, "#2e7d32"),
              (p.distances[20], p.altitudes[20] + 3.0, "#9ccc65")]
    assert cm.hauteur_de_vegetation(p, points, "#2e7d32") == pytest.approx(12.4, abs=0.05)
    assert cm.hauteur_de_vegetation(p, points[1:2], "#2e7d32") is None


def test_lignes_de_planche_sans_champ_vide():
    lignes = cm.lignes_de_planche("Tumulus", 12, {"fiabilite": "probable", "relief_m": 0.71, "forme": "bosse",
                                                   "diametre_m": 15.0, "validation": "non",
                                                   cp.CHAMP_RAISON: "végétation", cp.CHAMP_NOTE: None},
                                  mesures="Hauteur max +0,71 m", centre=(605123.4, 6843987.6), crs="EPSG:2154")
    assert lignes[0] == "Tumulus · n° 12" and "Fiabilité : probable" in lignes
    assert "Verdict : non (végétation)" in lignes and not any(ligne.startswith("Note") for ligne in lignes)
    assert lignes[-1] == "Centre : 605123 ; 6843988 (EPSG:2154)"
    assert cm.lignes_de_planche("Trait", None, {}) == ["Trait"]


# ── coupe en travers déplacée le long du tracé ───────────────────────────────────────────────────────

def test_la_coupe_en_travers_glisse_le_long_du_trace(mnt):
    """Retour de l'utilisateur (2026-12-19) : « pour talus et fossé, il faut que je puisse déplacer le plan de
    coupe le long ». Les trois coupes proposées en sont les positions 0,25, 0,5 et 0,75."""
    axe = LineString([(30.0, 40.0), (170.0, 40.0)])
    emprise = axe.buffer(3.0, cap_style=2)
    proposees = rd.coupes_d_une_emprise(emprise, RES, (0.0, 200.0), axe=axe)
    for part, attendue in zip(cm.POSITIONS_RAPIDES, proposees):
        assert cm.coupe_en_travers(emprise, axe, part, RES, (0.0, 200.0)) == attendue
    (x0, y0), (x1, y1) = cm.coupe_en_travers(emprise, axe, 0.9, RES, (0.0, 200.0))
    assert x0 == pytest.approx(30.0 + 0.9 * 140.0, abs=0.2) and x1 == pytest.approx(x0)   # un quart de pixel d'écart au plus and abs(y1 - y0) >= 30.0
    # Aux deux bouts, la coupe reste à 1 m du bout : elle a toujours une direction.
    assert cm.coupe_en_travers(emprise, axe, 0.0, RES)[0][0] == pytest.approx(31.0, abs=0.2)
    assert cm.coupe_en_travers(emprise, axe, 1.0, RES)[0][0] == pytest.approx(169.0, abs=0.2)
    assert cm.coupe_en_travers(emprise, None, 0.5, RES) is None
    assert cm.longueur_du_trace(axe) == pytest.approx(140.0) and cm.longueur_du_trace(None) == 0.0


def test_point_du_trace_pour_centrer_la_coupe_libre():
    axe = LineString([(30.0, 40.0), (170.0, 40.0)])
    assert cm.point_du_trace(axe, 0.5) == pytest.approx((100.0, 40.0))
    assert cm.point_du_trace(axe, 1.4) == pytest.approx((170.0, 40.0)) and cm.point_du_trace(None, 0.5) is None


def test_nom_de_la_coupe_en_travers():
    assert cm.nom_en_travers(0.5, 140.0) == "Au milieu" and cm.nom_en_travers(0.25, 140.0) == "Au quart"
    assert cm.nom_en_travers(0.9, 140.0) == "En travers à 126 m"


# ── retirer la pente d'un trait tracé ────────────────────────────────────────────────────────────────

def test_un_trait_trace_recoit_sa_pente_d_ensemble(mnt):
    """Retour de l'utilisateur (2026-12-19) : « pourquoi quand je trace une coupe moi-même, je ne peux pas
    retirer la pente ? ». Sans structure désignée, la pente retirée est celle de tout le trait, et c'est dit."""
    p = cm.avec_pente_d_ensemble(cm.profil_le_long(mnt, [(20.0, 20.0), (80.0, 20.0)]))      # versant nu, 5 %
    assert p.sol is not None and p.sol_d_ensemble and not any(p.dedans)
    assert max(abs(z - s) for z, s in zip(p.altitudes, p.sol)) < 0.01                       # un plan : rien ne dépasse
    assert (p.sol[-1] - p.sol[0]) / p.longueur == pytest.approx(0.05, abs=1e-3)
    assert cp.redresse(p).sol_d_ensemble and cm.mesures_auto(p) is None                     # pas de mesure sans structure


def test_la_structure_designee_entre_deux_marques_donne_une_vraie_ligne_de_sol(mnt):
    """Sur la butte de 1 m : la pente d'ensemble, tirée vers la butte, sous-estime son relief ; la structure
    désignée de part et d'autre le retrouve, et les mesures automatiques deviennent possibles."""
    trait = [(75.0, 100.1), (125.0, 100.1)]
    ensemble = cm.avec_pente_d_ensemble(cm.profil_le_long(mnt, trait))
    sommet_ensemble = max(z - s for z, s in zip(ensemble.altitudes, ensemble.sol))
    designee = cm.avec_structure_entre(cm.profil_le_long(mnt, trait), 13.0, 37.0, RES)
    assert designee.sol is not None and not designee.sol_d_ensemble and designee.emprise() == pytest.approx((13.0, 37.0))
    mesures = cm.mesures_auto(designee)
    assert mesures.hauteur == pytest.approx(1.0, abs=0.06)
    assert sommet_ensemble < mesures.hauteur - 0.15                                         # sous-estimé d'au moins 15 cm
    # Les bornes dans l'autre sens, et une structure collée au bout du trait : pas de ligne de sol, sans erreur.
    assert cm.avec_structure_entre(cm.profil_le_long(mnt, trait), 37.0, 13.0, RES).emprise() == pytest.approx((13.0, 37.0))
    assert cm.avec_structure_entre(cm.profil_le_long(mnt, trait), 0.0, 37.0, RES).sol is None


def test_contour_de_la_bande_autour_du_trait():
    """Retour de l'utilisateur (2026-12-19) : montrer sur la carte la largeur de la coupe en bande."""
    from shapely.geometry import Polygon

    coins = cm.contour_de_la_bande(((0.0, 0.0), (40.0, 30.0)), 10.0)           # trait de 50 m
    bande = Polygon(coins)
    assert len(coins) == 4 and bande.area == pytest.approx(500.0)
    assert bande.centroid.coords[0] == pytest.approx((20.0, 15.0))
    assert LineString([(0.0, 0.0), (40.0, 30.0)]).hausdorff_distance(bande.exterior) == pytest.approx(5.0)
    assert cm.contour_de_la_bande(((0.0, 0.0), (40.0, 30.0)), 0) == [] and cm.contour_de_la_bande(((1.0, 1.0), (1.0, 1.0)), 5) == []


# ── cadrer la carte ──────────────────────────────────────────────────────────────────────────────────

def test_cadre_de_la_carte_autour_de_l_objet():
    """Séance du 2026-12-22 dans le QGIS de l'utilisateur (« la détection affichée et celle montrée dans le
    graph ne correspondent pas niveau position ») : une couche en degrés cadrait la carte sur 120 **degrés**
    (49 700 km de large), et un talus de 140 m se perdait dans un carré de 560 m, étiré par une carte large."""
    # Structure compacte de 20 m : le minimum de 120 m, centré sur elle.
    assert cm.cadre((600090.0, 6800090.0, 600110.0, 6800110.0)) == (600040.0, 6800040.0, 600160.0, 6800160.0)
    # Talus de 140 m sur 6 : quatre fois sa longueur en largeur, le minimum en hauteur — plus un carré.
    x0, y0, x1, y1 = cm.cadre((600030.0, 6800037.0, 600170.0, 6800043.0))
    assert (x1 - x0, y1 - y0) == (560.0, 120.0)
    # Un point (emprise nulle) sur une carte en degrés : 120 m convertis, pas 120 degrés.
    x0, y0, x1, y1 = cm.cadre((2.5, 48.0, 2.5, 48.0), en_degres=True)
    assert (x1 - x0) == pytest.approx(120.0 / 111320.0) and (x1 - x0) < 0.01


def test_un_trait_en_plusieurs_clics_nomme_chacun_de_ses_points(mnt):
    """Demande de l'utilisateur (2026-12-22) : « ajoute des lettres si j'ajoute des clics à la coupe »."""
    points = [(20.0, 20.0), (60.0, 20.0), (60.0, 60.0), (90.0, 60.0)]
    p = cm.profil_le_long(mnt, points, nommer_les_sommets=True)
    assert p.sommets == pytest.approx([0.0, 40.0, 80.0, 110.0]) and cp.redresse(cm.avec_pente_d_ensemble(p)).sommets == p.sommets
    assert [cm.lettre(i) for i in range(len(p.sommets))] == ["A", "B", "C", "D"] and cm.lettre(26) == "27"
    # L'axe d'un tracé (profil en long), fait de dizaines de points, n'est pas nommé.
    assert cm.profil_le_long(mnt, points).sommets is None
    assert cm.profil_le_long(mnt, points[:2], nommer_les_sommets=True).sommets is None       # deux clics : A et B suffisent


# ── A du même côté d'un tracé ────────────────────────────────────────────────────────────────────────

def test_a_reste_du_meme_cote_d_un_trace_courbe():
    """Décision de l'utilisateur (2026-12-22). Un tracé en demi-cercle : lue chacune d'ouest en est, les coupes
    faisaient passer A de l'extérieur à l'intérieur du cercle."""
    arc = LineString([(100 + 50 * math.cos(math.radians(a)), 100 + 50 * math.sin(math.radians(a))) for a in range(0, 181, 5)])
    emprise = arc.buffer(3.0, cap_style=2)
    brutes = [cm.coupe_en_travers(emprise, arc, part, RES) for part in (0.05, 0.25, 0.5, 0.75, 0.95)]

    def exterieur(segment) -> bool:
        (x0, y0), (x1, y1) = segment
        return math.hypot(x0 - 100, y0 - 100) > math.hypot(x1 - 100, y1 - 100)

    assert len({exterieur(cp.de_gauche_a_droite(s)) for s in brutes}) == 2             # le défaut
    orientees = [cm.orienter(s, arc) for s in brutes]
    assert len({exterieur(s) for s in orientees}) == 1
    assert orientees[2] == cp.de_gauche_a_droite(brutes[2])                            # la coupe du milieu fait foi
    # Le même tracé parcouru à l'envers : même côté ; un trait retourné : même résultat.
    envers = LineString(list(arc.coords)[::-1])
    assert [exterieur(cm.orienter(s, envers)) for s in brutes] == [exterieur(s) for s in orientees]
    assert cm.orienter((brutes[0][1], brutes[0][0]), arc) == orientees[0]


def test_sans_trace_ou_le_long_de_lui_la_coupe_se_lit_d_ouest_en_est():
    axe = LineString([(30.0, 40.0), (170.0, 40.0)])
    assert cm.orienter(((10.0, 0.0), (0.0, 5.0)), None) == ((0.0, 5.0), (10.0, 0.0))
    assert cm.orienter(((120.0, 40.0), (80.0, 40.0)), axe) == ((80.0, 40.0), (120.0, 40.0))


@pytest.mark.parametrize("sens", [1, -1])
def test_les_coupes_empilees_ont_a_du_meme_cote_que_les_coupes_une_a_une(mnt, sens):
    axe = LineString([(30.0, 40.0), (170.0, 40.0)][::sens])
    emprise = axe.buffer(3.0, cap_style=2)
    p = cm.coupes_empilees(mnt, emprise, axe)
    une = cm.orienter(cm.coupe_en_travers(emprise, axe, 0.5, RES), axe)
    assert all((t[0][1] > t[1][1]) == (une[0][1] > une[1][1]) for t in p.traits) and p.orientation == cp.orientation(une)


def test_la_carte_sous_la_coupe_montre_la_largeur_de_la_bande():
    """Demande de l'utilisateur, 2026-12-23 : elle montrait 1 m de large sous une coupe moyennée sur 5 m."""
    from app.services import coupe_mesures as cm

    assert [cm.largeur_de_la_carte(b) for b in cm.BANDES_M] == [5, 2, 5, 10]
    assert cm.taille_de_rendu(40.0, 10.0, 900, 60) == (900, 225)          # plus haute que la place : resserrée ensuite
    long_, haut = cm.taille_de_rendu(100.0, 2.0, 900, 60)
    assert haut == 60 and abs(long_ / haut - 50.0) < 0.5                   # plus basse : rendue plus fin, jamais floue
    long_, haut = cm.taille_de_rendu(5000.0, 2.0, 900, 60)
    assert long_ == 4000 and haut >= 1


def test_le_parcours_reconnait_les_niveaux_ecrits_par_un_vrai_traitement():
    """Signalé le 2026-12-23 : « Seulement les « douteux » » ne trouvait rien parmi 88 « Douteux » ; les couches
    écrivent le libellé de la légende, avec sa majuscule, et l'essai était en minuscules."""
    from app.services import coupe_mesures as cm
    from app.services import fiabilite

    libelles = fiabilite.LABELS_FR
    fiches = [cm.Fiche(i, fiabilite=libelles[c], confiance=0.5) for i, c in enumerate(("quasi_certain", "possible", "douteux", "probable"), 1)]
    assert cm.parcours(fiches, lot="douteux") == [3]
    assert cm.parcours(fiches, "douteux") == [3, 2, 4, 1]


def test_les_lots_tiennent_dans_une_seule_entree_qui_dit_le_lot_en_cours():
    """Demande de l'utilisateur, 2026-12-23 : les options « Seulement … » réunies dans une seule."""
    from app.services import coupe_mesures as cm

    assert not any("Seulement" in libelle for _cle, libelle in cm.LOTS)
    assert cm.titre_des_lots("toutes") == "Ne parcourir que…"
    assert cm.titre_des_lots("sans-forme") == "Ne parcourir que : celles sans relief net (ni bosse ni creux)"


def test_les_lots_du_parcours_et_leur_nombre():
    from app.services import coupe_mesures as cm

    fiches = [cm.Fiche(1, fiabilite="Douteux", validation="oui", forme="bosse", note="à dater"),
              cm.Fiche(2, fiabilite="Probable", validation="non", aussi="Charbonnières (probable)"),
              cm.Fiche(3, fiabilite="Probable", validation="peut-être", forme="creux", contexte="mare à 6 m"),
              cm.Fiche(4, fiabilite="Douteux", forme="creux", note="  ", sur_la_carte=True)]
    attendu = {"toutes": [1, 2, 3, 4], "oui": [1], "non": [2], "peut-etre": [3], "note": [1], "douteux": [1, 4],
               "sans-forme": [2], "double": [2], "contexte": [3], "visibles": [4]}
    assert {cle: cm.parcours(fiches, lot=cle) for cle, _l in cm.LOTS} == attendu
    assert cm.compte_des_lots(fiches) == {cle: len(v) for cle, v in attendu.items()}
    assert set(cm.TITRES_DES_LOTS) <= {cle for cle, _l in cm.LOTS} and set(cm.VERDICT_DU_LOT) <= set(attendu)
