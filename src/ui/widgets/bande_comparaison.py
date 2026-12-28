"""La barre des coupes comparées, sous le dessin du panneau « Coupe » (2026-12-22).

Une puce par coupe (son trait, son numéro, son nom) : un clic la masque ou la montre, sa croix la retire. À
droite, l'alignement, la vue, le tableau des mesures. La barre suit la palette de QGIS, comme le panneau.
"""
from __future__ import annotations

from qgis.PyQt.QtCore import QPointF, QRectF, QSize, Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor, QFont, QFontMetrics, QPainter, QPalette, QPen
from qgis.PyQt.QtWidgets import QComboBox, QHBoxLayout, QSizePolicy, QToolButton, QWidget

from ...app.services import comparaison as cmp_

LARGEUR_CROIX = 18


def trait_de_coupe(style: int, epaisseur: float = 2.4) -> QPen:
    """Le trait d'une coupe comparée, le même sur la courbe, la puce et la légende."""
    return QPen(QColor(cmp_.COULEURS[style]), epaisseur)


class Puce(QWidget):
    bascule = pyqtSignal()
    retiree = pyqtSignal()

    def __init__(self, coupe: cmp_.Coupe, courante: bool, a_l_etroit: str, parent=None):
        super().__init__(parent)
        self.a_l_etroit = a_l_etroit
        self._coupe, self._courante, self._sur_croix = coupe, courante, False
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        mesure = cmp_.mesures([coupe])[0]
        self.setToolTip(coupe.libelle + (f"\nhauteur max {mesure[4]:+.2f} m".replace(".", ",") if mesure[4] is not None else "")
                        + ("\nC'est la coupe affichée." if courante else "")
                        + f"\nClic : la {'masquer' if coupe.visible else 'montrer'}. ✕ : la retirer de la comparaison.")

    def sizeHint(self):  # noqa: N802 — Qt
        fm = QFontMetrics(self.font())
        return QSize(min(38 + fm.horizontalAdvance(self._coupe.libelle) + 12 + LARGEUR_CROIX, 210), fm.height() + 8)

    def paintEvent(self, _evenement):  # noqa: N802 — Qt
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        texte = QColor(self.palette().color(QPalette.ColorRole.Text))
        cadre = QColor(texte)
        cadre.setAlpha(70)
        if not self._coupe.visible:
            texte.setAlpha(120)
        p.setPen(QPen(cadre, 1))
        p.setBrush(self.palette().color(QPalette.ColorRole.Base) if self._coupe.visible else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 3, 3)
        y = self.height() / 2
        replie = self.width() < 80                  # barre pleine sur un panneau étroit : le trait et le numéro seuls
        police = QFont(self.font())
        police.setBold(self._courante)              # la coupe affichée : en gras
        police.setStrikeOut(not self._coupe.visible)
        fm = QFontMetrics(police)
        entier = fm.horizontalAdvance(self._coupe.libelle) <= self.width() - 38 - LARGEUR_CROIX
        gauche = 38 if entier else 18               # à l'étroit, l'échantillon de trait raccourcit et le nom de la couche tombe
        if self._coupe.visible:
            p.setPen(trait_de_coupe(self._coupe.style))
            p.drawLine(QPointF(7 if entier else 4, y), QPointF(31 if entier else 15, y))
        p.setFont(police)
        p.setPen(texte)
        place = max(self.width() - gauche - LARGEUR_CROIX, 10)
        libelle = self._coupe.libelle if entier else self.a_l_etroit
        nom = str(self._coupe.numero) if replie else fm.elidedText(libelle, Qt.TextElideMode.ElideRight, place)
        p.drawText(QRectF(gauche, 0, place, self.height()), int(Qt.AlignmentFlag.AlignVCenter), nom)
        police.setStrikeOut(False)
        police.setBold(self._sur_croix)
        p.setFont(police)
        p.drawText(QRectF(self.width() - LARGEUR_CROIX, 0, LARGEUR_CROIX - 2, self.height()), int(Qt.AlignmentFlag.AlignCenter), "✕")
        p.end()

    def mouseMoveEvent(self, evenement):  # noqa: N802 — Qt
        dessus = evenement.pos().x() >= self.width() - LARGEUR_CROIX
        if dessus != self._sur_croix:
            self._sur_croix = dessus
            self.update()

    def leaveEvent(self, _evenement):  # noqa: N802 — Qt
        self._sur_croix = False
        self.update()

    def mouseReleaseEvent(self, evenement):  # noqa: N802 — Qt
        if evenement.button() == Qt.MouseButton.LeftButton and self.rect().contains(evenement.pos()):
            (self.retiree if evenement.pos().x() >= self.width() - LARGEUR_CROIX else self.bascule).emit()


class _RangeeDePuces(QWidget):
    """Les puces côte à côte : les noms courts en entier, les longs se partagent le reste. Une disposition de Qt
    retranchait la même largeur à toutes, et « Trait 1 » devenait « … »."""
    MINIMUM, ECART = 40, 4

    def __init__(self, parent=None):
        super().__init__(parent)
        self.puces: list = []
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def poser(self, puces: list) -> None:
        for ancienne in self.puces:
            ancienne.hide()
            ancienne.setParent(None)
            ancienne.deleteLater()
        self.puces = puces
        for puce in puces:
            puce.setParent(self)
            puce.show()
        self.setMinimumWidth(len(puces) * (self.MINIMUM + self.ECART))
        self.setFixedHeight(max((puce.sizeHint().height() for puce in puces), default=0))
        self._ranger()

    def _ranger(self) -> None:
        x = 0
        voulues = [puce.sizeHint().width() for puce in self.puces]
        for puce, large in zip(self.puces, cmp_.largeurs(voulues, self.width() - self.ECART * len(voulues), self.MINIMUM)):
            puce.setGeometry(x, 0, large, self.height())
            x += large + self.ECART

    def resizeEvent(self, evenement):  # noqa: N802 — Qt
        super().resizeEvent(evenement)
        self._ranger()


class BandeComparaison(QWidget):
    """``coupes`` : la liste que tient le panneau ; la barre la montre et dit les gestes, elle ne la change pas."""
    bascule = pyqtSignal(int)                       # le style (donc le numéro) de la coupe
    retiree = pyqtSignal(int)
    videe = pyqtSignal()
    cale = pyqtSignal(str)
    vue = pyqtSignal(str)
    tableau = pyqtSignal()
    sur_la_carte = pyqtSignal(bool)                 # prendre l'outil qui choisit les objets, ou le rendre

    def __init__(self, parent=None):
        super().__init__(parent)
        ligne = QHBoxLayout(self)
        ligne.setContentsMargins(0, 0, 0, 0)
        ligne.setSpacing(4)
        self._puces, self._montre = _RangeeDePuces(), None
        ligne.addWidget(self._puces, 1)
        self.bouton_carte = QToolButton()           # juste après les puces : ajouter d'autres coupes
        self.bouton_carte.setText(cmp_.BOUTON_CARTE)
        self.bouton_carte.setToolTip(cmp_.AIDE_BOUTON_CARTE)
        self.bouton_carte.setCheckable(True)
        self.bouton_carte.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.bouton_carte.clicked.connect(self.sur_la_carte)
        ligne.addWidget(self.bouton_carte)
        self._cale, self._vue = QComboBox(), QComboBox()
        for liste, choix, aide, signal in ((self._cale, cmp_.CALES, cmp_.AIDE_CALE, self.cale), (self._vue, cmp_.VUES, cmp_.AIDE_VUE, self.vue)):
            for valeur, libelle in choix:
                liste.addItem(libelle, valeur)
            liste.setToolTip(aide)
            liste.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            liste.setMinimumContentsLength(13)
            liste.setMinimumWidth(100)              # panneau étroit : la liste cède, son texte se lit déroulée
            liste.activated.connect(lambda i, li=liste, s=signal: s.emit(li.itemData(i)))
            ligne.addWidget(liste)
        for libelle, aide, signal in (("Tableau", "Les mesures de toutes les coupes comparées, à lire ou à copier", self.tableau),
                                      ("Tout retirer", "Vide la comparaison", self.videe)):
            bouton = QToolButton()
            bouton.setText(libelle)
            bouton.setToolTip(aide)
            bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            bouton.clicked.connect(lambda _c=False, s=signal: s.emit())
            ligne.addWidget(bouton)

    def montrer(self, coupes, courante, cale: str, vue: str) -> None:
        """Refait les puces ; ``courante`` : le style de la coupe affichée si elle est comparée, sinon ``None``."""
        montre = [(c.libelle, c.visible, c.style == courante, id(c.profil)) for c in coupes]
        if montre != self._montre:                  # rien n'a changé pour les puces : elles restent, sans clignoter
            self._montre, puces = montre, []
            for c, a_l_etroit in zip(coupes, cmp_.noms_a_l_etroit(coupes)):
                puce = Puce(c, c.style == courante, a_l_etroit)
                puce.bascule.connect(lambda s=c.style: self.bascule.emit(s))
                puce.retiree.connect(lambda s=c.style: self.retiree.emit(s))
                puces.append(puce)
            self._puces.poser(puces)
        self._cale.setCurrentIndex(self._cale.findData(cale))
        self._vue.setCurrentIndex(self._vue.findData(vue))
        self.setVisible(bool(coupes))
