"""Le bandeau des mesures, sous la coupe (2026-12-23) : toujours là, donc rien ne bouge quand une mesure change.

Hauteur, largeur à mi-hauteur et flancs, puis la mesure demandée dans « Mesurer ▾ », chacune avec son nom ; à
droite, d'où elles sont prises (le contour, ou les pieds de l'utilisateur). À l'étroit, les noms raccourcissent
avant qu'une valeur ne soit coupée, puis les mesures de base cèdent la place à celle qu'on a demandée ;
l'infobulle porte toujours le texte entier.
"""
from __future__ import annotations

from qgis.PyQt.QtCore import QRectF, Qt
from qgis.PyQt.QtGui import QColor, QFont, QFontMetrics, QPainter, QPalette
from qgis.PyQt.QtWidgets import QSizePolicy, QWidget

from ...app.services.coupe_releve import BANDEAU, regrouper

ECART = 18


class BandeauMesures(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._releves: list = []
        self._origine, self._alerte, self._vide = "", "", ""
        self.coupe = None                           # (numéro, couleur) de la coupe mesurée, quand on en compare
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(QFontMetrics(self.font()).height() + 8)
        self.setMinimumWidth(120)

    def poser(self, releves, origine: str, alerte: str = "") -> None:
        self._releves, self._origine, self._alerte, self._vide = list(releves), origine, alerte, ""
        self.setToolTip("Mesures de la coupe affichée.\n" + "\n".join([r.texte() for r in self._releves] + [m[:1].upper() + m[1:] + "." for m in (origine, alerte) if m]))
        self.update()

    def designer(self, coupe) -> None:
        """Plusieurs coupes comparées : de laquelle parlent ces mesures. ``None`` : il n'y en a qu'une, rien à dire."""
        if coupe != self.coupe:
            self.coupe = coupe
            self.update()

    def _place_du_numero(self) -> int:
        return self.height() if self.coupe is not None and self._releves else 0

    def dire(self, message: str) -> None:
        """Pas de mesure : la raison, à la même place."""
        self._releves, self._origine, self._alerte, self._vide = [], "", "", message
        self.setToolTip(message)
        self.update()

    def texte(self) -> str:
        return " · ".join([r.texte() for r in self._releves] + [m for m in (self._origine, self._alerte) if m]) or self._vide

    def morceaux(self, largeur: int) -> tuple:
        """``([(nom, valeur)], fin)`` : la version la plus complète qui tient dans ``largeur`` pixels."""
        gras = QFont(self.font())
        gras.setBold(True)
        fm, fm_gras = QFontMetrics(self.font()), QFontMetrics(gras)
        fins = [" · ".join(m for m in (("⚠ " + self._alerte) if self._alerte else "", self._origine) if m),
                ("⚠ " + self._alerte) if self._alerte else "", "⚠" if self._alerte else ""]
        longs, courts = regrouper(self._releves, courts=False), regrouper(self._releves)
        essais = [([(n, v or f"— ({raison})") for n, v, raison in longs], fins[0]),
                  ([(n, v or f"— ({raison})") for n, v, raison in courts], fins[0]),
                  ([(n, v or f"— ({raison})") for n, v, raison in courts], fins[1]),
                  ([(n, v or "—") for n, v, _raison in courts], fins[1]),
                  ([(n, v.partition(" ± ")[0] or "—") for n, v, _raison in courts], fins[2])]
        def place(mots, fin) -> int:
            return sum(fm.horizontalAdvance(n + " ") + fm_gras.horizontalAdvance(v) + ECART for n, v in mots) + fm.horizontalAdvance(fin)

        for mots, fin in essais:
            if place(mots, fin) <= largeur:
                return mots, fin
        # Trop étroit pour toutes : la mesure demandée (la dernière, après celles de base) reste, les autres s'en vont.
        demandee, fin = len(self._releves) > len(BANDEAU), f"{fin} …".strip()
        while len(mots) > 1 and place(mots, fin) > largeur:
            mots.pop(-2 if demandee else -1)
        return mots, fin

    def paintEvent(self, _evenement):  # noqa: N802 — Qt
        p = QPainter(self)
        texte = self.palette().color(QPalette.ColorRole.Text)
        discret = QColor(texte)
        discret.setAlpha(180)
        p.fillRect(self.rect(), self.palette().color(QPalette.ColorRole.Base))
        cadre = QRectF(self.rect()).adjusted(8, 0, -8, 0)
        milieu = int(Qt.AlignmentFlag.AlignVCenter)
        gras = QFont(self.font())
        gras.setBold(True)
        fm, fm_gras = QFontMetrics(self.font()), QFontMetrics(gras)
        if self._vide or not self._releves:
            p.setPen(discret)
            p.drawText(cadre, milieu, fm.elidedText(self._vide, Qt.TextElideMode.ElideRight, int(cadre.width())))
            p.end()
            return
        if self._place_du_numero():
            numero, couleur = self.coupe
            pastille = QRectF(cadre.left(), 3, self.height() - 6, self.height() - 6)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(couleur) if couleur else texte)
            p.drawRoundedRect(pastille, 3, 3)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setFont(gras)
            p.setPen(QColor(255, 255, 255) if couleur else self.palette().color(QPalette.ColorRole.Base))
            p.drawText(pastille, int(Qt.AlignmentFlag.AlignCenter), numero)
            cadre.setLeft(cadre.left() + self._place_du_numero())
        mots, fin = self.morceaux(int(cadre.width()))
        x = cadre.left()
        for nom, valeur in mots:
            p.setFont(self.font())
            p.setPen(discret)
            large = fm.horizontalAdvance(nom + " ")
            p.drawText(QRectF(x, 0, large, self.height()), milieu, nom)
            x += large
            p.setFont(gras)
            p.setPen(texte)
            place = max(cadre.right() - x, 0)
            p.drawText(QRectF(x, 0, place, self.height()), milieu, fm_gras.elidedText(valeur, Qt.TextElideMode.ElideRight, int(place)))
            x += fm_gras.horizontalAdvance(valeur) + ECART
        if fin:
            p.setFont(self.font())
            p.setPen(texte if self._alerte else discret)
            p.drawText(cadre, milieu | int(Qt.AlignmentFlag.AlignRight), fin)
        p.end()
