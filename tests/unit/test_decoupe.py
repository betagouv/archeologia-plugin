"""Découpage des grands rasters en dalles (module pur ``app.services.decoupe``) : quelles unités de travail
un dossier de rasters donne, où passent les lignes de coupe, comment les dalles se nomment."""
import random
import re
from pathlib import Path

import pytest

from app.services import decoupe as dc

X0, Y0 = 605000.0, 6842000.0


def src(nom, x0, y0, x1, y1, pas=0.5):
    return dc.Source(Path(nom), (x0, y0, x1, y1), pas, int(round((x1 - x0) / pas)), int(round((y1 - y0) / pas)))


def _aire(b):
    return (b[2] - b[0]) * (b[3] - b[1])


def test_un_raster_sous_le_seuil_reste_seul():
    p = dc.plan([src("fenetre.tif", X0 + 300, Y0 + 300, X0 + 1500, Y0 + 1500)])     # 2 400 px, hors grille
    assert p.seuls == (Path("fenetre.tif"),) and not p.cellules and not p.decoupe


def test_un_grand_raster_aligne_donne_ses_cellules_du_kilometre():
    p = dc.plan([src("grand.tif", X0, Y0, X0 + 2000, Y0 + 2000)])
    assert not p.seuls and p.decoupes == (Path("grand.tif"),)
    assert [c.nom_xy for c in p.cellules] == [(605, 6843), (605, 6844), (606, 6843), (606, 6844)]
    assert p.cellules[0].emprise == (X0, Y0, X0 + 1000, Y0 + 1000)
    assert p.cellules[3].emprise == (X0 + 1000, Y0 + 1000, X0 + 2000, Y0 + 2000)
    assert all(c.rang == "" and c.sources == (Path("grand.tif"),) for c in p.cellules)


def test_les_cellules_pavent_sans_trou_ni_recouvrement():
    alea = random.Random(20261217)
    for _ in range(50):
        pas = alea.choice([0.25, 0.5, 1.0, 0.3])
        x0 = X0 + round(alea.uniform(0, 3000) / pas) * pas
        y0 = Y0 + round(alea.uniform(0, 3000) / pas) * pas
        s = src("g.tif", x0, y0, x0 + round(alea.uniform(3000, 9000) / pas) * pas,
                y0 + round(alea.uniform(3000, 9000) / pas) * pas, pas)
        cs = dc.cellules([s])
        assert abs(sum(_aire(c.emprise) for c in cs) - _aire(s.emprise)) < 1e-3
        for c in cs:        # chaque bord tombe sur un bord de pixel de la source
            for v, o in ((c.emprise[0], x0), (c.emprise[2], x0), (c.emprise[1], y0), (c.emprise[3], y0)):
                assert abs((v - o) / pas - round((v - o) / pas)) < 1e-6
        assert len({(c.nom_xy, c.rang) for c in cs}) == len(cs)


def test_grille_decalee_d_un_demi_pixel():
    p = dc.plan([src("g.tif", X0 + 0.25, Y0 + 0.25, X0 + 2000.25, Y0 + 2000.25)])
    assert len(p.cellules) == 4
    assert {round(c.emprise[2] - c.emprise[0], 6) for c in p.cellules} == {1000.0}
    assert p.cellules[0].emprise[0] == X0 + 0.25


def test_bande_de_moins_de_50_m_absorbee():
    cs = dc.cellules([src("g.tif", X0 - 30, Y0, X0 + 1970, Y0 + 1000)])
    assert sorted(round(c.emprise[2] - c.emprise[0]) for c in cs) == [970, 1030]


def test_bande_de_250_m_reste_une_cellule_partielle():
    s = src("decale.tif", X0 + 250, Y0 + 250, X0 + 1750, Y0 + 1750)
    cs = dc.plan([s]).cellules
    assert len(cs) == 4 and {round(c.emprise[2] - c.emprise[0]) for c in cs} == {750}
    assert dc._enveloppe(c.emprise for c in cs) == s.emprise


def test_pas_qui_ne_divise_pas_le_kilometre():
    cs = dc.cellules([src("g.tif", X0, Y0, X0 + 3000, Y0 + 999.9, 0.3)])
    largeurs = sorted(round((c.emprise[2] - c.emprise[0]) / 0.3) for c in cs)
    assert sum(largeurs) == 10000 and set(largeurs) <= {3333, 3334}


def test_nom_d_une_cellule_est_celui_d_une_dalle():
    c = dc.plan([src("g.tif", X0, Y0, X0 + 2000, Y0 + 2000)]).cellules[1]
    assert dc.nom_de_travail(c) == "MNT_EXT_0605_6844" and dc.suffixe_de_nom(c) == ""


def test_dalles_standard_jamais_dans_un_groupe():
    dalles = [src(f"d{i}{j}.tif", X0 + i * 1000, Y0 + j * 1000, X0 + (i + 1) * 1000, Y0 + (j + 1) * 1000)
              for i in range(2) for j in range(2)]
    p = dc.plan(dalles)
    assert len(p.seuls) == 4 and not p.cellules


def test_dalle_ign_calee_au_demi_pixel_reste_standard():
    assert dc.est_standard((X0 - 0.25, Y0 + 0.25, X0 + 999.75, Y0 + 1000.25), 0.5)
    assert not dc.est_standard((X0 + 20, Y0, X0 + 1020, Y0 + 1000), 0.5)


def test_dalles_de_500_m_jointives_font_un_groupe():
    dalles = [src(f"d_{i}_{j}.tif", X0 + i * 500, Y0 + j * 500, X0 + (i + 1) * 500, Y0 + (j + 1) * 500)
              for i in range(4) for j in range(4)]
    p = dc.plan(dalles)
    assert not p.seuls and len(p.cellules) == 4 and all(len(c.sources) == 4 for c in p.cellules)
    assert not dc.plan(dalles, jointifs=False).cellules


def test_deux_fenetres_isolees_ne_sont_pas_coupees():
    p = dc.plan([src("a.tif", X0 + 850, Y0 + 100, X0 + 1150, Y0 + 400),
                 src("b.tif", X0 + 3000, Y0 + 100, X0 + 3300, Y0 + 400)])
    assert len(p.seuls) == 2 and not p.cellules


def test_deux_petits_rasters_jointifs_tenant_dans_un_kilometre():
    p = dc.plan([src("a.tif", X0 + 100, Y0 + 100, X0 + 400, Y0 + 400),
                 src("b.tif", X0 + 400, Y0 + 100, X0 + 700, Y0 + 400)])
    assert len(p.cellules) == 1 and p.cellules[0].emprise == (X0 + 100, Y0 + 100, X0 + 700, Y0 + 400)


def test_un_coin_commun_ne_lie_pas():
    g = dc.groupes([src("a.tif", X0, Y0, X0 + 300, Y0 + 300), src("b.tif", X0 + 300, Y0 + 300, X0 + 600, Y0 + 600)])
    assert len(g) == 2


def test_kilometre_tenu_par_une_dalle_standard_ecarte():
    p = dc.plan([src("grand.tif", X0, Y0, X0 + 2000, Y0 + 2000),
                 src("dalle.tif", X0, Y0 + 1000, X0 + 1000, Y0 + 2000)])
    assert p.seuls == (Path("dalle.tif"),)
    assert [c.nom_xy for c in p.cellules] == [(605, 6843), (606, 6843), (606, 6844)]


def test_deux_grands_rasters_jointifs_partagent_la_cellule_a_cheval():
    p = dc.plan([src("ouest.tif", X0, Y0, X0 + 1500, Y0 + 1000), src("est.tif", X0 + 1500, Y0, X0 + 3000, Y0 + 1000)])
    milieu = [c for c in p.cellules if c.nom_xy == (606, 6843)]
    assert len(p.cellules) == 3 and len(milieu) == 1 and len(milieu[0].sources) == 2


def test_fenetre_de_cellule_marge_cote_interieur_seulement():
    grand = (X0, Y0, X0 + 2000, Y0 + 2000)
    coin = (X0, Y0, X0 + 1000, Y0 + 1000)
    assert dc.fenetre_de_cellule(coin, 50.0, [grand]) == (X0, Y0, X0 + 1050, Y0 + 1050)
    # jamais au-delà de ce que les rasters fournis couvrent
    assert dc.fenetre_de_cellule(coin, 200.0, [(X0, Y0, X0 + 1120, Y0 + 1000)]) == (X0, Y0, X0 + 1120, Y0 + 1000)


def test_cote_de_cellule_suit_la_resolution():
    assert [dc.cote_cellule_m(p) for p in (1.0, 0.5, 0.25, 0.2, 0.125, 0.1, 0.05)] == [
        1000, 1000, 1000, 500, 500, 250, 250]


def test_sous_cellules_nommees_par_rang():
    cs = dc.cellules([src("fin.tif", X0, Y0, X0 + 1000, Y0 + 1000, 0.1)], cote=500.0)
    assert [(c.nom_xy, c.rang) for c in cs] == [((605, 6843), r) for r in ("c0l0", "c0l1", "c1l0", "c1l1")]
    haut_gauche = next(c for c in cs if c.rang == "c0l0")
    assert haut_gauche.emprise == (X0, Y0 + 500, X0 + 500, Y0 + 1000)
    assert dc.nom_de_travail(haut_gauche) == "MNT_EXT_0605_6843_c0l0" and dc.suffixe_de_nom(haut_gauche) == "_c0l0"


def test_un_raster_tres_fin_est_decoupe_en_sous_cellules():
    p = dc.plan([src("fin.tif", X0 + 700, Y0 + 700, X0 + 1300, Y0 + 1300, 0.1)])     # 6 000 px de côté
    assert p.cote_m == 250.0 and p.cellules and len({(c.nom_xy, c.rang) for c in p.cellules}) == len(p.cellules)
    assert max(round((c.emprise[2] - c.emprise[0]) / 0.1) for c in p.cellules) <= dc.COTE_MAX_PX


def test_plan_stable():
    dalles = [src(f"d_{i}_{j}.tif", X0 + i * 500, Y0 + j * 500, X0 + (i + 1) * 500, Y0 + (j + 1) * 500)
              for i in range(4) for j in range(4)]
    melange = dalles[:]
    random.Random(3).shuffle(melange)
    assert dc.plan(dalles) == dc.plan(melange)


def test_le_seuil_est_la_borne_de_partage_du_moteur():
    pytest.importorskip("numpy")
    try:
        from pipeline.ign.products.moteur_indices import PARTAGE_MAX_PX
    except Exception:  # noqa: BLE001 — module non importable hors QGIS
        pytest.skip("moteur d'indices non importable ici")
    assert dc._SEUIL_PX == PARTAGE_MAX_PX == dc.seuil_bloc_px()


def test_phrase_de_decoupe_sans_jargon():
    s = src("grand.tif", X0, Y0, X0 + 2000, Y0 + 2000)
    un = dc.phrase_decoupe(dc.plan([s]), [s])
    assert un == "1 fichier de 2 × 2 km traité en 4 dalles de 1 km, celles sans donnée sont sautées"
    dalles = [src(f"d_{i}_{j}.tif", X0 + i * 500, Y0 + j * 500, X0 + (i + 1) * 500, Y0 + (j + 1) * 500)
              for i in range(4) for j in range(4)]
    plusieurs = dc.phrase_decoupe(dc.plan(dalles), dalles)
    assert plusieurs.startswith("16 fichiers jointifs traités comme un seul relief, en 4 dalles de 1 km")
    for t in (un, plusieurs):
        assert not re.search(r"cellule|VRT|NoData|seuil|\bGo\b|minute|seconde|heure", t, re.I)
    assert dc.phrase_decoupe(dc.plan([src("p.tif", X0, Y0, X0 + 300, Y0 + 300)])) == ""


def test_le_decoupage_est_ecrit_dans_la_trace_du_traitement(tmp_path):
    import json
    import time

    pytest.importorskip("shapely")  # resolve_cv_runs importé par finalize_pipeline
    from app.progress_reporter import NullProgressReporter
    from app.services.finalize_service import finalize_pipeline

    bloc = {"methode": dc.DECOUPE, "fichiers": 1, "dalles": 4, "sans_donnee": 1}
    finalize_pipeline(output_dir=tmp_path, cv_cfg={}, rvt_params={}, reporter=NullProgressReporter(),
                      slog=None, start_time=time.time(), decoupe=bloc)
    assert json.loads((tmp_path / "livrable" / "traitement.json").read_text(encoding="utf-8"))["decoupe"] == bloc
    autre = tmp_path / "sans"
    autre.mkdir()
    finalize_pipeline(output_dir=autre, cv_cfg={}, rvt_params={}, reporter=NullProgressReporter(),
                      slog=None, start_time=time.time())
    assert "decoupe" not in json.loads((autre / "livrable" / "traitement.json").read_text(encoding="utf-8"))
