"""« Comparer au terrain voisin » (2026-12-23) : la même mesure là où rien n'est détecté.

À gauche, un plan : la structure et les emplacements où son contour est glissé, numérotés ; à droite, une barre
par emplacement, avec le même numéro. Survoler l'un allume l'autre (demande de l'utilisateur : voir la surface
comparée).
"""
from __future__ import annotations

from qgis.PyQt.QtCore import QPointF, QRectF, Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor, QFont, QFontMetrics, QPainter, QPalette, QPen, QPolygonF
from qgis.PyQt.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ...app.services.vue_3d import COULEUR_DES_PIEDS as BLEU
from ..theme import eclaircir

LEGENDE = "En bleu, la structure. En noir, le même contour glissé autour d'elle : la mesure y est refaite. En gris, les emplacements écartés."
NOTE = ("Un emplacement est vide quand aucune détection n'y est, pas forcément quand il n'y a aucun vestige ; un versant "
        "qui change fausse aussi la comparaison.")
COTE = 300


def anneaux(contour) -> list:
    """Les contours extérieurs d'une géométrie shapely, en listes de points."""
    parties = getattr(contour, "geoms", [contour])
    return [[(x, y) for x, y, *_z in p.exterior.coords] for p in parties if hasattr(p, "exterior")]


class Plan(QWidget):
    """La carte autour de la structure, et les surfaces comparées."""

    survole = pyqtSignal(int)                       # le numéro sous la souris ; −1 : aucun, 0 : la structure

    def __init__(self, structure, places, cadre, image, parent=None):
        super().__init__(parent)
        self.places, self.image, self.allume = list(places), image, -1
        self._structure, self._cadre = structure, cadre         # (x0, y0, x1, y1), carré, dans le système du terrain
        self.setFixedSize(COTE, COTE)
        self.setMouseTracking(True)

    def _ecran(self, x: float, y: float) -> QPointF:
        x0, y0, x1, y1 = self._cadre
        return QPointF((x - x0) / (x1 - x0) * self.width(), (y1 - y) / (y1 - y0) * self.height())

    def _contour(self, numero: int):
        return self._structure if numero == 0 else next(p.contour for p in self.places if p.numero == numero)

    def _polygones(self, numero: int) -> list:
        return [QPolygonF([self._ecran(x, y) for x, y in a]) for a in anneaux(self._contour(numero))]

    def cadre_de(self, numero: int) -> QRectF:
        x0, y0, x1, y1 = self._contour(numero).bounds
        return QRectF(self._ecran(x0, y1), self._ecran(x1, y0))

    def allumer(self, numero: int) -> None:
        if numero != self.allume:
            self.allume = numero
            self.update()

    def mouseMoveEvent(self, evenement):  # noqa: N802 — Qt
        ici = QPointF(evenement.pos())
        self.survole.emit(next((n for n in (0, *(p.numero for p in self.places))
                                if any(q.containsPoint(ici, Qt.FillRule.OddEvenFill) for q in self._polygones(n))), -1))

    def leaveEvent(self, _evenement):  # noqa: N802 — Qt
        self.survole.emit(-1)

    def paintEvent(self, _evenement):  # noqa: N802 — Qt
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(255, 255, 255))
        if self.image is not None:
            p.drawImage(QRectF(self.rect()), self.image)
        gras = QFont(self.font())
        gras.setBold(True)
        p.setFont(gras)
        fm = QFontMetrics(gras)
        for numero, raison in [(q.numero, q.raison) for q in self.places] + [(0, "")]:
            couleur = QColor(BLEU) if numero == 0 else QColor(120, 120, 120) if raison else QColor(20, 20, 20)
            actif, polygones = numero == self.allume, self._polygones(numero)
            if actif:
                voile = QColor(couleur)
                voile.setAlpha(90)
                p.setBrush(voile)
            for crayon in (QPen(QColor(255, 255, 255, 220), 5), QPen(couleur, 3 if actif or numero == 0 else 1.8,
                                                                     Qt.PenStyle.DotLine if raison else Qt.PenStyle.SolidLine)):
                p.setPen(crayon)
                for polygone in polygones:
                    p.drawPolygon(polygone)
                p.setBrush(Qt.BrushStyle.NoBrush)
            if numero:
                rayon, centre = max(fm.height() / 2, 8.0), self.cadre_de(numero).center()
                p.setPen(QPen(couleur, 1.2))
                p.setBrush(couleur if actif else QColor(255, 255, 255, 235))
                p.drawEllipse(centre, rayon, rayon)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QColor(255, 255, 255) if actif else couleur)
                p.drawText(QRectF(centre.x() - rayon, centre.y() - rayon, 2 * rayon, 2 * rayon), int(Qt.AlignmentFlag.AlignCenter), str(numero))
        p.end()


class Barres(QWidget):
    """Une barre par emplacement, à la même échelle ; la structure d'abord, pleine."""

    survole = pyqtSignal(int)

    def __init__(self, titre: str, unite: str, decimales: int, lignes, parent=None):
        super().__init__(parent)
        self._titre, self._unite, self._decimales = titre, unite, decimales
        self.lignes, self.allume = list(lignes), -1
        self.pas = QFontMetrics(self.font()).height() + 6
        self.setMinimumSize(270, self.pas * (len(self.lignes) + 1) + 4)
        self.setMouseTracking(True)

    def allumer(self, numero: int) -> None:
        if numero != self.allume:
            self.allume = numero
            self.update()

    def mouseMoveEvent(self, evenement):  # noqa: N802 — Qt
        k = int(evenement.pos().y() // self.pas) - 1
        self.survole.emit(self.lignes[k][0] if 0 <= k < len(self.lignes) else -1)

    def leaveEvent(self, _evenement):  # noqa: N802 — Qt
        self.survole.emit(-1)

    def paintEvent(self, _evenement):  # noqa: N802 — Qt
        p = QPainter(self)
        fm = QFontMetrics(self.font())
        texte = self.palette().color(QPalette.ColorRole.Text)
        milieu = int(Qt.AlignmentFlag.AlignVCenter)
        gras = QFont(self.font())
        gras.setBold(True)
        p.setPen(texte)
        p.setFont(gras)
        p.drawText(QRectF(0, 0, self.width(), self.pas), milieu, self._titre)
        gauche, droite = QFontMetrics(gras).horizontalAdvance("Emplacement 8") + 10, fm.horizontalAdvance("−00 000,0 m³") + 10
        plus_fort = max((abs(v) for _n, v in self.lignes), default=0.0) or 1.0
        for k, (numero, v) in enumerate(self.lignes):
            y, actif = self.pas * (k + 1), numero == self.allume
            p.setFont(gras if actif else self.font())
            p.drawText(QRectF(0, y, gauche, self.pas), milieu, f"Emplacement {numero}" if numero else "La structure")
            teinte = QColor(texte) if numero else QColor(BLEU)
            teinte.setAlpha(255 if numero == 0 else 190 if actif else 90)
            large = (self.width() - gauche - droite) * abs(v) / plus_fort
            p.fillRect(QRectF(gauche, y + 4, max(large, 1.0), self.pas - 8), teinte)
            valeur = f"{'+' if v >= 0 else '−'}{abs(v):.{self._decimales}f} {self._unite}".replace(".", ",")
            p.drawText(QRectF(gauche + large + 6, y, droite, self.pas), milieu, valeur)
        p.end()


class TerrainVoisin(QDialog):
    def __init__(self, nom: str, voisinage, structure, cadre, image, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.setWindowTitle(f"Comparer au terrain voisin · {nom}")
        racine = QVBoxLayout(self)
        rangee = QHBoxLayout()
        rangee.setSpacing(20)
        gauche = QVBoxLayout()
        self.plan = Plan(structure, voisinage.places, cadre, image)
        gauche.addWidget(self.plan)
        legende = QLabel(LEGENDE)
        legende.setWordWrap(True)
        legende.setFixedWidth(COTE)
        gauche.addWidget(legende)
        gauche.addStretch(1)
        rangee.addLayout(gauche)
        self.barres = []
        for quoi, titre, unite, decimales in (("relief", "Relief de la surface", "m", 2), ("volume", "Volume (dessus moins dessous)", "m³", 1)):
            colonne = QVBoxLayout()
            self.barres.append(Barres(titre, unite, decimales, voisinage.barres(quoi)))
            colonne.addWidget(self.barres[-1])
            dit = QLabel(voisinage.conclusion(quoi))
            dit.setWordWrap(True)
            colonne.addWidget(dit)
            colonne.addStretch(1)
            rangee.addLayout(colonne, 1)
        racine.addLayout(rangee)
        for element in (self.plan, *self.barres):
            element.survole.connect(self._allumer)
        note = QLabel(" ".join(m for m in (voisinage.ecartes_en_clair(), NOTE) if m))
        note.setWordWrap(True)
        racine.addWidget(note)
        bas = QHBoxLayout()
        bas.addStretch(1)
        fermer = QPushButton("Fermer")
        fermer.clicked.connect(self.accept)
        bas.addWidget(fermer)
        racine.addLayout(bas)
        self.resize(960, self.sizeHint().height())
        eclaircir(self)

    def _allumer(self, numero: int) -> None:
        for element in (self.plan, *self.barres):
            element.allumer(numero)
