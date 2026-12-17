"""Interface : ce qui dépend de la version de Qt doit se construire sous Qt5 comme sous Qt6."""

import unittest

from _qgis import RACINE  # noqa: F401  (initialise QGIS)

from mutafriches.ui import style


class TestStyle(unittest.TestCase):
    def test_feuille_de_style(self):
        # QFontDatabase ne s'instancie plus sous Qt6 : le panneau ne s'ouvrait pas sous QGIS 4
        self.assertIn(style.famille_police(), ("", "Marianne"))
        self.assertIn("#mfRacine", style.feuille_de_style())


if __name__ == "__main__":
    unittest.main()
