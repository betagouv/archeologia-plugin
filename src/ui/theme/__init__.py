"""Thème de l'assistant : la feuille ``v2.qss`` et, quand QGIS est sombre, une palette claire.

L'assistant est dessiné en clair : ``v2.qss`` fixe ses fonds et ses textes, les dessins au pinceau
(frise, profil des scores, cartes) portent leurs couleurs. Tout ce que la feuille ne nomme pas —
zones de défilement, onglets, listes déroulantes, menus, navigateur du manuel — prend la palette de
l'application. Quand elle est sombre (QGIS 4 en style « fusion » sous un Windows sombre, ou thème
« Night Mapping »), ces fonds deviennent noirs sous des textes restés foncés. D'où la règle :

**l'assistant passe par** :func:`habiller`, **toute autre fenêtre et tout menu du plugin par**
:func:`eclaircir`, **tout texte riche à liens par** :func:`eclaircir_palette`. En sombre, la feuille
est précédée de ``isolement.qss`` (un widget sous feuille de style n'hérite plus la palette de son
parent : c'est la feuille qui lui donne fond et texte) ; en clair rien de plus qu'avant n'est posé,
le rendu ne change pas.

Aucun import de Qt au chargement : les constantes se lisent sans QGIS (tests).
"""
from __future__ import annotations

from pathlib import Path

DOSSIER = Path(__file__).parent

#: Palette claire de référence : celle de QGIS en style « fusion » sous un Windows clair. Son
#: ``Window`` est le fond ``QDialog`` de ``v2.qss`` ; les trois groupes sont complets une fois
#: ``Active`` reporté sur les deux autres.
PALETTE_CLAIRE = {
    "Active": {
        "Window": "#f0f0f0", "WindowText": "#000000", "Base": "#ffffff", "AlternateBase": "#e9e7e3",
        "ToolTipBase": "#ffffdc", "ToolTipText": "#000000", "Text": "#000000", "Button": "#f0f0f0",
        "ButtonText": "#000000", "BrightText": "#ffffff", "Highlight": "#0078d7",
        "HighlightedText": "#ffffff", "Link": "#0000ff", "LinkVisited": "#ff00ff", "Light": "#ffffff",
        "Midlight": "#e3e3e3", "Dark": "#a0a0a0", "Mid": "#a0a0a0", "Shadow": "#696969",
        "PlaceholderText": "#808080",
    },
    "Disabled": {
        "WindowText": "#787878", "Base": "#f0f0f0", "AlternateBase": "#f7f7f7", "Text": "#787878",
        "ButtonText": "#787878", "Midlight": "#f7f7f7", "Shadow": "#000000",
    },
    "Inactive": {"Highlight": "#f0f0f0", "HighlightedText": "#000000"},
}

#: Propriétés dynamiques : le widget porte la feuille en tout temps (:func:`habiller`), l'état de la
#: feuille posée ("claire", "sombre", ""), la palette claire, le filtre d'événements.
_FEUILLE = "archeoFeuille"
_ETAT = "archeoFeuilleEtat"
_PALETTE = "archeoPaletteClaire"
_GARDIEN = "archeoGardien"
_SANS_FEUILLE = "archeoPaletteSeule"

#: Dans ``isolement.qss`` : ce qui précède cette ligne est posé avant ``v2.qss``, le reste après.
COUPE = "/* ==== APRES v2.qss ==== */"
#: Entre cette ligne et la précédente : posé avant ``v2.qss``, et seulement si QGIS a un thème.
COUPE_THEME = "/* ==== SI QGIS PORTE UNE FEUILLE ==== */"

_feuilles = {}


def fond_sombre(rouge: int, vert: int, bleu: int) -> bool:
    """Vrai pour un fond de fenêtre sur lequel un texte foncé ne se lit pas (clarté HSL < 50 %)."""
    return (max(rouge, vert, bleu) + min(rouge, vert, bleu)) / 2 < 128


def couleurs(groupe: str) -> dict:
    """Les couleurs d'un groupe (``Active``, ``Disabled``, ``Inactive``), ``Active`` complété."""
    out = dict(PALETTE_CLAIRE["Active"])
    out.update(PALETTE_CLAIRE.get(groupe, {}))
    return out


def feuille(sombre: bool = False, theme_qgis: bool = False) -> str:
    """``v2.qss``, le jeton ``@ICONS@`` remplacé par le dossier des icônes (lue une fois).

    ``sombre`` : encadrée par ``isolement.qss``, qui donne un fond et un texte clairs à tout ce que
    ``v2.qss`` ne nomme pas (avant elle) et corrige quelques-unes de ses règles (après elle).
    ``theme_qgis`` : l'application porte sa propre feuille (« Night Mapping ») — s'ajoutent les
    règles qui contredisent ses sous-éléments (onglets, lignes de liste, flèches)."""
    cle = (bool(sombre), bool(sombre and theme_qgis))
    if cle not in _feuilles:
        qss = (DOSSIER / "v2.qss").read_text(encoding="utf-8")
        if sombre:
            isolement = (DOSSIER / "isolement.qss").read_text(encoding="utf-8")
            avant, _, apres = isolement.partition(COUPE)
            avant, _, si_theme = avant.partition(COUPE_THEME)
            qss = avant + "\n" + (si_theme if theme_qgis else "") + "\n" + qss + "\n" + apres
        # Les url() d'une feuille sont relatives au dossier courant, pas au fichier.
        _feuilles[cle] = qss.replace("@ICONS@", (DOSSIER / "icons").as_posix())
    return _feuilles[cle]


def palette_claire():
    from qgis.PyQt.QtGui import QColor, QPalette

    # Rôles et groupes nommés par la palette ci-dessus : énumérés scopés (Qt 6), lus par leur nom.
    roles, groupes = getattr(QPalette, "ColorRole"), getattr(QPalette, "ColorGroup")
    palette = QPalette()
    for groupe in ("Active", "Disabled", "Inactive"):
        for role, couleur in couleurs(groupe).items():
            r = getattr(roles, role, None)
            if r is not None:          # PlaceholderText n'existe qu'à partir de Qt 5.12
                palette.setColor(getattr(groupes, groupe), r, QColor(couleur))
    return palette


def application_sombre() -> bool:
    """La palette de l'application a-t-elle un fond de fenêtre sombre ?"""
    from qgis.PyQt.QtGui import QPalette
    from qgis.PyQt.QtWidgets import QApplication

    fond = QApplication.palette().color(QPalette.ColorGroup.Active, QPalette.ColorRole.Window)
    return fond_sombre(fond.red(), fond.green(), fond.blue())


def application_a_une_feuille() -> bool:
    """QGIS a-t-il posé une feuille de style sur l'application (thème « Night Mapping ») ?"""
    from qgis.PyQt.QtWidgets import QApplication

    app = QApplication.instance()
    return bool(app is not None and app.styleSheet())


def _porte_la_feuille(widget) -> bool:
    """Un ancêtre de ``widget`` porte-t-il déjà la feuille du plugin (elle descend dans les
    fenêtres filles, contrairement à la palette) ?"""
    parent = widget.parentWidget()
    while parent is not None:
        if parent.property(_FEUILLE):
            return True
        parent = parent.parentWidget()
    return False


def _ajuster(widget) -> None:
    from qgis.PyQt.QtGui import QPalette

    sombre = application_sombre()
    voulue = widget.property(_FEUILLE)          # "claire" pour l'assistant, None pour une fenêtre fille
    if widget.property(_SANS_FEUILLE):
        pass                                    # palette seule (eclaircir_palette)
    elif voulue or (sombre and not _porte_la_feuille(widget)):
        theme_qgis = sombre and application_a_une_feuille()
        etat = ("sombre+theme" if theme_qgis else "sombre") if sombre else ("claire" if voulue else "")
        if widget.property(_ETAT) != etat:
            widget.setProperty(_ETAT, etat)
            widget.setStyleSheet(feuille(sombre, theme_qgis) if etat else "")
    elif not sombre and str(widget.property(_ETAT) or "").startswith("sombre"):
        widget.setProperty(_ETAT, "")           # fenêtre sans feuille en clair : elle la rend
        widget.setStyleSheet("")
    claire = bool(widget.property(_PALETTE))
    if sombre and not claire:
        widget.setProperty(_PALETTE, True)
        widget.setPalette(palette_claire())
    elif claire and not sombre:
        widget.setProperty(_PALETTE, False)
        widget.setPalette(QPalette())           # rend la main à la palette de l'application


_Gardien = None


def _gardien(widget):
    """Filtre d'événements : le thème suit un changement de palette de QGIS fenêtre ouverte."""
    global _Gardien
    if _Gardien is None:
        from qgis.PyQt.QtCore import QEvent, QObject

        suivis = (QEvent.Type.ApplicationPaletteChange, QEvent.Type.PaletteChange)

        class _Filtre(QObject):
            def eventFilter(self, objet, evenement):      # noqa: N802 — nom imposé par Qt
                if evenement.type() in suivis:
                    try:
                        _ajuster(objet)
                    except Exception:
                        pass
                return False

        _Gardien = _Filtre
    return _Gardien(widget)


def eclaircir(widget) -> None:
    """Garde ``widget`` clair tant que QGIS est sombre — ne pose rien en clair.

    À appeler sur chaque fenêtre, menu ou boîte de dialogue que le plugin ouvre. En sombre : la
    palette claire (une palette ne descend pas dans les fenêtres filles) et, si aucun ancêtre ne
    la porte déjà, la feuille du plugin précédée de ``isolement.qss``."""
    try:
        _ajuster(widget)
        if not widget.property(_GARDIEN):
            widget.setProperty(_GARDIEN, True)
            widget.installEventFilter(_gardien(widget))
    except Exception:
        pass   # jamais une raison de ne pas ouvrir la fenêtre


def eclaircir_palette(widget) -> None:
    """La palette claire seule, sur un widget dont une couleur ne se règle pas par feuille : le
    bleu des liens d'un texte riche (``QLabel``, ``QTextBrowser``) vient du rôle ``Link`` de sa
    palette — un bleu très pâle en sombre, illisible sur le fond clair de l'assistant."""
    try:
        widget.setProperty(_SANS_FEUILLE, True)
    except Exception:
        return
    eclaircir(widget)


def habiller(widget) -> None:
    """Le thème entier, en clair comme en sombre : la feuille ``v2.qss`` sur ``widget`` (précédée de
    ``isolement.qss`` si QGIS est sombre) et la palette claire."""
    widget.setProperty(_FEUILLE, "claire")
    eclaircir(widget)
