"""QGIS sombre (QGIS 4 en style fusion sous un Windows sombre, ou thème « Night Mapping ») :
l'assistant reste clair et lisible.

Constat du 2026-12-16 : ``v2.qss`` fixe ses fonds et ses textes, mais tout ce qu'elle ne nomme
pas (zones de défilement, onglets, champs numériques, listes, menus, manuel) prenait la palette
sombre de QGIS — fonds noirs sous des textes restés foncés. Sous une feuille de style, un widget
n'hérite plus la palette de son parent : c'est donc une feuille, ``isolement.qss``, posée
**seulement en sombre** et **avant** ``v2.qss``, qui donne un fond et un texte à ces widgets.

``src/ui`` ne s'importe pas sans QGIS ; ``src/ui/theme`` si (aucun import de Qt au chargement),
et le reste se lit dans le source."""
from __future__ import annotations

import ast
import importlib.util
import re
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
UI = RACINE / "src" / "ui"
THEME = UI / "theme"
COMMENTAIRES = re.compile(r"/\*.*?\*/", re.DOTALL)
HEX = re.compile(r"#[0-9a-fA-F]{6}\b")
#: AA à l'arrondi près : le bleu de sélection de Windows (#0078d7) sous du blanc fait 4,499.
AA = 4.49

#: Classes de Qt que le plugin importe et dont le fond ou le texte vient de la palette :
#: le sélecteur qui doit les nommer dans ``isolement.qss``.
SELECTEUR = {
    "QScrollArea": "QAbstractScrollArea", "QAbstractScrollArea": "QAbstractScrollArea",
    "QTextBrowser": "QTextBrowser", "QTextEdit": "QTextEdit", "QPlainTextEdit": "QPlainTextEdit",
    "QListWidget": "QAbstractItemView", "QTreeWidget": "QAbstractItemView",
    "QListWidgetItem": "QAbstractItemView", "QTreeWidgetItem": "QAbstractItemView",
    "QTableWidget": "QAbstractItemView", "QTableWidgetItem": "QAbstractItemView",
    "QComboBox": "QComboBox", "QSpinBox": "QAbstractSpinBox", "QDoubleSpinBox": "QAbstractSpinBox",
    "QAbstractSpinBox": "QAbstractSpinBox", "QMenu": "QMenu", "QToolTip": "QToolTip",
    "QTabWidget": "QTabBar", "QTabBar": "QTabBar", "QStackedWidget": "QStackedWidget",
    "QScrollBar": "QScrollBar:vertical", "QProgressBar": "QProgressBar", "QToolButton": "QToolButton",
    "QSplitter": "QSplitter", "QCheckBox": "QWidget", "QGroupBox": "QWidget", "QRadioButton": "QWidget",
}
#: Classes sans fond propre, ou entièrement tenues par ``v2.qss`` (règle de type) ou par la feuille
#: de la fenêtre mère (boîtes : ``QDialog``, ``QLabel``, ``QPushButton``, ``QLineEdit``).
SANS_FOND_PROPRE = {
    "QApplication", "QWidget", "QFrame", "QLabel", "QPushButton", "QLineEdit", "QDialog",
    "QDialogButtonBox", "QMessageBox", "QInputDialog", "QFileDialog", "QSizePolicy",
    "QVBoxLayout", "QHBoxLayout", "QGridLayout", "QFormLayout", "QStackedLayout", "QBoxLayout",
    "QLayout", "QSpacerItem", "QButtonGroup", "QShortcut", "QAction", "QStyle", "QStyleOption",
    "QStyleOptionButton", "QStylePainter", "QGraphicsOpacityEffect", "QGraphicsDropShadowEffect",
    "QAbstractButton", "QAbstractItemView", "QWidgetAction", "QCompleter", "QActionGroup",
    "QLayoutItem", "QStyleOptionFrame", "QStyleOptionViewItem", "QStyledItemDelegate",
    # Panneau « Coupe des détections » : ancré dans QGIS, il suit la palette de QGIS (clair ou
    # sombre) et ne reçoit pas le thème de l'assistant.
    "QDockWidget", "QSlider",
}


def _theme():
    spec = importlib.util.spec_from_file_location("theme_du_plugin", THEME / "__init__.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)        # aucun import de Qt au chargement : c'est le contrat
    return module


def _regles(fichier: Path) -> dict:
    texte = COMMENTAIRES.sub("", fichier.read_text(encoding="utf-8"))
    out: dict = {}
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", texte):
        decls = {}
        for d in m.group(2).split(";"):
            if ":" in d:
                prop, _, val = d.partition(":")
                decls[prop.strip().lower()] = val.strip()
        for sel in m.group(1).split(","):
            sel = " ".join(sel.split())
            if sel:
                out.setdefault(sel, {}).update(decls)
    return out


def _luminance(hexa: str) -> float:
    def lin(c: int) -> float:
        v = c / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hexa[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def _contraste(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _sources_ui():
    return [f for f in sorted(UI.rglob("*.py")) if "__pycache__" not in f.parts]


# ---------------------------------------------------------------- la palette claire
def test_la_palette_claire_est_complete_et_reprend_le_fond_de_la_feuille():
    theme = _theme()
    roles = {"Window", "WindowText", "Base", "AlternateBase", "ToolTipBase", "ToolTipText", "Text",
             "Button", "ButtonText", "BrightText", "Highlight", "HighlightedText", "Link",
             "LinkVisited", "Light", "Midlight", "Dark", "Mid", "Shadow", "PlaceholderText"}
    for groupe in ("Active", "Disabled", "Inactive"):
        assert set(theme.couleurs(groupe)) == roles, groupe
    actif = theme.couleurs("Active")
    assert actif["Window"] == _regles(THEME / "v2.qss")["QDialog"]["background"]
    for texte, fond in (("WindowText", "Window"), ("Text", "Base"), ("ButtonText", "Button"),
                        ("HighlightedText", "Highlight"), ("ToolTipText", "ToolTipBase")):
        assert _contraste(actif[texte], actif[fond]) >= AA, (texte, fond)


@pytest.mark.parametrize("fond, sombre", [
    ((0x1E, 0x1E, 0x1E), True),      # Qt 6, Windows sombre, style fusion
    ((0x32, 0x32, 0x32), True),      # Night Mapping
    ((0xF0, 0xF0, 0xF0), False),     # Windows clair
    ((0xEF, 0xEF, 0xEF), False),     # palette standard de Qt
])
def test_un_fond_de_fenetre_sombre_se_reconnait(fond, sombre):
    assert _theme().fond_sombre(*fond) is sombre


# ---------------------------------------------------------------- les deux feuilles
def test_en_clair_la_feuille_est_v2_seule_et_en_sombre_isolement_la_precede():
    theme = _theme()
    v2 = (THEME / "v2.qss").read_text(encoding="utf-8")
    icones = (THEME / "icons").as_posix()
    claire, sombre = theme.feuille(False), theme.feuille(True)
    assert claire == v2.replace("@ICONS@", icones)       # rendu clair : rien n'a bougé
    assert "@ICONS@" not in sombre
    avant, coupe, apres = (THEME / "isolement.qss").read_text(encoding="utf-8").partition(theme.COUPE)
    assert coupe and apres.strip(), "isolement.qss : la ligne de coupe a disparu"
    avant, coupe_theme, si_theme = avant.partition(theme.COUPE_THEME)
    assert coupe_theme and si_theme.strip(), "isolement.qss : la partie « thème de QGIS » a disparu"
    assert sombre.startswith(avant)                       # avant : à sélecteur égal, v2.qss gagne
    assert sombre.endswith(apres)                         # après : corrige une règle de v2.qss
    assert claire in sombre
    assert "QWidget {" in avant and "QWidget {" not in COMMENTAIRES.sub("", apres)
    # Les onglets ne sont stylés que si QGIS porte déjà une feuille (v2.qss : libellés rognés sinon).
    assert "\nQTabBar::tab {" not in sombre
    avec_theme = theme.feuille(True, True)
    assert avec_theme.index("\nQTabBar::tab {") < avec_theme.index(claire)
    assert theme.feuille(False, True) == claire           # un thème clair de QGIS : rien de plus


def test_isolement_ne_pose_que_des_fonds_clairs_et_des_textes_lisibles():
    regles = _regles(THEME / "isolement.qss")
    assert regles, "isolement.qss vide"
    for sel, decls in regles.items():
        fond = next((HEX.search(decls[p]).group(0) for p in ("background-color", "background")
                     if p in decls and HEX.search(decls[p])), None)
        if fond:
            assert _luminance(fond) > 0.2 or ":selected" in sel, f"{sel} : fond sombre {fond}"
        if fond and "color" in decls and HEX.search(decls["color"]):
            assert _contraste(decls["color"], fond) >= AA, sel


def test_isolement_reprend_les_couleurs_de_la_palette_claire():
    actif = _theme().couleurs("Active")
    regles = _regles(THEME / "isolement.qss")
    assert regles["QWidget"]["color"] == actif["WindowText"]
    assert regles["QWidget"]["selection-background-color"] == actif["Highlight"]
    assert regles["QWidget"]["selection-color"] == actif["HighlightedText"]
    assert regles["QWidget"]["alternate-background-color"] == actif["AlternateBase"]
    assert regles["QAbstractScrollArea"]["background-color"] == actif["Window"]
    assert regles["QComboBox"]["background-color"] == actif["Base"]
    assert regles["QToolTip"]["background-color"] == actif["ToolTipBase"]
    assert regles["QWidget:disabled"]["color"] == _theme().couleurs("Disabled")["WindowText"]


def test_les_ascenseurs_gardent_la_largeur_du_style_fusion():
    """Un ascenseur plus large ou plus étroit déplacerait tout le contenu des pages."""
    regles = _regles(THEME / "isolement.qss")
    assert regles["QScrollBar:vertical"]["width"] == "14px"
    assert regles["QScrollBar:horizontal"]["height"] == "14px"


def test_chaque_classe_de_widget_importee_est_classee():
    """Par classe, pas par liste fermée : un widget nouveau dans ``src/ui`` doit être rangé —
    nommé par ``isolement.qss`` s'il tire son fond ou son texte de la palette."""
    selecteurs = set(_regles(THEME / "isolement.qss"))
    types_nommes = {re.split(r"[\s>:#\[]", s, maxsplit=1)[0] for s in selecteurs} | selecteurs
    inconnues, absentes = {}, {}
    for fichier in _sources_ui():
        for noeud in ast.walk(ast.parse(fichier.read_text(encoding="utf-8"))):
            if isinstance(noeud, ast.ImportFrom) and (noeud.module or "").endswith("PyQt.QtWidgets"):
                for alias in noeud.names:
                    nom = alias.name
                    if nom in SANS_FOND_PROPRE:
                        continue
                    if nom not in SELECTEUR:
                        inconnues.setdefault(nom, fichier.name)
                    elif SELECTEUR[nom] not in types_nommes:
                        absentes.setdefault(nom, SELECTEUR[nom])
    assert not inconnues, f"classes à ranger dans SELECTEUR ou SANS_FOND_PROPRE : {inconnues}"
    assert not absentes, f"classes sans règle dans isolement.qss : {absentes}"


# ---------------------------------------------------------------- qui porte le thème
def _appelle(noeud: ast.AST, noms: tuple) -> bool:
    return any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in noms
               and n.args and isinstance(n.args[0], ast.Name) and n.args[0].id == "self"
               for n in ast.walk(noeud))


def test_chaque_fenetre_du_plugin_passe_par_le_theme():
    """Une palette ne descend pas dans les fenêtres filles : chaque ``QDialog`` du plugin
    s'éclaircit lui-même, directement ou par la classe du plugin dont il dérive."""
    classes = {}
    for fichier in _sources_ui():
        for noeud in ast.walk(ast.parse(fichier.read_text(encoding="utf-8"))):
            if isinstance(noeud, ast.ClassDef):
                bases = [b.id if isinstance(b, ast.Name) else getattr(b, "attr", "") for b in noeud.bases]
                classes[noeud.name] = (bases, _appelle(noeud, ("eclaircir", "habiller")), fichier.name)

    def fenetre(nom, vu=()):
        bases = classes.get(nom, ([], False, ""))[0]
        return "QDialog" in bases or any(b in classes and b not in vu and fenetre(b, vu + (nom,)) for b in bases)

    def tenue(nom, vu=()):
        bases, appel, _ = classes[nom]
        return appel or any(b in classes and b not in vu and tenue(b, vu + (nom,)) for b in bases)

    fenetres = [n for n in classes if fenetre(n)]
    assert {"WizardDialog", "AideDialog", "FicheDialog", "ConfigsDialog"} <= set(fenetres)
    oubliees = {n: classes[n][2] for n in fenetres if not tenue(n)}
    assert not oubliees, f"fenêtres sans eclaircir(self) ni habiller(self) : {oubliees}"


def test_chaque_menu_est_eclairci():
    for fichier in _sources_ui():
        src = fichier.read_text(encoding="utf-8")
        for m in re.finditer(r"^\s*([\w.]+) = QMenu\(", src, re.MULTILINE):
            assert f"eclaircir({m.group(1)})" in src, f"{fichier.name} : {m.group(1)} sans eclaircir"


def test_la_feuille_ne_se_pose_que_par_le_module_du_theme():
    """Lire ``v2.qss`` ailleurs poserait la feuille sans l'isolement ni la palette."""
    for fichier in _sources_ui():
        if fichier.parent == THEME:
            continue
        assert "v2.qss\"" not in fichier.read_text(encoding="utf-8"), fichier.name
    assistant = (UI / "wizard_dialog.py").read_text(encoding="utf-8")
    assert "habiller(self)" in assistant


def test_le_theme_se_charge_sans_qt():
    """Les constantes se lisent hors QGIS : aucun import de Qt au niveau du module."""
    arbre = ast.parse((THEME / "__init__.py").read_text(encoding="utf-8"))
    for noeud in arbre.body:
        if isinstance(noeud, (ast.Import, ast.ImportFrom)):
            nom = getattr(noeud, "module", None) or noeud.names[0].name
            assert "qgis" not in nom and "PyQt" not in nom, nom


# ---------------------------------------------------------------- ce qu'une feuille ne règle pas
def test_tout_texte_riche_a_liens_garde_une_palette_claire():
    """Le bleu d'un lien vient du rôle ``Link`` de la palette du widget, qu'aucune feuille ne
    règle : #99ebff en sombre, illisible sur fond clair. Le journal du traitement est hors
    contrat : ses liens portent leur couleur (fond sombre voulu)."""
    motifs = (r"([\w.]+)\.setOpenExternalLinks\(", r"([\w.]+)\.linkActivated\.connect\(",
              r"([\w.]+)\.anchorClicked\.connect\(")
    vus = 0
    for fichier in _sources_ui():
        src = fichier.read_text(encoding="utf-8")
        for motif in motifs:
            for m in re.finditer(motif, src):
                porteur = m.group(1)
                if porteur == "self._journal":
                    assert 'style="color:' in src, "le journal ne colore plus ses liens lui-même"
                    continue
                vus += 1
                assert f"eclaircir_palette({porteur})" in src, f"{fichier.name} : {porteur}"
    assert vus >= 5


def test_la_fiche_garde_le_gris_de_fenetre():
    """En clair le corps d'une fiche couvre le blanc de ``#FicheScroll`` ; la règle d'isolement
    doit l'emporter sur celle de ``v2.qss`` : même sélecteur, écrite après (un sélecteur plus
    précis posé avant ne suffisait pas sous Qt 5)."""
    theme = _theme()
    assert _regles(THEME / "v2.qss")["#FicheScroll"]["background"] == "#ffffff"
    sombre = COMMENTAIRES.sub("", theme.feuille(True))
    assert sombre.rindex("#FicheScroll { background: #f0f0f0; }") > sombre.rindex("#FicheScroll { background: #ffffff; }")


def test_l_image_du_profil_ne_prend_pas_le_fond_sombre_de_qgis():
    """« Enregistrer l'image » pose le fond de fenêtre de la palette du widget sous une encre
    foncée : relevé à #1e1e1e sous QGIS 4 sombre. Le widget garde donc une palette claire."""
    src = (UI / "widgets" / "profil_scores.py").read_text(encoding="utf-8")
    classe = src[src.index("class ProfilScoresWidget"):]
    init = classe[classe.index("def __init__"):classe.index("\n    def ", classe.index("def __init__") + 10)]
    assert "eclaircir_palette(self)" in init
