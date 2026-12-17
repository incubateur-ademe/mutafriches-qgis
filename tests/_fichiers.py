"""Classeurs et GeoPackage d'essai, écrits par QGIS au moment du test (aucun fichier binaire au dépôt)."""

from pathlib import Path

from _qgis import RACINE
from qgis.core import QgsCoordinateTransformContext, QgsFeature, QgsGeometry, QgsVectorFileWriter, QgsVectorLayer

DOSSIER = Path(RACINE) / "dist" / "test-formats"
PILOTES = {".xlsx": "XLSX", ".ods": "ODS", ".gpkg": "GPKG"}
# Colonnes obligatoires, toutes en texte : le cas où GDAL ne reconnaît pas l'en-tête d'un classeur
TEXTE = "site_id:string,site_nom:string,comm_insee:string,unite_fonciere_refcad:string,geompoint:string"
SITE_A: list[object] = ["A", "Site A", "01004", "01004000AB0160", "POINT(5.35 45.95)"]
SITE_B: list[object] = ["B", "Site B", "77305", "77305000AB0160|77305000AB0161", "POINT(2.95 48.38)"]


def nouveau(nom: str) -> Path:
    """Chemin d'un fichier d'essai, débarrassé de celui du passage précédent."""
    DOSSIER.mkdir(parents=True, exist_ok=True)
    chemin = DOSSIER / nom
    chemin.unlink(missing_ok=True)
    return chemin


def ecrire_table(
    chemin: Path,
    nom: str,
    champs: str,
    lignes: list[list[object]],
    geometries: list[str] | None = None,
    type_geometrie: str = "none",
) -> Path:
    """Ajoute une feuille ou une couche au fichier ; une géométrie vide laisse l'entité sans géométrie."""
    definition = f"{type_geometrie}?crs=EPSG:2154&" + "&".join(f"field={champ}" for champ in champs.split(","))
    memoire = QgsVectorLayer(definition, nom, "memory")
    entites = []
    for rang, valeurs in enumerate(lignes):
        entite = QgsFeature(memoire.fields())
        entite.setAttributes(valeurs)
        if geometries and geometries[rang]:
            entite.setGeometry(QgsGeometry.fromWkt(geometries[rang]))
        entites.append(entite)
    memoire.dataProvider().addFeatures(entites)
    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName = PILOTES[chemin.suffix]
    options.layerName = nom
    if chemin.exists():
        options.actionOnExistingFile = QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer
    resultat = QgsVectorFileWriter.writeAsVectorFormatV3(memoire, str(chemin), QgsCoordinateTransformContext(), options)
    if resultat[0] != QgsVectorFileWriter.WriterError.NoError:
        raise OSError(f"Écriture de {chemin.name} impossible : {resultat[1]}")
    return chemin
