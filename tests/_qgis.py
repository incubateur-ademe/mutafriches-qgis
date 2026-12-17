"""Initialise une application QGIS sans interface, partagée par les tests."""

import atexit
import sys
from pathlib import Path

from qgis.core import QgsApplication
from qgis.PyQt.QtCore import QEvent

RACINE = Path(__file__).resolve().parent.parent
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

_APP = QgsApplication.instance()
if _APP is None:
    _APP = QgsApplication([], False)
    _APP.initQgis()


def _vider_les_destructions_differees() -> None:
    # Sans boucle d'événements, la connexion qu'OGR garde après la lecture d'un GeoPackage n'est
    # jamais fermée : sous Qt6, l'interpréteur plantait en quittant (code 139) après des tests réussis
    QgsApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


atexit.register(_vider_les_destructions_differees)
