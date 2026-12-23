"""« Et le terrain voisin ? » (2026-12-23) : la même mesure là où rien n'est détecté, en barres."""
from __future__ import annotations

from qgis.PyQt.QtCore import QRectF, Qt
from qgis.PyQt.QtGui import QColor, QFont, QFontMetrics, QPainter, QPalette
from qgis.PyQt.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..theme import eclaircir

NOTE = ("Le contour est glissé dans huit directions autour de la structure, et la même mesure y est refaite. « Vide » veut "
        "dire sans détection, pas forcément sans vestige ; un versant qui change fausse aussi la comparaison.")


class _Barres(QWidget):
    """Une barre par emplacement, à la même échelle ; la structure d'abord, pleine."""

    def __init__(self, titre: str, unite: str, decimales: int, moi, autres, parent=None):
        super().__init__(parent)
        self._titre, self._unite, self._decimales = titre, unite, decimales
        self._lignes = ([("La structure", moi)] if moi is not None else []) + [(f"Vide {k + 1}", v) for k, v in enumerate(autres)]
        self._pas = QFontMetrics(self.font()).height() + 6
        self.setMinimumSize(300, self._pas * (len(self._lignes) + 1) + 4)

    def paintEvent(self, _evenement):  # noqa: N802 — Qt
        p = QPainter(self)
        fm = QFontMetrics(self.font())
        texte = self.palette().color(QPalette.ColorRole.Text)
        milieu = int(Qt.AlignmentFlag.AlignVCenter)
        gras = QFont(self.font())
        gras.setBold(True)
        p.setPen(texte)
        p.setFont(gras)
        p.drawText(QRectF(0, 0, self.width(), self._pas), milieu, self._titre)
        p.setFont(self.font())
        gauche, droite = fm.horizontalAdvance("La structure") + 10, fm.horizontalAdvance("−00 000,0 m³") + 10
        plus_fort = max((abs(v) for _n, v in self._lignes), default=0.0) or 1.0
        for k, (nom, v) in enumerate(self._lignes):
            y = self._pas * (k + 1)
            p.drawText(QRectF(0, y, gauche, self._pas), milieu, nom)
            teinte = QColor(self.palette().color(QPalette.ColorRole.Highlight) if k == 0 and nom == "La structure" else texte)
            teinte.setAlpha(255 if k == 0 and nom == "La structure" else 90)
            large = (self.width() - gauche - droite) * abs(v) / plus_fort
            p.fillRect(QRectF(gauche, y + 4, max(large, 1.0), self._pas - 8), teinte)
            valeur = f"{'+' if v >= 0 else '−'}{abs(v):.{self._decimales}f} {self._unite}".replace(".", ",")
            p.drawText(QRectF(gauche + large + 6, y, droite, self._pas), milieu, valeur)
        p.end()


class TerrainVoisin(QDialog):
    def __init__(self, nom: str, voisinage, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Terrain voisin · {nom}")
        racine = QVBoxLayout(self)
        rangee = QHBoxLayout()
        rangee.setSpacing(24)
        for quoi, titre, unite, decimales in (("relief", "Relief de la surface", "m", 2), ("volume", "Volume (dessus moins dessous)", "m³", 1)):
            colonne = QVBoxLayout()
            colonne.addWidget(_Barres(titre, unite, decimales, *voisinage.serie(quoi)))
            dit = QLabel(voisinage.conclusion(quoi))
            dit.setWordWrap(True)
            colonne.addWidget(dit)
            colonne.addStretch(1)
            rangee.addLayout(colonne, 1)
        racine.addLayout(rangee)
        note = QLabel(NOTE + (f" Emplacements écartés : {voisinage.ecartes}." if voisinage.ecartes else ""))
        note.setWordWrap(True)
        racine.addWidget(note)
        bas = QHBoxLayout()
        bas.addStretch(1)
        fermer = QPushButton("Fermer")
        fermer.clicked.connect(self.accept)
        bas.addWidget(fermer)
        racine.addLayout(bas)
        self.resize(720, self.sizeHint().height())
        eclaircir(self)
