"""Le panneau « Coupe » (``ui/coupe_dock.py``) n'est pas importable sans QGIS : ses règles se lisent dans le
source. Énumérations Qt scopées (Qt6), nuage jamais ajouté au projet, entrée de menu retirée au déchargement."""
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "dev" / "hooks"))
from enums_qt import enums_plats  # noqa: E402

DOCK = (RACINE / "src" / "ui" / "coupe_dock.py").read_text(encoding="utf-8")
MAIN = (RACINE / "main.py").read_text(encoding="utf-8")


def test_aucune_enumeration_plate():
    assert enums_plats(DOCK) == []


def test_le_nuage_n_entre_jamais_dans_le_projet():
    """Rien n'est chargé sans geste : le nuage sert à la coupe, il n'apparaît pas dans l'arbre des couches."""
    assert "addMapLayer" not in DOCK and "QgsPointCloudLayer(" in DOCK
    assert 'setSubsetString(f"Classification = {code}")' in DOCK


def test_le_panneau_ne_touche_ni_au_terrain_ni_a_une_vue_3d():
    assert "setTerrainProvider" not in DOCK and "Qgs3DMapCanvas" not in DOCK


def test_les_trois_verdicts_sont_ceux_du_formulaire():
    from src.app.services import coupe

    assert coupe.VERDICTS == ("oui", "peut-être", "non") and "cp.VERDICTS" in DOCK


def test_l_entree_de_menu_est_retiree_au_dechargement():
    assert MAIN.count("self.coupe_action") >= 5 and "removePluginMenu(self.tr(\"Archéolog'IA\"), self.coupe_action)" in MAIN
    assert "fermer(self.iface)" in MAIN


# ── « Voir le relief en 3D » ─────────────────────────────────────────────────────────────────────────
VUE = (RACINE / "src" / "ui" / "vue_3d.py").read_text(encoding="utf-8")


def test_vue_3d_creee_par_qgis_et_terrain_du_projet_intact():
    """Détruire une vue créée depuis Python fait tomber QGIS 4 ; le terrain du projet appartient à l'utilisateur."""
    assert enums_plats(VUE) == []
    assert "createNewMapCanvas3D(" in VUE and "Qgs3DMapCanvas(" not in VUE
    assert "setTerrainProvider" not in VUE and "addMapLayer" not in VUE and "deleteLater" not in VUE
    assert "setTerrainSettings(" in VUE
    # Projet sans système de coordonnées (vu : projet écrit par QGIS 4, ouvert dans QGIS 3) : scène blanche sinon.
    assert "reglages.setCrs(self._mnt.crs())" in VUE


def test_vue_3d_disponibilite_et_produit_d_une_couche(tmp_path):
    from src.app.services import vue_3d

    assert not vue_3d.disponible(34000) and vue_3d.disponible(34200) and vue_3d.disponible(40003)
    tif = tmp_path / "livrable" / "indices" / "SVF_R10_D16_V1_N0" / "tif" / "index_SVF.vrt"
    assert vue_3d.produit_de(str(tif), tmp_path) == "SVF"
    assert vue_3d.produit_de(str(tmp_path / "livrable" / "indices" / "MNT" / "tif" / "index_MNT.vrt"), tmp_path) == "MNT"
    assert vue_3d.produit_de(str(tmp_path / "ailleurs" / "x.tif"), tmp_path) is None
    assert vue_3d.cote_de_scene(10, 20) == 400.0 and vue_3d.cote_de_scene(300, 100) == 1200.0
    assert vue_3d.borne(0) == 1.0 and vue_3d.borne(25) == 10.0 and vue_3d.borne(3) == 3.0
    assert vue_3d.habillage_possible("ombre", {"MNT"}) and not vue_3d.habillage_possible("qualite", {"MNT", "SVF"})
    assert vue_3d.habillage_possible("qualite", {"MNT", "COUVERTURE"})
    assert [c for c, _l in vue_3d.HABILLAGES] == ["couches", "ombre", "qualite"]


def test_le_module_3d_est_importe_avant_toute_vue_3d_recue_de_qgis():
    """Recevoir en Python un ``Qgs3DMapCanvas`` (``createNewMapCanvas3D``, ``mapCanvases3D``) avant que
    ``qgis._3d`` soit importé fait tomber QGIS 3.44 (violation d'accès dans sip, vu en séance le 2026-12-12) :
    chaque fonction qui en reçoit un importe le module avant l'appel."""
    import ast

    arbre = ast.parse(VUE)
    appels = 0
    for fonction in (n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef)):
        lignes_import = [n.lineno for n in ast.walk(fonction)
                         if isinstance(n, (ast.Import, ast.ImportFrom)) and "qgis._3d" in ast.unparse(n)]
        for appel in (n for n in ast.walk(fonction) if isinstance(n, ast.Attribute)
                      and n.attr in ("createNewMapCanvas3D", "mapCanvases3D")):
            appels += 1
            assert lignes_import and min(lignes_import) < appel.lineno, (
                f"{fonction.name}() reçoit une vue 3D sans avoir importé qgis._3d")
    assert appels >= 2


def test_le_terrain_de_la_vue_3d_a_un_maillage_fin():
    """Créé depuis Python, le terrain d'une vue a 16 points par tuile : une structure de 30 m tombe entre
    les mailles et l'exagération ne grossit que le bloc (vu en séance le 2026-12-12). Le maillage et la
    hauteur des jupes sont posés à chaque réglage du terrain."""
    from src.app.services import vue_3d

    assert vue_3d.MAILLAGE_TERRAIN >= 128 and 0 < vue_3d.JUPE_M <= 1.0
    assert "terrain.setResolution(v3.MAILLAGE_TERRAIN)" in VUE and "terrain.setSkirtHeight(v3.JUPE_M)" in VUE


def test_la_selection_ne_remplit_pas_la_detection_dans_la_vue_3d():
    """Drapée, la détection sélectionnée est remplie du jaune de la sélection et cache le relief qu'on veut
    voir ; ``Qgs3DMapSettings.setSelectionColor`` n'y change rien (vu en séance le 2026-12-12). La vue drape
    des copies sans sélection, gardées hors du projet."""
    assert "def _sans_selection(" in VUE and ".clone()" in VUE and ".removeSelection()" in VUE
    assert "self._sans_selection(c)" in VUE and "setSelectionColor" not in VUE and "addMapLayer" not in VUE


def test_la_selection_est_en_contour_seul_sur_la_carte_tant_que_le_panneau_est_ouvert():
    """Le jaune plein de la sélection cache la détection qu'on valide (décision de l'utilisateur, 2026-12-12) :
    panneau ouvert, la couleur de sélection de la carte est transparente ; panneau rangé, celle d'avant
    revient. La couleur de sélection du projet n'est jamais touchée."""
    assert "def _alleger_la_selection(" in DOCK and "def _rendre_la_selection(" in DOCK
    # Même teinte, opacité nulle : un noir transparent égale le fond transparent des symboles en contour seul,
    # et QGIS donne alors au contour la couleur de sélection — la détection disparaît (vu en séance).
    assert "transparente.setAlpha(0)" in DOCK and "QColor(0, 0, 0, 0)" not in DOCK
    assert "self._canevas.setSelectionColor(self._couleur_selection)" in DOCK
    assert "self._projet.setSelectionColor" not in DOCK and "instance().setSelectionColor" not in DOCK
    ranger = DOCK[DOCK.index("    def ranger(self)"):]
    assert "self._rendre_la_selection()" in ranger[:ranger.index("\nclass ")]


def test_le_trait_de_coupe_se_masque_dans_la_vue_3d():
    """Le trait de coupe peut gêner la lecture de la détection : une case du panneau le retire de la carte
    et du relief de la vue 3D ; la coupe dessinée ne change pas."""
    assert "def montrer_trait(" in VUE and "self.trait" in VUE
    assert 'self._trait_case = QAction("Trait de coupe sur la carte", self)' in DOCK and ".montrer_trait(" in DOCK
    assert "menu.addAction(self._trait_case)" in DOCK          # dans « Affichage ▾ » depuis le 2026-12-19
    assert "self._bande.setVisible(self._trait_case.isChecked())" in DOCK


def test_la_courbe_n_est_coloree_que_dans_l_emprise():
    """La couleur de la structure s'arrête aux bords de la bande « détection » : pas d'échantillon voisin
    colorié au-delà (vu en séance le 2026-12-12)."""
    assert "pr.dedans[i - 1]" not in DOCK and "pr.dedans[i + 1]" not in DOCK


def test_la_qualite_du_sol_montre_aussi_les_zones_mal_couvertes(tmp_path):
    """« Qualité du sol » : la Densité (sinon la Couverture) et, par-dessus, les zones mal couvertes du
    traitement si la couche est dans le projet (demande de l'utilisateur, 2026-12-12)."""
    from src.app.services import vue_3d

    zones = tmp_path / "livrable" / "indices" / "COUVERTURE" / "zones_mal_couvertes.gpkg"
    assert vue_3d.est_zones_mal_couvertes(f"{zones}|layername=zones_mal_couvertes", tmp_path)
    assert not vue_3d.est_zones_mal_couvertes(str(tmp_path / "livrable" / "detections" / "enclos" / "enclos.gpkg"), tmp_path)
    assert not vue_3d.est_zones_mal_couvertes(str(tmp_path / "ailleurs" / "zones_mal_couvertes.gpkg"), tmp_path)
    assert "v3.est_zones_mal_couvertes(" in VUE and "self._zones" in VUE


def test_toutes_les_couches_calculees_sont_proposees_en_habillage():
    """Sur le relief de la vue 3D, chaque image calculée par le traitement et présente dans le projet se
    choisit dans la liste, après les trois habillages fixes (demande de l'utilisateur, 2026-12-16)."""
    from src.app.services import vue_3d

    liste = vue_3d.habillages([("id_ld", "LD · Structures en relief"), ("id_mnt", "MNT · Relief nu")])
    assert liste[:3] == list(vue_3d.HABILLAGES)
    assert liste[3:] == [("couche:id_ld", "LD · Structures en relief"), ("couche:id_mnt", "MNT · Relief nu")]
    assert vue_3d.habillages([]) == list(vue_3d.HABILLAGES)
    assert vue_3d.couche_de("couche:id_ld") == "id_ld" and vue_3d.couche_de("ombre") is None
    # Une couche choisie puis retirée du projet (ou un autre traitement) : retour aux couches affichées.
    assert vue_3d.habillage_possible("couche:id_ld", {"MNT"}, ["id_ld"])
    assert not vue_3d.habillage_possible("couche:id_ld", {"MNT"}, ["autre"])
    assert "def habillages(" in VUE and "v3.couche_de(self.habillage)" in VUE
    assert "def _remplir_habillages(" in DOCK and "self._vue3d.habillages(" in DOCK


def test_le_panneau_pilote_une_seule_vue_3d():
    """La vue suit la détection : une vue réutilisée, réglée depuis la barre du panneau."""
    assert VUE.count("createNewMapCanvas3D(") == 1 and "def ouverte(" in VUE
    for reglage in ("regler_exageration", "regler_habillage", "regler_azimut", "montrer_detections", "tracer"):
        assert f"def {reglage}(" in VUE and f".{reglage}(" in DOCK


# ── Étude UI/UX du 2026-12-16 (D:/brouillons/etude_3d/ui_ux) : une proposition, un test ──────────────


def test_p3_une_touche_donne_un_verdict_et_ne_l_efface_jamais():
    """La touche d'un verdict déjà donné l'effaçait (bascule du bouton), et une touche maintenue écrivait et
    effaçait en boucle. Les touches passent ``bascule=False`` ; Suppr et le second clic effacent."""
    assert "self._raccourci(touche, b.click)" not in DOCK
    assert "self._raccourci(touche, lambda v=verdict: self._donner_verdict(v, bascule=False))" in DOCK
    assert "raccourci.setAutoRepeat(repete)" in DOCK and "repete: bool = False" in DOCK
    assert 'self._raccourci("Delete", self._effacer_verdict)' in DOCK
    assert "if actuel == verdict and not bascule:" in DOCK


def test_p15_choisir_une_coupe_coche_son_bouton():
    """Appelé sans clic (touche, script de rendu), ``_choisir_coupe`` laissait l'ancien bouton enfoncé : les
    captures de recette montraient « Au milieu » sous une coupe libre."""
    corps = DOCK[DOCK.index("    def _choisir_coupe("):DOCK.index("    def _segment(")]
    assert "self._groupe_coupes.button(len(self._segments) if i < 0 else i)" in corps and "bouton.setChecked(True)" in corps


def test_p1_passer_a_la_suivante_apres_le_verdict():
    """Une case, décochée par défaut et gardée d'une session à l'autre : le verdict écrit amène la détection
    suivante. Jamais après un effacement ni un échec d'écriture."""
    assert 'self._enchainer = QCheckBox("Passer à la suivante après le verdict")' in DOCK
    assert "self._enchainer.setChecked(self._reglage(CLE_ENCHAINER, False))" in DOCK
    assert "if ok and enchainer and valeur is not None and self._enchainer.isChecked():" in DOCK
    assert "self._minuteur_suite.setInterval(DELAI_ENCHAINER_MS)" in DOCK and "singleShot(DELAI_ENCHAINER_MS" not in DOCK     # un seul, qui s'arrête


def test_p2_les_touches_marchent_depuis_la_carte():
    """Les raccourcis du panneau meurent dès qu'on clique sur la carte : panneau visible, O, P, N et Entrée
    tapés sur la carte sont lus (signal ``keyPressed`` du canevas, débranché quand le panneau se range).
    Espace reste à QGIS. Le panneau prend la main à l'ouverture et après « Suivante »."""
    assert "self._canevas.keyPressed.connect(self._touche_sur_la_carte)" in DOCK
    assert "self._canevas.keyPressed.disconnect(self._touche_sur_la_carte)" in DOCK
    ranger = DOCK[DOCK.index("    def ranger(self)"):]
    assert "self._ecouter_la_carte(False)" in ranger[:ranger.index("\nclass ")]
    touche = DOCK[DOCK.index("    def _touche_sur_la_carte("):DOCK.index("    def _cadrer(")]
    assert "bascule=False" in touche and "Key_Space" not in DOCK and "_MODIFICATEURS_EXCLUS" in touche
    assert DOCK.count("_suivante.setFocus()") >= 2
    from src.app.services import coupe

    assert "(touche Espace)" in coupe.VIDE_SELECTION


def test_p14_raccourcis_des_coupes_et_de_precedente():
    """Touches 1, 2, 3 pour les coupes proposées, L pour la coupe libre, Maj+Espace pour « Précédente » ;
    chaque touche est écrite dans l'infobulle de son bouton."""
    assert "self._raccourci(str(k + 1), lambda k=k: self._coupe_au_clavier(k))" in DOCK
    assert 'self._raccourci("L", lambda: self._coupe_au_clavier(-1))' in DOCK
    assert 'self._raccourci("Shift+Space", self._precedente.click)' in DOCK
    assert "touche Maj+Espace" in DOCK and 'b.setToolTip(f"Touche {i + 1}")' in DOCK and "(touche L)" in DOCK


def test_p10_verdict_donne_visible_et_compteur_de_ce_qui_reste():
    """Le verdict donné se lit par une coche et la graisse (jamais par une couleur : elle se heurterait à
    celles des couches) ; le compteur dit aussi combien de détections affichées ont un verdict, compte tenu
    à jour par le signal ``attributeValueChanged`` de la couche (panneau, formulaire ou table)."""
    assert 'b.setText(("✓ " if donne else "") + self._libelles[verdict])' in DOCK and "police.setBold(donne)" in DOCK
    assert "avec verdict" in DOCK and "(couche.attributeValueChanged," in DOCK
    assert "def _valeur_changee(" in DOCK and "self._verdicts_donnes.clear()" in DOCK
    assert "setStyleSheet" not in DOCK[DOCK.index("    def _activer_gestes("):DOCK.index("    def _texte_du_rang(")]


def test_p11_ce_qui_ne_peut_rien_faire_est_grise():
    """Sans coupe affichée, « Retirer la pente » et « Trait de coupe » sont grisées ; « Voir le relief en 3D »
    ne s'active qu'avec une détection sélectionnée et le MNT du traitement dans le projet, et son infobulle
    dit ce qui manque. La vue ne s'ouvre plus sur toute l'étendue de la carte."""
    gestes = DOCK[DOCK.index("    def _activer_gestes("):DOCK.index("    def _texte_du_rang(")]
    assert "self._regler_la_pente()" in gestes and "self._trait_case.setEnabled(coupe_montree)" in gestes
    assert "self._bouton_3d.setEnabled(refus is None)" in gestes and "refus or self._infobulle_3d" in gestes
    assert "def possible(" in VUE and "v3.SANS_DETECTION" in DOCK
    assert "if self._vue3d is None or self._refus_3d() is not None:" in DOCK


def test_p13_les_champs_de_la_coupe_libre_se_nomment():
    """« 0 ° » et « 60 m » sans étiquette ne se devinaient pas : chaque champ porte son nom en préfixe, et
    la direction s'écrit aussi en clair (« nord → sud », la même fonction que sous la coupe) : sous le dessin
    (« A · nord … sud · B ») et, depuis le 2026-12-19, dans l'infobulle du champ plutôt que dans un texte à côté."""
    assert 'self._direction.setPrefix("direction ")' in DOCK and 'self._longueur.setPrefix("longueur ")' in DOCK
    assert "self._direction.setToolTip(f\"{AIDE_DIRECTION} Ici : {profil.orientation}.\"" in DOCK


def test_p5_titre_et_etat_elides_et_structure_ecrite_une_fois():
    """Le titre et la ligne d'état étaient coupés net, au milieu d'un mot sous Qt6 : étiquettes élidées (points
    de suspension, texte entier en infobulle). Le nom de la structure, déjà dans la liste voisine, quitte le titre."""
    assert DOCK.count("EtiquetteElidee(") == 1 and "self._etat.setText(" not in DOCK and "self._titre.setText(" not in DOCK
    assert 'cp.titre(self._nom_de_l_objet(self._couche, self._fid), self._attributs, sol_d_abord=True)' in DOCK
    elide = (RACINE / "src" / "ui" / "widgets" / "etiquette_elidee.py").read_text(encoding="utf-8")
    assert enums_plats(elide) == [] and "ElideRight" in elide and "def texte(" in elide


def test_p4_le_mode_d_emploi_quitte_la_ligne_d_etat():
    """La ligne d'état ne reçoit plus que le message du dernier geste, les alertes et les faits de la détection
    (``coupe.ligne_d_etat``) ; « tirets : ligne de sol » s'écrit dans le dessin, la phrase entière dans son
    infobulle, qui ne s'ouvre pas sur le tracé (le survol y lit les valeurs)."""
    assert "self._etat.set_texte(" in DOCK and DOCK.count("self._etat.set_texte(") == 1
    assert "cp.ligne_d_etat(self._message, [*self._alertes, *self._alertes_de_la_comparaison()], self._faits)" in DOCK
    assert "cp.LEGENDE_SOL" in DOCK and "cp.AIDE_PENTE_RETIREE" in DOCK and "QEvent.Type.ToolTip" in DOCK
    assert 'self._dire("erreur", "Le verdict n' in DOCK
    assert "Hauteurs par rapport à la ligne de sol (tirets).\"" not in DOCK


def test_p6_les_legendes_sont_dans_le_dessin():
    """La légende des classes du nuage n'existait que dans la ligne d'état, où elle était coupée : elle est
    dessinée (pastille et nom par classe présente). L'unité s'écrit sur la graduation du haut ; un tronçon sans
    point sol porte un trait au-dessus de la bande (pas la seule teinte) ; l'infobulle explique la bande."""
    from src.app.services import coupe

    assert "for _code_las, nom, couleur in cp.CLASSES_NUAGE if couleur in vues" in DOCK
    assert "LARGEUR_LEGENDE_NUAGE" in DOCK and 'valeur += " m"' in DOCK and "échelle du nuage" in DOCK
    assert "if rang == 0:" in DOCK and "cp.AIDE_BANDE" in DOCK
    assert '"vert clair"' not in DOCK
    assert "moins de 2" in coupe.AIDE_BANDE and "16 et plus" in coupe.AIDE_BANDE and "aucun" in coupe.AIDE_BANDE


def test_p12_contrastes_du_dessin_et_lisere_du_trait_sur_la_carte():
    """Textes discrets plus opaques (≈ 4,6:1), « détection » dans la couleur du texte, liseré de la couleur
    du fond sous la courbe quand la couleur de la couche contraste trop peu, trait de coupe de la carte noir
    sur liseré blanc comme dans la vue 3D."""
    assert "OPACITE_DISCRET = 165" in DOCK and "discret.setAlpha(OPACITE_DISCRET)" in DOCK
    assert "cp.contraste(self._couleur.getRgb(), fond.getRgb()) < cp.CONTRASTE_MINIMAL" in DOCK
    assert "self._lisere = QgsRubberBand(" in DOCK and "self._lisere.setVisible(self._trait_case.isChecked())" in DOCK
    assert "for element in (self._bande, self._lisere, self._emprise_bande, self._marqueur, self._lisere_des_pieds," in DOCK


def test_p8_la_barre_3d_est_repliee_tant_que_la_vue_est_fermee():
    """Vue fermée, la rangée de réglages 3D prenait sa hauteur au dessin pour des réglages sans effet : seule
    reste « Voir le relief en 3D », dans la colonne des gestes. Vue ouverte, la rangée apparaît (« Vue 3D : »,
    « Sur le relief : », « Soleil : sud-est » pour le seul relief ombré) et le bouton recadre. Une veille d'une
    seconde, panneau visible, replie la rangée quand la vue est fermée à la main."""
    from src.app.services import vue_3d

    assert "self._barre_3d.setVisible(ouverte)" in DOCK and "self._barre_3d.setVisible(True)" not in DOCK
    assert "self._veille_3d.timeout.connect(self._suivre_la_vue)" in DOCK
    assert "self._veille_3d.start()" in DOCK and "self._veille_3d.stop()" in DOCK
    assert 'QLabel("Vue 3D :")' in DOCK and 'QLabel("Sur le relief :")' in DOCK
    assert "recadrer=self._vue3d.ouverte()" in DOCK and "recadrer: bool = False" in VUE
    assert vue_3d.direction(135) == "sud-est" and vue_3d.direction(0) == "nord" and vue_3d.direction(359) == "nord"
    assert vue_3d.direction(315) == "nord-ouest" and vue_3d.direction(15) == "nord-nord-est"
    assert (vue_3d.OUVRIR, vue_3d.RECADRER) == ("Voir le relief en 3D", "Recadrer la vue 3D")


def test_la_ligne_d_etat_suit_un_changement_de_theme():
    """Vu au rendu en palette sombre (2026-12-16) : la ligne d'état gardait le gris du thème clair."""
    assert "evenement.type() == QEvent.Type.PaletteChange" in DOCK


def test_p9_tourner_autour_de_la_detection_depuis_le_panneau():
    """Sept commandes de caméra dans la rangée « Vue 3D : » (boutons, et touches quand le panneau a la main),
    qui visent toujours la détection par l'appel déjà éprouvé (``_viser``) : aucun événement de QGIS n'est
    intercepté. Vue fermée, les touches sont rendues aux listes et aux curseurs."""
    from src.app.services import vue_3d

    assert vue_3d.pose(100, 40, 0, "gauche") == (100, 40, 30) and vue_3d.pose(100, 40, 10, "droite") == (100, 40, 340)
    assert vue_3d.pose(100, 5, 0, "haut") == (100, 0, 0) and vue_3d.pose(100, 75, 0, "bas") == (100, 80, 0)
    assert vue_3d.pose(100, 40, 0, "pres") == (80, 40, 0) and vue_3d.pose(5, 40, 0, "pres") == (5, 40, 0)
    assert vue_3d.pose(80, 40, 0, "loin")[0] == 100 and vue_3d.pose(100, 40, 77, "dessus") == (100, 0, 0)
    assert [c[0] for c in vue_3d.COMMANDES_CAMERA] == ["gauche", "droite", "haut", "bas", "loin", "pres", "dessus"]
    assert "def bouger(" in VUE and "self._viser(*v3.pose(" in VUE
    assert "for geste, libelle, touche, infobulle in v3.COMMANDES_CAMERA:" in DOCK
    assert "raccourci.setEnabled(ouverte)" in DOCK
    # Entrée dans un champ de nombre, double-clic sur un verdict : jamais un filtre sur la carte de QGIS.
    assert sorted(re.findall(r"(\w+)\.installEventFilter", DOCK)) == ["b", "champ"]


def test_p16_la_souris_de_la_vue_3d_est_celle_de_la_demonstration():
    """Demande de l'utilisateur (2026-12-16) : la navigation de la démonstration de l'étude — glisser tourne
    autour du point visé, la molette approche, le clic droit glissé déplace. Un filtre d'événements sur la vue
    de QGIS, retiré avant que l'extension la lâche ; aucune exception n'en sort (elle ferait tomber QGIS)."""
    import pytest

    from src.app.services import vue_3d

    assert vue_3d.orbite(40, 0, 10, 0) == (40, 357) and vue_3d.orbite(40, 0, 0, 10) == (37, 0)
    assert vue_3d.orbite(1, 0, 0, 100)[0] == 0 and vue_3d.orbite(80, 0, 0, -100)[0] == 88        # ni dessous, ni à l'horizon
    # Cap au nord : glisser à droite amène le relief à droite (le point visé part à l'ouest) ; vers le bas, au nord.
    x, y = vue_3d.glisse(0, 0, 100, 0, 10, 0, 500)
    assert x < 0 and y == pytest.approx(0)
    x, y = vue_3d.glisse(0, 0, 100, 0, 0, 10, 500)
    assert x == pytest.approx(0) and y > 0
    assert vue_3d.glisse(0, 0, 200, 0, 10, 0, 500)[0] == pytest.approx(2 * vue_3d.glisse(0, 0, 100, 0, 10, 0, 500)[0])
    assert vue_3d.molette(100, 1) == pytest.approx(90) and vue_3d.molette(100, -1) > 100 and vue_3d.molette(5, 3) == 5
    assert "class _Souris(QObject):" in VUE and "installEventFilter(self._filtre)" in VUE
    assert "removeEventFilter(filtre)" in VUE and "setInputHandlersEnabled(True)" in VUE
    oublier = VUE[VUE.index("    def oublier(self)"):]
    assert "self._retirer_la_souris()" in oublier
    filtre = VUE[VUE.index("    def eventFilter("):VUE.index("    def _position(")]
    assert "except Exception" in filtre and "return False" in filtre
    assert "vue.regler_souris(self._souris_3d.isChecked())" in DOCK and "vue.sur_touche = self._touche_sur_la_carte" in DOCK


def test_p17_le_panneau_s_ouvre_depuis_la_barre_d_outils():
    """Une icône à côté de celle de l'assistant : une case qui suit la visibilité du panneau, retirée de la
    barre d'outils au déchargement."""
    assert "self.iface.addToolBarIcon(self.coupe_action)" in MAIN and "self.iface.removeToolBarIcon(self.coupe_action)" in MAIN
    assert "self.coupe_action.setCheckable(True)" in MAIN and "icon_coupe.png" in MAIN
    assert (RACINE / "data" / "icon_coupe.png").is_file()
    assert 'NOM_ACTION = "ArcheologiaCoupeAction"' in DOCK and 'setObjectName("ArcheologiaCoupeAction")' in MAIN
    assert "self._action.setChecked(not self.isHidden())" in DOCK and "def masquer(" in DOCK


def test_p7_le_manuel_decrit_le_panneau():
    """Règle du projet : toute fonctionnalité visible a son chapitre. Le panneau a le sien depuis le
    2026-12-23 (cinq mille mots noyaient « Vos résultats »), avec son image et ses touches ; « Aide » l'ouvre."""
    assert 'cle="coupe"' in _corps(DOCK, "CoupePanel", "_ouvrir_l_aide")
    chapitre = (RACINE / "aide" / "09-coupe.md").read_text(encoding="utf-8")
    assert "## Donner un verdict" in chapitre and "img/coupe-detections.png" in chapitre
    assert (RACINE / "aide" / "img" / "coupe-detections.png").is_file()
    for mot in ("Passer à la suivante après le verdict", "Souris : tourner autour de la détection", "Suppr", "Maj+Espace", "Recadre"):
        assert mot.lower() in chapitre.lower(), mot


def test_un_i_montre_les_raccourcis_du_panneau():
    """Demande de l'utilisateur (2026-12-16) : un petit « ⓘ » à côté des verdicts liste les raccourcis, au
    survol et au clic. Chaque raccourci branché dans le panneau y figure, et le manuel dit les mêmes."""
    from src.app.services import coupe

    html = coupe.raccourcis_html()
    for touche in ("O · P · N", "Suppr", "Maj+Espace", "1 · 2 · 3 · L", "←"):
        assert touche in html
    assert 'QPushButton("ⓘ")' in DOCK and "cp.raccourcis_html()" in DOCK and "Qt.FocusPolicy.NoFocus" in DOCK
    manuel = (RACINE / "aide" / "09-coupe.md").read_text(encoding="utf-8")
    assert "ⓘ" in manuel


def test_la_coupe_libre_s_allonge_devant_une_detection_plus_grande():
    assert "cp.longueur_libre_minimale(self._geometrie, (c.x, c.y), self._direction.value())" in DOCK
    assert "if self._longueur.value() < besoin:" in DOCK


def test_l_action_du_panneau_est_detruite_au_dechargement():
    """Vu en séance le 2026-12-16 : après un rechargement de l'extension, l'ancienne action (enfant de la
    fenêtre de QGIS) survivait sous le même nom ; le panneau et le clic retrouvaient la morte."""
    decharger = MAIN[MAIN.index("    def unload(self)"):]
    assert "self.coupe_action.deleteLater()" in decharger
    assert decharger.index("self.coupe_action.deleteLater()") < decharger.index("self.coupe_action = None")


def test_la_fenetre_de_la_vue_3d_s_ouvre_a_une_taille_lisible():
    """Demande de l'utilisateur (2026-12-16) : la vue 3D s'ouvrait trop petite. On agrandit à l'ouverture
    seulement, sans dépasser l'écran, et sans réduire une fenêtre déjà plus grande."""
    from src.app.services import vue_3d

    assert vue_3d.taille_de_fenetre(400, 300, 1920, 1040) == (1000, 760)
    assert vue_3d.taille_de_fenetre(1400, 300, 1920, 1040) == (1400, 760)      # on n'ôte rien
    assert vue_3d.taille_de_fenetre(1000, 760, 1920, 1040) is None
    assert vue_3d.taille_de_fenetre(1200, 900, 1920, 1040) is None
    assert vue_3d.taille_de_fenetre(400, 300, 1000, 700) == (900, 630)         # petit écran : 90 %
    assert "self._agrandir()" in VUE and "v3.taille_de_fenetre(" in VUE


def test_la_vue_3d_reprend_ses_couches_quand_la_carte_change_les_siennes():
    """Vu sous QGIS 4 (2026-12-16) : à chaque changement des couches de la carte, QGIS redonne à la vue 3D
    les couches du projet, et la détection sélectionnée revient remplie de jaune. La vue écoute la carte et
    repose ses copies sans sélection juste après, tant qu'elle est ouverte ; l'écoute s'arrête au déchargement."""
    assert "mapCanvas().layersChanged" in VUE and "def _carte_changee(" in VUE
    reposer = VUE[VUE.index("    def _reposer_les_couches("):]
    reposer = reposer[:reposer.index("\n    def ", 10)]
    assert "self.ouverte()" in reposer and "self._couches()" in reposer
    assert "QTimer.singleShot(0, self._reposer_les_couches)" in VUE          # après la remise de QGIS
    oublier = VUE[VUE.index("    def oublier("):]
    assert "self._ecouter_la_carte(False)" in oublier[:oublier.index("\n    def ", 10) if "\n    def " in oublier[10:] else len(oublier)]
    assert "self._ecouter_la_carte(True)" in VUE


def test_choisir_une_structure_montre_sa_premiere_detection():
    """Demande de l'utilisateur (2026-12-16) : changer de structure dans la liste laissait le panneau vide
    jusqu'au clic sur « Suivante ». Le choix fait à la main (``activated``, jamais le remplissage de la liste)
    montre la première détection à valider, sauf si la couche en a déjà une de sélectionnée."""
    assert "self._combo.activated.connect(self._structure_choisie)" in DOCK
    choisie = DOCK[DOCK.index("    def _structure_choisie("):]
    choisie = choisie[:choisie.index("\n    def ", 10)]
    assert "selectedFeatureCount()" in choisie and "self._fid = None" in choisie and "self._aller(1)" in choisie
    # La couche garde sa détection déjà sélectionnée, mais la carte s'y cadre aussi (vu en séance : la coupe
    # changeait, la carte restait sur l'ancienne structure).
    assert "self._cadrer(self._couche, self._fid)" in choisie


def test_le_panneau_porte_la_raison_la_nature_et_la_note():
    """Les trois compléments du verdict (2026-12-16), facultatifs. Une raison donne le « non » d'une seule
    touche et n'empêche pas d'enchaîner ; un verdict qui n'est plus « non » efface la raison ; la note part
    vers SA détection, même si Entrée a déjà fait passer à la suivante ; une colonne absente est créée à la
    première écriture, jamais à l'ouverture."""
    for nom in ("def _donner_raison(", "def _donner_nature(", "def _ecrire_la_note(", "def _ecrire_champ(",
                "def _ajouter_champ(", "def _poser_les_complements("):
        assert nom in DOCK, nom
    raison = DOCK[DOCK.index("    def _donner_raison("):]
    raison = raison[:raison.index("\n    def ", 10)]
    assert 'self._donner_verdict("non", bascule=False, enchainer=False)' in raison
    assert "self._enchainer.isChecked()" in raison
    verdict = DOCK[DOCK.index("    def _donner_verdict("):]
    verdict = verdict[:verdict.index("\n    def ", 10)]
    assert 'valeur != "non"' in verdict and "self._ecrire_champ(cp.CHAMP_RAISON, None)" in verdict
    poser = DOCK[DOCK.index("    def _poser_les_complements("):]
    poser = poser[:poser.index("\n    def ", 10)]
    assert poser.index("self._note_cle = cle") < poser.index("self._ecrire_la_note(ancienne)")
    champ = DOCK[DOCK.index("    def _ecrire_champ("):]
    champ = champ[:champ.index("\n    def ", 10)]
    assert "if valeur is None:" in champ and "self._ajouter_champ(" in champ      # rien à effacer : rien à créer
    assert "QMetaType.Type.QString" in DOCK and "QVariant.Type.String" in DOCK     # QGIS 4 et QGIS 3.34
    assert "for touche, valeur, exemples in cp.RAISONS" in DOCK and "_TOUCHES_RAISON" in DOCK


def test_ouvrir_le_panneau_montre_une_detection_et_cadre_la_carte():
    """Demande de l'utilisateur (2026-12-16) : le clic sur l'icône du panneau montre aussitôt une détection
    (celle déjà sélectionnée, sinon la première à valider) et cadre la carte dessus. Seulement à ce clic :
    un panneau que QGIS rouvre au démarrage ne déplace pas la carte."""
    ouvrir_ = DOCK[DOCK.index("\ndef ouvrir("):DOCK.index("\ndef masquer(")]
    assert "_dock.panneau.commencer()" in ouvrir_
    afficher = DOCK[DOCK.index("    def afficher(self)"):DOCK.index("    def _ecouter_la_carte(")]
    assert "commencer" not in afficher and "_structure_choisie" not in afficher
    commencer = DOCK[DOCK.index("    def commencer(self)"):]
    assert "self._structure_choisie(" in commencer[:commencer.index("\n    def ", 10)]


def test_un_lancement_libere_les_fichiers_que_le_panneau_et_la_vue_3d_tiennent():
    """Vu en recette (2026-12-17) : relancer un traitement dans le même dossier échouait sur chaque modèle
    (« ce fichier est utilisé par un autre processus ») — la vue 3D, même fermée, gardait hors du projet ses
    copies sans sélection des couches de détections, donc leurs GeoPackages ouverts. Le lancement détache les
    couches du projet ; il fait aussi lâcher ces copies, le relief ombré et les rasters lus par le panneau.
    Une vue fermée à la main les lâche d'elle-même."""
    vue_run = (RACINE / "src" / "ui" / "run_view.py").read_text(encoding="utf-8")
    assert vue_run.index("liberer_les_fichiers()") < vue_run.index("detacher_couches_du_dossier(ctx.output_dir")
    liberer = DOCK[DOCK.index("\ndef liberer_les_fichiers("):]
    assert "_rasters.clear()" in liberer and "_vue3d.liberer()" in liberer
    lacher = VUE[VUE.index("    def liberer(self)"):]
    lacher = lacher[:lacher.index("\n    def ", 10)]
    assert "self._copies, self._a_lacher = {}, []" in lacher and "self._ombre = None" in lacher and "setLayers(" in lacher
    ouverte = VUE[VUE.index("    def ouverte(self)"):VUE.index("    def produits(self)")]
    assert "self._copies" in ouverte and "self._ombre = None" in ouverte


def _corps(source: str, classe: str, methode: str) -> str:
    import ast

    arbre = ast.parse(source)
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.ClassDef) and noeud.name == classe:
            for f in noeud.body:
                if isinstance(f, ast.FunctionDef) and f.name == methode:
                    return ast.get_source_segment(source, f)
    raise AssertionError(f"{classe}.{methode} introuvable")


def test_vue_3d_ne_detruit_jamais_une_couche_que_la_scene_montre():
    """2026-12-18, QGIS 3.44 : « Voir en 3D » sur une vue ouverte vidait ``_copies`` avant ``setLayers`` ; les
    copies détruites, la scène se débranchait d'adresses mortes (access violation dans setLayers)."""
    montrer = _corps(VUE, "Vue3D", "montrer")
    assert "self._copies = {}" not in montrer and "self._ombre = None" not in montrer
    assert "self._lacher_les_copies()" in montrer and "self._lacher_l_ombre()" in montrer
    couches = _corps(VUE, "Vue3D", "_couches")
    assert couches.index("setLayers(couches)") < couches.index("self._a_lacher = []")
    oublier = _corps(VUE, "Vue3D", "oublier")
    assert oublier.index("setLayers([])") < oublier.index("self._copies")
    liberer = _corps(VUE, "Vue3D", "liberer")
    assert liberer.index("setLayers(garde)") < liberer.index("self._copies, self._a_lacher = {}, []")


def test_la_coupe_s_exporte_en_png_svg_et_pdf_par_le_clic_droit():
    menu = _corps(DOCK, "ProfilWidget", "menu_export")
    assert "cp.FORMATS_EXPORT" in menu and "eclaircir(menu)" in menu
    assert "self.menu_export().actions()" in _corps(DOCK, "ProfilWidget", "contextMenuEvent")
    # Le petit bouton du panneau ouvre le même menu, grisé tant qu'aucune coupe n'est dessinée.
    assert "self._bouton_export.setMenu(self._dessin.menu_export())" in DOCK
    assert "self._dessin.exportable.connect(self._bouton_export.setEnabled)" in DOCK
    ecrire = _corps(DOCK, "ProfilWidget", "_ecrire")
    assert "QSvgGenerator" in ecrire and "QPdfWriter" in ecrire and "self.image().save(chemin, \"PNG\")" in ecrire
    assert "self._dessin.dit.connect(self._dire)" in DOCK and "self._dessin.decrire(" in DOCK


def test_des_marques_se_posent_d_un_clic_sur_la_coupe():
    clic = _corps(DOCK, "ProfilWidget", "mousePressEvent")
    assert "Qt.MouseButton.LeftButton" in clic and "cp.basculer_marque(" in clic
    assert "cp.marques_gardees(" in _corps(DOCK, "ProfilWidget", "montrer")
    assert "self._marques = []" in _corps(DOCK, "ProfilWidget", "dire")
    assert "cp.EFFACER_MARQUES" in _corps(DOCK, "ProfilWidget", "contextMenuEvent")
    dessin = _corps(DOCK, "ProfilWidget", "_dessiner_les_marques")
    assert "cp.cote_entre(" in dessin


# ── coupe ouverte (2026-12-19) : au-delà des détections ──────────────────────────────────────────────

def test_le_panneau_n_ecrit_jamais_dans_une_couche_de_l_utilisateur():
    """Décision du 2026-12-19 : devant une couche de l'archéologue, le panneau mesure et n'écrit rien. Les
    touches O, P, N restent des raccourcis du panneau : chaque geste d'écriture refuse hors des détections."""
    ecrire = _corps(DOCK, "CoupePanel", "_ecrire_champ")
    assert "not est_couche_de_detections(couche)" in ecrire and ecrire.index("est_couche_de_detections") < ecrire.index("indexFromName")
    assert 'self._mode != "detections"' in _corps(DOCK, "CoupePanel", "_donner_verdict").split("idx")[0]
    activer = _corps(DOCK, "CoupePanel", "_activer_gestes")
    assert "for element in self._bloc_verdict" in activer and "element.setVisible(detections)" in activer


def test_les_coupes_gardees_vont_dans_leur_propre_fichier():
    """Jamais dans le GeoPackage des détections : une relance ne les écrase pas. L'ajout d'une structure a été
    retiré à la demande de l'utilisateur (2026-12-19) : il ne doit pas revenir par un autre chemin."""
    ecritures = (RACINE / "src" / "ui" / "coupe_ecritures.py").read_text(encoding="utf-8")
    assert "cs.chemin_des_mesures(dossier)" in ecritures and "ajouts" not in ecritures
    assert "_ajouter_la_structure" not in DOCK and "QDialog" not in DOCK
    assert "detections" not in ecritures.split('"""', 2)[2]                          # le code, sans la note d'en-tête
    assert "ce.couche_des_mesures(" in _corps(DOCK, "CoupePanel", "_garder_la_coupe")
    # La couche des coupes gardées n'est pas proposée à la coupe (on couperait en travers de ses propres traits).
    assert "cs.NOM_COUCHE_MESURES" in DOCK.split("def couches_de_l_utilisateur")[1].split("\nclass ")[0]


def test_l_outil_de_trace_rend_la_carte():
    """Le tracé prend l'outil de la carte : il le rend à la fin, à l'abandon, et quand le panneau se range."""
    assert "self._lacher_l_outil()" in _corps(DOCK, "CoupePanel", "ranger")
    assert "self._lacher_l_outil()" in _corps(DOCK, "CoupePanel", "_outil_fini")
    lacher = _corps(DOCK, "CoupePanel", "_lacher_l_outil")
    assert "setMapTool(precedent)" in lacher and "RuntimeError" in lacher
    outil = (RACINE / "src" / "ui" / "map_tools" / "tracer_tool.py").read_text(encoding="utf-8")
    assert "int(event.key())" in outil and "_code(Qt.Key.Key_Escape)" in outil      # Qt6 : Qt.Key n'est plus un entier


def test_une_grande_couche_de_l_utilisateur_ne_se_parcourt_pas():
    """La grille IGN (525 000 dalles) dans le projet ne doit pas être lue en entier à chaque objet montré."""
    fids = _corps(DOCK, "CoupePanel", "_fids_de")
    assert "couche.featureCount() > PARCOURS_MAX" in fids and fids.index("PARCOURS_MAX") < fids.index("self._fiches_de(")
    # Choisir une couche dans la liste montre aussitôt un objet (retour du 2026-12-19), sauf une couche trop grande.
    choisie = _corps(DOCK, "CoupePanel", "_structure_choisie")
    assert "self._couche.id() in self._trop_grande" in choisie
    assert choisie.index("self._trop_grande") < choisie.index("self._aller(1)")


def test_le_terrain_se_trouve_par_l_emprise_et_une_couche_d_altitude_ne_se_prend_que_choisie():
    trouver = _corps(DOCK, "CoupePanel", "_trouver_terrain")
    assert "cs.choisir(" in trouver and "t.dossier is not None or t.cle == self._terrain_impose" in trouver
    assert "isGeographic()" in _corps(DOCK, "CoupePanel", "_terrains")              # jamais un terrain en degrés
    assert "self._crs" in _corps(DOCK, "CoupePanel", "_vers_carte")                 # le trait vit dans le CRS du terrain


def test_les_menus_gardent_la_largeur_du_panneau_et_marchent_sous_qt6():
    choix = _corps(DOCK, "CoupePanel", "_choix")
    assert "from qgis.PyQt.QtGui import QActionGroup" in choix and "from qgis.PyQt.QtWidgets import QActionGroup" in choix
    menus = _corps(DOCK, "CoupePanel", "_construire_menus")
    for libelle in ("Mesurer ▾", "Affichage ▾"):
        assert libelle in menus
    assert "bas.addWidget(self._bouton_parcours)" in menus     # dans la colonne des verdicts, il rognait le compteur
    assert "cm.FORMATS_PLANCHE" in menus and '"Tracer une coupe"' in _corps(DOCK, "CoupePanel", "_construire")


def test_rien_ne_bouge_quand_on_pose_une_marque():
    """Retour de l'utilisateur (2026-12-19) : la première marque faisait descendre la courbe (rangée des
    numéros réservée seulement une fois posée)."""
    zone = _corps(DOCK, "ProfilWidget", "_zone")
    assert "rangee = fm.height() + 6\n" in zone and "if self._marques" not in zone


def test_la_carte_montre_ce_qui_est_coupe():
    """Retour de l'utilisateur (2026-12-19) : « Empilées » et « En long » dessinaient le même trait sur la carte
    (l'axe). Les coupes empilées y dessinent leur peigne de coupes en travers."""
    assert "self._montrer_trait(trait, peigne=profil.traits, " in _corps(DOCK, "CoupePanel", "_tracer")
    assert "fromMultiPolylineXY" in _corps(DOCK, "CoupePanel", "_montrer_trait")


def test_la_coupe_de_comparaison_reste_dans_le_cadre():
    """Retour de l'utilisateur (2026-12-19) : un profil type plus haut que la détection montrée sortait du
    cadre par le haut. L'échelle ajustée tient compte de la coupe de comparaison, comme des points du nuage."""
    echelle = _corps(DOCK, "ProfilWidget", "_echelle")
    assert "self._fantome_dessine()" in echelle and echelle.index("_fantome_dessine") < echelle.index("impose is not None")
    assert "self._fantome_dessine()" in _corps(DOCK, "ProfilWidget", "_peindre")


def test_les_reglages_de_la_coupe_sont_reunis_sous_elle():
    """Retours de l'utilisateur (2026-12-19) : déplacer la coupe le long d'un talus ; une première glissière, en
    haut, sans étiquette et cachée pour la coupe libre, ne se trouvait pas ; puis « ce n'est pas logique que ce
    paramètre soit séparé de ceux gérant la longueur de la coupe et l'angle ». Les trois réglages (où la coupe
    passe le long du tracé, sa direction, sa longueur) sont côte à côte sous la coupe, nommés, à largeurs
    fixes, juste avant la ligne d'état : aucun bouton ne bouge quand ils apparaissent."""
    menus = _corps(DOCK, "CoupePanel", "_construire_menus")
    assert "QLabel(cm.TITRE_GLISSIERE)" in menus
    assert "self._glissiere.setMaximumWidth(" in menus and "self._ou.setFixedWidth(" in menus
    groupe = menus.split("QLabel(cm.TITRE_GLISSIERE)")[1]
    assert groupe.index("bas.addWidget(element)") < groupe.index("for champ in (self._direction, self._longueur):")
    assert "bas.addWidget(champ)" in groupe
    assert menus.index("bas.addWidget(self._bouton_parcours)") < menus.index("QLabel(cm.TITRE_GLISSIERE)")
    construire = _corps(DOCK, "CoupePanel", "_construire")
    assert "haut.addWidget(champ)" not in construire and "_sens_libre" not in DOCK
    regler = _corps(DOCK, "CoupePanel", "_regler_la_glissiere")
    assert "visible = part is not None and not self._speciale" in regler            # montrée aussi pour la coupe libre
    segment = _corps(DOCK, "CoupePanel", "_segment")
    assert "cm.coupe_en_travers(" in segment and "cm.point_du_trace(" in segment
    assert "self._position = None" in _corps(DOCK, "CoupePanel", "_choisir_coupe")
    actualiser = _corps(DOCK, "CoupePanel", "_actualiser")
    assert actualiser.index("!= self._objet_montre") < actualiser.index("self._position = None")
    assert "setTracking(not self._nuage.currentData())" in construire


def test_on_peut_retirer_la_pente_d_un_trait_trace():
    """Retour de l'utilisateur (2026-12-19) : « pourquoi quand je trace une coupe moi-même, je ne peux pas
    retirer la pente ? », puis « fais les deux ». Sans structure désignée : la pente d'ensemble du trait, et le
    dessin le dit (ce n'est pas une ligne de sol). Deux marques désignent la structure : vraie ligne de sol."""
    courante = _corps(DOCK, "CoupePanel", "_coupe_courante")
    assert "cr.avec_pieds(profil, *pieds, self._mnt.resolution)" in _corps(DOCK, "CoupePanel", "_avec_les_pieds")
    assert "cm.avec_pente_d_ensemble(profil)" in courante
    dessin = _corps(DOCK, "ProfilWidget", "_peindre")
    assert "pr.sol is not None and not pr.sol_d_ensemble and" in dessin      # « tirets : … » retiré le 2026-12-22
    assert "pente d'ensemble retirée" in dessin
    assert 'if k[0] != "trait"' in _corps(DOCK, "CoupePanel", "montrer_trait")


def test_mesures_automatiques_sur_un_trait_agit_des_le_clic():
    """Retours de l'utilisateur (2026-12-23) : « j'ai cliqué sur mesure automatique mais ça n'a rien fait », puis,
    deux marques posées, « toujours rien », et « je ne comprends pas le principe de la structure est entre les
    marques ». Deux marques sont les limites ; sans elles, le dessin demande un pied puis l'autre."""
    demander = _corps(DOCK, "CoupePanel", "_demander")
    assert "self._poser_les_limites(" in demander and "self._suivre_la_mesure()" in demander
    assert "and not sans_pieds" in demander         # sans limites, un second clic ne retire pas la mesure : il guide
    suivre = _corps(DOCK, "CoupePanel", "_suivre_la_mesure")
    assert "cm.MESURER_UN_PIED" in suivre and "cm.MESURER_L_AUTRE_PIED" in suivre
    assert "self._dessin.marquee.connect(self._suivre_la_mesure)" in DOCK
    assert "self._consigne and not self._en_export" in _corps(DOCK, "ProfilWidget", "_peindre")
    assert "STRUCTURE_ENTRE_LES_MARQUES" not in DOCK


def test_la_carte_montre_la_largeur_de_la_coupe_en_bande():
    """Retour de l'utilisateur (2026-12-19) : « pour la coupe en bande, peux-tu afficher la largeur autour du
    trait de coupe ? ». La bande moyennée se dessine sur la carte, sous le trait, et suit la case du trait."""
    assert "largeur=self._bande_m if profil.enveloppe is not None else 0" in _corps(DOCK, "CoupePanel", "_tracer")
    montrer = _corps(DOCK, "CoupePanel", "_montrer_trait")
    assert "cm.contour_de_la_bande(" in montrer and "self._emprise_bande.setToGeometry(" in montrer
    assert montrer.index("self._emprise_bande.reset(") < montrer.index("if segment is None:")     # effacée à chaque trait
    assert "self._emprise_bande.setVisible(self._trait_case.isChecked())" in _corps(DOCK, "CoupePanel", "_trait_change")
    assert "self._emprise_bande" in _corps(DOCK, "CoupePanel", "ranger")


def test_la_carte_sous_la_coupe_suit_un_changement_de_fond():
    """Retour de l'utilisateur (2026-12-19) : « pour l'affichage de la carte sous la coupe, ça ne s'actualise
    pas si je change de fond ». Le changement des couches affichées refait la bande, après un court délai."""
    debut = _corps(DOCK, "CoupePanel", "__init__")
    assert "canevas.layersChanged.connect(self._minuteur_carte.start)" in debut and "setSingleShot(True)" in debut
    refaire = _corps(DOCK, "CoupePanel", "_rafraichir_la_carte_sous_la_coupe")
    assert "self._action_image.isChecked()" in refaire and "self._dessin.poser_l_image(self._image_sous(" in refaire


def test_un_bouton_efface_toutes_les_marques():
    """Retour de l'utilisateur (2026-12-19) : « mets un bouton qui apparaît quand on place des points sur le
    graph et qui permet de tous les supprimer ». Posé par-dessus le dessin, dans la rangée des numéros déjà
    réservée (rien ne bouge) ; caché sans marque, et absent des fichiers exportés."""
    debut = _corps(DOCK, "ProfilWidget", "__init__")
    assert "self._bouton_effacer = QToolButton(self)" in debut and "self._effacer_les_marques()" in debut
    assert "self._bouton_effacer.hide()" in debut and "NoFocus" in debut
    placer = _corps(DOCK, "ProfilWidget", "_placer_le_bouton_effacer")
    assert "setVisible(bool(self._marques)" in placer and "self._zone().right()" in placer
    assert "self._placer_le_bouton_effacer()" in _corps(DOCK, "ProfilWidget", "_poser_les_marques")
    export = _corps(DOCK, "ProfilWidget", "_peindre_l_export")
    assert "(self._bouton_effacer, self._bouton_revenir)" in export
    assert export.index("bouton.hide()") < export.index("self.render(") < export.index("bouton.show()")


def test_la_carte_se_cadre_dans_son_propre_systeme():
    """Séance du 2026-12-22 dans le QGIS de l'utilisateur : la carte et la coupe ne montraient pas le même
    endroit. L'emprise est ramenée dans le système de la carte **avant** le calcul du cadre."""
    cadrer = _corps(DOCK, "CoupePanel", "_cadrer")
    assert cadrer.index("geometrie.transform(") < cadrer.index("cm.cadre(") < cadrer.index("self._canevas.setExtent(")
    assert "en_degres=cible.isValid() and cible.isGeographic()" in cadrer


def test_la_carte_nomme_les_deux_bouts_du_trait():
    """Demande de l'utilisateur (2026-12-22) : « écris A et B aux bouts du trait sur la carte ». La coupe se lit
    de A, à gauche, vers B ; pour un trait presque nord-sud le côté gauche change d'un coup (0° : A au nord ;
    5° : A au sud) et rien sur la carte ne le disait."""
    montrer = _corps(DOCK, "CoupePanel", "_montrer_trait")
    assert 'LettreDeBout(self._canevas, "A"), LettreDeBout(self._canevas, "B")' in montrer
    assert "self._lettres[rang].placer(point, autre, cm.lettre(rang))" in montrer
    # « ajoute des lettres si j'ajoute des clics à la coupe » : un trait tracé nomme chacun de ses points, sur la
    # carte comme dans la coupe ; l'axe d'un profil en long, seulement ses deux bouts.
    assert 'if len(bouts) > 2 and self._mode != "trait":' in montrer
    assert "nommer_les_sommets=True" in _corps(DOCK, "CoupePanel", "_coupe_courante")
    dessin = _corps(DOCK, "ProfilWidget", "_peindre")
    assert "cm.lettre(len(pr.sommets) - 1) if pr.sommets else \"B\"" in dessin and "(pr.sommets or [])[1:-1]" in dessin
    assert montrer.index("lettre.placer(None, None)") < montrer.index("if segment is None:")     # retirées à chaque trait
    assert "*self._lettres" in _corps(DOCK, "CoupePanel", "ranger")
    assert "lettre.setVisible(self._trait_case.isChecked()" in _corps(DOCK, "CoupePanel", "_trait_change")
    item = (RACINE / "src" / "ui" / "map_tools" / "lettre_item.py").read_text(encoding="utf-8")
    assert "def updatePosition(self)" in item and "self.toCanvasCoordinates(self._bout)" in item   # suit zoom et déplacement


def test_un_panneau_detruit_ne_repond_plus_au_projet():
    """Séance du 2026-12-22 : après un rechargement de l'extension (une mise à jour, donc), charger un projet
    levait « wrapped C/C++ object of type QComboBox has been deleted » : l'ancien panneau, détruit, restait
    branché sur les signaux du projet par des fonctions anonymes, que Qt ne débranche pas à la destruction.
    Les signaux du projet vont à des méthodes du panneau, débranchées quand l'extension se décharge."""
    debut = _corps(DOCK, "CoupePanel", "__init__")
    assert "projet.layersAdded.connect(self._couches_ajoutees)" in debut
    assert "projet.layersRemoved.connect(self._couches_retirees)" in debut
    assert "projet.layersAdded.connect(lambda" not in DOCK and "projet.layersRemoved.connect(lambda" not in DOCK
    debrancher = _corps(DOCK, "CoupePanel", "debrancher")
    for signal in ("layersAdded.disconnect(self._couches_ajoutees)", "layersRemoved.disconnect(self._couches_retirees)",
                   "selectionChanged.disconnect(self._selection_changee)"):
        assert signal in debrancher
    fermer = DOCK[DOCK.index("def fermer(iface)"):]
    assert fermer.index("_dock.panneau.debrancher()") < fermer.index("_dock.deleteLater()")


def test_les_lettres_de_la_coupe_sont_en_gras():
    """Demande de l'utilisateur (2026-12-22) : « rends les lettres plus visibles sur le graph (en gras) »."""
    dessin = _corps(DOCK, "ProfilWidget", "_peindre")
    assert "grasse.setBold(True)" in dessin
    assert dessin.count("p.setFont(grasse)") >= 2          # les deux bouts, et les points intermédiaires
    assert 'int(Qt.AlignmentFlag.AlignLeft), "A")' in dessin and "int(Qt.AlignmentFlag.AlignRight), fin)" in dessin


# ── comparer plusieurs coupes (2026-12-22) ───────────────────────────────────────────────────────────

def test_une_coupe_ne_rejoint_la_comparaison_que_par_le_bouton():
    """Six coupes au plus (décision de l'utilisateur) ; un nouveau trait n'y entre jamais de lui-même."""
    assert DOCK.count("cmp_.Coupe(") == 1 and "cmp_.Coupe(" in _corps(DOCK, "CoupePanel", "_coupe_montree")
    assert DOCK.count("[*self._comparees") == 1
    ajouter = _corps(DOCK, "CoupePanel", "_ajouter_a_la_comparaison")
    assert "if style is None:" in ajouter and "cmp_.PLEINE" in ajouter
    assert "_ajouter_a_la_comparaison" not in _corps(DOCK, "CoupePanel", "montrer_trait")


def test_la_comparaison_quitte_la_carte_le_projet_et_les_planches():
    assert "self._effacer_les_comparees()" in _corps(DOCK, "CoupePanel", "ranger")
    assert "projet.cleared.connect(self._projet_vide)" in _corps(DOCK, "CoupePanel", "__init__")
    assert "self._vider_la_comparaison()" in _corps(DOCK, "CoupePanel", "_projet_vide")
    assert "cleared.disconnect(self._projet_vide)" in _corps(DOCK, "CoupePanel", "debrancher")
    planches = _corps(DOCK, "CoupePanel", "ecrire_des_planches")
    assert "comparees, self._comparees = self._comparees, []" in planches and "self._comparees = comparees" in planches.split("finally:")[1]


def test_un_seul_tableau_qui_suit_la_comparaison():
    """Chaque clic sur « Tableau » ouvrait une fenêtre de plus (signalé par l'utilisateur, 2026-12-23)."""
    assert DOCK.count("TableauCoupes(self") == 1 and "if self._tableau is None:" in _corps(DOCK, "CoupePanel", "_montrer_le_tableau")
    for methode in ("_poser_la_comparaison", "_mesurer_la_coupe"):
        assert "self._suivre_le_tableau()" in _corps(DOCK, "CoupePanel", methode), methode
    assert "self._bandeau.designer(" in _corps(DOCK, "CoupePanel", "_poser_la_comparaison")


def test_la_comparaison_tient_dans_le_cadre_et_dans_la_legende():
    """L'axe s'élargit aux coupes plus longues que celle montrée ; un export nomme chacune de ses courbes."""
    echelle = _corps(DOCK, "ProfilWidget", "_echelle")
    assert "self._domaine()" in echelle and "(*self._series(), *self._nuages_compares())" in echelle
    assert "self._legende()" in _corps(DOCK, "ProfilWidget", "_peindre_l_export")
    assert "(coupe affichée)" in _corps(DOCK, "ProfilWidget", "_legende")


def test_une_couche_decochee_montre_quand_meme_sa_coupe():
    """Signalé le 2026-12-19 (« quand je change de type de site, ça doit switch directement »), reproduit le 22
    dans le QGIS de l'utilisateur : la carte ne signale la sélection que d'une couche affichée ; choisir une
    structure décochée dans l'arbre ne montrait rien."""
    aller = _corps(DOCK, "CoupePanel", "_montrer_l_objet")
    assert aller.index("couche.selectByIds([courant])") < aller.index("if self._fid != courant:")
    assert "self._est_cachee()" in _corps(DOCK, "CoupePanel", "_tracer")


def test_toutes_les_coupes_d_un_trace_passent_par_la_meme_orientation():
    assert "cm.orienter(s, axe) for s in rd.coupes_d_une_emprise(" in _corps(DOCK, "CoupePanel", "_segments_de")
    assert "self._segments_de(" in _corps(DOCK, "CoupePanel", "_actualiser") and "self._segments_de(" in _corps(DOCK, "CoupePanel", "_coupes_d_un_objet")
    segment = _corps(DOCK, "CoupePanel", "_segment")
    assert segment.count("cm.orienter(") == 2 and "de_gauche_a_droite" not in segment       # glissière et coupe libre


def test_chaque_coupe_comparee_a_les_points_de_son_nuage():
    lire = _corps(DOCK, "CoupePanel", "_lire_les_nuages_compares")
    assert "self._points_du_nuage(c.dossier, " in lire                       # le nuage du traitement de la coupe
    assert "self._lire_les_nuages_compares()" in _corps(DOCK, "CoupePanel", "_poser_la_comparaison")
    assert "self._semer(p, semis, k.couleur" in _corps(DOCK, "ProfilWidget", "_peindre")
    assert "self._semer(" in _corps(DOCK, "ProfilWidget", "_peindre_la_grille")


def test_on_choisit_les_objets_a_comparer_sur_la_carte():
    """Retour de l'utilisateur (2026-12-22) : « je dois les retrouver avec « Suivant », ce n'est pas pratique »."""
    construire = _corps(DOCK, "CoupePanel", "_construire")
    assert "cmp_.SUR_LA_CARTE" in construire and "MenuButtonPopup" in construire      # le clic simple reste direct
    choisi = _corps(DOCK, "CoupePanel", "_objet_choisi")
    assert "self._retirer_des_comparees(" in choisi and "self._ajouter_les_coupes(" in choisi
    assert "self._lacher_l_outil()" in _corps(DOCK, "CoupePanel", "_fin_du_choix")
    assert "self._geometrie is None" in _corps(DOCK, "CoupePanel", "montrer_entite")    # après un trait tracé, même objet


def test_une_etiquette_a_l_etroit_garde_le_numero_de_l_objet():
    """Barre pleine : couper au milieu donnait « 3 · n…d axe », le numéro de l'objet disparaissait."""
    from pathlib import Path
    source = (Path(__file__).resolve().parents[2] / "src/ui/widgets/bande_comparaison.py").read_text(encoding="utf-8")
    assert "noms_a_l_etroit" in source
    assert "TextElideMode.ElideRight" in source and "ElideMiddle" not in source


def test_le_message_d_accueil_porte_un_bouton_qui_montre_la_premiere_coupe():
    """« Sélectionnez une détection… » laissait chercher « Suivante » : le bouton est sous le message (2026-12-22).
    Il montre toujours quelque chose, même tout validé ou couche trop grande pour le parcours."""
    assert "proposer_la_premiere=message in (cp.VIDE_SELECTION, VIDE_SELECTION_COUCHE)" in _corps(DOCK, "CoupePanel", "_vider")
    corps = _corps(DOCK, "CoupePanel", "_montrer_la_premiere")
    assert "self._aller(1)" in corps and "fids[0]" in corps and "_trop_grande" in corps
    assert "not self._en_grille()" in _corps(DOCK, "ProfilWidget", "_placer_le_bouton_premiere")


def test_le_panneau_ne_recharge_jamais_les_couches_de_la_carte():
    """Signalé le 2026-12-22 : QGIS réduit puis rouvert, la coupe avait disparu. ``refreshAllLayers`` recharge
    les données des couches et vide leur sélection ; redessiner suffit."""
    assert "refreshAllLayers()" not in DOCK
    assert "redrawAllLayers()" in _corps(DOCK, "CoupePanel", "_alleger_la_selection")
    assert "redrawAllLayers()" in _corps(DOCK, "CoupePanel", "_rendre_la_selection")


def test_suivante_dit_quand_il_ne_reste_qu_une_detection_sans_verdict():
    """Signalé le 2026-12-23 : six tumulus, cinq validés, « Suivante » retombait sur le même sans rien dire."""
    aller = _corps(DOCK, "CoupePanel", "_aller")
    assert "courant == self._fid and (len(fids) > 1 or a_revoir)" in aller
    assert aller.index("self._montrer_l_objet(couche, courant)") < aller.index("cp.SEULE_SANS_VERDICT")


def test_la_selection_reste_en_contour_seul_quand_un_projet_s_ouvre():
    """Signalé le 2026-12-23 : panneau déjà ouvert, un projet chargé remet le jaune plein de QGIS, qui cache la
    détection. La couleur est revue à chaque objet montré, pas seulement à l'ouverture du panneau."""
    actualiser = _corps(DOCK, "CoupePanel", "_actualiser")
    assert "if self.isVisible():" in actualiser and "self._alleger_la_selection()" in actualiser


def test_un_niveau_coche_dans_la_legende_entre_dans_la_revue():
    """Signalé le 2026-12-23 : douteuses et possibles cochées pendant la revue, « Suivante » les ignorait. Une case
    de la légende émet ``styleChanged``, pas ``rendererChanged`` : la liste gardée en mémoire restait l'ancienne."""
    assert "(couche.styleChanged, self._legende_changee)" in _corps(DOCK, "CoupePanel", "_fids_de")
    corps = _corps(DOCK, "CoupePanel", "_legende_changee")
    assert "self._fids_visibles.clear()" in corps and "self._minuteur_rang.start()" in corps


def test_l_objet_montre_garde_le_trait_de_son_niveau():
    """Signalé le 2026-12-23 : une « douteuse » montrée perdait ses pointillés. QGIS trace un objet sélectionné en
    fin et plein : la carte ne dessine plus l'effet de sélection, sauf quand plusieurs objets sont sélectionnés."""
    assert "self._dessiner_la_selection(self._couche.selectedFeatureCount() > 1)" in _corps(DOCK, "CoupePanel", "_actualiser")
    assert "MapSettingsFlag.DrawSelection" in _corps(DOCK, "CoupePanel", "_dessiner_la_selection")
    assert "self._dessiner_la_selection(True)" in _corps(DOCK, "CoupePanel", "_rendre_la_selection")
    assert "DrawSelection, False" in _corps(DOCK, "CoupePanel", "_rendre")       # les planches aussi


def test_le_panneau_detruit_n_ecoute_plus_les_couches():
    """Signalé le 2026-12-23 : extension rechargée, un verdict rappelait l'ancien panneau (« wrapped C/C++ object of
    type QLabel has been deleted »). Une ``lambda`` branchée sur une couche survit au panneau : elle se débranche."""
    assert "self._ecoutes.append((signal, geste))" in _corps(DOCK, "CoupePanel", "_fids_de")
    corps = _corps(DOCK, "CoupePanel", "debrancher")
    assert "for signal, geste in self._ecoutes:" in corps and "signal.disconnect(geste)" in corps
    assert "self._couches_suivies.discard(" in _corps(DOCK, "CoupePanel", "_couches_retirees")


def test_le_lot_peut_etre_se_parcourt_meme_en_passant_les_validees():
    """Signalé le 2026-12-23 : « peut-être » est un verdict, « Passer les détections déjà validées » (cochée par
    défaut) sautait donc tout le lot. Et choisir un lot montre aussitôt sa première détection."""
    aller = _corps(DOCK, "CoupePanel", "_aller")
    assert "a_revoir = cm.VERDICT_DU_LOT.get(self._lot)" in aller and "if a_revoir else" in aller
    assert "self._aller(1)" in _corps(DOCK, "CoupePanel", "_lot_choisi")


def test_chaque_lot_dit_son_nombre_et_la_carte_est_figee_au_choix():
    """Lots ajoutés le 2026-12-23. « Suivante » recadre la carte : le lot « visibles » garde celle du choix."""
    compter = _corps(DOCK, "CoupePanel", "_compter_les_lots")
    assert "cm.compte_des_lots(" in compter and "a.setEnabled(" in compter
    assert "self._cadre_du_lot = self._cadre_de_la_carte()" in _corps(DOCK, "CoupePanel", "_lot_choisi")
    assert "self._cadre_du_lot if self._lot" in _corps(DOCK, "CoupePanel", "_fids_de")


def test_le_menu_mesurer_ne_conseille_rien():
    """Décision de l'utilisateur (2026-12-23) : ni « Conseillées pour cette structure » ni « Peu adaptées ici » ;
    une seule liste, dans le même ordre, quelle que soit la structure."""
    menus = _corps(DOCK, "CoupePanel", "_construire_menus")
    assert "for cle, nom, _court in cr.MESURES:" in menus and "onseill" not in menus and "adaptée" not in menus
    assert "self._titre_de_menu(menu, \"Le terrain lu\")" in menus


def test_les_mesures_ont_une_place_fixe():
    """Le bandeau est toujours dans la fenêtre, à hauteur fixe : une mesure ne fait rien bouger."""
    assert "self._bandeau.setVisible" not in DOCK
    bandeau = (RACINE / "src/ui/widgets/bandeau_mesures.py").read_text(encoding="utf-8")
    assert "self.setFixedHeight(" in bandeau


def test_un_pied_se_tire_et_ne_pose_pas_de_marque():
    clic = _corps(DOCK, "ProfilWidget", "mousePressEvent")
    assert clic.index("self._pied_a(") < clic.index("cp.basculer_marque(")
    assert "not self._en_export" in DOCK[DOCK.index("self._dessiner_les_pieds(p, zone") - 160:DOCK.index("self._dessiner_les_pieds(p, zone")]


def test_le_message_sans_terrain_nomme_un_menu_qui_existe():
    """Il renvoyait à « Terrain », rangé depuis dans « Affichage ▾ » (retour de l'utilisateur, 2026-12-23)."""
    from src.app.services.coupe_sources import AUCUN_TERRAIN

    chemin = AUCUN_TERRAIN.split("« ")[1].split(" »")[0].split(" › ")
    assert chemin == ["Affichage ▾", "Modèle de terrain"]
    menus = _corps(DOCK, "CoupePanel", "_construire_menus")
    assert all(f'"{nom}"' in menus for nom in chemin)
