"""Point d'entrée QGIS : bouton de barre d'outils et panneau."""

from pathlib import Path

from qgis.core import Qgis
from qgis.gui import QgisInterface
from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction, QToolBar

from .core import reglages
from .ui import contenus
from .ui.dock import DockMutafriches
from .ui.options import FabriqueOptions
from .ui.parcours import NOM_PAGE_OPTIONS, Parcours

METADONNEES = Path(__file__).resolve().parent / "metadata.txt"


def version_extension() -> str:
    for ligne in METADONNEES.read_text(encoding="utf-8").splitlines():
        if ligne.startswith("version="):
            return ligne.split("=", 1)[1].strip()
    return ""


def empreinte_installation() -> str:
    # QGIS réécrit les fichiers à chaque installation depuis un ZIP : leur date change, même à version égale
    try:
        return str(METADONNEES.stat().st_mtime_ns)
    except OSError:
        return ""


ICONE = str(Path(__file__).resolve().parent / "icons" / "mutafriches.svg")
MENU = "&Mutafriches"


class MutafrichesPlugin:
    def __init__(self, iface: QgisInterface) -> None:
        self.iface = iface
        self.action: QAction | None = None
        self.barre: QToolBar | None = None
        self.dock: DockMutafriches | None = None
        self.parcours: Parcours | None = None
        self.options: FabriqueOptions | None = None
        self.action_reglages: QAction | None = None

    def initGui(self) -> None:
        reglages.migrer_anciens_reglages()
        self.action = QAction(QIcon(ICONE), "Mutafriches", self.iface.mainWindow())
        self.action.setToolTip("Ouvrir le panneau Mutafriches")
        self.action.setCheckable(True)
        self.action.toggled.connect(self._basculer)
        self.barre = self.iface.addToolBar("Mutafriches")
        self.barre.setObjectName("MutafrichesToolbar")
        self.barre.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.barre.addAction(self.action)
        self.iface.addPluginToMenu(MENU, self.action)
        # Page « Mutafriches » de Préférences › Options, et son raccourci dans le menu de l'extension
        self.options = FabriqueOptions(lambda: self.parcours)
        self.iface.registerOptionsWidgetFactory(self.options)
        self.action_reglages = QAction("Réglages…", self.iface.mainWindow())
        self.action_reglages.triggered.connect(
            lambda: self.iface.showOptionsDialog(self.iface.mainWindow(), NOM_PAGE_OPTIONS)
        )
        self.iface.addPluginToMenu(MENU, self.action_reglages)
        # Fenêtre affichée : l'extension vient d'être installée. Au démarrage de QGIS elle ne l'est pas
        # encore, et une minuterie se déclencherait avant la fin de l'initialisation
        if self.iface.mainWindow().isVisible():
            QTimer.singleShot(0, self._confirmer_installation)
        else:
            self.iface.initializationCompleted.connect(self._confirmer_installation)

    def _confirmer_installation(self) -> None:
        """Panneau ouvert et message, une fois par installation : elle se voit sans chercher le bouton."""
        if self.action is None or not reglages.installation_a_confirmer(empreinte_installation()):
            return
        self.action.setChecked(True)
        self.iface.messageBar().pushMessage(
            contenus.TITRE_INSTALLATION,
            contenus.INSTALLATION_CONFIRMEE.format(version=version_extension()),
            Qgis.MessageLevel.Success,
            0,
        )

    def _assurer_panneau(self) -> DockMutafriches:
        if self.dock is None:
            self.parcours = Parcours(self.iface, version_extension())
            self.dock = DockMutafriches(self.parcours, self.iface.mainWindow())
            self.dock.visibilityChanged.connect(self._visibilite)
            self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
        return self.dock

    def _basculer(self, visible: bool) -> None:
        dock = self._assurer_panneau()
        dock.setUserVisible(visible)
        if visible and self.parcours is not None:
            self.parcours.preparer_carte()

    def _visibilite(self, visible: bool) -> None:
        if self.action is not None and self.dock is not None:
            self.action.blockSignals(True)
            self.action.setChecked(self.dock.isUserVisible())
            self.action.blockSignals(False)

    def unload(self) -> None:
        if self.parcours is not None:
            self.parcours.nettoyer()
        if self.dock is not None:
            self.iface.removeDockWidget(self.dock)
            self.dock.deleteLater()
        if self.action is not None:
            self.iface.removePluginMenu(MENU, self.action)
        if self.barre is not None:
            self.barre.deleteLater()
        if self.action_reglages is not None:
            self.iface.removePluginMenu(MENU, self.action_reglages)
        if self.options is not None:
            self.iface.unregisterOptionsWidgetFactory(self.options)
        reglages.retirer_de_l_arbre()
        self.options = None
        self.dock = None
        self.parcours = None
