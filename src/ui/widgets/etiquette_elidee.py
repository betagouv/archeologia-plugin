"""Une étiquette élidée à la largeur disponible, texte entier en infobulle.

Sortie d'``entity_row.py`` le 2026-12-16 pour servir aussi au panneau « Coupe des détections », qui vit dans
la fenêtre de QGIS et n'a pas à importer les widgets de l'assistant. Qt5/Qt6 : énumérés scopés.
"""
from __future__ import annotations

from qgis.PyQt.QtCore import QSize, Qt
from qgis.PyQt.QtWidgets import QLabel, QSizePolicy


class EtiquetteElidee(QLabel):
    """QLabel élidé à droite à la largeur disponible, texte complet en infobulle.

    Un QLabel ordinaire fait de la largeur de son texte une largeur minimale :
    onze descriptions non élidées imposeraient la leur à la page, qui défilerait
    de côté. Ici la taille conseillée est fixe, le texte s'adapte au cadre.
    """

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._texte = ""
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.set_texte(text)

    def set_texte(self, text: str) -> None:
        self._texte = text or ""
        self.setToolTip(self._texte)
        self._refaire()

    def _refaire(self) -> None:
        self.setText(self.fontMetrics().elidedText(
            self._texte, Qt.TextElideMode.ElideRight, max(0, self.width() - 2)
        ))

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (signature Qt)
        return QSize(40, super().minimumSizeHint().height())

    def sizeHint(self) -> QSize:  # noqa: N802 (signature Qt)
        return QSize(160, super().sizeHint().height())

    def resizeEvent(self, event):  # noqa: N802 (signature Qt)
        super().resizeEvent(event)
        self._refaire()

    def texte(self) -> str:
        """Le texte entier, celui de l'infobulle (``text()`` rend le texte élidé)."""
        return self._texte
