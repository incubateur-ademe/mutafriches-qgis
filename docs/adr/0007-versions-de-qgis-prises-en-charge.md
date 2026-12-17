# ADR-0007 : Versions de QGIS prises en charge

- Statut : accepté (amende l'ADR-0001 sur la version cible)
- Date : 2026-12-17

## Contexte

L'extension ne déclarait qu'une version : `qgisMinimumVersion=3.44` et `qgisMaximumVersion=3.99`,
celle de l'installation inspectée pour l'ADR-0001. Un partenaire sous QGIS 3.40 n'a pas pu la
lancer : hors de ces bornes, QGIS liste l'extension mais ne la charge pas, sans message.

État des versions au 2026-12-17, d'après la feuille de route de QGIS : 3.44 est la version long
terme (LTR), 4.4 la dernière version publiée, sous Qt6, et la LTR annoncée pour mars 2027. La
3.40 n'est plus maintenue depuis janvier 2026, mais reste installée chez des partenaires. Le site
de QGIS propose la 4.4 par défaut : la borne haute refusait donc aussi les installations neuves.

Mesures faites les 16 et 17 décembre 2026 dans les images Docker officielles `qgis/qgis` (Linux,
API factice) :

- telle quelle, l'extension n'est chargée ni sous 3.40.15 ni sous 4.4.0, seulement sous 3.44.16 ;
- bornes élargies, le parcours complet passe sous 3.40 sans rien changer au code ;
- sous 4.4 (Qt 6.10), le panneau ne s'ouvrait pas : `QFontDatabase` ne s'instancie plus sous Qt6
  (`ui/style.py`). C'était le seul défaut ; les tests unitaires, eux, passaient déjà.

Le code lui-même exige QGIS 3.38 (`QgsField` construit avec un `QMetaType`), l'arbre de réglages
de QGIS 3.30 (ADR-0004) et Python 3.10 (annotations `X | None` évaluées au chargement).

## Décision

- **De QGIS 3.40 à 4.x** : `qgisMinimumVersion=3.40`, `qgisMaximumVersion=4.99`.
- **Un seul code pour Qt5 et Qt6.** Imports par `qgis.PyQt` et énumérations qualifiées, comme
  depuis l'ADR-0001 ; là où l'API diverge, un repli explicite et commenté, jamais de test sur un
  numéro de version.
- **Trois versions en CI** : le plancher (3.40), la LTR (3.44) et la dernière version publiée
  (4.4). Chacune joue les tests unitaires et le parcours complet dans une vraie session QGIS
  (`scripts/tests-docker.sh`, `scripts/e2e-docker.sh`).
- **Veille hebdomadaire** : chaque lundi, les mêmes tests tournent sur les images `ltr`, `stable`
  et `latest`, qui suivent les sorties de QGIS (`.github/workflows/veille-qgis.yml`). Un échec
  signale qu'une version nouvelle, ou à venir, casse l'extension.
- **Le plancher se réexamine à chaque nouvelle LTR.** Le relever reste une décision, prise avec
  les partenaires encore sur l'ancienne version.
- **Ce qui est annoncé** distingue le test à la main (QGIS 3.44, macOS) du parcours automatisé
  (3.40, 3.44 et 4.4, Linux).

## Options écartées

- **Rester sur la 3.44 seule** : écarte la 3.40 encore installée, et la 4.4 que QGIS propose
  aujourd'hui par défaut.
- **Descendre à la 3.34** : il faudrait contourner `QMetaType` et réécrire les annotations pour
  Python 3.9, encore embarqué par certains paquets de cette version, pour une version qui n'est
  plus maintenue depuis 2025.
- **Une matrice de CI sans veille** : la casse d'une nouvelle version de QGIS serait apprise par
  un utilisateur.
- **Les tests unitaires seuls** : ils ne construisent pas le panneau, et passaient sous QGIS 4.4
  alors qu'il ne s'ouvrait pas.

## Conséquences

- Aucune API postérieure à QGIS 3.40 ni à Qt 5.15 sans repli ; la CI le vérifie.
- Toute modification de `ui/` se vérifie sous Qt5 et Qt6 par le parcours, pas seulement par les
  tests unitaires.
- La CI passe d'une à trois versions et joue le parcours : elle est plus longue, et les délais
  fixes du parcours peuvent la rendre instable.
- Les versions de la matrice se mettent à jour à la main quand QGIS en publie une nouvelle ; la
  veille couvre l'intervalle.
- `latest` est la version de développement de QGIS : un échec isolé peut venir de QGIS lui-même.
- GitHub suspend un workflow programmé après 60 jours sans activité sur le dépôt, et ne prévient
  de son échec que la dernière personne à l'avoir modifié.
- Limites : ces tests tournent sous Linux. Windows et macOS ne sont couverts que par des tests à
  la main, et le Python embarqué par le paquet macOS de la 3.40 n'a pas été vérifié.
