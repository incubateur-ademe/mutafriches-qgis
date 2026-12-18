"""Interface : ce qui dépend de la version de Qt doit se construire sous Qt5 comme sous Qt6."""

import tempfile
import unittest
from pathlib import Path

from _qgis import RACINE  # noqa: F401  (initialise QGIS)
from qgis.PyQt.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from qgis.PyQt.QtGui import QDragEnterEvent, QDropEvent
from qgis.PyQt.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from mutafriches.ui import style
from mutafriches.ui.widgets import DepotDeFichier, fichier_local


class TestStyle(unittest.TestCase):
    def test_feuille_de_style(self):
        # QFontDatabase ne s'instancie plus sous Qt6 : le panneau ne s'ouvrait pas sous QGIS 4
        self.assertIn(style.famille_police(), ("", "Marianne"))
        self.assertIn("#mfRacine", style.feuille_de_style())


def glisser(*chemins: Path) -> QMimeData:
    donnees = QMimeData()
    donnees.setUrls([QUrl.fromLocalFile(str(chemin)) for chemin in chemins])
    return donnees


def deposer(cible: QWidget, donnees: QMimeData) -> bool:
    """Comme Qt : l'entrée remonte les parents, et le lâcher n'a lieu que si l'un d'eux l'a acceptée."""
    action, souris, clavier = Qt.DropAction.CopyAction, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    entree = QDragEnterEvent(QPoint(2, 2), action, donnees, souris, clavier)
    QApplication.sendEvent(cible, entree)
    if entree.isAccepted():
        QApplication.sendEvent(cible, QDropEvent(QPointF(2, 2), action, donnees, souris, clavier))
    return entree.isAccepted()


class TestDepotDeFichier(unittest.TestCase):
    def setUp(self) -> None:
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.dossier = Path(dossier.name)
        self.fichier = self.dossier / "inventaire.csv"
        self.fichier.write_text("site_id;site_nom\n", encoding="utf-8")

    def test_fichier_local(self) -> None:
        self.assertEqual(fichier_local(None), "")
        texte = QMimeData()
        texte.setText("site_id;site_nom")
        self.assertEqual(fichier_local(texte), "")
        # Un dossier ou un fichier disparu ne se lisent pas : laissés à QGIS
        self.assertEqual(fichier_local(glisser(self.dossier)), "")
        self.assertEqual(fichier_local(glisser(self.dossier / "absent.csv")), "")
        self.assertEqual(fichier_local(glisser(self.dossier, self.fichier)), str(self.fichier))

    def test_depot_sur_toute_la_zone(self) -> None:
        zone = QWidget()
        self.addCleanup(zone.deleteLater)
        titre = QLabel("Envoyer mes sites")
        QVBoxLayout(zone).addWidget(titre)
        ouverte = [True]
        recus: list[str] = []
        depot = DepotDeFichier(zone, lambda: ouverte[0])
        depot.fichier_depose.connect(recus.append)
        # Lâché sur un enfant qui n'accepte rien : la zone le prend, quel que soit son format
        self.assertFalse(titre.acceptDrops())
        self.assertTrue(deposer(titre, glisser(self.fichier)))
        self.assertEqual(recus, [str(self.fichier)])
        self.assertFalse(deposer(titre, glisser(self.dossier)))
        # Zone fermée (autre étape du panneau) : rien n'est pris, QGIS garde la main
        ouverte[0] = False
        self.assertFalse(deposer(titre, glisser(self.fichier)))
        self.assertEqual(recus, [str(self.fichier)])


if __name__ == "__main__":
    unittest.main()
