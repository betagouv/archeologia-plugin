"""Nuages LAZ/LAS fournis (mode local_laz) en Lambert zone ou tout CRS projeté en mètres (2026-12-01).

Même règle que pour les MNT et indices existants (docs/contrats.md § Système de coordonnées) : le CRS est lu,
contrôlé avant le lancement (géographique, non métrique, mélange → refus ; absent → « EPSG:2154 supposé » ⚠
ou le CRS déclaré), et les sorties restent dans ce CRS. Les métadonnées ci-dessous reprennent la forme
exacte de ``pdal info --metadata`` (PDAL d'OSGeo4W, nuages écrits en EPSG:27572, 2154, 4326, 2263, sans CRS).
"""
import pytest

from pipeline import laz_crs as lc


def _meta(code=None, units="metre", geo=False, minx=650000.2, miny=1859000.1, maxx=650999.8, maxy=1859998.8,
          wkt="PROJCS[\"x\"]", composante=False):
    ident = {"authority": "EPSG", "code": code} if code else None
    j = {"type": "ProjectedCRS", "id": ident} if ident else {"type": "ProjectedCRS"}
    if composante:
        j = {"type": "CompoundCRS", "components": [j, {"type": "VerticalCRS"}]}
    return {"metadata": {"minx": minx, "miny": miny, "maxx": maxx, "maxy": maxy,
                         "srs": {"horizontal": wkt if (code or units != "unknown") else "", "isgeographic": geo,
                                 "units": {"horizontal": units, "vertical": ""}, "json": j if code else {}}}}


def test_lecture_des_metadonnees_pdal():
    info = lc.depuis_metadata("a.laz", _meta(27572))
    assert info.crs == "EPSG:27572" and info.metrique and not info.geographique
    assert info.bornes == (650000.2, 1859000.1, 650999.8, 1859998.8)
    sans = lc.depuis_metadata("b.laz", _meta(None, units="unknown"))
    assert sans.crs is None
    compose = lc.depuis_metadata("c.laz", _meta(27572, composante=True))   # NTF + NGF-IGN69
    assert compose.crs == "EPSG:27572"


def test_lambert_zone_accepte_et_garde():
    a = lc.analyser([lc.depuis_metadata(f"{i}.laz", _meta(27572)) for i in range(3)])
    assert a.crs == "EPSG:27572" and not a.refus and not a.avertissements


@pytest.mark.parametrize("meta, motif", [
    (_meta(4326, units="unknown", geo=True), "géographique"),
    (_meta(2263, units="US survey foot"), "n'est pas en mètres"),
])
def test_refus_geographique_et_non_metrique(meta, motif):
    a = lc.analyser([lc.depuis_metadata("x.laz", meta)])
    assert a.refus and motif in a.refus[0]


def test_melange_refuse():
    a = lc.analyser([lc.depuis_metadata("a.laz", _meta(27572)), lc.depuis_metadata("b.laz", _meta(2154))])
    assert a.refus and "plusieurs systèmes" in a.refus[0] and "EPSG:27572" in a.refus[0] and "EPSG:2154" in a.refus[0]


def test_sans_crs_suppose_ou_declare():
    sans = [lc.depuis_metadata("a.laz", _meta(None, units="unknown"))]
    a = lc.analyser(sans)
    assert a.crs == "EPSG:2154" and not a.refus and "supposé" in a.avertissements[0]
    d = lc.analyser(sans, declared_crs="EPSG:27572")
    assert d.crs == "EPSG:27572" and not d.avertissements
    # Un LAZ sans CRS à côté d'un LAZ qui en a un : le CRS lu vaut pour lui (même jeu), avec un ⚠.
    m = lc.analyser(sans + [lc.depuis_metadata("b.laz", _meta(27572))])
    assert m.crs == "EPSG:27572" and not m.refus and m.avertissements


def test_nuages_hors_du_carre_sont_a_decouper():
    ok = lc.depuis_metadata("a.laz", _meta(27572))
    demi = lc.depuis_metadata("b.laz", _meta(27572, minx=651000, maxx=651500, miny=1859000, maxy=1859500))
    a_cheval = lc.depuis_metadata("c.laz", _meta(27572, minx=652500, maxx=653500, miny=1859000, maxy=1860000))
    trop = lc.depuis_metadata("d.laz", _meta(27572, minx=654000, maxx=656000, miny=1859000, maxy=1860000))
    a = lc.analyser([ok, demi, a_cheval, trop])
    assert a.hors_km == ["c.laz", "d.laz"]                 # une demi-dalle dans son carré passe
    assert not a.refus                                     # plus un refus (2026-12-17) : ils seront découpés
    assert [i.nom for i in a.infos] == ["a.laz", "b.laz", "c.laz", "d.laz"]
    assert lc.dans_un_km((650000.0, 1859000.0, 651000.0, 1860000.0))   # exactement le carré
    assert lc.dans_un_km((649997.0, 1858996.0, 651004.0, 1860003.0))   # bords à 5 m près


def test_carre_au_km_depuis_les_bornes():
    # le km de la dalle = xmin et ymax (convention des noms IGN : coin haut-gauche)
    assert lc.carre_km((650000.2, 1859000.1, 650999.8, 1859998.8)) == (650, 1860)
    assert lc.carre_km((649998.0, 1858998.0, 651001.0, 1860002.0)) == (650, 1860)


def test_preflight_local_laz_controle_crs_et_decoupage(monkeypatch, tmp_path):
    import pipeline.preflight as pf

    (tmp_path / "a.laz").write_bytes(b"x")
    monkeypatch.setattr(lc, "analyser_dossier",
                        lambda d, declared_crs=None, cancel=None: lc.analyser(
                            [lc.depuis_metadata("a.laz", _meta(27572)),
                             lc.depuis_metadata("b.laz", _meta(27572, minx=652500, maxx=653500))], declared_crs))
    res = {r.name: r for r in pf.collect_preflight_results(
        mode="local_laz", cv_config={"enabled": False}, products={"MNT": True},
        files_config={"local_laz_dir": str(tmp_path)}, output_dir=None)}
    crs = res["CRS des nuages"]
    assert crs.ok and crs.critical and "EPSG:27572" in crs.details
    dec = res["Découpage des nuages"]                      # une annonce, plus un refus (2026-12-17)
    assert dec.ok and dec.details == "1 nuage sera découpé en dalles de 1 km (au plus 2 dalles)."
    assert "Recouvrement des nuages" not in res and "Espace pour la mise en dalles" not in res


def _infos_preflight(monkeypatch, tmp_path, infos):
    import pipeline.preflight as pf

    (tmp_path / "a.laz").write_bytes(b"x")
    monkeypatch.setattr(lc, "analyser_dossier", lambda d, declared_crs=None, cancel=None: lc.analyser(infos, declared_crs))
    return pf


def test_preflight_dossier_deja_en_dalles_ne_dit_rien_de_plus(monkeypatch, tmp_path):
    pf = _infos_preflight(monkeypatch, tmp_path, [lc.depuis_metadata("a.laz", _meta(2154)),
                                                 lc.depuis_metadata("b.laz", _meta(2154, minx=651000.0, maxx=651999.9))])
    res = []
    pf._check_laz_crs(str(tmp_path), res, output_dir=tmp_path / "out")
    assert [r.name for r in res] == ["CRS des nuages"]


def test_preflight_annonce_la_copie_et_avertit_si_la_place_manque(monkeypatch, tmp_path):
    """La mise en dalles écrit une seconde copie des nuages concernés : l'étape 4 le dit par un fait (la taille
    de ces fichiers), et avertit — sans bloquer — quand le disque des résultats a moins de place libre."""
    from dataclasses import replace

    grand = replace(lc.depuis_metadata("grand.laz", _meta(2154, minx=605000, maxx=606999.99, miny=6842000,
                                                          maxy=6843999.99)), taille=3 * 1024 ** 3)
    pf = _infos_preflight(monkeypatch, tmp_path, [grand])
    place = {"libre": 100 * 1024 ** 3}
    monkeypatch.setattr(pf.shutil, "disk_usage", lambda p: __import__("types").SimpleNamespace(free=place["libre"]))
    res = []
    pf._check_laz_crs(str(tmp_path), res, output_dir=tmp_path / "pas_encore" / "cree")
    dec = {r.name: r for r in res}["Découpage des nuages"]
    assert dec.ok and "Une copie de ces nuages (3,0 Go) sera écrite dans le dossier des résultats" in dec.details
    assert "Espace pour la mise en dalles" not in {r.name for r in res}
    place["libre"] = 1024 ** 3
    res = []
    pf._check_laz_crs(str(tmp_path), res, output_dir=tmp_path / "pas_encore" / "cree")
    espace = {r.name: r for r in res}["Espace pour la mise en dalles"]
    assert not espace.ok and not espace.critical                       # ⚠, le lancement reste possible
    assert espace.details == "3,0 Go de nuages à recopier en dalles de 1 km, 1,0 Go libres sur le disque des résultats."


def test_preflight_avertit_des_recouvrements(monkeypatch, tmp_path):
    a = lc.depuis_metadata("a.laz", _meta(2154, minx=605000, maxx=605999.99, miny=6842000, maxy=6842999.99))
    b = lc.depuis_metadata("b.laz", _meta(2154, minx=605990, maxx=606989.99, miny=6842000, maxy=6842999.99))
    pf = _infos_preflight(monkeypatch, tmp_path, [a, b])
    res = []
    pf._check_laz_crs(str(tmp_path), res)
    par_nom = {r.name: r for r in res}
    rec = par_nom["Recouvrement des nuages"]
    assert not rec.ok and not rec.critical and "2 nuages se recouvrent" in rec.details and "deux fois" in rec.details
    assert par_nom["Découpage des nuages"].ok                           # b dépasse de son carré : il sera découpé


def test_les_controles_de_la_mise_en_dalles_ont_un_libelle():
    from app.services.vocabulaire import libelle_environnement, resume_detail

    assert libelle_environnement("Découpage des nuages") == "Mise en dalles de 1 km des nuages"
    assert libelle_environnement("Espace pour la mise en dalles") == "Place sur le disque pour la mise en dalles"
    assert libelle_environnement("Recouvrement des nuages") == "Recouvrement des nuages"
    # le détail est montré tel quel à l'étape 4 (ni « trouvé » ni « manquant »)
    detail = "1 nuage sera découpé en dalles de 1 km (au plus 2 dalles)."
    assert resume_detail(detail, True) == detail


def test_fusion_nomme_et_relie_les_dalles_par_leurs_coordonnees(tmp_path, monkeypatch):
    """Nuages fournis sans coordonnées dans le nom : nom tiré du carré (préfixe du CRS), voisines par coordonnées."""
    import pipeline.ign.preprocess as pp

    dalles = tmp_path / "dalles"
    dalles.mkdir()
    coords = {"chantier_nord.laz": ("0650", "1860"), "chantier_sud.laz": ("0650", "1859")}
    for n in coords:
        (dalles / n).write_bytes(b"x")
    liste = tmp_path / "tri.txt"
    liste.write_text("".join(f"{n},{dalles / n}\n" for n in coords), encoding="utf-8")
    monkeypatch.setattr(pp, "_extract_coordinates", lambda f, **kw: coords[f])
    vus = {}

    def _faux(task, file_index, log, cancel):
        vus[task.tile_name] = dict(file_index)
        merged = task.merged_dir / f"{task.tile_name}_merged.laz"
        merged.write_bytes(b"LAZ")
        return pp._PreprocessResult(index=task.index, tile_name=task.tile_name, merged_path=merged, success=True)

    monkeypatch.setattr(pp, "_process_single_tile_preprocess", _faux)
    pp.prepare_merged_tiles(sorted_list_file=liste, dalles_dir=dalles, output_dir=tmp_path / "out",
                            tile_overlap_percent=20, crs="EPSG:27572", max_workers=1)
    assert set(vus) == {"EPSG_27572_0650_1860", "EPSG_27572_0650_1859"}
    index = vus["EPSG_27572_0650_1860"]
    assert index["0650_1859"][0] == "chantier_sud.laz"   # la voisine du sud, retrouvée par ses coordonnées


def test_coordonnees_d_un_nuage_clairseme_prennent_le_km_du_haut(monkeypatch):
    import json
    import types

    import pipeline.coords as co

    monkeypatch.setattr(co, "trouver_executable", lambda n: "pdal")
    sortie = json.dumps({"metadata": {"minx": 650012.0, "maxy": 1859980.0}})
    monkeypatch.setattr(co, "run_pdal_command_cancellable",
                        lambda *a, **k: types.SimpleNamespace(returncode=0, stdout=sortie))
    r = co.infer_xy_from_pdal(__import__("pathlib").Path("x.laz"))
    assert (r.x_km, r.y_km) == (650, 1860)    # avant : 1859, le km de la voisine du sud


def test_crs_compose_a_code_propre_donne_sa_composante_horizontale():
    """Forme exacte de PDAL pour un nuage écrit en EPSG:5698 (Lambert-93 + NGF-IGN69) : le code est porté par le
    CRS composé, ses composantes n'en ont pas, et ``srs.horizontal`` finit par le code de la projection. Avant :
    « EPSG:5698 », donc dalles nommées EPSG_5698_…, sorties étiquetées en CRS composé, et refus « plusieurs
    systèmes » à côté d'un nuage en EPSG:2154."""
    def compose(code, horizontal):
        m = _meta(2154)
        m["metadata"]["srs"]["json"] = {"type": "CompoundCRS", "id": {"authority": "EPSG", "code": code},
                                        "components": [{"type": "ProjectedCRS"}, {"type": "VerticalCRS"}]}
        m["metadata"]["srs"]["horizontal"] = f'PROJCS["x",AXIS["Northing",NORTH],AUTHORITY["EPSG","{horizontal}"]]'
        return m

    assert lc.depuis_metadata("a.laz", compose(5698, 2154)).crs == "EPSG:2154"
    assert lc.depuis_metadata("b.laz", compose(7421, 27572)).crs == "EPSG:27572"
    a = lc.analyser([lc.depuis_metadata("a.laz", compose(5698, 2154)), lc.depuis_metadata("c.laz", _meta(2154))])
    assert a.crs == "EPSG:2154" and not a.refus


def test_preflight_ne_dit_rien_du_crs_sans_nuage_lu(monkeypatch, tmp_path):
    """PDAL absent ou nuages illisibles : aucun CRS n'a été lu, le contrôle ne doit pas afficher « EPSG:2154 ·
    n nuage(s) » ✓ (les contrôles d'outil et de dossier disent déjà ce qui manque)."""
    import pipeline.preflight as pf

    (tmp_path / "a.laz").write_bytes(b"x")
    monkeypatch.setattr(lc, "lire_laz", lambda p, cancel=None: None)
    res = []
    pf._check_laz_crs(str(tmp_path), res)
    assert res == []


def test_fusion_renomme_un_nom_ign_sans_coordonnees(tmp_path, monkeypatch):
    """« LHD_FXX_essai.laz » : le préfixe IGN sans x/y au nom. Gardé tel quel, les lecteurs de parts[2]/[3]
    (rognage) levaient « Nom de dalle inattendu » ; avant le 2026-12-01 il était renommé."""
    import pipeline.ign.preprocess as pp

    dalles = tmp_path / "dalles"
    dalles.mkdir()
    (dalles / "LHD_FXX_essai.laz").write_bytes(b"x")
    liste = tmp_path / "tri.txt"
    liste.write_text(f"LHD_FXX_essai.laz,{dalles / 'LHD_FXX_essai.laz'}\n", encoding="utf-8")
    monkeypatch.setattr(pp, "_extract_coordinates", lambda f, **kw: ("0650", "6860"))
    vus = []

    def _faux(task, file_index, log, cancel):
        vus.append(task.tile_name)
        merged = task.merged_dir / f"{task.tile_name}_merged.laz"
        merged.write_bytes(b"LAZ")
        return pp._PreprocessResult(index=task.index, tile_name=task.tile_name, merged_path=merged, success=True)

    monkeypatch.setattr(pp, "_process_single_tile_preprocess", _faux)
    pp.prepare_merged_tiles(sorted_list_file=liste, dalles_dir=dalles, output_dir=tmp_path / "out",
                            tile_overlap_percent=20, max_workers=1)
    assert vus == ["LHD_FXX_0650_6860"]


def test_couverture_exige_aussi_pdal_density(monkeypatch):
    """COUVERTURE dérive de la passe densité : sans pdal:density, le traitement mourrait à la première dalle."""
    import sys
    import types

    import pipeline.preflight as pf

    class _Registre:
        def algorithmById(self, a):
            return None if "density" in a else object()

        def providerById(self, p):
            return object()

    faux = types.SimpleNamespace(QgsApplication=types.SimpleNamespace(processingRegistry=lambda: _Registre()))
    monkeypatch.setitem(sys.modules, "qgis.core", faux)
    res = []
    pf._check_algos_pdal({"COUVERTURE": True}, res)
    assert not res[0].ok and "density" in res[0].details


def test_indexation_lit_les_extensions_en_majuscules(tmp_path, monkeypatch):
    """Le préflight compte *.LAZ (lister_laz) : l'indexation doit lire les mêmes fichiers (Linux/macOS)."""
    import pipeline.modes.local_laz as ll
    from pipeline.coords import CoordsResult

    (tmp_path / "A.LAZ").write_bytes(b"x")
    monkeypatch.setattr(ll, "infer_xy_from_file", lambda p: CoordsResult(x_km=650, y_km=1860))
    r = ll.build_sorted_list_from_local_laz(local_dir=tmp_path, sorted_list_file=tmp_path / "tri.txt")
    assert r.total == 1 and "A.LAZ" in (tmp_path / "tri.txt").read_text(encoding="utf-8")
