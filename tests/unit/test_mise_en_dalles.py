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


# ============================================================================== exécution (PDAL simulé)
class FauxPdal:
    """Tient lieu de ``pdal tile`` et de ``pdal pipeline`` : écrit des fichiers dont le contenu dit d'où ils
    viennent. ``cellules`` : par nom de source, les cellules ``(i, j)`` de 1 km que la découpe remplit."""

    def __init__(self, cellules, echec=(), annuler_a=None):
        self.cellules, self.echec, self.annuler_a = cellules, set(echec), annuler_a
        self.commandes = []

    def __call__(self, cmd, *, cancel=None, timeout_s=None, **_k):
        import json
        import types

        from pipeline.cancellation import PipelineCancelled

        self.commandes.append(cmd[1])
        if cmd[1] == "tile":
            source, gabarit = Path(cmd[2]), cmd[3]
            if source.name in self.echec:
                return types.SimpleNamespace(returncode=1, stdout="", stderr="readers.las: fichier tronqué\n")
            for k, (i, j) in enumerate(self.cellules[source.name]):
                Path(gabarit.replace("#", f"{i}_{j}")).write_text(f"{source.name}@{i}_{j}", encoding="utf-8")
                if self.annuler_a == k:
                    raise PipelineCancelled("Annulation demandée")
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        etapes = json.loads(Path(cmd[3]).read_text(encoding="utf-8"))["pipeline"]
        contenu = "+".join(Path(e["filename"]).read_text(encoding="utf-8") for e in etapes[:-1])
        Path(etapes[-1]["filename"]).write_text(contenu + (f"|{etapes[-1]['a_srs']}" if "a_srs" in etapes[-1] else ""),
                                               encoding="utf-8")
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")


@pytest.fixture
def faux_pdal(monkeypatch):
    import pipeline.ign.pdal_validation as pv

    def poser(cellules, **kw):
        faux = FauxPdal(cellules, **kw)
        monkeypatch.setattr(pv, "run_pdal_command_cancellable", faux)
        monkeypatch.setattr(pv, "validate_las_or_laz_with_pdal", lambda p, **k: (True, "ok"))
        return faux
    return poser


def _nuage(dossier, nom, xmin, ymin, xmax, ymax, crs="EPSG:2154"):
    f = dossier / nom
    f.write_text(nom, encoding="utf-8")
    st = f.stat()
    return InfoLaz(nom=nom, crs=crs, bornes=(xmin, ymin, xmax, ymax), taille=st.st_size, mtime_ns=st.st_mtime_ns,
                   chemin=str(f))


def _nuage_existant(f, bornes, crs="EPSG:2154"):
    st = f.stat()
    return InfoLaz(nom=f.name, crs=crs, bornes=bornes, taille=st.st_size, mtime_ns=st.st_mtime_ns, chemin=str(f))


QUATRE = [(605, 6842), (605, 6843), (606, 6842), (606, 6843)]      # cellules i_j de pdal tile (j = bord bas)


def _grand(src):
    return _nuage(src, "grand.laz", 605000.0, 6842000.0, 606999.99, 6843999.99)


def test_executer_grand_nuage_puis_relance(tmp_path, faux_pdal):
    src, out = tmp_path / "nuages", tmp_path / "decoupees"
    src.mkdir()
    plan = md.planifier([_grand(src)])
    pdal = faux_pdal({"grand.laz": QUATRE})
    vus = []
    r = md.executer(plan, dossier=out, crs="EPSG:2154", progression=lambda *a: vus.append(a))
    assert sorted(r.dalles) == [(605, 6843), (605, 6844), (606, 6843), (606, 6844)]
    assert r.dalles[(605, 6843)] == out / "LHD_FXX_0605_6843.laz"
    assert r.dalles[(605, 6843)].read_text(encoding="utf-8") == "grand.laz@605_6842"   # le morceau EST la dalle
    assert (r.decoupes, r.reunies, r.reutilisees, r.echecs) == (1, 0, 0, []) and len(r.ecrites) == 4
    assert pdal.commandes == ["tile"] and vus == [("decoupe", 1, 1, "grand.laz")]
    assert not (out / "_travail").exists()                     # rien ne traîne
    assert sorted(p.name for p in out.glob("*.sources.json")) == [f"LHD_FXX_{c}.sources.json" for c in
                                                                 ("0605_6843", "0605_6844", "0606_6843", "0606_6844")]
    # relance à l'identique : aucune commande, les dalles ne sont pas réécrites
    dates = {p.name: p.stat().st_mtime_ns for p in out.glob("*.laz")}
    pdal2 = faux_pdal({"grand.laz": QUATRE})
    r2 = md.executer(plan, dossier=out, crs="EPSG:2154")
    assert pdal2.commandes == [] and (r2.reutilisees, r2.ecrites, r2.decoupes) == (4, [], 0)
    assert r2.dalles == r.dalles and dates == {p.name: p.stat().st_mtime_ns for p in out.glob("*.laz")}
    # le nuage remplacé sous le même nom (autre date) : tout est refait
    pdal3 = faux_pdal({"grand.laz": QUATRE})
    import os
    os.utime(src / "grand.laz", ns=(1, 1))
    r3 = md.executer(md.planifier([_nuage_existant(src / "grand.laz", GRAND.bornes)]), dossier=out, crs="EPSG:2154")
    assert pdal3.commandes == ["tile"] and len(r3.ecrites) == 4 and r3.reutilisees == 0


def test_executer_reunit_les_morceaux_d_un_carre_dans_l_ordre_des_noms(tmp_path, faux_pdal):
    src, out = tmp_path / "nuages", tmp_path / "decoupees"
    src.mkdir()
    infos = [_nuage(src, f"m_{k}.laz", 605000.0 + 500 * (k % 2), 6842000.0 + 500 * (k // 2),
                    605499.99 + 500 * (k % 2), 6842499.99 + 500 * (k // 2)) for k in (3, 1, 0, 2)]
    seule = _nuage(src, "seule.laz", 610000.0, 6842000.0, 610999.99, 6842999.99)
    pdal = faux_pdal({})
    r = md.executer(md.planifier(infos + [seule]), dossier=out, crs="EPSG:2154")
    assert pdal.commandes == ["pipeline"] and (r.reunies, r.decoupes) == (1, 0)
    assert r.dalles[(605, 6843)].read_text(encoding="utf-8") == "m_0.laz+m_1.laz+m_2.laz+m_3.laz"
    assert r.dalles[(610, 6843)] == src / "seule.laz"           # conforme et seule : à sa place, pas de copie
    assert [p.name for p in out.glob("*.laz")] == ["LHD_FXX_0605_6843.laz"]
    assert sorted(p.name for p in src.iterdir()) == ["m_0.laz", "m_1.laz", "m_2.laz", "m_3.laz", "seule.laz"]


def test_executer_melange_grand_nuage_et_dalle_conforme(tmp_path, faux_pdal):
    src, out = tmp_path / "nuages", tmp_path / "decoupees"
    src.mkdir()
    conforme = _nuage(src, "a_conforme.laz", 605000.0, 6842000.0, 605999.99, 6842999.99)
    sans_morceau = _nuage(src, "z_coin.laz", 606000.0, 6843000.0, 606999.99, 6843999.99)
    faux_pdal({"grand.laz": [(605, 6842), (605, 6843)]})        # le grand nuage ne remplit que la colonne 605
    r = md.executer(md.planifier([conforme, sans_morceau, _grand(src)]), dossier=out, crs="EPSG:2154")
    assert r.dalles[(605, 6843)].read_text(encoding="utf-8") == "a_conforme.laz+grand.laz@605_6842"
    assert r.dalles[(605, 6844)].read_text(encoding="utf-8") == "grand.laz@605_6843"
    assert r.dalles[(606, 6844)] == src / "z_coin.laz"          # touché par l'emprise, mais aucun point du grand nuage
    assert sorted(r.dalles) == [(605, 6843), (605, 6844), (606, 6844)]


def test_executer_pose_le_systeme_quand_un_contributeur_n_en_a_pas(tmp_path, faux_pdal):
    src, out = tmp_path / "nuages", tmp_path / "decoupees"
    src.mkdir()
    a = _nuage(src, "a.laz", 605000.0, 6842000.0, 605400.0, 6842400.0, crs=None)
    b = _nuage(src, "b.laz", 605500.0, 6842000.0, 605900.0, 6842400.0)
    faux_pdal({})
    r = md.executer(md.planifier([a, b]), dossier=out, crs="EPSG:2154")
    assert r.dalles[(605, 6843)].read_text(encoding="utf-8") == "a.laz+b.laz|EPSG:2154"
    # tous avec un système (ou tous sans) : rien n'est posé, celui des points est gardé
    out2 = tmp_path / "decoupees2"
    r2 = md.executer(md.planifier([_nuage(src, "a.laz", 605000.0, 6842000.0, 605400.0, 6842400.0), b]),
                     dossier=out2, crs="EPSG:2154")
    assert r2.dalles[(605, 6843)].read_text(encoding="utf-8") == "a.laz+b.laz"


def test_executer_annulation_ne_laisse_rien_sous_un_nom_final_puis_la_relance_aboutit(tmp_path, faux_pdal):
    from pipeline.cancellation import PipelineCancelled

    src, out = tmp_path / "nuages", tmp_path / "decoupees"
    src.mkdir()
    plan = md.planifier([_grand(src)])
    faux_pdal({"grand.laz": QUATRE}, annuler_a=1)               # tué après deux dalles écrites
    with pytest.raises(PipelineCancelled):
        md.executer(plan, dossier=out, crs="EPSG:2154")
    assert list(out.rglob("*.laz")) == [] and not list(out.rglob("*.en_cours"))
    assert not (out / "decoupage.json").exists() or "grand.laz" not in (out / "decoupage.json").read_text(encoding="utf-8")
    faux_pdal({"grand.laz": QUATRE})
    r = md.executer(plan, dossier=out, crs="EPSG:2154")
    assert len(r.dalles) == 4 and r.decoupes == 1 and not r.echecs


def test_executer_annulation_demandee_avant_de_commencer(tmp_path, faux_pdal):
    from pipeline.cancellation import PipelineCancelled

    src = tmp_path / "nuages"
    src.mkdir()
    pdal = faux_pdal({"grand.laz": QUATRE})
    with pytest.raises(PipelineCancelled):
        md.executer(md.planifier([_grand(src)]), dossier=tmp_path / "d", crs="EPSG:2154", cancel=lambda: True)
    assert pdal.commandes == []


def test_executer_reprend_un_nuage_decoupe_avant_l_annulation(tmp_path, faux_pdal, monkeypatch):
    """Annulé pendant la réunion : le nuage déjà découpé n'est pas relu à la relance."""
    from pipeline.cancellation import PipelineCancelled

    src, out = tmp_path / "nuages", tmp_path / "decoupees"
    src.mkdir()
    petit = _nuage(src, "petit.laz", 605000.0, 6842000.0, 605400.0, 6842400.0)
    plan = md.planifier([petit, _grand(src)])
    faux_pdal({"grand.laz": QUATRE})
    monkeypatch.setattr(md, "_reunir", lambda *a, **k: (_ for _ in ()).throw(PipelineCancelled("Annulation demandée")))
    with pytest.raises(PipelineCancelled):
        md.executer(plan, dossier=out, crs="EPSG:2154")
    assert not (out / "LHD_FXX_0605_6843.laz").exists()         # la dalle à réunir n'existe pas à moitié
    assert (out / "_travail").is_dir()                          # son morceau attend la relance
    monkeypatch.undo()
    pdal = faux_pdal({"grand.laz": QUATRE})
    r = md.executer(plan, dossier=out, crs="EPSG:2154")
    assert pdal.commandes == ["pipeline"]                       # pas de seconde découpe
    assert r.dalles[(605, 6843)].read_text(encoding="utf-8") == "grand.laz@605_6842+petit.laz"
    assert len(r.dalles) == 4 and r.reutilisees == 3 and not (out / "_travail").exists()


def test_executer_echec_d_un_nuage_les_autres_carres_sont_rendus(tmp_path, faux_pdal):
    src, out = tmp_path / "nuages", tmp_path / "decoupees"
    src.mkdir()
    loin = _nuage(src, "loin.laz", 620000.0, 6842000.0, 621999.99, 6842999.99)             # 2 km, sain
    dessous = _nuage(src, "dessous.laz", 605000.0, 6842000.0, 605999.99, 6842999.99)        # conforme, sous « grand »
    ailleurs = _nuage(src, "ailleurs.laz", 630000.0, 6842000.0, 630999.99, 6842999.99)      # conforme, seul
    faux_pdal({"grand.laz": QUATRE, "loin.laz": [(620, 6842), (621, 6842)]}, echec={"grand.laz"})
    r = md.executer(md.planifier([loin, dessous, ailleurs, _grand(src)]), dossier=out, crs="EPSG:2154", max_workers=1)
    assert sorted(r.dalles) == [(620, 6843), (621, 6843), (630, 6843)]
    assert r.ecartes == [(605, 6843)]                           # une dalle à moitié vide vaut moins qu'une dalle absente dite
    assert any("grand.laz" in e and "tronqué" in e for e in r.echecs) and any("laissée" in e for e in r.echecs)
    assert r.decoupes == 1 and not list(out.rglob("*.en_cours"))


def test_executer_un_nuage_ajoute_ne_refait_que_ses_carres(tmp_path, faux_pdal):
    src, out = tmp_path / "nuages", tmp_path / "decoupees"
    src.mkdir()
    grand = _grand(src)
    loin = _nuage(src, "loin.laz", 620000.0, 6842000.0, 621999.99, 6842999.99)
    cellules = {"grand.laz": QUATRE, "loin.laz": [(620, 6842), (621, 6842)]}
    faux_pdal(cellules)
    md.executer(md.planifier([grand, loin]), dossier=out, crs="EPSG:2154")
    ajoute = _nuage(src, "ajoute.laz", 605000.0, 6842000.0, 605400.0, 6842400.0)
    pdal = faux_pdal(cellules)
    r = md.executer(md.planifier([grand, loin, ajoute]), dossier=out, crs="EPSG:2154", max_workers=1)
    assert pdal.commandes == ["tile", "pipeline"]               # « grand » redécoupé (il touche le carré), pas « loin »
    assert r.ecrites == [(605, 6843)] and r.reutilisees == 5
    assert r.dalles[(605, 6843)].read_text(encoding="utf-8") == "ajoute.laz+grand.laz@605_6842"
    # le nuage retiré : sa dalle redevient celle du grand nuage seul ; un grand nuage retiré : ses dalles partent
    pdal = faux_pdal(cellules)
    r = md.executer(md.planifier([grand]), dossier=out, crs="EPSG:2154")
    assert r.ecrites == [(605, 6843)] and sorted(r.retirees) == [(620, 6843), (621, 6843)]
    assert sorted(p.name for p in out.glob("*.laz")) == [f"LHD_FXX_{c}.laz" for c in
                                                        ("0605_6843", "0605_6844", "0606_6843", "0606_6844")]
    assert "loin.laz" not in (out / "decoupage.json").read_text(encoding="utf-8")


def test_executer_plusieurs_passes_pour_un_tres_grand_nuage(tmp_path, faux_pdal, monkeypatch):
    src, out = tmp_path / "nuages", tmp_path / "decoupees"
    src.mkdir()
    monkeypatch.setattr(md, "MAX_PAR_PASSE", 2)
    assert md.longueurs_de_passe(_grand(src).bornes, 2) == [10000, 1000]
    monkeypatch.setattr(md, "longueurs_de_passe", lambda b, m=2: [10000, 1000])

    class Emboite(FauxPdal):
        def __call__(self, cmd, **k):
            if cmd[1] == "tile" and cmd[cmd.index("--length") + 1] == "10000":
                self.commandes.append("bloc")
                Path(cmd[3].replace("#", "60_684")).write_text("bloc", encoding="utf-8")
                import types
                return types.SimpleNamespace(returncode=0, stdout="", stderr="")
            if cmd[1] == "tile":
                assert cmd[2].endswith("b0_60_684.laz")         # la seconde passe lit le bloc, pas la source
                self.commandes.append("tile")
                for i, j in QUATRE:
                    Path(cmd[3].replace("#", f"{i}_{j}")).write_text(f"{i}_{j}", encoding="utf-8")
                import types
                return types.SimpleNamespace(returncode=0, stdout="", stderr="")
            return super().__call__(cmd, **k)

    import pipeline.ign.pdal_validation as pv
    faux = Emboite({})
    monkeypatch.setattr(pv, "run_pdal_command_cancellable", faux)
    r = md.executer(md.planifier([_grand(src)]), dossier=out, crs="EPSG:2154")
    assert faux.commandes == ["bloc", "tile"] and len(r.dalles) == 4
    assert sorted(p.name for p in out.rglob("*.laz")) == sorted(p.name for p in r.dalles.values())   # bloc supprimé


def test_executer_nomme_les_dalles_dans_le_systeme_du_run(tmp_path, faux_pdal):
    src = tmp_path / "nuages"
    src.mkdir()
    g = _nuage(src, "grand.laz", 650000.0, 1859000.0, 651999.0, 1859999.0, crs="EPSG:27572")
    faux_pdal({"grand.laz": [(650, 1859), (651, 1859)]})
    r = md.executer(md.planifier([g]), dossier=tmp_path / "d", crs="EPSG:27572")
    assert sorted(p.name for p in r.dalles.values()) == ["EPSG_27572_0650_1860.laz", "EPSG_27572_0651_1860.laz"]


def test_purger_fusionnes(tmp_path):
    for n in ("A_merged.laz", "A_merged.inputs.json", "B_merged.laz", "A_merged_MNT.tif"):
        (tmp_path / n).write_bytes(b"x")
    assert md.purger_fusionnes(tmp_path, ["A", "C"]) == 1
    assert sorted(p.name for p in tmp_path.iterdir()) == ["A_merged_MNT.tif", "B_merged.laz"]


def test_dossier_des_dalles_decoupees():
    from pipeline.output_paths import dalles_decoupees_dir, intermediaires_dir, sources_dir
    out = Path("D:/resultats/essai")
    assert dalles_decoupees_dir(out) == sources_dir(out) / "dalles_decoupees"
    assert intermediaires_dir(out) not in dalles_decoupees_dir(out).parents    # jamais vidé par cache_guard
