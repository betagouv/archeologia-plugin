"""Nom de l'analyse (0.19.0) : champ de l'étape 1, groupe parent des couches dans QGIS,
titre du rapport, champ ``nom_analyse`` de la trace.

L'arbre des couches est simulé (même interface que ``QgsLayerTreeGroup`` pour ce que le plugin
en appelle) : ``app.services.nom_analyse`` place les couches, ``ui/layer_loader`` et
``ui/qgs_writer`` ne font que lui passer la racine de leur projet — même arbre par construction.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from app.services import nom_analyse as na
from app.services.rapport_run import DonneesRapport, construire_html

SORTIE = r"C:\Users\x\_crash_tests\be_vl\indices"


# ── nom proposé, suivi du dossier ───────────────────────────────────
def test_nom_par_defaut_parent_et_dossier():
    assert na.nom_par_defaut(SORTIE) == "be_vl · indices"
    assert na.nom_par_defaut(SORTIE + "\\") == "be_vl · indices"
    assert na.nom_par_defaut("/home/u/sorties/zone_a/") == "sorties · zone_a"
    assert na.nom_par_defaut(r"D:\sortie") == "sortie"      # le lecteur n'est pas un dossier parent
    assert na.nom_par_defaut("") == ""


def test_nom_suit_le_dossier_tant_qu_il_n_est_pas_modifie():
    assert na.est_automatique("", SORTIE)
    assert na.est_automatique("be_vl · indices", SORTIE)
    assert na.est_automatique("  be_vl · indices ", SORTIE)
    assert not na.est_automatique("Prospection Vlaanderen", SORTIE)
    # Saisi à la main, puis le dossier change : le nom reste celui de l'utilisateur.
    assert not na.est_automatique("Prospection Vlaanderen", r"C:\autre\dossier")


def test_nom_de_config_et_ancienne_config():
    cfg = {"app": {"files": {"output_dir": SORTIE, "nom_analyse": "Ma prospection"}}}
    assert na.nom_de_config(cfg) == "Ma prospection"
    ancienne = {"app": {"files": {"output_dir": SORTIE}}}          # avant 0.19.0 : pas de champ
    assert na.nom_de_config(ancienne) == "be_vl · indices"
    vide = {"app": {"files": {"output_dir": SORTIE, "nom_analyse": "   "}}}
    assert na.nom_de_config(vide) == "be_vl · indices"
    assert na.nom_de_config(None) == ""


def test_config_par_defaut_porte_le_champ_et_garde_la_valeur(tmp_path):
    from config.config_manager import ConfigManager

    cm = ConfigManager(tmp_path)
    assert cm.default_config()["app"]["files"]["nom_analyse"] == ""
    garde = cm.fusionner({"app": {"files": {"output_dir": SORTIE, "nom_analyse": "Ma prospection"}}})
    assert garde["app"]["files"]["nom_analyse"] == "Ma prospection"
    ancienne = cm.fusionner({"app": {"files": {"output_dir": SORTIE}}})
    assert na.nom_de_config(ancienne) == "be_vl · indices"


def test_titre_du_groupe_avec_date_et_heure():
    assert na.titre_groupe("be_vl · indices", "2026-11-01T14:05:09") == "be_vl · indices — 01/11/2026 14:05"
    assert na.titre_groupe("be_vl · indices", "") == "be_vl · indices"
    assert na.titre_groupe("", "2026-11-01T14:05:09") == "Analyse — 01/11/2026 14:05"


def test_titre_lu_dans_la_trace_du_livrable(tmp_path):
    out = tmp_path / "be_vl" / "indices"
    (out / "livrable").mkdir(parents=True)
    trace = out / "livrable" / "traitement.json"
    trace.write_text(json.dumps({"date": "2026-11-01T14:05:09", "nom_analyse": "Flandre"}), encoding="utf-8")
    assert na.titre_du_livrable(out) == "Flandre — 01/11/2026 14:05"
    trace.write_text(json.dumps({"date": "2026-11-01T14:05:09"}), encoding="utf-8")   # trace antérieure
    assert na.titre_du_livrable(out) == "be_vl · indices — 01/11/2026 14:05"
    assert na.titre_du_livrable(tmp_path / "absent") == f"{tmp_path.name} · absent"   # sans trace : sans date


# ── arbre des couches simulé ────────────────────────────────────────
class _Couche:
    def __init__(self, nom):
        self.nom = nom


class _Noeud:
    def __init__(self, nom, couche=None):
        self._nom, self.couche, self._enfants, self._props = nom, couche, [], {}

    def name(self):
        return self._nom

    def setName(self, n):
        self._nom = n

    def children(self):
        return list(self._enfants)

    def customProperty(self, cle, defaut=None):
        return self._props.get(cle, defaut)

    def setCustomProperty(self, cle, valeur):
        self._props[cle] = valeur

    def findGroup(self, nom):
        for e in self._enfants:
            if e.couche is None:
                if e.name() == nom:
                    return e
                trouve = e.findGroup(nom)
                if trouve is not None:
                    return trouve
        return None

    def insertGroup(self, i, nom):
        g = _Noeud(nom)
        self._enfants.insert(i, g)
        return g

    def addGroup(self, nom):
        return self.insertGroup(len(self._enfants), nom)

    def addLayer(self, couche):
        self._enfants.append(_Noeud(couche.nom, couche))

    def insertLayer(self, i, couche):
        self._enfants.insert(i, _Noeud(couche.nom, couche))

    def removeChildNode(self, n):
        self._enfants.remove(n)

    def arbre(self):
        return [(e.name(), e.arbre()) if e.couche is None else e.name() for e in self._enfants]


def _est_groupe(n):
    return n.couche is None


def _charger(root, titre, *, mnt=True, derive=False):
    """Ce que font load_result_layers et write_validation_project, dans le même ordre."""
    parent = na.groupe_analyse(root, titre)
    if mnt:
        na.groupe_indices(parent).addLayer(_Couche("MNT · Relief nu"))
    na.groupe_structures(parent).addLayer(_Couche("Cratères"))
    if derive:
        na.groupe_structures(parent, "Regroupement de cratères").addLayer(_Couche("Zones"))
    na.groupe_qualite(parent).insertLayer(0, _Couche("Zones mal couvertes (<30 %)"))
    return parent


def test_arbre_groupe_parent_structures_indices_qa():
    root = _Noeud("")
    root.addLayer(_Couche("OpenStreetMap"))                 # couche de l'utilisateur
    _charger(root, "be_vl · indices — 01/11/2026 14:05", derive=True)
    assert root.arbre() == [
        ("be_vl · indices — 01/11/2026 14:05", [
            ("Qualité de la donnée", ["Zones mal couvertes (<30 %)"]),
            ("Structures", [("Regroupement de cratères", ["Zones"]), "Cratères"]),
            ("Indices", ["MNT · Relief nu"]),
        ]),
        "OpenStreetMap",
    ]


def test_qualite_structures_indices_dans_cet_ordre_quel_que_soit_l_ordre_de_creation():
    """2026-11-18 : le chargement en direct crée d'abord les rasters (COUVERTURE → « Qualité de la
    donnée »), puis les structures, puis la couche QA ; le .qgs fait l'inverse. Même arbre."""
    for ordre in (("qualite", "structures", "indices"), ("indices", "structures", "qualite"),
                  ("structures", "qualite", "indices"), ("indices", "qualite", "structures")):
        root = _Noeud("")
        parent = na.groupe_analyse(root, "A — 01/11/2026 14:05")
        for quoi in ordre:
            {"qualite": na.groupe_qualite, "structures": na.groupe_structures,
             "indices": na.groupe_indices}[quoi](parent).addLayer(_Couche(quoi))
        assert [n for n, _ in parent.arbre()] == ["Qualité de la donnée", "Structures", "Indices"], ordre


def test_les_produits_de_qualite_sont_ceux_de_l_etape_2():
    """Le libellé et la liste viennent de la section « Qualité de la donnée » de l'étape 2."""
    from app.services.indices_model import quality_keys

    assert na.GROUPE_QUALITE == "Qualité de la donnée"
    assert set(quality_keys()) == {"DENSITE", "COUVERTURE"}
    assert na.est_qualite("COUVERTURE") and na.est_qualite("DENSITE")
    assert not na.est_qualite("LD_A15_Rmin10_Rmax20_H1p7_V1") and not na.est_qualite("MNT")


def test_indice_coche_le_ld_sinon_le_premier():
    assert na.indice_coche(["SVF_R10_D16_V1_N0", "LD_A15_Rmin10_Rmax20_H1p7_V1", "MNT"]) == 1
    assert na.indice_coche(["LD", "MNT"]) == 0
    assert na.indice_coche(["SVF_R10_D16_V1_N0", "VAT_T0_B0", "MNT"]) == 0
    assert na.indice_coche(["MNT"]) == 0
    assert na.indice_coche(["LDX_bidon", "LD_A15"]) == 1        # « LD » est un sigle, pas un préfixe libre


def test_deux_analyses_deux_groupes_la_derniere_en_haut():
    root = _Noeud("")
    _charger(root, "A — 01/11/2026 14:05")
    _charger(root, "B — 01/11/2026 15:30")
    assert [n for n, _ in root.arbre()] == ["B — 01/11/2026 15:30", "A — 01/11/2026 14:05"]


def test_recharger_la_meme_analyse_reutilise_son_groupe_meme_renomme():
    root = _Noeud("")
    g = na.groupe_analyse(root, "A — 01/11/2026 14:05")
    assert na.groupe_analyse(root, "A — 01/11/2026 14:05") is g
    g.setName("Mon groupe")                                  # renommé par l'utilisateur
    assert na.groupe_analyse(root, "A — 01/11/2026 14:05") is g
    assert len(root.children()) == 1
    assert na.groupe_indices(g) is na.groupe_indices(g)
    assert na.groupe_structures(g, "R") is na.groupe_structures(g, "R")


def test_sans_titre_l_arbre_reste_a_plat():
    root = _Noeud("")
    assert na.groupe_analyse(root, "") is root
    assert na.groupe_indices(root) is root      # rasters à la racine, comme avant 0.19.0
    assert na.groupe_qualite(root) is root      # pas de groupe « Qualité » ni d'exclusivité à la racine


def test_purge_retire_les_groupes_du_plugin_vides_jamais_ceux_de_l_utilisateur():
    root = _Noeud("")
    vieux = _charger(root, "A — 01/11/2026 14:05", derive=True)
    root.addGroup("Mon groupe vide")                         # groupe de l'utilisateur, vide
    root.addGroup("A — 01/11/2026 14:05")                    # même nom, mais pas du plugin
    garde = _charger(root, "B — 01/11/2026 15:30")
    # La purge (par chemin) a retiré toutes les couches de A : ne restent que ses groupes.
    for n in vieux.children():
        if not _est_groupe(n):
            vieux.removeChildNode(n)
    for g in (na.groupe_indices(vieux), na.groupe_qualite(vieux),
              na.groupe_structures(vieux, "Regroupement de cratères")):
        for n in g.children():
            g.removeChildNode(n)
    s = na.groupe_structures(vieux)
    for n in s.children():
        if not _est_groupe(n):
            s.removeChildNode(n)
    # Un groupe ajouté par l'utilisateur DANS le groupe d'analyse reste.
    perso = vieux.addGroup("Mes notes")
    na.retirer_groupes_vides(root, _est_groupe)
    noms = [n.name() for n in root.children()]
    assert noms == ["B — 01/11/2026 15:30", "A — 01/11/2026 14:05", "Mon groupe vide", "A — 01/11/2026 14:05"]
    assert vieux.children() == [perso]                      # Qualité, Structures et Indices vides retirés
    assert garde.findGroup("Structures") is not None
    vieux.removeChildNode(perso)
    na.retirer_groupes_vides(root, _est_groupe)
    assert [n.name() for n in root.children()] == ["B — 01/11/2026 15:30", "Mon groupe vide", "A — 01/11/2026 14:05"]


def test_purge_retire_aussi_l_ancien_structures_a_la_racine():
    root = _Noeud("")
    s = root.insertGroup(0, "Structures")                    # chargé avant 0.19.0
    s.addGroup("Regroupement de cratères")
    na.retirer_groupes_vides(root, _est_groupe)
    assert root.children() == []


def test_chargement_et_qgs_passent_par_le_meme_placement():
    src = Path(__file__).resolve().parents[2] / "src" / "ui"
    for nom in ("layer_loader.py", "qgs_writer.py"):
        code = (src / nom).read_text(encoding="utf-8")
        assert "groupe_analyse(" in code and "groupe_structures(" in code and "groupe_indices(" in code, nom
    loader = (src / "layer_loader.py").read_text(encoding="utf-8")
    assert "retirer_groupes_vides(project.layerTreeRoot(), QgsLayerTree.isGroup)" in loader
    vue = (src / "run_view.py").read_text(encoding="utf-8")
    assert vue.count("titre_du_livrable(") >= 2               # chargement en direct et .qgs
    assert "titre_du_livrable(" in (src / "steps" / "step_6_resultats.py").read_text(encoding="utf-8")


# ── rapport et trace ────────────────────────────────────────────────
def test_titre_du_rapport():
    d = DonneesRapport(version="0.19.0", date="01/11/2026 à 14:05", mode="MNT existant",
                       nom_analyse="be_vl · indices")
    h = construire_html(d)
    assert "<h1>be_vl · indices</h1>" in h and "<title>be_vl · indices — 01/11/2026 à 14:05</title>" in h
    assert "Rapport de traitement" in h
    sans = construire_html(DonneesRapport(version="0.19.0", date="d", mode="m"))
    assert "<h1>Rapport de traitement</h1>" in sans


def test_traitement_json_et_rapport_portent_le_nom(tmp_path, monkeypatch):
    from app.services import finalize_service

    monkeypatch.setattr(finalize_service, "_collect_vrt_paths_and_build", lambda *a, **k: [])
    monkeypatch.setattr(finalize_service, "_build_coverage_polygons", lambda *a, **k: None)

    class _R:
        def __getattr__(self, _n):
            return lambda *a, **k: None

    out = tmp_path / "be_vl" / "indices"
    out.mkdir(parents=True)
    finalize_service.finalize_pipeline(output_dir=out, cv_cfg={}, rvt_params={}, reporter=_R(),
                                       start_time=time.time(), tiles_processed=1, active_products=["MNT"],
                                       ui_config={"app": {"files": {"output_dir": str(out)}}})
    trace = json.loads((out / "livrable" / "traitement.json").read_text(encoding="utf-8"))
    assert trace["nom_analyse"] == "be_vl · indices"          # config sans le champ : nom proposé
    assert "<h1>be_vl · indices</h1>" in (out / "livrable" / "rapport.html").read_text(encoding="utf-8")
    meta = next((out / "technique" / "journaux").glob("metadata_*.json"))
    assert json.loads(meta.read_text(encoding="utf-8"))["nom_analyse"] == "be_vl · indices"
    finalize_service.finalize_pipeline(output_dir=out, cv_cfg={}, rvt_params={}, reporter=_R(),
                                       start_time=time.time(), tiles_processed=1, active_products=["MNT"],
                                       ui_config={"app": {"files": {"output_dir": str(out),
                                                                    "nom_analyse": "Flandre"}}})
    trace = json.loads((out / "livrable" / "traitement.json").read_text(encoding="utf-8"))
    assert trace["nom_analyse"] == "Flandre"


def test_contexte_moderne_entre_structures_et_indices():
    """Recette du 2026-12-01 : « Contexte moderne » se rangeait à la racine, sous le groupe de l'analyse, donc
    dessiné sous l'indice opaque (invisible). Il va dans le groupe de SON analyse, sous les détections et
    au-dessus des indices, quel que soit l'ordre de création."""
    root = _Noeud("")
    g = _charger(root, "A — 01/11/2026 14:05")
    c = na.groupe_contexte(g)
    noms = [n.name() for n in g.children() if _est_groupe(n)]
    assert noms.index("Structures") < noms.index("Contexte moderne") < noms.index("Indices")
    assert na.groupe_contexte(g) is c
    # Sans groupe d'analyse (traitement d'avant 0.19.0) : pas de groupe d'analyse retrouvé.
    assert na.trouver_groupe_analyse(root, "B — 01/11/2026 15:30") is None
    assert na.trouver_groupe_analyse(root, "A — 01/11/2026 14:05") is g


def test_le_bouton_range_le_contexte_dans_son_analyse():
    from pathlib import Path

    src = Path(__file__).resolve().parents[2] / "src" / "ui"
    vue = (src / "run_view.py").read_text(encoding="utf-8")
    page = (src / "fonds_page.py").read_text(encoding="utf-8")
    assert "ajouter_contexte_du_traitement(" in vue      # la logique vit dans fonds_page (2026-12-01)
    assert "trouver_groupe_analyse(" in page and "groupe_contexte(analyse)" in page


def test_relance_dans_le_meme_dossier_reprend_le_groupe():
    """Séance MCP du 2026-12-01 : après une relance dans le même dossier, « Ajouter au projet » créait un second
    groupe (titre = nom + date) ; les polygones restaient dans l'ancien, les nouvelles couches (axes, centres)
    et l'indice partaient dans le nouveau, posé au-dessus — le raster cachait les polygones. Le groupe est
    reconnu par son dossier de sortie et prend la nouvelle date."""
    root = _Noeud("")
    g = na.groupe_analyse(root, "A — 01/12/2026 14:19", dossier="C:/sorties/demo")
    # Même dossier écrit autrement : « / » final partout ; « \ » seulement sous Windows (sous Linux et macOS,
    # c'est un autre chemin — vu par la CI du 2026-12-01).
    import os
    autre_ecriture = r"C:\sorties\demo" if os.name == "nt" else "C:/sorties/demo/"
    assert na.groupe_analyse(root, "A — 01/12/2026 16:36", dossier=autre_ecriture) is g
    assert g.name() == "A — 01/12/2026 16:36" and len(root.children()) == 1
    assert na.trouver_groupe_analyse(root, "A — 02/12/2026 09:00", dossier="C:/sorties/demo") is g
    # Renommé par l'utilisateur : repris, nom gardé.
    g.setName("Mon analyse")
    assert na.groupe_analyse(root, "A — 02/12/2026 09:00", dossier="C:/sorties/demo") is g
    assert g.name() == "Mon analyse"
    # Un autre dossier, même nom d'analyse : un autre groupe.
    autre = na.groupe_analyse(root, "A — 02/12/2026 09:00", dossier="C:/sorties/autre")
    assert autre is not g and len(root.children()) == 2


def test_les_appelants_donnent_le_dossier():
    from pathlib import Path

    src = Path(__file__).resolve().parents[2] / "src" / "ui"
    chargeur = (src / "layer_loader.py").read_text(encoding="utf-8")
    assert "groupe_analyse(root, titre_analyse)" not in chargeur
    for f in ("run_view.py", "steps/step_6_resultats.py"):
        assert "dossier_analyse=" in (src / f).read_text(encoding="utf-8"), f
    assert "trouver_groupe_analyse(QgsProject.instance().layerTreeRoot(), titre_du_livrable(out_dir), dossier=out_dir)" \
        in (src / "fonds_page.py").read_text(encoding="utf-8")


# ── Courbes de niveau (2026-12-12) ──────────────────────────────────────────

def test_pas_et_nom_des_courbes():
    """Pas = le plus grand de 0,25 m et de la demi-résolution : un MNT à 1 m ne dessine pas du bruit."""
    assert na.pas_des_courbes(0.5) == 0.25 and na.pas_des_courbes(0.25) == 0.25
    assert na.pas_des_courbes(1.0) == 0.5 and na.pas_des_courbes(2.0) == 1.0
    assert na.pas_des_courbes(0) == 0.25                      # résolution illisible : le pas par défaut
    assert na.nom_des_courbes(0.25) == "Courbes de niveau (0,25 m)"
    assert na.nom_des_courbes(0.5) == "Courbes de niveau (0,5 m)"
    assert na.nom_des_courbes(1.0) == "Courbes de niveau (1 m)"


def test_courbes_juste_au_dessus_des_indices():
    """Une couche à plat dans le groupe de l'analyse, entre « Structures » et « Indices » : hors du groupe
    exclusif (elle se superpose à l'indice affiché), dessinée par-dessus lui."""
    root = _Noeud("")
    parent = _charger(root, "A — 01/11/2026 14:05")
    na.ranger_courbes(parent, _Couche("Courbes de niveau (0,25 m)"))
    assert [n if isinstance(n, str) else n[0] for n in parent.arbre()] == [
        "Qualité de la donnée", "Structures", "Courbes de niveau (0,25 m)", "Indices"]
    racine = _Noeud("")                                       # sans titre : à plat, en fin d'arbre
    racine.addLayer(_Couche("MNT · Relief nu"))
    na.ranger_courbes(racine, _Couche("Courbes de niveau (0,25 m)"))
    assert racine.arbre() == ["MNT · Relief nu", "Courbes de niveau (0,25 m)"]


def _arbre(enfants):
    return {"nom": "", "couche": False, "coche": True, "exclusif": False, "enfants": [
        {"nom": "A", "couche": False, "coche": True, "exclusif": False, "enfants": enfants}]}


def _g(nom, exclusif=False, enfants=()):
    return {"nom": nom, "couche": False, "coche": True, "exclusif": exclusif, "enfants": list(enfants)}


def _c(nom, coche=False):
    return {"nom": nom, "couche": True, "coche": coche, "exclusif": False, "enfants": []}


def test_arbre_conforme_avec_les_courbes_decochees_avant_les_indices():
    indices = _g("Indices", True, [_c("LD · Structures en relief", True), _c("MNT · Relief nu")])
    assert na.ecarts_arbre(_arbre([_g("Structures"), _c("Courbes de niveau (0,25 m)"), indices]), "A") == []
    assert na.ecarts_arbre(_arbre([_g("Structures"), _c("Courbes de niveau (0,25 m)", True), indices]), "A") \
        == ["« Courbes de niveau (0,25 m) » cochée"]
    assert na.ecarts_arbre(_arbre([_c("Courbes de niveau (0,25 m)"), _g("Structures"), indices]), "A") \
        == ["« Courbes de niveau (0,25 m) » pas juste au-dessus de « Indices »"]
    assert na.ecarts_arbre(_arbre([_g("Structures"), _c("Autre"), indices]), "A") == ["couches hors des groupes : ['Autre']"]


def test_les_courbes_aux_deux_chargements():
    src = Path(__file__).resolve().parents[2] / "src" / "ui"
    assert "ajouter_courbes(" in (src / "qgs_writer.py").read_text(encoding="utf-8")
    assert (src / "layer_loader.py").read_text(encoding="utf-8").count("ajouter_courbes(") >= 2
