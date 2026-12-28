"""Toast — message éphémère affiché en bas-centre d'un widget parent.

Utilisé pour expliquer le verrou MNT (étape 2) au lieu d'un blocage silencieux.
"""
from __future__ import annotations

from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtWidgets import QLabel


class Toast(QLabel):
    def __init__(self, parent, message: str, duration: int = 4000):
        super().__init__(message, parent)
        self.setObjectName("Toast")
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # Largeur de la ligne la plus longue, 380 px au plus : laissé à lui-même, Qt coupe les lignes bien avant.
        self.setWordWrap(False)
        self.ensurePolished()
        largeur = min(380, self.sizeHint().width())
        self.setWordWrap(True)
        self.setMinimumWidth(largeur)
        self.setMaximumWidth(380)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.adjustSize()
        self._reposition()
        self.show()
        self.raise_()
        QTimer.singleShot(duration, self.close)

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        x = (parent.width() - self.width()) // 2
        y = parent.height() - self.height() - 48
        self.move(max(8, x), max(8, y))


def show_toast(parent, message: str, duration: int = 4000) -> Toast:
    # Le message précédent s'efface : au même endroit, deux gestes rapprochés se recouvriraient.
    for ancien in parent.findChildren(Toast, options=Qt.FindChildOption.FindDirectChildrenOnly):
        ancien.close()
    return Toast(parent, message, duration)
