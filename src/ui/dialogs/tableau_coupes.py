"""Le tableau des mesures des coupes comparées (2026-12-22) : à lire, ou à copier dans un tableur.

Une seule fenêtre, tenue par le panneau : ouverte, elle suit la comparaison, les pieds déplacés et la mesure
demandée dans « Mesurer ▾ ».
"""
from __future__ import annotations

from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor, QPalette
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ...app.services import comparaison as cmp_
from ..theme import eclaircir

AIDE = ("La ligne en gras est la coupe affichée ; double-cliquez une autre pour l'afficher et régler ses pieds. "
        "En gris : une hauteur qui ne sort pas de l'irrégularité du terrain.")


class _EnCouleur(QStyledItemDelegate):
    """Écrit une case dans la couleur qu'elle porte. Sous un QGIS sombre, la feuille qui garde la fenêtre claire
    impose du noir à toutes les cases : ni la couleur des coupes ni le gris du bruit ne se voyaient."""

    def paint(self, p, option, index):
        encre = index.data(Qt.ItemDataRole.ForegroundRole)
        if encre is None:
            super().paint(p, option, index)
            return
        case = QStyleOptionViewItem(option)
        self.initStyleOption(case, index)
        texte, case.text = case.text, ""
        case.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, case, p, case.widget)
        p.save()
        p.setFont(case.font)
        p.setPen(encre.color())
        p.drawText(case.rect.adjusted(4, 0, -4, 0), int(case.displayAlignment), texte)
        p.restore()


class TableauCoupes(QDialog):
    montree = pyqtSignal(int)                       # le style de la coupe à afficher

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Mesures des coupes comparées")
        self._contenu, self._styles, self._vu = None, [], None
        racine = QVBoxLayout(self)
        self.table = QTableWidget()
        self.table.verticalHeader().setVisible(False)
        self.table.setItemDelegate(_EnCouleur(self.table))
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.cellDoubleClicked.connect(lambda i, _j: self.montree.emit(self._styles[i]))
        racine.addWidget(self.table)
        bas = QHBoxLayout()
        self._dit = QLabel(AIDE)
        self._dit.setWordWrap(True)
        bas.addWidget(self._dit, 1)
        copier, fermer = QPushButton("Copier le tableau"), QPushButton("Fermer")
        copier.clicked.connect(self._copier)
        fermer.clicked.connect(self.accept)
        for bouton in (copier, fermer):
            bouton.setAutoDefault(False)
            bas.addWidget(bouton)
        racine.addLayout(bas)
        eclaircir(self)

    def montrer(self, coupes, mesure: str, courante) -> None:
        """Remplit le tableau ; ``courante`` : le style de la coupe affichée, ``None`` si elle n'est pas comparée."""
        contenu = cmp_.tableau(coupes, mesure)
        vu = (contenu, [(c.style, c.visible) for c in coupes], courante)
        if vu == self._vu:                          # rien de nouveau : la sélection et le défilement restent
            return
        premiere, self._vu = self._vu is None, vu
        self._contenu, self._styles = contenu, [c.style for c in coupes]
        self._dit.setText(AIDE)
        discret = QColor(self.palette().color(QPalette.ColorRole.Text))
        discret.setAlpha(120)
        self.table.setRowCount(len(coupes))
        self.table.setColumnCount(len(contenu.entetes))
        for j, texte in enumerate(contenu.entetes):
            entete = QTableWidgetItem(texte)
            police = entete.font()
            police.setBold(j in contenu.fortes)
            entete.setFont(police)
            self.table.setHorizontalHeaderItem(j, entete)
        de_texte = {cmp_.COLONNES_MESURES[k] for k in cmp_.COLONNES_DE_TEXTE}
        for i, (coupe, ligne) in enumerate(zip(coupes, contenu.lignes)):
            for j, texte in enumerate(ligne):
                case = QTableWidgetItem((texte or "—") + (" (masquée)" if j == 1 and not coupe.visible else ""))
                if contenu.entetes[j] not in de_texte:
                    case.setTextAlignment(int(Qt.AlignmentFlag.AlignRight) | int(Qt.AlignmentFlag.AlignVCenter))
                police = case.font()
                police.setBold(coupe.style == courante or j in (0, *contenu.fortes))
                case.setFont(police)
                if j == 0:
                    case.setForeground(QColor(coupe.couleur))
                elif i in contenu.bruit and contenu.entetes[j].startswith("Hauteur"):
                    case.setForeground(discret)
                    case.setToolTip("Dans le bruit : pas plus que l'irrégularité du terrain autour.")
                if not texte:
                    raison = contenu.raisons.get((i, j), "donnée absente, ou pieds de la structure non donnés")
                    case.setToolTip(raison[:1].upper() + raison[1:] + ".")
                self.table.setItem(i, j, case)
        self.table.resizeColumnsToContents()
        if premiere:                                # ensuite, la taille est celle que l'utilisateur lui a donnée
            large = sum(self.table.columnWidth(j) for j in range(self.table.columnCount())) + 48
            self.resize(min(large, 1100), 160 + 32 * max(len(coupes), 3))

    def _copier(self) -> None:
        QApplication.clipboard().setText(self._contenu.a_copier())
        self._dit.setText("Tableau copié : il se colle tel quel dans un tableur.")
