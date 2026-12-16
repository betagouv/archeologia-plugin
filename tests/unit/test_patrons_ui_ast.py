"""Patrons uniques de l'interface rationalisée (2026-10-24), vérifiés par AST :
un seul bouton de fiche « ⓘ », un seul geste pour cocher, les réglages dans la
carte, les « ↺ » libellés par leur infobulle, le verrou du MNT sans toast."""
import ast
import re
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
UI = RACINE / "src" / "ui"
STEP2 = UI / "steps" / "step_2_indices.py"
STEP3 = UI / "steps" / "step_3_detection.py"
CARD = UI / "widgets" / "entity_row.py"
VIGNETTE = UI / "widgets" / "vignette.py"
DIALOG = UI / "dialogs" / "indice_info_dialog.py"
DIALOG_CLASSE = UI / "dialogs" / "class_info_dialog.py"
DIALOG_MODELE = UI / "dialogs" / "model_info_dialog.py"
WIZARD = UI / "wizard_dialog.py"


def _fonctions(source: str) -> dict:
    return {n.name: n for n in ast.walk(ast.parse(source)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def _appels(node: ast.AST) -> set:
    noms = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Call):
            f = n.func
            noms.add(f.id if isinstance(f, ast.Name) else getattr(f, "attr", ""))
    return noms


def test_un_seul_patron_de_fiche():
    for fichier in (STEP2, STEP3, CARD):
        src = fichier.read_text(encoding="utf-8")
        assert 'QPushButton("Fiche")' not in src, fichier.name
        assert "FicheButton(" not in src, fichier.name
    for fichier in (STEP2, CARD):
        assert "InfoButton" in fichier.read_text(encoding="utf-8"), fichier.name
    for fichier in list((UI / "steps").glob("*.py")) + list((UI / "widgets").glob("*.py")):
        assert "FicheButton" not in fichier.read_text(encoding="utf-8"), fichier


def test_mnt_verrou_sans_toast():
    fn = _fonctions(STEP2.read_text(encoding="utf-8"))["_on_product_clicked"]
    assert "show_toast" not in _appels(fn), "le verrou du MNT est une infobulle, plus un toast"


def test_etape_2_sans_vue_separee():
    src = STEP2.read_text(encoding="utf-8")
    for interdit in ("QStackedWidget", "QTabWidget", "QTabBar", "_build_advanced", "_make_param_tab"):
        assert interdit not in src, interdit
    assert "set_reglages(" in src, "les réglages se déplient dans la carte"


def test_reinit_tooltip_libellee():
    for fichier in (STEP2, CARD):
        src = fichier.read_text(encoding="utf-8")
        tooltips = re.findall(r'setToolTip\(\s*(?:f?"([^"]*)")', src)
        reinit = [t for t in tooltips if t.startswith("Revenir au")]
        assert reinit, f"{fichier.name} : aucun « ↺ » libellé « Revenir au … »"


def test_cartes_focusables_au_clavier():
    src = STEP2.read_text(encoding="utf-8")
    assert "Qt.FocusPolicy.StrongFocus" in src and "keyPressEvent" in _fonctions(src)


def test_lien_comparer_depuis_la_page():
    assert "Comparer les produits ▸" in STEP2.read_text(encoding="utf-8")
    assert "__comparaison__" in DIALOG.read_text(encoding="utf-8")


# ---------------------------------------------------------------- lot 4 : panneau ⓘ, lignes

def _constantes(path) -> list:
    return [n.value for n in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
            if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def _fonction(fichier: Path, nom: str) -> ast.AST:
    fns = _fonctions(fichier.read_text(encoding="utf-8"))
    assert nom in fns, f"{fichier.name} : {nom} introuvable"
    return fns[nom]


def test_fiches_sans_exec_depuis_les_pages():
    """Une fiche s'ouvre dans une fenêtre à part, non modale (show), jamais en modal
    depuis une page (le panneau latéral du lot 4 est retiré le 2026-10-25)."""
    for fichier in (STEP2, STEP3, CARD):
        src = fichier.read_text(encoding="utf-8")
        # Seul le menu « Changer ▾ » (QMenu) a le droit de s'ouvrir sur place.
        modaux = [
            ast.unparse(n) for n in ast.walk(ast.parse(src))
            if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "exec"
            and getattr(n.func.value, "id", "") != "menu"
        ]
        assert not modaux, f"{fichier.name} ouvre encore un dialogue modal : {modaux}"
        assert "fiche_requested" in src, fichier.name
    poser = ast.unparse(_fonction(WIZARD, "_poser_fiche"))
    assert "FicheDialog(" in poser and ".show()" in poser and ".exec(" not in poser
    assert not (UI / "widgets" / "fiche_panel.py").exists(), "le panneau latéral est retiré"
    for fichier, fabrique in ((DIALOG, "corps_fiche_indice"), (DIALOG_CLASSE, "corps_fiche_entite"),
                              (DIALOG_MODELE, "corps_fiche_modele")):
        assert f"def {fabrique}(" in fichier.read_text(encoding="utf-8"), fabrique
    assert "modele_demande" in DIALOG_CLASSE.read_text(encoding="utf-8"), "la fiche de structure demande celle du modèle"
    assert "modele_requested" in STEP3.read_text(encoding="utf-8")


def test_lecture_seule_conserve_fiches():
    """Pendant un traitement, les pages sont en lecture seule mais les fiches restent ouvrables."""
    src = WIZARD.read_text(encoding="utf-8")
    assert "self._fiches" in src
    fn = _fonction(WIZARD, "_enter_review_mode")
    texte = ast.unparse(fn)
    assert "_fiches" not in texte, "la lecture seule ne doit pas toucher aux fenêtres des fiches"
    # Les boutons ⓘ des lignes de l'étape 3 ne sont pas désactivés par la lecture seule.
    ro = ast.unparse(_fonction(CARD, "set_readonly"))
    assert "_fiche_btn" not in ro and "_model_info" not in ro, "les ⓘ restent cliquables en lecture seule"


def test_etape_3_sans_filtres():
    src = STEP3.read_text(encoding="utf-8")
    for interdit in ("_add_filter_chip", "_apply_filter", "EntityChip", "QButtonGroup", "_filter"):
        assert interdit not in src, interdit
    assert "EntityRow" in src and "EntityCard" not in src


def test_seuil_deux_decimales():
    """D-07 : la case affiche deux décimales ; la valeur du modèle garde ses trois décimales
    (jamais réécrite tant qu'on ne la touche pas) et l'infobulle la montre."""
    src = CARD.read_text(encoding="utf-8")
    assert "self._conf_spin.setDecimals(2)" in src
    assert "setDecimals(3)" not in src
    assert "nombre(" in src and ", 3)" in src, "l'infobulle montre le seuil appliqué à trois décimales"


def test_trois_decimales_conservees():
    """C-01 : la page ne stocke que la clé modifiée, sans arrondir la valeur émise."""
    texte = ast.unparse(_fonction(STEP3, "_on_thresholds_changed"))
    assert "fusionner_surcharge(" in texte
    assert "round(" not in texte and ".2f" not in texte and ".3f" not in texte


def test_decocher_conserve_les_seuils():
    """C-02 : décocher une structure ne perd ni ses seuils ni ses paramètres de regroupement."""
    texte = ast.unparse(_fonction(STEP3, "collect_into"))
    assert "cv['entity_thresholds'] = dict(self._entity_thresholds)" in texte
    assert "cv['entity_cluster_params'] = dict(self._entity_cluster_params)" in texte


def test_lignes_sans_modele():
    src = CARD.read_text(encoding="utf-8")
    assert '"nomodel"' in src
    elide = (CARD.parent / "etiquette_elidee.py").read_text(encoding="utf-8")   # sortie d'entity_row le 2026-12-16
    assert "_Elide(description)" in src and "elidedText(" in elide, "la description est élidée, texte complet en infobulle"
    assert "thresholds_changed = pyqtSignal(str, dict)" in src


# ---------------------------------------------------------------- lot 5 : étape 4

STEP4 = UI / "steps" / "step_4_launch.py"


def test_bandeau_quatre_etats():
    src = STEP4.read_text(encoding="utf-8")
    for etat in ("incomplete", "pending", "tool_missing"):
        assert f'setProperty("state", "{etat}")' in src, etat
    # « warn » et « ok » : posés par validation_ui.bandeau_pret (testé dans test_validation_ui, 2026-11-02)
    assert "etat, texte = bandeau_pret(" in src and 'setProperty("state", etat)' in src
    assert 'setProperty("state", "error")' not in src, "l'ancien état « error » est remplacé"
    assert "bandeau_controles_en_echec(" in src, "outil manquant / données refusées : vocabulaire.py"
    voc = (STEP4.parents[2] / "app" / "services" / "vocabulaire.py").read_text(encoding="utf-8")
    assert "manuel:depannage#" in voc, "le bandeau « outil manquant » renvoie au Dépannage"
    assert "classer_erreurs(" in src, "les points à corriger sont rangés par étape"


def test_details_en_infobulle():
    """Dans l'Environnement, le détail brut (chemin, erreur) ne va qu'en infobulle ;
    la colonne porte le résumé français (resume_detail) et le nom est traduit."""
    fn = _fonction(STEP4, "_render_preflight")
    usages = []
    for n in ast.walk(fn):
        if isinstance(n, ast.Call):
            for a in n.args:
                if isinstance(a, ast.Attribute) and a.attr == "details":
                    usages.append(getattr(n.func, "attr", None) or getattr(n.func, "id", ""))
    assert usages and set(usages) <= {"setToolTip", "resume_detail"}, usages
    texte = ast.unparse(fn)
    assert "libelle_environnement(" in texte


def test_recap_modifier_par_section():
    src = STEP4.read_text(encoding="utf-8")
    assert "step: int = 0" in src and "modifier_demande = pyqtSignal(int)" in src
    assert 'QPushButton("modifier")' in src
    wizard = WIZARD.read_text(encoding="utf-8")
    recap = ast.unparse(_fonction(WIZARD, "_update_launch_recap"))
    for n in (1, 2, 3):
        assert f"step={n}" in recap, f"section sans lien « modifier » vers l'étape {n}"
    assert "modifier_demande.connect(self._goto_step)" in wizard
    assert "reverifier_demande.connect(" in wizard
    assert "sorties_prevues(" in recap


def test_bouton_gris_dit_pourquoi():
    src = WIZARD.read_text(encoding="utf-8")
    assert "_next_hint" in src and 'setObjectName("ActionHint")' in src
    texte = ast.unparse(_fonction(WIZARD, "_update_launch_button"))
    # 2026-12-03 : la phrase vit dans blocage_lancement (testée), qui compte aussi les vérifications de l'étape 4.
    assert "blocage_lancement(" in texte and "verifications_en_echec()" in texte


# ---------------------------------------------------------------- revue de branche (2026-10-25)

def test_entree_ne_coche_pas_une_carte_depuis_ses_reglages():
    """Entrée dans un champ des réglages dépliés remonte à la carte (QAbstractSpinBox,
    QComboBox et QLineEdit l'ignorent) : seule Espace coche, à l'étape 2 comme à la 3."""
    for fichier, classe in ((STEP2, "_IndexCard"), (CARD, "EntityRow")):
        arbre = ast.parse(fichier.read_text(encoding="utf-8"))
        cls = next(n for n in ast.walk(arbre) if isinstance(n, ast.ClassDef) and n.name == classe)
        fn = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "keyPressEvent")
        texte = ast.unparse(fn)
        assert "Key_Space" in texte and "Key_Return" not in texte and "Key_Enter" not in texte, classe


def test_lecture_seule_rend_le_reinit_et_garde_les_fiches_de_l_etape_2():
    """Fin de traitement : la page de l'étape 3 se rafraîchit (le « ↺ » d'une structure réglée
    redevient actif) ; à l'étape 2, la lecture seule ne grise plus toute la carte (son « ⓘ » et
    « ▸ Réglages » restent) : elle passe par IndexCard.set_readonly."""
    ro3 = ast.unparse(_fonction(STEP3, "set_readonly"))
    assert "self._refresh()" in ro3
    src2 = STEP2.read_text(encoding="utf-8")
    assert "card.setEnabled(not ro)" not in src2 and "card.set_readonly(ro)" in src2
    assert "def set_readonly" in src2


def test_le_profil_suit_le_seuil_applique():
    """D-07 : la ligne orange du mini-profil suit le seuil appliqué (trois décimales), pas la
    valeur arrondie de la case."""
    texte = ast.unparse(_fonction(CARD, "_maj_profils"))
    assert "_seuil_effectif" in texte


def test_tampon_avant_journal_referme_sur_chaque_sortie():
    """Les sorties anticipées de start_run (réorganisation refusée ou incomplète) referment le
    tampon, sinon tout ce que le journal émet hors traitement s'y accumule."""
    src = (UI / "run_view.py").read_text(encoding="utf-8")
    lancer = src[src.index("def start_run("):src.index("def request_cancel(")]
    apres = lancer[lancer.index("self._tampon.actif = True"):]
    assert apres.count("return") == apres.count("self._tampon.actif = False") - 1   # + la fermeture avant le thread


# ---------------------------------------------------------------- lot 8 (2026-10-25)

def test_etape_3_nomme_les_couches_par_la_structure():
    src = STEP3.read_text(encoding="utf-8")
    assert src.count("label=") >= 2 and "ancien=" in src, "layer_name_for_class(label=…) et couleur_de_classe(ancien=…)"
    profil = (UI / "widgets" / "profil_scores.py").read_text(encoding="utf-8")
    assert "def couleur_de_classe(classe: str, ancien: str = \"\")" in profil


# ---------------------------------------------------------------- nom du modèle hors de la ligne (2026-10-25)

def test_la_ligne_ne_porte_plus_le_nom_du_modele():
    """Demande de l'utilisateur : ni nom du modèle ni son « ⓘ » sur la ligne d'une structure ;
    un seul ⓘ par ligne (la structure). Le modèle se lit dans « Ce qui sera analysé » (phrase
    + ⓘ), dans la fiche de la structure (lien « Fiche du modèle ») et dans le menu « Modèle ▾ »
    quand plusieurs modèles couvrent la structure."""
    src = CARD.read_text(encoding="utf-8")
    assert "_model_name" not in src and "_model_info" not in src
    assert src.count("InfoButton(") == 1 and 'QPushButton("Modèle ▾")' in src
    page = STEP3.read_text(encoding="utf-8")
    assert "self.modele_requested.emit(m)" in page
    # La vignette de la ligne ouvre la fiche de la STRUCTURE (demande du 2026-10-26, qui
    # remplace la fiche du modèle du 2026-10-25) : plus aucun chemin ligne → modèle.
    assert "row.modele_requested.connect(" not in page and "modele_requested" not in src
    assert "class _Vignette(QLabel)" in src and "WA_TransparentForMouseEvents" not in src


def test_reglages_sous_chaque_ligne_comme_a_l_etape_2():
    """Demande de l'utilisateur (2026-10-25) : plus de case globale « Seuils et réglages par
    structure » ; chaque ligne cochée porte son lien « ▸ Réglages » (même patron #CardToggle
    que les images de l'étape 2) qui déplie ses seuils, son profil et ses paramètres de
    regroupement ; la page recharge les profils d'une ligne quand elle se déplie."""
    page = STEP3.read_text(encoding="utf-8")
    assert "Seuils et réglages par structure" not in page and "_adv_check" not in page
    assert "row.reglages_toggled.connect(" in page and "row.est_deplie()" in page
    src = CARD.read_text(encoding="utf-8")
    assert 'setObjectName("CardToggle")' in src and "reglages_toggled = pyqtSignal(str, bool)" in src
    assert "def est_deplie(self)" in src and "def _basculer_reglages(self)" in src


def test_le_bouton_de_fiche_est_un_i_dans_un_rond():
    """Demande de l'utilisateur (2026-10-25) : le bouton de fiche du plugin reprend le « i » des
    maquettes, un « i » gras dans un rond de 24 px ; le glyphe ⓘ dessinait un second cercle."""
    src = (UI / "widgets" / "info_button.py").read_text(encoding="utf-8")
    assert 'setText("i")' in src and 'setText("ⓘ")' not in src
    qss = (UI / "theme" / "v2.qss").read_text(encoding="utf-8")
    regle = qss[qss.index("#InfoButton {"):qss.index("#InfoButton:hover")]
    assert "border-radius: 12px" in regle and "font-weight: bold" in regle


def test_etape_1_sans_defilement_et_blocs_de_hauteur_fixe():
    """Demande de l'utilisateur (2026-12-03) : pas de barre de défilement à l'étape 1 à la taille d'ouverture, et
    aucun bloc ne change de hauteur d'un point de départ à l'autre. Refonte du 2026-12-04 : trois blocs, et la
    règle vaut aussi d'un ÉTAT à l'autre (rien choisi, lecture en cours, rempli, erreur). Mesuré hors écran sous
    QGIS 3.44 et 4.0.3 (1120 × 700, quatre modes, 25 états : 156 + 254 + 88 px) ; ici, les règles qui le tiennent."""
    step1 = UI / "steps" / "step_1_source.py"
    src = step1.read_text(encoding="utf-8")
    assert "WizardPageHeading" not in src and "WizardPageSub" not in src        # ni titre ni phrase en tête
    build = ast.unparse(_fonction(step1, "_build"))
    assert "_zone_corps.setFixedHeight(_HAUTEUR_ZONE)" in build                  # choix + aperçu : hauteur constante
    mode = ast.unparse(_fonction(step1, "_apply_mode_ui"))
    assert "_intro.setFixedHeight(" in mode                                      # deux lignes pour la phrase du mode
    # aucune ligne n'apparaît ni ne disparaît dans les blocs : on change de page (pile) ou de texte, jamais de hauteur
    for nom in ("_apply_mode_ui", "_montrer", "_refresh_output_validation", "_refresh_source_validation"):
        corps = ast.unparse(_fonction(step1, nom))
        assert "setVisible(" not in corps and ".hide()" not in corps and ".show()" not in corps, nom
    sortie = ast.unparse(_fonction(step1, "_refresh_output_validation"))
    assert "texte or 'Dossier des résultats" in sortie                           # la ligne du message reste réservée
    widgets = UI / "widgets" / "zone_etude.py"
    liste = ast.unparse(next(n for n in ast.walk(ast.parse(widgets.read_text(encoding="utf-8")))
                             if isinstance(n, ast.ClassDef) and n.name == "ListeAttendu"))
    assert "setVisible(" not in liste and "range(3)" in liste                    # toujours trois lignes


def test_etape_1_trois_blocs_et_zone_d_etude_dans_les_quatre_modes():
    """Décision du porteur du produit (2026-12-04) : le bloc 2 s'intitule « Votre zone d'étude » dans les quatre
    points de départ, jamais « Vos fichiers » ; le bandeau bleu du point de départ disparaît (sa phrase passe en
    tête du bloc 2) ; « Vos résultats » est un bloc à part."""
    step1 = UI / "steps" / "step_1_source.py"
    src = step1.read_text(encoding="utf-8")
    build = ast.unparse(_fonction(step1, "_build"))
    titres = [n.args[0].value for n in ast.walk(_fonction(step1, "_build"))
              if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "build_card"]
    assert titres == ["Point de départ", "Votre zone d'étude", "Vos résultats"]
    assert "Vos fichiers" not in [c for c in _constantes(step1)]
    assert "ModeBanner" not in src and "_banner" not in src
    assert "ModeBanner" not in (UI / "theme" / "v2.qss").read_text(encoding="utf-8")
    assert "zone_etude.intro(" in ast.unparse(_fonction(step1, "_apply_mode_ui"))
    assert "_output_edit" in build and "_nom_edit" in build


def test_etape_1_ign_trois_cartes_sans_champ_de_chemin():
    """Point de départ IGN : trois cartes de choix qui déclenchent les gestes existants, « Choisir sur la carte »
    en premier et marquée « le plus simple » ; plus de champ de chemin (le fichier de travail du plugin,
    data/temp_zones, ne s'affiche jamais)."""
    step1 = UI / "steps" / "step_1_source.py"
    src = step1.read_text(encoding="utf-8")
    voies = ast.literal_eval(src[src.index("_VOIES = (") + len("_VOIES = "):src.index("\n)\n", src.index("_VOIES = (")) + 2])
    assert [v[1] for v in voies] == ["Choisir sur la carte", "Fichier de zone…", "Couche du projet QGIS…"]
    assert voies[0][3] == "LE PLUS SIMPLE" and not voies[1][3] and not voies[2][3]
    page = ast.unparse(_fonction(step1, "_build_voies"))
    assert "QLineEdit" not in page
    for geste in ("self._pick_dalles_on_canvas", "self._browse_source", "self._pick_qgis_layer"):
        assert geste in page, geste
    widgets = (UI / "widgets" / "zone_etude.py").read_text(encoding="utf-8")
    assert 'QPushButton("Modifier")' in widgets and 'QPushButton("Effacer")' in widgets


def test_etape_1_la_source_se_lit_en_arriere_plan():
    """Un dossier de centaines de fichiers, un disque réseau injoignable : rien ne se lit dans le fil de
    l'interface, ni le contenu ni même l'existence du chemin. La lecture part dans un fil, son résultat revient
    par un signal, et une lecture périmée (jeton) est ignorée."""
    step1 = UI / "steps" / "step_1_source.py"
    rafraichir = ast.unparse(_fonction(step1, "_refresh_source_validation"))
    for bloquant in ("path_state(", "is_dir(", "is_file(", "exists(", "zone_etude.lire("):
        assert bloquant not in rafraichir, bloquant
    assert "apercu_lecture(" in rafraichir and "self._jeton += 1" in rafraichir
    lire = _fonction(step1, "_lire_la_source")
    travail = next(n for n in ast.walk(lire) if isinstance(n, ast.FunctionDef) and n.name == "travail")
    assert "zone_etude.lire(" in ast.unparse(travail)
    assert ast.unparse(lire).count("zone_etude.lire(") == 1                      # nulle part ailleurs que dans le fil
    assert "threading.Thread(target=travail" in ast.unparse(lire)
    assert "if jeton != self._jeton:\n        return" in ast.unparse(_fonction(step1, "_sur_lecture_finie"))
    # tapé au clavier : une lecture par pause, pas par touche
    assert "differe=self._source_edit.hasFocus()" in ast.unparse(_fonction(step1, "_on_source_text_changed"))


def test_etape_3_structure_incluse_se_decoche_avec_sa_derivee():
    """Retour du 2026-12-09 : « Cratères », incluse par « Regroupement de cratères », ne se décochait pas et le
    clic ne disait rien. Aucun clic sans effet : il décoche aussi la dérivée, et le dit."""
    fn = _fonctions(STEP3.read_text(encoding="utf-8"))["_on_entity_toggled"]
    assert not [n for n in ast.walk(fn) if isinstance(n, ast.Return)], "clic ignoré sur une structure incluse"
    assert "show_toast" in _appels(fn)
