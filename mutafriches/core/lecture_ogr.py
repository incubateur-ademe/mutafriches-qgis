"""Feuilles d'un classeur et couches d'un GeoPackage, lues par le fournisseur OGR de QGIS (ADR-0008)."""

import re
from dataclasses import dataclass
from pathlib import Path

from qgis.core import QgsFeatureRequest, QgsProviderRegistry, QgsVariantUtils, QgsVectorLayer
from qgis.PyQt.QtCore import QDate, QDateTime, Qt

EXTENSIONS_CLASSEUR = (".xlsx", ".ods")
EXTENSIONS = (*EXTENSIONS_CLASSEUR, ".gpkg")
# Nom que GDAL donne aux colonnes d'une feuille dont il n'a pas reconnu la ligne d'en-tête
COLONNE_SANS_NOM = re.compile(r"^Field\d+$")


@dataclass(frozen=True)
class Ligne:
    # Rang dans la feuille, en-tête en ligne 1 ; rang de l'entité plus un dans une couche
    numero: int
    valeurs: dict[str, object]
    geometrie: bool


def _valeur(valeur: object) -> object:
    if QgsVariantUtils.isNull(valeur):
        return None
    if isinstance(valeur, (QDate, QDateTime)):
        return valeur.toString(Qt.DateFormat.ISODate)
    return valeur


def _vide(valeur: object) -> bool:
    return valeur is None or (isinstance(valeur, str) and not valeur.strip())


class Table:
    """Une feuille ou une couche : ses colonnes d'abord, ses lignes à la demande."""

    def __init__(self, couche: QgsVectorLayer, classeur: bool) -> None:
        self.nom: str = couche.name()
        self.spatiale: bool = couche.isSpatial()
        self._couche = couche
        noms = [champ.name() for champ in couche.fields()]
        # GDAL ne reconnaît pas un en-tête suivi de lignes tout en texte, et son option HEADERS
        # n'est pas suivie dans un classeur à plusieurs feuilles : l'en-tête est alors la ligne 1
        self._entete_en_ligne = classeur and bool(noms) and all(COLONNE_SANS_NOM.match(nom) for nom in noms)
        if self._entete_en_ligne:
            premiere = next(couche.getFeatures(QgsFeatureRequest().setLimit(1)), None)
            cellules = [_valeur(v) for v in premiere.attributes()] if premiere is not None else []
            noms = ["" if _vide(cellule) else str(cellule) for cellule in cellules]
        self._colonnes = {index: nom.strip() for index, nom in enumerate(noms) if nom.strip()}
        self.colonnes: list[str] = list(self._colonnes.values())

    def lignes(self) -> list[Ligne]:
        entites = self._couche.getFeatures()
        if self._entete_en_ligne:
            next(entites, None)
        lignes = []
        for numero, entite in enumerate(entites, start=2):
            attributs = entite.attributes()
            valeurs = {nom: _valeur(attributs[index]) for index, nom in self._colonnes.items()}
            # Une géométrie vide (MULTIPOLYGON EMPTY) est une géométrie absente
            geometrie = self.spatiale and not entite.geometry().isEmpty()
            # Ligne vide au milieu ou en fin de feuille : ni un site, ni une erreur
            if geometrie or not all(_vide(v) for v in valeurs.values()):
                lignes.append(Ligne(numero, valeurs, geometrie))
        return lignes


def tables(chemin: Path) -> list[Table]:
    """Les feuilles ou couches vectorielles du fichier, dans son ordre."""
    registre = QgsProviderRegistry.instance()
    classeur = chemin.suffix.lower() in EXTENSIONS_CLASSEUR
    # Un import ne modifie jamais le fichier de l'utilisateur : QGIS l'ouvrirait sinon en écriture
    options = QgsVectorLayer.LayerOptions()
    options.forceReadOnly = True
    options.loadDefaultStyle = False
    resultat = []
    for details in registre.querySublayers(str(chemin)):
        # Un GeoPackage peut aussi porter des tuiles raster
        if details.providerKey() != "ogr":
            continue
        elements: dict[str, object] = {"path": str(chemin), "layerName": details.name()}
        if classeur:
            # Tout en texte : un code ou une date ne change pas de forme selon le type de la cellule
            elements["openOptions"] = ["FIELD_TYPES=STRING"]
        couche = QgsVectorLayer(registre.encodeUri("ogr", elements), details.name(), "ogr", options)
        if couche.isValid():
            resultat.append(Table(couche, classeur))
    return resultat
