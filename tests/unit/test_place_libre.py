"""Où poser une étiquette sans rien cacher de la coupe."""
from app.services.place_libre import Occupation

ZONE = (0.0, 0.0, 400.0, 200.0)


def _pic(x):
    return 150.0 - max(0.0, 60.0 - abs(x - 200.0))


def test_place_naturelle_gardee_quand_elle_est_libre():
    o = Occupation()
    o.ligne([(x, 150.0) for x in range(0, 401, 10)])
    assert o.placer(80, 16, 100, 50, ZONE) == (100, 50)


def test_l_etiquette_quitte_la_courbe_sans_s_eloigner():
    o = Occupation()
    o.ligne([(x, _pic(x)) for x in range(0, 401, 10)])
    x, y = o.placer(100, 16, 150, 100, ZONE)           # posée au milieu du pic, comme avant
    assert o.libre(x, y, 100, 16) and not o.libre(150, 100, 100, 16)
    assert abs(x - 150) + abs(y - 100) < 80
    assert all(not (x <= c <= x + 100 and y <= _pic(c) <= y + 16) for c in range(0, 401))


def test_deux_etiquettes_ne_se_recouvrent_pas():
    o = Occupation()
    a = o.placer(80, 16, 100, 50, ZONE)
    o.cadre(*a, 80, 16)
    x, y = o.placer(80, 16, 110, 52, ZONE)
    assert x >= a[0] + 80 or x + 80 <= a[0] or y >= a[1] + 16 or y + 16 <= a[1]


def test_nulle_part_de_libre():
    o = Occupation()
    o.cadre(0, 0, 400, 200)
    assert o.placer(80, 16, 100, 50, ZONE) == (100, 50)     # sa place naturelle, ramenée dans la zone
    assert Occupation().placer(80, 16, 390, 300, ZONE) == (320, 184)


def test_un_segment_raide_occupe_toute_sa_hauteur():
    o = Occupation()
    o.ligne([(50, 0), (50, 100)])
    assert not o.libre(40, 40, 20, 10) and o.libre(60, 40, 20, 10) and o.libre(40, 110, 20, 10)
