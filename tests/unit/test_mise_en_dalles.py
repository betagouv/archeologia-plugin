"""Mise en dalles de 1 km des nuages fournis (mode local_laz, 2026-12-17) : la partie pure.

Un nuage plus grand que 1 km, à cheval sur plusieurs carrés, ou plusieurs nuages dans un même carré ne sont plus
refusés : le plan dit quoi découper et quoi réunir, d'après les seuls en-têtes. Les emprises ci-dessous sont
celles des jeux d'essai (quatre dalles IGN jointives 0605-0606 × 6843-6844, leur réunion en 2 × 2 km, leurs
morceaux de 500 m, un nuage de 1 km décalé de 500 m).
"""
from pathlib import Path

import pytest

from pipeline import mise_en_dalles as md
from pipeline.laz_crs import InfoLaz


def _info(nom, xmin, ymin, xmax, ymax, taille=1000, crs="EPSG:2154", mtime_ns=1):
    return InfoLaz(nom=nom, crs=crs, bornes=(xmin, ymin, xmax, ymax), taille=taille, mtime_ns=mtime_ns,
                   chemin=f"D:/nuages/{nom}")


def _dalle(x, y, nom=None, **kw):
    """Une dalle conforme, bornes à la façon de l'IGN (605000.00 → 605999.99)."""
    return _info(nom or f"d_{x}_{y}.laz", x * 1000.0, (y - 1) * 1000.0, x * 1000 + 999.99, (y - 1) * 1000 + 999.99, **kw)


GRAND = _info("grand_2x2.laz", 605000.0, 6842000.0, 606999.99, 6843999.99, taille=875_569_086)
A_CHEVAL = _info("chantier_decale.laz", 605500.0, 6842500.0, 606499.99, 6843499.99, taille=200_000_000)


def test_carres_couverts_grand_nuage():
    assert sorted(md.carres_couverts(GRAND.bornes)) == [(605, 6843), (605, 6844), (606, 6843), (606, 6844)]
    assert md.nombre_de_carres(GRAND.bornes) == 4


def test_carres_couverts_bord_exact():
    # Un point exactement sur x = 606000 appartient au carré 606 (bord gauche inclus), comme dans pdal tile.
    carres = md.carres_couverts((605000.0, 6842000.0, 606000.0, 6842999.99))
    assert (606, 6843) in carres and len(carres) == 2
    assert md.couvre((605000.0, 6842000.0, 606000.0, 6842999.99), (606, 6843))
    assert not md.couvre((605000.0, 6842000.0, 605999.99, 6842999.99), (606, 6843))


def test_carres_couverts_coordonnees_negatives():
    assert md.carres_couverts((-500.0, -500.0, -1.0, -1.0)) == [(-1, 0)]


def test_longueurs_de_passe():
    assert md.longueurs_de_passe(GRAND.bornes) == [1000]
    trente = (600000.0, 6800000.0, 629999.0, 6829999.0)            # 30 × 30 km = 900 dalles
    assert md.longueurs_de_passe(trente) == [10000, 1000]
    trois_cents = (400000.0, 6600000.0, 699999.0, 6899999.0)       # 300 × 300 km
    assert md.longueurs_de_passe(trois_cents) == [100000, 10000, 1000]
    for bornes in (trente, trois_cents):
        passes = md.longueurs_de_passe(bornes)
        assert md.nombre_de_carres(bornes, passes[0]) <= md.MAX_PAR_PASSE     # la première passe est bornée
    # Une emprise aberrante (un point à l'origine) reste découpable : plus de passes, jamais plus de dalles ouvertes.
    aberrant = (0.0, 0.0, 606999.0, 6843999.0)
    assert md.nombre_de_carres(aberrant, md.longueurs_de_passe(aberrant)[0]) <= md.MAX_PAR_PASSE


def test_carre_du_morceau():
    assert md.carre_du_morceau("m_605_6842.laz") == (605, 6843)     # j de pdal tile = bord bas ; y du plugin = bord haut
    assert md.carre_du_morceau("D:/x/_travail/s_abc/m_-1_-3.laz") == (-1, -2)
    assert md.carre_du_morceau("chantier_nord.laz") is None
    assert md.cle_carre((605, 6843)) == "0605_6843" and md.carre_de_cle("0605_6843") == (605, 6843)
    assert md.carre_de_cle("n'importe quoi") is None


def test_plan_dalles_conformes_rien_a_faire():
    plan = md.planifier([_dalle(605, 6843), _dalle(605, 6844), _dalle(606, 6843), _dalle(606, 6844)])
    assert plan.rien_a_faire and not plan.a_decouper and not plan.a_reunir
    assert len(plan.directes) == 4 and plan.octets_a_recopier == 0 and plan.dalles_max == 4
    assert plan.recouvrements == ()


def test_plan_grand_nuage():
    plan = md.planifier([GRAND])
    assert not plan.rien_a_faire and [i.nom for i in plan.a_decouper] == ["grand_2x2.laz"]
    assert plan.dalles_max == 4 and plan.octets_a_recopier == GRAND.taille
    assert [i.nom for i in plan.candidats((605, 6843))] == ["grand_2x2.laz"]
    assert plan.candidats((604, 6843)) == ()


def test_plan_a_cheval():
    plan = md.planifier([A_CHEVAL])
    assert [i.nom for i in plan.a_decouper] == ["chantier_decale.laz"] and plan.dalles_max == 4


def test_plan_morceaux_500m():
    morceaux = [_info(f"m_{i}_{j}.laz", i * 500.0, j * 500.0, i * 500 + 499.99, j * 500 + 499.99, taille=10)
                for i in range(1210, 1214) for j in range(13684, 13688)]
    plan = md.planifier(morceaux)
    assert not plan.a_decouper and not plan.rien_a_faire
    assert sorted(plan.a_reunir) == [(605, 6843), (605, 6844), (606, 6843), (606, 6844)]
    assert all(len(v) == 4 for v in plan.a_reunir.values()) and plan.nuages_a_reunir == 16
    assert plan.dalles_max == 4 and plan.octets_a_recopier == 160 and plan.recouvrements == ()
    # ordre des contributeurs d'un carré : par nom de source (résultat reproductible)
    assert [i.nom for i in plan.a_reunir[(605, 6843)]] == sorted(i.nom for i in plan.a_reunir[(605, 6843)])


def test_plan_melange():
    seule = _dalle(610, 6850, taille=7)                 # conforme, seule, loin du grand nuage : directe
    partagee = _dalle(605, 6843, taille=11)             # conforme, mais le grand nuage touche son carré
    plan = md.planifier([seule, partagee, GRAND])
    assert list(plan.directes) == [(610, 6850)]
    assert [i.nom for i in plan.candidats((605, 6843))] == ["d_605_6843.laz", "grand_2x2.laz"]
    assert plan.octets_a_recopier == GRAND.taille + 11   # la dalle seule n'est pas recopiée
    assert plan.dalles_max == 5


def test_plan_recouvrements():
    a = _info("a.laz", 605000.0, 6842000.0, 605999.99, 6842999.99)
    b = _info("b.laz", 605990.0, 6842000.0, 606989.99, 6842999.99)      # 10 m de débord sur a
    c = _info("c.laz", 606990.0, 6842000.0, 607500.0, 6842999.99)       # jointif de b, à 1 cm près
    plan = md.planifier([c, b, a])
    assert plan.recouvrements == (("a.laz", "b.laz"),)
    assert md.nuages_en_recouvrement(plan) == 2
    # jointifs par un bord (surface commune nulle) : pas de recouvrement
    d = _info("d.laz", 605000.0, 6843000.0, 605999.99, 6843999.99)
    assert md.planifier([a, d]).recouvrements == ()


def test_plan_ignore_les_nuages_sans_emprise():
    plan = md.planifier([None, InfoLaz(nom="illisible.laz", crs=None), _dalle(605, 6843)])
    assert plan.sans_emprise == ("illisible.laz",) and plan.rien_a_faire and len(plan.directes) == 1


def test_regrouper_ordre_par_nom_de_source():
    z = _info("z_petit.laz", 605000.0, 6842000.0, 605400.0, 6842400.0)
    plan = md.planifier([z, GRAND])
    pieces = {"grand_2x2.laz": {(605, 6843): Path("t/m_605_6842.laz"), (606, 6843): Path("t/m_606_6842.laz")}}
    groupes = md.regrouper(plan, pieces)
    assert [nom for nom, _ in groupes[(605, 6843)]] == ["grand_2x2.laz", "z_petit.laz"]
    assert groupes[(605, 6843)][1][1] == Path("D:/nuages/z_petit.laz")
    assert groupes[(606, 6843)] == [("grand_2x2.laz", Path("t/m_606_6842.laz"))]


def test_commande_decoupe_lit_par_readers_las():
    cmd = md.commande_decoupe("pdal", Path("a.copc.laz"), Path("t/m_#.laz"))
    assert cmd[:2] == ["pdal", "tile"] and "--stream" not in cmd      # pdal tile est en flux par construction
    assert cmd[cmd.index("--driver") + 1] == "readers.las"            # jamais readers.copc (ordre variable)
    assert cmd[cmd.index("--length") + 1] == "1000"
    assert cmd[cmd.index("--origin_x") + 1] == "0" and cmd[cmd.index("--origin_y") + 1] == "0"
    assert "--writers.las.forward=all" in cmd and "--writers.las.compression=laszip" in cmd
    assert md.commande_decoupe("pdal", Path("a.laz"), Path("b_#.laz"), 10000)[7] == "10000"


def test_pipeline_reunion_un_seul_ecrivain():
    p = md.pipeline_reunion([Path("a.laz"), Path("b.laz"), Path("c.laz")], Path("dalle.laz"))["pipeline"]
    lecteurs = [e for e in p if e["type"] == "readers.las"]
    ecrivains = [e for e in p if e["type"].startswith("writers.")]
    assert [e["filename"] for e in lecteurs] == ["a.laz", "b.laz", "c.laz"]     # l'ordre donné
    assert len(ecrivains) == 1 and p[-1] is ecrivains[0]                        # une seule feuille
    assert ecrivains[0]["inputs"] == [e["tag"] for e in lecteurs]
    assert ecrivains[0]["forward"] == "all" and ecrivains[0]["compression"] == "laszip"
    assert "a_srs" not in ecrivains[0]
    avec = md.pipeline_reunion([Path("a.laz")], Path("dalle.laz"), a_srs="EPSG:2154")["pipeline"][-1]
    assert avec["a_srs"] == "EPSG:2154"


def test_dalle_a_jour():
    a, b = _dalle(605, 6843, nom="a.laz", taille=10, mtime_ns=5), _dalle(605, 6843, nom="b.laz", taille=20, mtime_ns=6)
    sidecar = md.contenu_sidecar([a, b])
    assert sidecar == {"decoupage": md.DECOUPAGE, "sources": {"a.laz": [10, 5], "b.laz": [20, 6]}}
    assert md.dalle_a_jour(sidecar, [a, b]) and md.dalle_a_jour(sidecar, [b, a])
    assert not md.dalle_a_jour(None, [a, b])                                            # sidecar absent
    assert not md.dalle_a_jour(sidecar, [a])                                            # un nuage retiré
    assert not md.dalle_a_jour(sidecar, [a, _dalle(605, 6843, nom="b.laz", taille=21, mtime_ns=6)])   # taille
    assert not md.dalle_a_jour(sidecar, [a, _dalle(605, 6843, nom="b.laz", taille=20, mtime_ns=7)])   # date
    assert not md.dalle_a_jour(sidecar, [a, _dalle(605, 6843, nom="c.laz", taille=20, mtime_ns=6)])   # nom
    assert not md.dalle_a_jour({**sidecar, "decoupage": "dalles-0"}, [a, b])            # méthode


def test_fusionnes_a_refaire():
    assert md.fusionnes_a_refaire([(605, 6843)]) == {(x, y) for x in (604, 605, 606) for y in (6842, 6843, 6844)}
    assert md.fusionnes_a_refaire([]) == set()


def test_dossier_de_travail_stable():
    assert md.dossier_de_travail("grand.laz") == md.dossier_de_travail("grand.laz")
    assert md.dossier_de_travail("grand.laz") != md.dossier_de_travail("autre.laz")


def test_lire_laz_releve_taille_date_et_chemin(tmp_path, monkeypatch):
    import json
    import types

    import pipeline.executables as ex
    import pipeline.subprocess_utils as su
    from pipeline import laz_crs as lc

    f = tmp_path / "a.laz"
    f.write_bytes(b"x" * 37)
    sortie = json.dumps({"metadata": {"minx": 1.0, "miny": 2.0, "maxx": 3.0, "maxy": 4.0}})
    monkeypatch.setattr(ex, "trouver_executable", lambda n: "pdal")
    monkeypatch.setattr(su, "run_subprocess_cancellable",
                        lambda *a, **k: types.SimpleNamespace(returncode=0, stdout=sortie))
    info = lc.lire_laz(f)
    assert info.taille == 37 and info.mtime_ns == f.stat().st_mtime_ns and info.chemin == str(f)
    assert md.empreinte(info) == [37, f.stat().st_mtime_ns]


@pytest.mark.parametrize("nb, attendu", [(2, 2), (0, 0)])
def test_octets_a_recopier_ne_compte_que_les_nuages_copies(nb, attendu):
    conformes = [_dalle(700 + k, 6000, taille=1) for k in range(3)]
    doubles = [_info(f"double_{k}.laz", 700000.0, 5999000.0, 700400.0, 5999400.0, taille=1) for k in range(nb)]
    plan = md.planifier(conformes + doubles)
    # le carré (700, 6000) porte alors 1 + nb nuages : tous recopiés s'il y en a plusieurs, aucun sinon
    assert plan.octets_a_recopier == (attendu + 1 if nb else 0)
