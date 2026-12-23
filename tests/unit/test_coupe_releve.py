"""Les mesures nommées d'une coupe (« Mesurer ▾ », bandeau) sur des terrains de forme connue."""
import math

import numpy as np
import pytest
from shapely.geometry import Point

from app.services import coupe as cp
from app.services import coupe_mesures as cm
from app.services import coupe_releve as cr
from app.services import relief_detections as rd

R = 0.5


def _profil(f, longueur=60.0, de=20.0, a=40.0):
    d = [i * R for i in range(int(longueur / R) + 1)]
    p = cp.Profil(d, [f(x) for x in d], [de <= x <= a for x in d])
    p.sol = cp.ligne_de_sol(p.distances, p.altitudes, p.dedans, R)
    return p


def _butte(x, c=30.0, demi=8.0, h=1.0):
    return h * (1 + math.cos(math.pi * (x - c) / demi)) / 2 if abs(x - c) < demi else 0.0


def test_menu_dans_le_meme_ordre_et_chaque_mesure_a_son_aide():
    cles = [c for c, _n, _k in cr.MESURES]
    assert len(cles) == len(set(cles)) == 11 and set(cr.AIDES) == set(cles)
    assert cr.du_bandeau("") == ("haut", "mi", "flanc") == cr.du_bandeau("haut")
    assert cr.du_bandeau("vol") == ("haut", "mi", "flanc", "vol")


def test_une_raison_commune_ne_se_lit_qu_une_fois():
    """Coupe libre trop courte : « pas de ligne de sol » était répété pour chacune des trois mesures."""
    trois = [cr.Releve("haut", raison="pas de sol"), cr.Releve("mi", raison="pas de sol"), cr.Releve("vol", valeur="≈ 9 m³"),
             cr.Releve("flanc", raison="pas de sol"), cr.Releve("replat", raison="aucun")]
    assert cr.regrouper(trois) == [("Hauteur, Mi-hauteur, Flancs", "", "pas de sol"), ("Volume", "≈ 9 m³", ""), ("Replat", "", "aucun")]
    assert cr.regrouper(trois, courts=False)[0][0] == "Hauteur ou profondeur, largeur à mi-hauteur, pente des flancs"


def test_une_butte():
    p = _profil(lambda x: 100 + _butte(x))
    assert cr.relever("haut", p, R).valeur == "+1,00 m ± 0,01"
    assert cr.relever("mi", p, R).valeur == "8,0 m"
    au_pied = float(cr.relever("base", p, R).valeur[:-2].replace(",", "."))
    assert 12.0 < au_pied < 14.0                    # plus large que la mi-hauteur, dans les 16 m de la butte
    haut, bas = cr.section(p)
    assert haut == pytest.approx(8.0, abs=0.05) and bas == pytest.approx(0.0, abs=0.01)
    assert cr.relever("corde", p, R).valeur == "+1,00 m"
    assert cr.relever("reliefs", p, R).valeur == "+1,00 m, pas de creux"
    assert cr.relever("replat", p, R).raison and cr.relever("sillons", p, R).raison


def _trapeze(x):
    """1 m de haut, plat de 24 à 36 m, flancs de 4 m : 25 % de chaque côté."""
    return min(max(1.0 - max(abs(x - 30.0) - 6.0, 0.0) / 4.0, 0.0), 1.0)


def test_flancs_d_un_sommet_plat():
    """La pente allait jusqu'au premier point du plat, donc tout le plat comptait d'un côté : « A 50 % · B 12 % »."""
    p = _profil(lambda x: 100 + 2 * _trapeze(x), de=18.0, a=42.0)
    m = cm.mesures_auto(p)
    assert m.pente_gauche_pct == pytest.approx(50, abs=3) and m.pente_droite_pct == pytest.approx(50, abs=3)
    fond = cm.mesures_auto(_profil(lambda x: 100 - _trapeze(x), de=18.0, a=42.0))
    assert fond.pente_gauche_pct == pytest.approx(25, abs=2) and fond.pente_droite_pct == pytest.approx(25, abs=2)
    pointe = cm.mesures_auto(_profil(lambda x: 100 + max(0.0, 1 - abs(x - 30) / 8), de=20.0, a=40.0))
    assert pointe.pente_gauche_pct == pytest.approx(12.5, abs=1) and pointe.pente_droite_pct == pytest.approx(12.5, abs=1)
    trait = cr.relever("flanc", p, R).traits
    assert len(trait) == 2 and trait[0][-1][0] == pytest.approx(24, abs=0.6) and trait[1][0][0] == pytest.approx(36, abs=0.6)


def test_largeurs_interrompues_par_un_trou_de_donnee():
    """Un trou sur un flanc : la largeur s'arrêtait au bord du trou, et passait pour vraie."""
    p = _profil(lambda x: math.nan if 24.0 <= x <= 27.0 else 100 + _butte(x))
    assert cm.mesures_auto(p).largeur_mi_hauteur is None
    for cle in ("mi", "base"):
        r = cr.relever(cle, p, R)
        assert not r.valeur and r.raison == cr.INTERROMPU and not r.traits
    assert cr.relever("haut", p, R).valeur.startswith("+1,00 m")
    assert "largeur" not in cm.mesures_auto(p).texte()


def test_une_mesure_porte_ce_qui_la_dessine():
    p = _profil(lambda x: 100 + _butte(x))
    (bas, haut), = cr.relever("haut", p, R).traits
    assert bas[0] == haut[0] == 30.0 and haut[1] - bas[1] == pytest.approx(1.0, abs=0.01)
    (g, d), = cr.relever("mi", p, R).traits
    assert (g[0], d[0]) == pytest.approx((26.0, 34.0))


def test_talus_et_fosse_les_deux_reliefs():
    p = _profil(lambda x: 50 + _butte(x, 26, 4, 0.8) - _butte(x, 34, 4, 1.0))
    assert cr.relever("haut", p, R).valeur.startswith("−1,00")          # la seule hauteur tait le talus
    texte = cr.relever("reliefs", p, R).valeur
    assert "+0,8" in texte and "−1,0" in texte and "8,0 m l'un de l'autre" in texte
    haut, bas = cr.section(p)
    assert haut == pytest.approx(3.2, abs=0.2) and bas == pytest.approx(4.0, abs=0.2)


def test_replat_d_une_charbonniere_sur_pente():
    p = _profil(lambda x: 100 - 0.2 * (x if x < 25 else 25 if x < 35 else x - 10), de=20, a=40)
    i, j, pente = cr.replat(p)
    assert 9.0 <= p.distances[j] - p.distances[i] <= 13.0 and abs(pente) < 0.1
    assert cr.relever("replat", _profil(lambda x: 100 - 0.2 * x), R).raison == "le versant ne s'aplanit pas entre les pieds"


def test_marche_d_un_rideau():
    p = _profil(lambda x: 100.0 if x < 28 else 98.5 if x > 32 else 100 - 1.5 * (x - 28) / 4, de=27, a=33)
    assert cr.relever("marche", p, R).valeur == "1,50 m, plus bas côté B"


def test_sillons_reguliers():
    p = _profil(lambda x: 100 + 0.15 * math.sin(2 * math.pi * x / 8), longueur=80, de=10, a=70)
    pas, relief = cr.sillons(p)
    assert pas == pytest.approx(8.0, abs=0.5) and relief == pytest.approx(0.3, abs=0.03)


def test_un_relief_dans_le_bruit_est_dit():
    alea = np.random.default_rng(3)
    p = _profil(lambda x: 100 + _butte(x, h=0.12) + float(alea.normal(0, 0.06)))
    assert cr.DANS_LE_BRUIT in cr.relever("haut", p, R).valeur
    assert cr.dans_le_bruit(0.09, 0.0) and not cr.dans_le_bruit(0.5, 0.05)


def test_les_pieds_se_deplacent_sans_se_croiser_ni_manger_le_terrain():
    p = _profil(lambda x: 100 + _butte(x))
    bornes = cr.bornes_des_pieds(p, R)
    assert bornes == (2.5, 57.5)
    assert cr.deplacer((20, 40), 0, -5, bornes, R) == (2.5, 40) and cr.deplacer((20, 40), 0, 55, bornes, R) == (39.0, 40)
    for de, a in (bornes, (25.0, 35.0)):
        q = cr.avec_pieds(p, de, a, R)
        assert q.sol is not None and q.emprise() == (de, a)
    assert p.emprise() == (20.0, 40.0)              # la coupe d'origine n'est pas touchée
    assert cr.bornes_des_pieds(_profil(lambda x: 0.0, longueur=4, de=1, a=2), R) is None


def test_le_contour_suit_les_pieds():
    e = Point(50, 50).buffer(10)
    q = cr.contour_ajuste(e, ((20, 50), (80, 50)), (20, 40), (20, 50))
    x0, _y0, x1, _y1 = q.bounds
    assert (x0, x1) == (pytest.approx(40, abs=0.1), pytest.approx(70, abs=0.1))


def test_signes_contraires():
    p = _profil(lambda x: 100 + _butte(x))
    assert cr.signes_contraires(-0.5, p) and not cr.signes_contraires(0.5, p)
    assert not cr.signes_contraires(None, p) and not cr.signes_contraires(-0.05, p) and not cr.signes_contraires("NULL", p)


def test_volume_et_raisons():
    p = _profil(lambda x: 100 + _butte(x))
    assert cr.relever("vol", p, R, cm.Volume(85.4, 1.0, 12.0)).valeur == "≈ 85 m³ au-dessus du sol (± 12)"
    assert cr.relever("vol", p, R, None, cr.VOLUME_D_UN_TRAIT).texte() == "Volume : — (un trait seul ne donne pas de volume)"
    p.dedans = [False] * len(p.dedans)
    assert cr.relever("haut", p, R).raison
    assert "Largeur au pied" in cr.toutes(_profil(lambda x: 100 + _butte(x)), R)


def _mnt(z):
    return rd.Raster.depuis_tableau(z, 0, z.shape[0] * R, R)


def test_le_terrain_voisin():
    n = 400
    y, x = np.mgrid[0:n, 0:n] * R
    alea = np.random.default_rng(1).normal(0, 0.02, (n, n))
    z = 100 + alea + np.exp(-((x - 100) ** 2 + (y - 100) ** 2) / 32)
    emprise = Point(100, 100).buffer(9)
    v = cr.terrain_voisin(_mnt(z), emprise)
    assert len(v.voisins) == 8 and v.relief > 0.5 and "sort nettement" in v.conclusion("relief")
    assert [p.numero for p in v.places] == list(range(1, 9)) and not any(p.raison for p in v.places)
    assert [n for n, _v in v.barres("relief")] == [0, *range(1, 9)] and v.barres("relief")[0][1] == v.relief
    assert all(p.contour.area == pytest.approx(emprise.area) and not p.contour.intersects(emprise) for p in v.places)
    assert "sort nettement" in v.conclusion("volume")
    v = cr.terrain_voisin(_mnt(z), emprise, [Point(100, 100).buffer(60).difference(Point(100, 100).buffer(12))])
    assert v.ecartes == 8 and "trop peu" in v.conclusion("relief")
    assert {p.raison for p in v.places} == {cr.PRIS} and v.ecartes_en_clair() == "Écartés : 1, 2, 3, 4, 5, 6, 7, 8 (une autre détection y est)."


def test_aucune_valeur_nulle_avec_un_signe_ou_un_sens():
    """« −0,00 m » et « 0,00 m, plus bas côté B » (banc de gestes au hasard, 2026-12-23)."""
    assert cm._signe(-0.001) == "0,00" == cm._signe(0.0) and cm._signe(-0.006) == "−0,01"
    plat = _profil(lambda x: 100.0 - 1e-5 * x)
    assert cr.relever("marche", plat, R).valeur == cr.MARCHE_NULLE
    assert cr.relever("corde", plat, R).valeur == "0,00 m"
    plat.altitudes = [100 + 1e-4 * math.sin(d) for d in plat.distances]
    assert cr.relever("sillons", plat, R).raison


def test_le_profil_type_nomme_sa_couche():
    fantome = cm.profil_type([_profil(lambda x: 100 + _butte(x)) for _ in range(cm.PROFIL_TYPE_MIN)], nom="Tumulus")
    assert fantome[2] == f"profil type de « Tumulus » ({cm.PROFIL_TYPE_MIN} validées « oui »)"


def test_bilan_de_la_selection():
    from app.services import comparaison as cmp_

    assert cmp_.bilan_de_la_selection(3, 3) == "3 objets ajoutés à la comparaison."
    assert cmp_.bilan_de_la_selection(1, 3).startswith("1 objet ajouté à la comparaison. 2 autres : pas de modèle")
    assert "ajoutés" not in cmp_.bilan_de_la_selection(0, 2)


def test_la_ligne_de_cote_sur_la_carte():
    p = _profil(lambda x: 100 + _butte(x))
    assert cr.cote_sur_la_carte(p) == []            # sans positions sur la carte
    p.xy = [(1000 + d, 500.0) for d in p.distances]
    chemin, a, b = cr.cote_sur_la_carte(p)
    assert chemin == [(1020.0, 500.0), (1040.0, 500.0)]     # droite : ses deux bouts suffisent
    assert a[0][0] == a[1][0] == 1020.0 and a[0][1] != a[1][1] and b[0][0] == 1040.0       # un tiret en travers à chaque pied
    p.xy = [(1000 + min(d, 30), 500 + max(d - 30, 0)) for d in p.distances]     # un trait coudé : la cote suit le coude
    assert (1030.0, 500.0) in cr.cote_sur_la_carte(p)[0]
    p.dedans = [False] * len(p.dedans)
    assert cr.cote_sur_la_carte(p) == []
