"""La planche d'une structure, en PDF (2026-12-19) : un extrait de carte, ses coupes, ses mesures et le verdict.

Une page A4 par structure. Le panneau « Coupe » fournit le contenu (:class:`Page`) ; ce module ne fait que
mettre en page. Importé au runtime seulement.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import List, Optional, Sequence, Tuple

from qgis.PyQt.QtCore import QMarginsF, QRectF, Qt
from qgis.PyQt.QtGui import QColor, QFont, QFontMetricsF, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen

RESOLUTION = 150            # points par pouce de la page : les images y gardent leur netteté
MARGE_MM = 15.0
CARTE_MM = 80.0
GRIS = QColor(140, 140, 140)


@dataclass
class Page:
    titre: str
    lignes: List[str] = field(default_factory=list)
    carte: Optional[object] = None                          # ``QImage`` de l'extrait de carte
    coupes: List[Tuple[str, object]] = field(default_factory=list)    # (nom de la coupe, ``QPixmap``)
    legende: List[Tuple[str, str, str]] = field(default_factory=list)   # (couleur, numéro, nom) des coupes comparées
    tableau: Optional[Tuple[List[str], List[List[str]]]] = None         # (en-têtes, lignes), dans l'ordre de la légende
    grisees: Sequence[Tuple[int, int]] = ()                 # (ligne, colonne) des cases écrites en gris
    note: str = ""                                          # sous le tableau


def _mm(v: float) -> float:
    return v / 25.4 * RESOLUTION


def _tableau(p: QPainter, appareil, page: Page, x: float, y: float, large: float, police: QFont, encre, discret) -> float:
    """Le tableau des mesures à la largeur de la page ; rend sa hauteur. Chaque ligne porte la couleur de sa coupe."""
    entetes, lignes = page.tableau
    grasse = QFont(police)
    grasse.setBold(True)
    fm = QFontMetricsF(police, appareil)
    voulues = [max([fm.horizontalAdvance(ligne[j]) for ligne in lignes]
                   + [max(QFontMetricsF(grasse, appareil).horizontalAdvance(mot) for mot in entetes[j].split())]) + _mm(2)
               for j in range(len(entetes))]
    facteur = large / sum(voulues)
    largeurs = [v * facteur for v in voulues]
    au_centre = int(Qt.AlignmentFlag.AlignCenter) | int(Qt.TextFlag.TextWordWrap)
    p.setFont(grasse)
    haut_entete = max(p.boundingRect(QRectF(0, 0, w, _mm(40)), au_centre, e).height() for w, e in zip(largeurs, entetes)) + _mm(1)
    pas, y0 = fm.lineSpacing() + _mm(1), y
    for rang, ligne in enumerate([entetes, *lignes]):
        haut, x_case = haut_entete if rang == 0 else pas, x
        for j, texte in enumerate(ligne):
            p.setFont(grasse if rang == 0 or j == 0 else police)
            p.setPen(QColor(page.legende[rang - 1][0]) if rang and j == 0 else GRIS if (rang - 1, j) in page.grisees else encre)
            p.drawText(QRectF(x_case, y, largeurs[j], haut), au_centre, texte or "—")
            x_case += largeurs[j]
        y += haut
        p.setPen(QPen(discret, 1))
        p.drawLine(int(x), int(y), int(x + large), int(y))
    if page.note:
        p.setFont(police)
        p.setPen(discret)
        p.drawText(QRectF(x, y + _mm(1), large, pas), int(Qt.AlignmentFlag.AlignLeft), page.note)
        y += pas + _mm(1)
    return y - y0


def ecrire(chemin: str, pages: Sequence[Page], police: QFont, pied: str = "") -> bool:
    """Écrit les ``pages`` dans le PDF ``chemin`` ; ``False`` si le fichier ne peut pas être ouvert."""
    appareil = QPdfWriter(chemin)
    appareil.setResolution(RESOLUTION)
    appareil.setTitle(pages[0].titre if pages else "Planche")
    appareil.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                                       QMarginsF(0, 0, 0, 0)))
    p = QPainter()
    if not p.begin(appareil):
        return False
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    largeur, hauteur = _mm(210.0), _mm(297.0)
    marge = _mm(MARGE_MM)
    encre, discret = QColor(20, 20, 20), QColor(90, 90, 90)
    normale = QFont(police)
    normale.setPointSizeF(10.0)
    grasse = QFont(normale)
    grasse.setBold(True)
    grasse.setPointSizeF(14.0)
    petite = QFont(normale)
    petite.setPointSizeF(8.0)
    for n, page in enumerate(pages):
        if n:
            appareil.newPage()
        y = marge
        p.setPen(encre)
        p.setFont(grasse)
        haut_titre = QFontMetricsF(grasse, appareil).height()
        p.drawText(QRectF(marge, y, largeur - 2 * marge, haut_titre * 2),
                   int(Qt.AlignmentFlag.AlignLeft) | int(Qt.TextFlag.TextWordWrap), page.titre)
        y += haut_titre * 1.5
        p.setPen(QPen(discret, 1))
        p.drawLine(int(marge), int(y), int(largeur - marge), int(y))
        y += _mm(4)
        # L'extrait de carte à gauche, les mesures à droite.
        cote = _mm(CARTE_MM)
        x_texte = marge
        if page.carte is not None:
            p.drawImage(QRectF(marge, y, cote, cote), page.carte)
            p.setPen(QPen(discret, 1))
            p.drawRect(QRectF(marge, y, cote, cote))
            x_texte = marge + cote + _mm(6)
        p.setFont(normale)
        p.setPen(encre)
        interligne = QFontMetricsF(normale, appareil).lineSpacing()
        y_texte = y
        for couleur, numero, nom in page.legende:
            p.setPen(QPen(QColor(couleur), _mm(0.7)))
            p.drawLine(int(x_texte), int(y_texte + interligne / 2), int(x_texte + _mm(7)), int(y_texte + interligne / 2))
            p.setPen(encre)
            cadre = QRectF(x_texte + _mm(9), y_texte, largeur - marge - x_texte - _mm(9), interligne * 3)
            drapeaux = int(Qt.AlignmentFlag.AlignLeft) | int(Qt.TextFlag.TextWordWrap)
            y_texte += p.boundingRect(cadre, drapeaux, f"{numero} · {nom}").height() + interligne * 0.35
            p.drawText(cadre, drapeaux, f"{numero} · {nom}")
        for ligne in page.lignes[1:]:
            cadre = QRectF(x_texte, y_texte, largeur - marge - x_texte, interligne * 4)
            pris = p.boundingRect(cadre, int(Qt.AlignmentFlag.AlignLeft) | int(Qt.TextFlag.TextWordWrap), ligne)
            p.drawText(cadre, int(Qt.AlignmentFlag.AlignLeft) | int(Qt.TextFlag.TextWordWrap), ligne)
            y_texte += pris.height() + interligne * 0.35
        y = max(y + (cote if page.carte is not None else 0), y_texte) + _mm(6)
        if page.tableau is not None:
            y += _tableau(p, appareil, page, marge, y, largeur - 2 * marge, petite, encre, discret) + _mm(5)
        # Les coupes, l'une sous l'autre, à la largeur de la page.
        reste = hauteur - marge - _mm(8) - y
        if page.coupes:
            part = reste / len(page.coupes)
            for nom, image in page.coupes:
                p.setFont(normale)
                p.setPen(encre)
                cadre = QRectF(marge, y, largeur - 2 * marge, interligne * 4)      # le nom et ses mesures : deux lignes au besoin
                drapeaux = int(Qt.AlignmentFlag.AlignLeft) | int(Qt.TextFlag.TextWordWrap)
                haut_nom = p.boundingRect(cadre, drapeaux, nom).height()
                p.drawText(cadre, drapeaux, nom)
                y_image = y + haut_nom + interligne * 0.2
                dispo_l, dispo_h = largeur - 2 * marge, part - (y_image - y) - _mm(3)
                dessin = image.toImage() if hasattr(image, "toImage") else image    # les pixels réels, sans la densité d'écran
                echelle = min(dispo_l / max(dessin.width(), 1), dispo_h / max(dessin.height(), 1))
                p.drawImage(QRectF(marge, y_image, dessin.width() * echelle, dessin.height() * echelle), dessin)
                y += part
        p.setFont(petite)
        p.setPen(discret)
        p.drawText(QRectF(marge, hauteur - marge, largeur - 2 * marge, _mm(6)), int(Qt.AlignmentFlag.AlignLeft),
                   " · ".join(m for m in (pied, date.today().strftime("%d/%m/%Y"), f"{n + 1} / {len(pages)}") if m))
    return p.end()
