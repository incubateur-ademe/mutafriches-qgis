"""Composants réutilisables du panneau."""

from collections.abc import Callable
from pathlib import Path

from qgis.PyQt.QtCore import QEvent, QMimeData, QObject, QPoint, QRect, QSize, Qt, pyqtSignal
from qgis.PyQt.QtGui import QCursor, QDropEvent, QMouseEvent, QResizeEvent
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from . import style


def texte(contenu: str, nom: str = "", selectionnable: bool = False) -> QLabel:
    label = QLabel(contenu)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    if nom:
        label.setObjectName(nom)
    if selectionnable:
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


def fichier_local(donnees: QMimeData | None) -> str:
    """Premier fichier local d'un glisser-déposer ; rien pour un dossier, un texte ou une couche de QGIS."""
    if donnees is None or not donnees.hasUrls():
        return ""
    for adresse in donnees.urls():
        chemin = adresse.toLocalFile()
        if chemin and Path(chemin).is_file():
            return chemin
    return ""


class DepotDeFichier(QObject):
    """Rend une zone sensible au dépôt d'un fichier, n'importe où sur elle et ses enfants.

    Filtre d'événements plutôt que sous-classe : la feuille de style ne peint le fond que d'un QWidget nu.
    """

    fichier_depose = pyqtSignal(str)

    def __init__(self, zone: QWidget, ouverte: Callable[[], bool]) -> None:
        super().__init__(zone)
        self._ouverte = ouverte
        zone.setAcceptDrops(True)
        zone.installEventFilter(self)

    def eventFilter(self, objet: QObject | None, evenement: QEvent | None) -> bool:
        if not isinstance(evenement, QDropEvent):
            return False
        if evenement.type() not in (QEvent.Type.DragEnter, QEvent.Type.Drop):
            return False
        chemin = fichier_local(evenement.mimeData())
        # Laissé de côté, l'événement remonte à la fenêtre de QGIS, qui garde son comportement habituel
        if not chemin or not self._ouverte():
            return False
        evenement.acceptProposedAction()
        if evenement.type() == QEvent.Type.Drop:
            self.fichier_depose.emit(chemin)
        return True


class _LibelleDeCase(QLabel):
    """Libellé qui coche sa case au clic, comme le texte d'une QCheckBox."""

    def __init__(self, contenu: str, case: QCheckBox) -> None:
        super().__init__(contenu)
        self.case = case
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setBuddy(case)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, evenement: QMouseEvent) -> None:
        if evenement.button() == Qt.MouseButton.LeftButton and self.case.isEnabled():
            self.case.toggle()


class CaseACocher(QWidget):
    """Case à libellé long : QCheckBox ne passe pas à la ligne, le panneau en deviendrait trop large."""

    def __init__(self, libelle: str, aide: str = "") -> None:
        super().__init__()
        self.case = QCheckBox()
        self.case.setAccessibleName(libelle)
        if aide:
            self.case.setAccessibleDescription(aide)
        ligne = QHBoxLayout(self)
        ligne.setContentsMargins(0, 0, 0, 0)
        ligne.setSpacing(8)
        ligne.addWidget(self.case, 0, Qt.AlignmentFlag.AlignTop)
        # Sans cela, un formulaire (page d'options) étire la ligne et décale le libellé sous la case
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        colonne = QVBoxLayout()
        colonne.setSpacing(2)
        colonne.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.libelle = _LibelleDeCase(libelle, self.case)
        colonne.addWidget(self.libelle)
        if aide:
            colonne.addWidget(texte(aide, "mfAide"))
        ligne.addLayout(colonne, 1)

    def sizeHint(self) -> QSize:
        # Hauteur du libellé replié à la largeur réelle : plafonnée à celle d'un panneau large, elle le rognerait
        taille = super().sizeHint()
        hauteur = self.heightForWidth(self.width())
        return QSize(taille.width(), hauteur) if hauteur > 0 else taille

    def resizeEvent(self, evenement: QResizeEvent) -> None:
        super().resizeEvent(evenement)
        if evenement.size().width() != evenement.oldSize().width():
            self.updateGeometry()


def texte_riche(html: str, nom: str = "") -> QLabel:
    """Texte portant des liens, ouverts dans le navigateur. Réservé aux contenus de l'extension."""
    label = QLabel(html)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setOpenExternalLinks(True)
    label.setTextInteractionFlags(
        Qt.TextInteractionFlag.LinksAccessibleByMouse | Qt.TextInteractionFlag.LinksAccessibleByKeyboard
    )
    if nom:
        label.setObjectName(nom)
    return label


def lien(libelle: str, adresse: str) -> str:
    return f'<a href="{adresse}" style="color: {style.BLEU_FRANCE};">{libelle}</a>'


def bouton(libelle: str, variante: str = "primaire", action: Callable[[], None] | None = None) -> QPushButton:
    noms = {"primaire": "mfPrimaire", "secondaire": "mfSecondaire", "lien": "mfLien"}
    b = QPushButton(libelle)
    b.setObjectName(noms[variante])
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if variante != "lien":
        b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    if action is not None:
        b.clicked.connect(action)
    return b


def separateur() -> QFrame:
    ligne = QFrame()
    ligne.setObjectName("mfSeparateur")
    return ligne


def vider(layout: QLayout) -> None:
    while layout.count():
        element = layout.takeAt(0)
        widget = element.widget()
        if widget is not None:
            # Masqué tout de suite : la destruction différée laisserait des restes à l'écran
            widget.hide()
            widget.deleteLater()
        elif element.layout() is not None:
            vider(element.layout())
            element.layout().deleteLater()


class Encadre(QFrame):
    """Alerte à bordure gauche colorée (info, succès, avertissement, erreur)."""

    def __init__(self, niveau: str = "info", titre: str = "", contenu: str = "") -> None:
        super().__init__()
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(12, 8, 10, 8)
        self.layout_.setSpacing(4)
        self.titre = texte(titre)
        self.titre.setStyleSheet("font-weight: bold;")
        self.contenu = texte(contenu)
        self.layout_.addWidget(self.titre)
        self.layout_.addWidget(self.contenu)
        self.definir(niveau, titre, contenu)

    def definir(self, niveau: str, titre: str, contenu: str = "") -> None:
        couleur, fond = style.NIVEAUX[niveau]
        self.setStyleSheet(f"Encadre {{ background: {fond}; border: none; border-left: 4px solid {couleur}; }}")
        self.titre.setText(titre)
        self.titre.setStyleSheet(f"font-weight: bold; color: {couleur};")
        self.titre.setVisible(bool(titre))
        self.contenu.setText(contenu)
        self.contenu.setVisible(bool(contenu))
        self.setAccessibleName(f"{titre} {contenu}".strip())


class Stepper(QWidget):
    """Indicateur d'étapes du formulaire, comme sur l'application web."""

    def __init__(self, total: int = 3) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.numero = texte("", "mfAide")
        self.titre = texte("", "mfH2")
        layout.addWidget(self.numero)
        layout.addWidget(self.titre)
        barre = QHBoxLayout()
        barre.setSpacing(4)
        self.segments: list[QFrame] = []
        for _ in range(total):
            segment = QFrame()
            segment.setFixedHeight(6)
            self.segments.append(segment)
            barre.addWidget(segment)
        layout.addLayout(barre)
        self.suivante = texte("", "mfAide")
        layout.addWidget(self.suivante)

    def definir(self, courante: int, titre: str, suivante: str) -> None:
        self.numero.setText(f"Étape {courante} sur {len(self.segments)}")
        self.titre.setText(titre)
        self.suivante.setText(f"Étape suivante : {suivante}")
        for i, segment in enumerate(self.segments):
            couleur = style.BLEU_FRANCE if i < courante else "#dddddd"
            segment.setStyleSheet(f"background: {couleur}; border: none;")
        self.setAccessibleName(f"Étape {courante} sur {len(self.segments)} : {titre}")


class FlowLayout(QLayout):
    """Disposition en flux : les éléments passent à la ligne (badges, étiquettes)."""

    def __init__(self, parent: QWidget | None = None, espacement: int = 6) -> None:
        super().__init__(parent)
        self._elements: list[QLayoutItem] = []
        self._espacement = espacement
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, element: QLayoutItem) -> None:
        self._elements.append(element)

    def count(self) -> int:
        return len(self._elements)

    def itemAt(self, index: int) -> QLayoutItem | None:
        return self._elements[index] if 0 <= index < len(self._elements) else None

    def takeAt(self, index: int) -> QLayoutItem | None:
        return self._elements.pop(index) if 0 <= index < len(self._elements) else None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, largeur: int) -> int:
        return self._placer(QRect(0, 0, largeur, 0), simuler=True)

    def setGeometry(self, zone: QRect) -> None:
        super().setGeometry(zone)
        self._placer(zone, simuler=False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        taille = QSize()
        for element in self._elements:
            taille = taille.expandedTo(element.minimumSize())
        return taille

    def _placer(self, zone: QRect, simuler: bool) -> int:
        x, y, hauteur_ligne = zone.x(), zone.y(), 0
        for element in self._elements:
            taille = element.sizeHint()
            if x + taille.width() > zone.right() + 1 and hauteur_ligne > 0:
                x = zone.x()
                y += hauteur_ligne + self._espacement
                hauteur_ligne = 0
            if not simuler:
                element.setGeometry(QRect(QPoint(x, y), taille))
            x += taille.width() + self._espacement
            hauteur_ligne = max(hauteur_ligne, taille.height())
        return y + hauteur_ligne - zone.y()


def badge(contenu: str, nature: str = "enrichi", majuscules: bool = False) -> QLabel:
    couleur, fond = style.BADGES[nature]
    etiquette = QLabel(contenu.upper() if majuscules else contenu)
    etiquette.setWordWrap(False)
    etiquette.setStyleSheet(
        f"background: {fond}; color: {couleur}; border-radius: 4px; padding: 2px 6px;"
        f" font-size: 12px; font-weight: bold;"
    )
    return etiquette


def badges(valeurs: list[str], nature: str = "enrichi") -> QWidget:
    conteneur = QWidget()
    flux = FlowLayout(conteneur)
    for valeur in valeurs:
        flux.addWidget(badge(valeur, nature))
    return conteneur


# Libellé et action d'un lien proposé dans une infobulle
ActionAide = tuple[str, Callable[[], None]]
LARGEUR_BULLE = 280


class BoutonAide(QToolButton):
    """Bouton « ? » : infobulle au survol et au clic, comme les infobulles DSFR du web."""

    def __init__(self, aide: str, nom_accessible: str = "", action: ActionAide | None = None) -> None:
        super().__init__()
        self.setObjectName("mfAide")
        self.setText("?")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"<p style='max-width: 320px'>{aide}</p>")
        self.setAccessibleName(f"Infobulle {nom_accessible}".strip())
        self.setAccessibleDescription(aide)
        self._aide = aide
        self._action = action
        self.bulle: QFrame | None = None
        if action is None:
            self.clicked.connect(lambda: QToolTip.showText(QCursor.pos(), self.toolTip(), self))
        else:
            # Une infobulle Qt disparaît dès que le curseur la quitte : un lien n'y serait pas cliquable
            self.clicked.connect(self._ouvrir_bulle)

    def _ouvrir_bulle(self) -> None:
        if self._action is None:
            return
        libelle, action = self._action
        bulle = QFrame(self, Qt.WindowType.Popup)
        bulle.setObjectName("mfBulle")
        bulle.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        bulle.setFixedWidth(LARGEUR_BULLE)
        layout = QVBoxLayout(bulle)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)
        contenu = texte(self._aide)
        # Hors de toute mise en page parente, un texte replié ne réserve pas seul sa hauteur
        largeur = LARGEUR_BULLE - 24
        contenu.setFixedWidth(largeur)
        contenu.setMinimumHeight(contenu.heightForWidth(largeur))
        layout.addWidget(contenu)

        def suivre() -> None:
            bulle.close()
            action()

        layout.addWidget(bouton(libelle, "lien", suivre), 0, Qt.AlignmentFlag.AlignLeft)
        # Sous le « ? », sans dépasser le bord droit de la fenêtre qui porte le panneau
        position = self.mapToGlobal(QPoint(0, self.height() + 4))
        fenetre = self.window()
        gauche = fenetre.mapToGlobal(QPoint(0, 0)).x()
        droite = gauche + fenetre.width()
        position.setX(max(gauche + 8, min(position.x(), droite - LARGEUR_BULLE - 8)))
        bulle.move(position)
        bulle.show()
        self.bulle = bulle


def entete_champ(
    libelle: str, aide: str = "", gras: bool = True, action: ActionAide | None = None, aide_accolee: bool = False
) -> QWidget:
    ligne = QWidget()
    layout = QHBoxLayout(ligne)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(6)
    etiquette = texte(libelle)
    if gras:
        etiquette.setStyleSheet("font-weight: bold;")
    if aide_accolee:
        # Le « ? » suit le libellé au lieu d'être repoussé au bord droit
        etiquette.setWordWrap(False)
        layout.addWidget(etiquette, 0)
    else:
        layout.addWidget(etiquette, 1)
    if aide:
        layout.addWidget(BoutonAide(aide, libelle, action), 0, Qt.AlignmentFlag.AlignTop)
    if aide_accolee:
        layout.addStretch(1)
    return ligne
