"""Fusion : une dalle est désignée par le chemin et les coordonnées de sa ligne (2026-12-17).

La mise en dalles des nuages fournis donne à la fusion des dalles de DEUX dossiers (nuages de l'utilisateur à
leur place, dalles découpées sous ``technique/sources/dalles_decoupees/``) dont le carré est déjà connu : une
dalle lisière peut n'avoir de points qu'à 4 m d'un bord, et l'en-tête la rangerait alors chez la voisine.
"""
import pipeline.ign.preprocess as pp


def _faux(vus):
    def _process(task, file_index, log, cancel):
        vus[task.tile_name] = (task, dict(file_index))
        merged = task.merged_dir / f"{task.tile_name}_merged.laz"
        merged.write_bytes(b"LAZ")
        return pp._PreprocessResult(index=task.index, tile_name=task.tile_name, merged_path=merged, success=True)
    return _process


def test_chemin_de_dalle(tmp_path):
    dalles = tmp_path / "dalles"
    ailleurs = tmp_path / "decoupees"
    dalles.mkdir()
    ailleurs.mkdir()
    (ailleurs / "LHD_FXX_0605_6843.laz").write_bytes(b"x")
    # adresse de téléchargement (IGN) : le dossier des dalles, comme toujours
    assert pp.chemin_de_dalle(dalles, "a.copc.laz", "https://data.geopf.fr/a.copc.laz") == dalles / "a.copc.laz"
    # chemin d'un fichier présent : c'est lui, où qu'il soit
    present = ailleurs / "LHD_FXX_0605_6843.laz"
    assert pp.chemin_de_dalle(dalles, present.name, str(present)) == present
    # chemin absent, ou champ vide : le dossier des dalles
    assert pp.chemin_de_dalle(dalles, "b.laz", str(ailleurs / "b.laz")) == dalles / "b.laz"
    assert pp.chemin_de_dalle(dalles, "b.laz", "") == dalles / "b.laz"


def test_nom_de_dalle():
    assert pp.nom_de_dalle("LHD_FXX_0605_6843_PTS_LAMB93_IGN69.copc.laz", "0605", "6843") == "LHD_FXX_0605_6843_PTS_LAMB93_IGN69"
    assert pp.nom_de_dalle("LHD_FXX_0605_6843.laz", "0605", "6843") == "LHD_FXX_0605_6843"
    assert pp.nom_de_dalle("chantier_nord.laz", "0650", "1860", "EPSG:27572") == "EPSG_27572_0650_1860"
    assert pp.nom_de_dalle("EPSG_27572_0650_1860.laz", "0650", "1860", "EPSG:27572") == "EPSG_27572_0650_1860"


def test_coords_connues_priment_sur_les_metadonnees(tmp_path, monkeypatch):
    """Un morceau dont les points sont à moins de 5 m du bord est (xmin = 605 996) : l'en-tête dit 606, la mise
    en dalles sait que c'est 605."""
    dalles = tmp_path / "dalles"
    dalles.mkdir()
    (dalles / "LHD_FXX_0605_6843.laz").write_bytes(b"x")
    liste = tmp_path / "tri.txt"
    liste.write_text(f"LHD_FXX_0605_6843.laz,{dalles / 'LHD_FXX_0605_6843.laz'}\n", encoding="utf-8")
    lus = []
    monkeypatch.setattr(pp, "_extract_coordinates", lambda f, **kw: lus.append(f) or ("0606", "6843"))
    vus = {}
    monkeypatch.setattr(pp, "_process_single_tile_preprocess", _faux(vus))
    pp.prepare_merged_tiles(sorted_list_file=liste, dalles_dir=dalles, output_dir=tmp_path / "out",
                            tile_overlap_percent=20, max_workers=1,
                            coords_connues={"LHD_FXX_0605_6843.laz": ("0605", "6843")})
    tache, index = vus["LHD_FXX_0605_6843"]
    assert (tache.x, tache.y) == ("0605", "6843") and lus == []     # l'en-tête n'est même pas relu
    assert index["0605_6843"][0] == "LHD_FXX_0605_6843.laz"


def test_deux_dossiers_de_dalles(tmp_path, monkeypatch):
    """Centrale sous dalles_decoupees/, voisine dans le dossier de l'utilisateur : chacune lue à son chemin."""
    utilisateur = tmp_path / "nuages"
    decoupees = tmp_path / "out" / "technique" / "sources" / "dalles_decoupees"
    utilisateur.mkdir()
    decoupees.mkdir(parents=True)
    centrale = decoupees / "LHD_FXX_0605_6843.laz"
    voisine = utilisateur / "chantier_est.laz"
    centrale.write_bytes(b"x")
    voisine.write_bytes(b"x")
    liste = tmp_path / "tri.txt"
    liste.write_text(f"{centrale.name},{centrale}\n{voisine.name},{voisine}\n", encoding="utf-8")
    coords = {centrale.name: ("0605", "6843"), voisine.name: ("0606", "6843")}
    monkeypatch.setattr(pp, "validate_las_or_laz_with_pdal", lambda p, **k: (True, "ok"))
    fusions = {}

    def _fusion(*, central_path, voisines, output_path, log, cancel, filtre=None):
        fusions[output_path.name] = (central_path, [p for p, _ in voisines])
        output_path.write_bytes(b"LAZ")
        return True

    monkeypatch.setattr(pp, "merge_tiles_flux", _fusion)
    monkeypatch.setattr(pp, "download_one", lambda *a, **k: (_ for _ in ()).throw(AssertionError("téléchargement")))
    res = pp.prepare_merged_tiles(sorted_list_file=liste, dalles_dir=utilisateur, output_dir=tmp_path / "out",
                                  tile_overlap_percent=20, max_workers=1, coords_connues=coords)
    assert not res.failed and len(res.merged_files) == 2
    assert fusions["LHD_FXX_0605_6843_merged.laz"] == (centrale, [voisine])
    assert fusions["LHD_FXX_0606_6843_merged.laz"] == (voisine, [centrale])


def test_deux_nuages_du_meme_carre_n_ecrivent_pas_le_meme_fusionne(tmp_path, monkeypatch):
    """Défaut d'avant le 2026-12-17 : deux nuages d'un même carré (dalles de 500 m) devenaient deux tâches de
    même nom de dalle, deux fils écrivaient le même ``<dalle>_merged.laz`` et il était compté deux fois."""
    dalles = tmp_path / "dalles"
    dalles.mkdir()
    for n in ("ouest.laz", "est.laz"):
        (dalles / n).write_bytes(b"x")
    liste = tmp_path / "tri.txt"
    liste.write_text("".join(f"{n},{dalles / n}\n" for n in ("ouest.laz", "est.laz")), encoding="utf-8")
    monkeypatch.setattr(pp, "_extract_coordinates", lambda f, **kw: ("0605", "6843"))
    ecrits = []

    def _process(task, file_index, log, cancel):
        merged = task.merged_dir / f"{task.tile_name}_merged.laz"
        ecrits.append(merged.name)
        merged.write_bytes(b"LAZ")
        return pp._PreprocessResult(index=task.index, tile_name=task.tile_name, merged_path=merged, success=True)

    monkeypatch.setattr(pp, "_process_single_tile_preprocess", _process)
    res = pp.prepare_merged_tiles(sorted_list_file=liste, dalles_dir=dalles, output_dir=tmp_path / "out",
                                  tile_overlap_percent=20, max_workers=2)
    assert ecrits == ["LHD_FXX_0605_6843_merged.laz"]              # un seul fil écrit ce fichier
    assert len(res.merged_files) == 1
    assert len(res.failed) == 1 and "est.laz" in res.failed[0] and "ouest.laz" in res.failed[0]


def test_liste_locale_avec_carres_deja_lus(tmp_path, monkeypatch):
    """L'indexation ne relit pas un nuage dont l'appelant a déjà le carré (mêmes lignes, même ordre)."""
    import pipeline.modes.local_laz as ll

    for n in ("b.laz", "a.laz"):
        (tmp_path / n).write_bytes(b"x")
    monkeypatch.setattr(ll, "infer_xy_from_file", lambda p: (_ for _ in ()).throw(AssertionError("relu")))
    r = ll.build_sorted_list_from_local_laz(local_dir=tmp_path, sorted_list_file=tmp_path / "tri.txt",
                                            xy_connus={"a.laz": (606, 6843), "b.laz": (605, 6843)})
    lignes = (tmp_path / "tri.txt").read_text(encoding="utf-8").splitlines()
    assert [ligne.split(",")[0] for ligne in lignes] == ["b.laz", "a.laz"] and r.total == 2
    assert r.coords == {} and r.mise_en_dalles is None
