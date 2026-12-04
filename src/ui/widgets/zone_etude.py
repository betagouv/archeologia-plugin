"""Widgets du bloc « Votre zone d'étude » de l'étape 1 (refonte du 2026-12-04).

- :class:`CarteChoix` : une des trois façons de désigner la zone (point de départ IGN), choix exclusif ;
- :class:`ApercuZone` : ce qui est retenu, dessiné (un carré par dalle ou par fichier) et dit en une phrase ;
- :class:`ListeAttendu` : « Ce que le plugin attend », qui se coche à la lecture des fichiers.

Ils ne décident de rien : tout leur contenu vient d'un ``Apercu`` de ``app.services.zone_etude``.
"""
from __future__ import annotations

from qgis.PyQt.QtCore import QRectF, Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor, QPainter, QPen
from qgis.PyQt.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from .entity_row import _Elide


def _repolir(*widgets) -> None:
    for w in widgets:
        w.style().unpolish(w)
        w.style().polish(w)


class CarteChoix(QFrame):
    """Carte cliquable à puce de bouton radio : titre, étiquette facultative (« LE PLUS SIMPLE »), une ligne
    d'explication. Se choisit à la souris, ou au clavier (Tab, puis Espace ou Entrée), comme la frise."""

    clicked = pyqtSignal()

    def __init__(self, titre: str, sous: str, etiquette: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("ChoixCarte")
        self.setProperty("on", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._titre_texte = titre
        ligne = QHBoxLayout(self)
        ligne.setContentsMargins(10, 6, 10, 6)
        ligne.setSpacing(8)
        self._puce = QLabel("○")
        self._puce.setObjectName("ChoixPuce")
        textes = QVBoxLayout()
        textes.setSpacing(1)
        haut = QHBoxLayout()
        haut.setSpacing(8)
        self._titre = QLabel(titre)
        self._titre.setObjectName("ChoixTitre")
        haut.addWidget(self._titre)
        if etiquette:
            tag = QLabel(etiquette)
            tag.setObjectName("ChoixTag")
            haut.addWidget(tag)
        haut.addStretch(1)
        sous_label = _Elide(sous)
        sous_label.setObjectName("ChoixSous")
        textes.addLayout(haut)
        textes.addWidget(sous_label)
        ligne.addWidget(self._puce, 0, Qt.AlignmentFlag.AlignVCenter)
        ligne.addLayout(textes, 1)

    def titre(self) -> str:
        return self._titre_texte

    def set_on(self, on: bool) -> None:
        self.setProperty("on", bool(on))
        self._puce.setText("◉" if on else "○")
        _repolir(self, self._puce, self._titre)

    def mousePressEvent(self, event):  # noqa: N802 (signature Qt)
        self.clicked.emit()
        super().mousePressEvent(event)

    def keyPressEvent(self, event):  # noqa: N802 (signature Qt)
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.clicked.emit()
            return
        super().keyPressEvent(event)


class _Dessin(QWidget):
    """Les carrés ``(xmin, ymin, xmax, ymax)`` (mètres) ajustés au cadre, nord en haut, sur un quadrillage
    kilométrique pâle quand il reste lisible."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._carres: tuple = ()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_carres(self, carres) -> None:
        self._carres = tuple(carres)
        self.update()

    def paintEvent(self, _event):  # noqa: N802 (signature Qt)
        if not self._carres:
            return
        x0 = min(c[0] for c in self._carres)
        y0 = min(c[1] for c in self._carres)
        x1 = max(c[2] for c in self._carres)
        y1 = max(c[3] for c in self._carres)
        marge = 4.0
        larg, haut = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
        k = min((self.width() - 2 * marge) / larg, (self.height() - 2 * marge) / haut)
        if k <= 0:
            return
        dx = (self.width() - larg * k) / 2.0
        dy = (self.height() - haut * k) / 2.0

        def rect(c) -> QRectF:
            return QRectF(dx + (c[0] - x0) * k, dy + (y1 - c[3]) * k, (c[2] - c[0]) * k, (c[3] - c[1]) * k)

        p = QPainter(self)
        if k * 1000.0 >= 6.0:   # quadrillage au kilomètre, sur toute la surface du cadre
            p.setPen(QPen(QColor("#e3e3e3"), 1))
            pas = 1000.0 * k
            x = dx - (x0 % 1000.0) * k
            x -= pas * int(x // pas)
            while x < self.width():
                p.drawLine(int(x), 0, int(x), self.height())
                x += pas
            y = dy + (y1 % 1000.0) * k
            y -= pas * int(y // pas)
            while y < self.height():
                p.drawLine(0, int(y), self.width(), int(y))
                y += pas
        fin = min(rect(c).width() for c in self._carres[:50]) < 4.0     # carrés minuscules : aplat sans contour
        p.setPen(Qt.PenStyle.NoPen if fin else QPen(QColor("#2b79c2"), 1))
        p.setBrush(QColor("#2b79c2" if fin else "#d6e6f4"))
        for c in self._carres:
            p.drawRect(rect(c))


class ApercuZone(QFrame):
    """Le cadre de droite : titre, dessin ou message, le fait (« 12 dalles · 12 km² · … ») et d'où il vient,
    avec « Modifier » et « Effacer » quand la page les demande."""

    modifier = pyqtSignal()
    effacer = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Apercu")
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 8, 10, 8)
        v.setSpacing(4)
        self._titre = QLabel("")
        self._titre.setObjectName("ApercuTitre")
        self._dessin = _Dessin()
        self._message = QLabel("")
        self._message.setObjectName("ApercuMessage")
        self._message.setWordWrap(True)
        self._message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._message.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._fait = _Elide("")
        self._fait.setObjectName("ApercuFait")
        bas = QHBoxLayout()
        bas.setSpacing(8)
        self._detail = _Elide("")
        self._detail.setObjectName("ApercuDetail")
        self._modifier = QPushButton("Modifier")
        self._effacer = QPushButton("Effacer")
        for b, signal in ((self._modifier, self.modifier), (self._effacer, self.effacer)):
            b.setObjectName("SeeLink")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(signal)
        bas.addWidget(self._detail, 1)
        bas.addWidget(self._modifier)
        bas.addWidget(self._effacer)
        v.addWidget(self._titre)
        v.addWidget(self._dessin, 1)
        v.addWidget(self._message, 1)
        v.addWidget(self._fait)
        v.addLayout(bas)

    def montrer(self, apercu, liens: bool) -> None:
        dessine = apercu.etat == "ok" and bool(apercu.carres)
        self._titre.setText(apercu.titre.upper())
        self._dessin.set_carres(apercu.carres if dessine else ())
        self._dessin.setVisible(dessine)
        self._message.setVisible(not dessine)
        self._message.setText(apercu.message)
        self._message.setProperty("kind", "error" if apercu.etat == "erreur" else "")
        self._fait.set_texte(apercu.fait)
        self._fait.setVisible(bool(apercu.fait))
        self._detail.set_texte(apercu.detail)
        self._detail.setToolTip(apercu.infobulle)     # le chemin, seulement s'il vient de l'utilisateur
        self._modifier.setVisible(liens)
        self._effacer.setVisible(liens)
        _repolir(self._message)

    def verrouiller(self, oui: bool) -> None:
        """Lecture seule pendant un traitement : l'aperçu se lit, « Modifier » et « Effacer » sont grisés."""
        self._modifier.setEnabled(not oui)
        self._effacer.setEnabled(not oui)

    def textes(self) -> dict:
        """Ce qui est affiché (rendu hors écran, recette automatique)."""
        return {"titre": self._titre.text(), "message": self._message.text() if self._message.isVisibleTo(self) else "",
                "fait": self._fait._texte, "detail": self._detail._texte, "infobulle": self._detail.toolTip(),
                "carres": len(self._dessin._carres), "liens": self._modifier.isVisibleTo(self)}


_PUCES = {"attente": "•", "ok": "✓", "warn": "!", "ko": "✕"}


class ListeAttendu(QWidget):
    """« Ce que le plugin attend » : trois lignes, cochées (ou refusées) une fois les fichiers lus."""

    def __init__(self, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(3)
        tete = QHBoxLayout()
        tete.setSpacing(6)
        titre = QLabel("Ce que le plugin attend")
        titre.setObjectName("AttenduTitre")
        self._verifie = QLabel("· vérifié dans vos fichiers")
        self._verifie.setObjectName("FieldMessage")
        tete.addWidget(titre)
        tete.addWidget(self._verifie)
        tete.addStretch(1)
        v.addLayout(tete)
        self._lignes = []
        for _ in range(3):
            rang = QHBoxLayout()
            rang.setSpacing(6)
            puce = QLabel("•")
            puce.setObjectName("AttenduPuce")
            puce.setFixedWidth(14)
            puce.setAlignment(Qt.AlignmentFlag.AlignCenter)
            texte = _Elide("")
            texte.setObjectName("AttenduTexte")
            rang.addWidget(puce)
            rang.addWidget(texte, 1)
            v.addLayout(rang)
            self._lignes.append((puce, texte))

    def montrer(self, lignes) -> None:
        lus = [ligne for ligne in lignes if ligne.etat != "attente"]
        # « vérifié » n'est dit que si tout a été lu sans refus ; la ligne reste réservée (hauteur constante).
        self._verifie.setText("· vérifié dans vos fichiers" if len(lus) == len(lignes) > 0
                              and all(ligne.etat != "ko" for ligne in lus) else " ")
        for (puce, texte), ligne in zip(self._lignes, lignes):
            puce.setText(_PUCES.get(ligne.etat, "•"))
            texte.set_texte(ligne.texte)
            if ligne.detail:
                texte.setToolTip(ligne.detail)
            for w in (puce, texte):
                w.setProperty("kind", ligne.etat)
            _repolir(puce, texte)

    def textes(self) -> list:
        return [(puce.property("kind"), texte._texte) for puce, texte in self._lignes]
