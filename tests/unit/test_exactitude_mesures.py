"""Les mesures de la coupe contre des formes dont la valeur exacte se calcule à la main (vérification du 2026-12-23).

Chaque cas est une erreur trouvée puis recalculée à part ; aucun ne reprend le calcul du plugin comme référence."""
from __future__ import annotations

import math

import numpy as np
import pytest
from shapely.geometry import LineString, Point, box

from src.app.services import comparaison as cmp_
from src.app.services import coupe as cp
from src.app.services import coupe_mesures as cm
from src.app.services import coupe_releve as cr
from src.app.services import relief_detections as rd

X0, Y1 = 1000.0, 2000.0


def _raster(f, res=0.5, cote=100.0):
    n = int(round(cote / res))
    X, Y = np.meshgrid(X0 + (np.arange(n) + 0.5) * res, Y1 - (np.arange(n) + 0.5) * res)
    return rd.Raster.depuis_tableau(f(X - X0, Y1 - Y), X0, Y1, res)


def _p(x, y):
    """Un point donné en mètres depuis le coin nord-ouest."""
    return X0 + x, Y1 - y


def _cone(h=2.0, r=10.0):
    return lambda x, y: 80 + np.clip(h * (1 - np.hypot(x - 50, y - 50) / r), 0, None)


def test_flanc_la_pente_d_un_fosse_ou_qu_il_tombe_sur_la_grille():
    """Prise sur les points de terrain les plus proches des 10 et 90 %, la pente d'un flanc de 2 m (40 %) se lisait de
    33 à 40 % selon la place du fossé sur la grille. Il reste ce que perd un terrain au pas de 50 cm : ses arêtes."""
    for decalage in np.arange(0, 0.5, 0.05):
        c = 50 + decalage
        mnt = _raster(lambda x, y: 80 - 0.8 * np.clip((4 - np.abs(x - c)) / 2, 0, 1))
        m = cm.mesures_auto(cp.profil(mnt, (_p(25.1, 50.1), _p(75.1, 50.1)), box(*_p(c - 4, 60), *_p(c + 4, 40))))
        assert m.pente_gauche_pct == pytest.approx(40, rel=0.11) and m.pente_droite_pct == pytest.approx(40, rel=0.11), decalage


def test_flanc_un_talus_de_trois_metres():
    """33,3 % : lus jusqu'à 30,1."""
    for decalage in np.arange(0, 0.5, 0.05):
        c = 50 + decalage
        mnt = _raster(lambda x, y: 80 + np.clip((8 - np.abs(x - c)) / 3, 0, 1))
        m = cm.mesures_auto(cp.profil(mnt, (_p(25.1, 50.1), _p(75.1, 50.1)), box(*_p(c - 8, 60), *_p(c + 8, 40))))
        assert m.pente_gauche_pct == pytest.approx(33.3, rel=0.055), decalage


def test_la_fleche_va_d_un_bord_a_l_autre():
    """Un disque de 50 m se lisait 49,0 m : du premier au dernier point du terrain dedans, pas d'un bord à l'autre."""
    for res in (0.5, 1.0):
        p = cp.profil(_raster(_cone(2, 25), res), (_p(5.2, 50), _p(95.2, 50)), Point(_p(50, 50)).buffer(25, 256))
        de, a = p.emprise()
        assert a - de == pytest.approx(50.0, abs=0.02)
        assert (cp.redresse(p).emprise()) == (de, a)
        assert cr.avec_pieds(p, 10.0, 30.0, res).emprise() == (10.0, 30.0)


def test_profondeur_entre_les_bords_d_un_fosse_plat():
    """0,80 m, lus 0,70 : les bords étaient pris un pas trop loin dans le flanc. Il manque encore ce que le terrain au pas
    de 50 cm arrondit à l'arête."""
    f = lambda x, y: 80 - 0.8 * np.clip((4 - np.abs(x - 50)) / 2, 0, 1)      # noqa: E731
    p = cp.profil(_raster(f), (_p(30.1, 50), _p(70.1, 50)), box(*_p(46, 60), *_p(54, 40)))
    valeur = cr.relever("corde", p, 0.5).valeur
    assert float(valeur.split()[0].replace("−", "-").replace(",", ".")) == pytest.approx(-0.8, abs=0.07)


def test_sillons_le_meme_pas_quel_que_soit_le_nombre_de_clics():
    """Un tronçon de 0,3 m au pied de la structure donnait 3,6 m au lieu de 6 : son pas servait pour toute la coupe."""
    mnt = _raster(lambda x, y: 80 + 0.15 * np.sin(2 * np.pi * x / 6.0))
    for coupures in ((), (18.0, 18.3), (18.1, 18.4, 60.2)):
        points = [_p(x, 50) for x in (10, *coupures, 90)]
        p = cm.avec_structure_entre(cm.profil_le_long(mnt, points), 8, 72, 0.5)
        assert cr.sillons(p)[0] == pytest.approx(6.0, abs=0.26), coupures


def test_bande_a_moitie_sans_donnee():
    """Un talus d'un mètre dont le long descend de 10 %, la crête sans donnée d'un côté du trait : la moyenne ne
    prenait que l'autre moitié, plus basse, et l'alerte disparaissait."""
    def f(x, y):
        z = 80 + np.clip(1 - np.abs(x - 50) / 6, 0, None) - 0.1 * y
        return np.where((np.abs(x - 50) < 2) & (y < 50.6), np.nan, z)
    p = cm.profil_en_bande(_raster(f), (_p(25, 50), _p(75, 50)), box(*_p(44, 100), *_p(56, 0)), 10)
    for d, z in zip(p.distances, p.altitudes):
        if z == z:
            assert z == pytest.approx(80 + max(1 - abs(d - 25) / 6, 0) - 5, abs=0.03)
    assert p.partie_sans_donnee


def test_bande_de_la_largeur_demandee():
    """« 2 m » ne faisait rien sur un terrain au pas de 2 m ; « 5 m » n'en couvrait que 4 au pas de 1 m."""
    for res, largeur in ((2.0, 2), (1.0, 5), (0.5, 2), (0.5, 5), (0.5, 10)):
        p = cm.profil_en_bande(_raster(lambda x, y: 80 + 0.1 * y, res), (_p(20, 50), _p(80, 50)), None, largeur)
        bas, haut = p.enveloppe
        assert haut[10] - bas[10] == pytest.approx(0.1 * largeur, abs=1e-6), (res, largeur)


def test_volume_un_trou_se_dit():
    """Un trou de donnée comptait pour zéro, sans un mot : 226 m³ « ± moins de 1 » pour 237."""
    emprise = Point(_p(50, 50)).buffer(10, 64)

    def troue(x, y):
        z = _cone()(x, y)
        z[(np.abs(x - 50) < 2) & (np.abs(y - 45) < 2)] = np.nan
        return z
    assert "sans donnée" not in cm.volume(_raster(_cone()), emprise).texte()
    v = cm.volume(_raster(troue), emprise)
    assert v.sans_donnee_pct == pytest.approx(100 * 16 / (math.pi * 100), abs=0.6)
    assert "5 % du contour sans donnée" in v.texte()


def test_volume_les_deux_cotes_se_disent():
    """Une plateforme taillée : autant de remblai que de déblai se lisait « ≈ 55 m³ au-dessus du sol »."""
    v = cm.Volume(131.0, 77.0, 12.0)
    assert v.court()[0] == "≈ 131 m³ au-dessus et 77 m³ au-dessous du sol (± 12)"
    assert cm.Volume(131.0, 9.0, 12.0).court()[0] == "≈ 131 m³ au-dessus du sol (± 12)"
    assert cm.Volume(20.0, 77.0, 12.0).court()[0] == "≈ 77 m³ au-dessous et 20 m³ au-dessus du sol (± 12)"


def _coupe(p, volume=None):
    return cmp_.Coupe(nom="Charbonnière n° 29 · Grand axe", profil=p, points=[_p(0, 0), _p(1, 0)], crs=None, style=0, volume=volume)


def test_le_gris_du_tableau_dit_la_meme_chose_que_le_bandeau():
    """0,12 m pour une irrégularité de 0,044 : dans le bruit ; arrondie à 0,04, le tableau disait le contraire."""
    vus = set()
    for graine in range(400):
        bruit = np.random.default_rng(graine).normal(0, 0.043, 81)
        d = [0.5 * i for i in range(81)]
        dedans = [15 <= x <= 25 for x in d]
        z = [80 + (0.125 if x == 20 else 0.0 if dans else float(b)) for x, dans, b in zip(d, dedans, bruit)]
        p = cp.Profil(distances=d, altitudes=z, dedans=dedans, sol=[80.0] * 81)
        ecrit = cr.DANS_LE_BRUIT in cr.relever("haut", p, 0.5).valeur
        assert (0 in cmp_.tableau([_coupe(p)]).bruit) == ecrit, graine
        vus.add(ecrit)
    assert vus == {True, False}


def test_petits_volumes_et_petites_irregularites_au_tableau():
    """Le bandeau écrivait 2,6 m³ et ± 0,01 ; le tableau 3 et 0,00."""
    p = cp.profil(_raster(_cone()), (_p(25, 50), _p(75, 50)), Point(_p(50, 50)).buffer(10, 64))
    ligne = dict(zip(cmp_.COLONNES_MESURES, cmp_.mesures_en_texte([_coupe(p, cm.Volume(2.6, 0.0, 0.3))])[0]))
    assert (ligne["Volume (m³)"], ligne["Marge du volume (± m³)"], ligne["Irrégularité du sol (± m)"]) == ("2,6", "0,3", "0,01")
    ligne = dict(zip(cmp_.COLONNES_MESURES, cmp_.mesures_en_texte([_coupe(p, cm.Volume(96.4, 0.0, 12.2))])[0]))
    assert (ligne["Volume (m³)"], ligne["Marge du volume (± m³)"]) == ("96", "12")


def test_empilees_un_talus_qui_serpente_garde_sa_hauteur():
    """Un mètre partout ; lu à une seule position, il donnait « médian +0,16 m, de 0,00 à +1,00 »."""
    axe = LineString([_p(50 + 3 * math.sin(2 * math.pi * y / 40), y) for y in np.arange(5, 95.1, 1)])
    droit = LineString([_p(50, 5), _p(50, 95)])
    mnt = _raster(lambda x, y: 80 + np.clip(1 - np.abs(x - 50 - 3 * np.sin(2 * np.pi * y / 40)) / 2, 0, None))
    texte = cm.constance(cm.coupes_empilees(mnt, axe.buffer(5), droit))
    nombres = [float(m.replace(",", ".").replace("+", "")) for m in texte.replace("·", " ").split() if m[0] == "+"]
    assert len(nombres) == 3 and min(nombres) > 0.85, texte


def test_lecture_des_marques_dit_a_quoi_se_rapporte_la_hauteur():
    empilees = cp.Profil(distances=[0, 1], altitudes=[0.0, 0.68], dedans=[False, True], sol=[0, 0], empilees=[[0, 0.68]])
    assert "altitude" not in cp.lecture_marque(empilees, 1) and "+0,68 m par rapport au sol" in cp.lecture_marque(empilees, 1)
    trait = cp.Profil(distances=[0, 1], altitudes=[80.0, 80.93], dedans=[False, False], sol=[80, 80], sol_d_ensemble=True)
    assert "par rapport à la pente d'ensemble" in cp.lecture_marque(trait, 1)
    assert "Δh" in cp.texte_des_marques(empilees, [0, 1]) and "pente" not in cp.texte_des_marques(empilees, [0, 1])


def test_exageration_jamais_arrondie_a_l_entier():
    """« × 2 » pour 2,48 : un quart d'écart pour qui mesure sur le dessin."""
    assert [cm.fois(v) for v in (1, 2, 2.48, 2.58, 5, 9.96, 12.4, 0.8)] == ["1", "2", "2,5", "2,6", "5", "10", "12", "0,8"]


def test_glissiere_dit_ou_passe_la_coupe():
    """Tenue à un mètre des bouts, elle disait « à 0 m » et « à 94 m »."""
    assert cm.distance_en_travers(0.0, 94.12) == 1.0 and cm.distance_en_travers(1.0, 94.12) == pytest.approx(93.12)
    assert cm.distance_en_travers(0.5, 94.12) == pytest.approx(47.06) and cm.distance_en_travers(0.0, 1.2) == pytest.approx(0.6)
    assert cm.nom_en_travers(0.0, 94.12) == "En travers à 1 m"


def test_csv_d_un_trait_sans_limites_nomme_sa_pente():
    p = cp.Profil(distances=[0, 1], altitudes=[80.0, 81.0], dedans=[False, False], sol=[80, 80.5], sol_d_ensemble=True)
    entete = cm.csv_du_profil(p).splitlines()[0]
    assert "pente_d_ensemble_m" in entete and "ecart_a_la_pente_m" in entete and "sol_m" not in entete.split(";")


def test_echelle_et_decalage_de_la_bande():
    """Des altitudes en centimètres, à l'échelle 0,01 : 8 193 m lus pour 81,93."""
    brut = np.array([[8193.0, -9999.0], [8000.0, 8100.0]])
    r = rd.Raster(lambda c, lig, w, h: brut[lig:lig + h, c:c + w], 2, 2, 0.0, 1.0, 0.5, -9999.0, echelle=0.01, decalage=10.0)
    z = r.fenetre(0, 0, 1, 1)[0]
    assert z[0, 0] == pytest.approx(91.93) and z[0, 1] != z[0, 1] and z[1, 0] == pytest.approx(90.0)
