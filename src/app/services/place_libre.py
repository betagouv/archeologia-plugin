"""Où poser une étiquette sur la coupe sans cacher la courbe (retour de l'utilisateur, 2026-12-23).

Ce qui est déjà dessiné est retenu par colonnes de quelques pixels ; l'étiquette prend sa place naturelle si elle
est libre, sinon la place libre la plus proche. Module pur : ni QGIS, ni Qt.
"""
from __future__ import annotations

import math
from typing import Dict, List, Sequence, Tuple

PAS = 4.0                       # largeur d'une colonne, en pixels
AIR = 3.0                       # l'espace gardé autour d'un trait
PAS_X, PAS_Y = 14.0, 6.0        # la grille des places essayées
PORTEE_X, PORTEE_Y = 16, 40     # et jusqu'où : ± 224 px et ± 240 px


class Occupation:
    """Ce que le dessin occupe déjà."""

    def __init__(self):
        self._colonnes: Dict[int, List[Tuple[float, float]]] = {}

    def _occuper(self, colonne: int, haut: float, bas: float) -> None:
        self._colonnes.setdefault(colonne, []).append((haut, bas))

    def ligne(self, points: Sequence[Tuple[float, float]]) -> None:
        """Une ligne brisée, en pixels."""
        for (xa, ya), (xb, yb) in zip(points, points[1:]):
            if xa > xb:
                xa, ya, xb, yb = xb, yb, xa, ya
            for c in range(math.floor(xa / PAS), math.floor(xb / PAS) + 1):
                if xb == xa:
                    y0, y1 = ya, yb
                else:
                    y0, y1 = (ya + (yb - ya) * (min(max(x, xa), xb) - xa) / (xb - xa) for x in (c * PAS, (c + 1) * PAS))
                self._occuper(c, min(y0, y1), max(y0, y1))

    def cadre(self, x: float, y: float, largeur: float, hauteur: float) -> None:
        """Un rectangle : une étiquette déjà posée."""
        for c in range(math.floor(x / PAS), math.floor((x + largeur) / PAS) + 1):
            self._occuper(c, y, y + hauteur)

    def libre(self, x: float, y: float, largeur: float, hauteur: float) -> bool:
        haut, bas = y - AIR, y + hauteur + AIR
        return not any(h < bas and b > haut for c in range(math.floor(x / PAS), math.floor((x + largeur) / PAS) + 1)
                       for h, b in self._colonnes.get(c, ()))

    def placer(self, largeur: float, hauteur: float, x: float, y: float, zone: Tuple[float, float, float, float]) -> Tuple[float, float]:
        """Le coin haut gauche d'une étiquette de cette taille : ``(x, y)`` si c'est libre, sinon la place libre la
        plus proche dans ``zone`` (gauche, haut, droite, bas) ; aucune : ``(x, y)`` quand même."""
        gauche, haut, droite, bas = zone
        x = max(gauche, min(x, droite - largeur))
        y = max(haut, min(y, bas - hauteur))
        if self.libre(x, y, largeur, hauteur):
            return x, y
        for i, j in _ESSAIS:
            u, v = x + i * PAS_X, y + j * PAS_Y
            if gauche <= u <= droite - largeur and haut <= v <= bas - hauteur and self.libre(u, v, largeur, hauteur):
                return u, v
        return x, y


_ESSAIS = sorted(((i, j) for i in range(-PORTEE_X, PORTEE_X + 1) for j in range(-PORTEE_Y, PORTEE_Y + 1) if i or j),
                 key=lambda e: (math.hypot(e[0] * PAS_X, e[1] * PAS_Y), e[1], abs(e[0]), e[0]))
