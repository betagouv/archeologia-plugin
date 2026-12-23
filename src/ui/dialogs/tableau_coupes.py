"""Le tableau des mesures des coupes comparées (2026-12-22) : à lire, ou à copier dans un tableur."""
from __future__ import annotations

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ...app.services import comparaison as cmp_
from ..theme import eclaircir


class TableauCoupes(QDialog):
    def __init__(self, coupes, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Mesures des coupes comparées")
        self._lignes = cmp_.mesures_en_texte(coupes)
        racine = QVBoxLayout(self)
        table = QTableWidget(len(self._lignes), len(cmp_.COLONNES_MESURES))
        table.setHorizontalHeaderLabels(list(cmp_.COLONNES_MESURES))
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        for i, ligne in enumerate(self._lignes):
            for j, texte in enumerate(ligne):
                case = QTableWidgetItem(texte or "—")
                if j not in cmp_.COLONNES_DE_TEXTE:
                    case.setTextAlignment(int(Qt.AlignmentFlag.AlignRight) | int(Qt.AlignmentFlag.AlignVCenter))
                table.setItem(i, j, case)
        table.resizeColumnsToContents()
        racine.addWidget(table)
        bas = QHBoxLayout()
        self._dit = QLabel("Une case « — » ne se mesure pas : donnée absente, ou pieds de la structure non donnés (« Mesurer ▾ »).")
        bas.addWidget(self._dit, 1)
        copier, fermer = QPushButton("Copier le tableau"), QPushButton("Fermer")
        copier.clicked.connect(self._copier)
        fermer.clicked.connect(self.accept)
        bas.addWidget(copier)
        bas.addWidget(fermer)
        racine.addLayout(bas)
        largeur = sum(table.columnWidth(j) for j in range(table.columnCount())) + 48
        self.resize(min(largeur, 1100), 150 + 32 * len(self._lignes))
        eclaircir(self)

    def _copier(self) -> None:
        QApplication.clipboard().setText("\n".join("\t".join(ligne) for ligne in [list(cmp_.COLONNES_MESURES), *self._lignes]))
        self._dit.setText("Tableau copié : il se colle tel quel dans un tableur.")
