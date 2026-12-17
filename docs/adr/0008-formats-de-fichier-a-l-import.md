# ADR-0008 : Formats de fichier acceptés à l'import

- Statut : accepté (amende l'ADR-0002 sur l'entrée « CSV ou GeoJSON »)
- Date : 2026-12-17

## Contexte

L'import ne lisait que le CSV et le GeoJSON (ADR-0002). Les partenaires tiennent leurs inventaires
dans un tableur, et le Cerema publie les sites de Cartofriches en GeoPackage
(`friches-surfaces.gpkg` sur data.gouv.fr : une couche de 36 170 sites, avec `site_id`, `site_nom`,
`comm_insee` et `unite_fonciere_refcad`, sans colonne `geompoint`).

Le Python de QGIS n'embarque aucune bibliothèque de tableur (`openpyxl` absent), et l'extension
n'installe rien (ADR-0001). En revanche GDAL, embarqué par QGIS, a les pilotes XLSX, ODS et GPKG :
vérifié le 2026-12-17 sous QGIS 3.44.15 (macOS, GDAL 3.13.3) et dans les images Docker `qgis/qgis`
3.40 (GDAL 3.8.4), 3.44 et 4.4 (GDAL 3.12.2).

Ce que les essais de lecture ont montré :

- **En-tête d'un classeur.** GDAL ne reconnaît la première ligne comme en-tête que si la suivante
  porte au moins une cellule qui n'est pas du texte. Une feuille tout en texte arrive avec des
  colonnes `Field1`, `Field2`… et l'en-tête en première ligne de données. L'option d'ouverture
  `HEADERS=FORCE` corrige un classeur à une feuille, mais n'est pas suivie dès qu'il en compte
  plusieurs.
- **Code INSEE.** Un tableur lit `01004` comme le nombre 1004 : le zéro initial est perdu dans le
  fichier lui-même, quel que soit l'outil de lecture.
- **CSV d'Excel.** « CSV (séparateur : point-virgule) » s'enregistre dans l'encodage de Windows,
  pas en UTF-8 : un nom accentué rendait le fichier illisible.
- **GeoPackage.** Plusieurs couches possibles, une clé `fid` ajoutée par le format, et une entité
  écrite sans géométrie relue avec une géométrie vide plutôt qu'absente.

## Décision

- **Formats acceptés** : `.csv`, `.xlsx`, `.ods`, `.gpkg`, `.geojson` et `.json`. L'ancien `.xls`
  est refusé avec un message qui demande d'enregistrer en `.xlsx`.
- **Lecture par le fournisseur OGR de QGIS** (`core/lecture_ogr.py`), sans dépendance. Le CSV et le
  GeoJSON gardent leur lecteur en Python pur.
- **Ouverture en lecture seule** (`forceReadOnly`) : QGIS ouvrirait sinon le fichier en écriture.
  L'import ne modifie jamais le fichier de l'utilisateur, et un dossier en lecture seule ne
  provoque plus d'avertissement.
- **Feuille ou couche lue** : la première qui porte toutes les colonnes obligatoires. Quand le
  fichier en compte plusieurs, l'écran de contrôle la nomme. Si aucune n'est complète, le refus
  nomme la plus complète et ce qui lui manque.
- **En-tête sur la première ligne**, reconnu par l'extension elle-même quand GDAL ne l'a pas fait
  (colonnes toutes nommées `FieldN`). Aucune option `HEADERS` n'est passée.
- **Cellules lues en texte** (`FIELD_TYPES=STRING`) : un code ou une date ne change pas de forme
  selon le type de la cellule.
- **Lignes vides d'un classeur ignorées**, sans décaler les numéros de ligne affichés.
- **Géométrie d'une couche GeoPackage** : elle tient lieu de `geompoint`, comme pour le GeoJSON.
  Une géométrie vide vaut une géométrie absente. La colonne `fid` n'est pas signalée comme hors
  standard.
- **Code INSEE à 4 chiffres** : le zéro initial est rétabli, dans tous les formats, quand une
  parcelle du site est dans le département ainsi obtenu (`1004` et la parcelle `01004000AB0160`).
  Sinon l'erreur reste : `7730` saisi pour `77305` n'est pas un zéro perdu, et serait devenu une
  commune de l'Ardèche.
- **CSV** : lu en UTF-8, puis dans l'encodage de Windows (cp1252) si ce n'en est pas.

## Options écartées

- **Une bibliothèque de tableur** (`openpyxl`, `pandas`) : il faudrait l'installer dans le Python
  de QGIS, ce que l'extension s'interdit.
- **`osgeo.ogr` directement** : présent dans les paquets testés, mais l'API de QGIS suffit et son
  fournisseur est celui que l'utilisateur emploie déjà pour ouvrir ces fichiers.
- **L'ancien format `.xls`** : son pilote dépend d'une bibliothèque que tous les paquets de QGIS
  n'embarquent pas forcément.
- **Une liste pour choisir la feuille** : plus d'interface à construire et à tester, pour un cas
  que le choix automatique annoncé couvre.
- **Refuser un code INSEE à 4 chiffres** avec un conseil : l'utilisateur devrait reformater sa
  colonne en texte pour un défaut sans ambiguïté.
- **Chercher l'en-tête plus bas dans la feuille** (titre au-dessus du tableau) : le refus conseille
  de placer les noms de colonnes sur la première ligne.

## Conséquences

- `core/cnig.py` dépend de `qgis.core` par `core/lecture_ogr.py` : il ne s'importe plus hors du
  Python de QGIS.
- Les classeurs et GeoPackage d'essai sont écrits par QGIS au moment du test
  (`tests/_fichiers.py`) : aucun fichier binaire au dépôt. `QgsVectorFileWriter` n'écrit pas de
  feuille pour une couche sans entité ; le cas « en-tête seul » n'est donc pas couvert par les
  tests.
- Après lecture, un classeur est relâché aussitôt. Pour un GeoPackage, le fournisseur OGR garde
  une connexion que Qt ferme par une destruction différée : au retour dans la boucle
  d'événements dans une session, jamais dans un script qui n'en a pas (mesuré sous macOS). Les
  tests vident donc ces destructions en quittant (`tests/_qgis.py`) : sans cela, sous QGIS 4.4
  (Qt6), l'interpréteur plantait à la sortie (code 139) après des tests réussis.
- La lecture d'un classeur encore ouvert dans le tableur n'a pas été vérifiée, en particulier
  sous Windows, où le tableur verrouille le fichier.
- Limites des vérifications : fichiers écrits par GDAL (tests) et, hors dépôt, par `openpyxl` et
  `odfpy`. Aucun classeur enregistré par Excel ou LibreOffice eux-mêmes n'a été lu à ce jour : à
  faire à la main.
- Le fichier national de Cartofriches se lit et se contrôle en quelques secondes (mesuré sur un
  GeoPackage de même taille, 36 170 sites), mais son analyse site par site prendrait une quinzaine
  d'heures : la question du volume reste entière, hors de cette décision.
