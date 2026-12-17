# Plan de la prochaine version de l'extension

Date : 2026-12-16. Liste des travaux à inclure dans la prochaine version, issue des retours de
l'équipe et des partenaires. **Méthode : on avance point par point, avec Samir** ; chaque point
est discuté et tranché avant d'être codé, puis coché ici.

## Travaux

- [ ] Gérer différents formats de fichiers
  - [ ] CSV séparé par des points-virgules
  - [ ] CSV séparé par des virgules
  - [ ] GeoPackage
  - [ ] Excel ?
- [ ] Renommer « Mutafriches (maquette) » dans la liste des extensions
- [ ] Voir s'il est possible de confirmer que le plugin est installé, par un message ou autre
- [ ] Afficher dans l'explication qu'on peut glisser-déposer le fichier
- [ ] Gérer les versions anciennes de QGIS
  - [ ] 3.40 à 3.44
  - [ ] Faire une veille des versions
- [ ] Préciser que le parcellaire peut changer : il faut le plus récent, ou indiquer le
      parcellaire à telle date
- [ ] Modifier la phrase d'explication des profils des sites
  - [ ] Revoir le nombre de classes
- [ ] Mettre plus en avant le fait de remplir les champs optionnels pour avoir des résultats
      fiables
- [ ] Besoin d'un tutoriel de lecture des tableaux ?
- [ ] Faire apparaître un tutoriel : champs à minima et structure site / parcelles
- [ ] Envisager une vue site à site
  - [ ] Tableau de bord
  - [ ] Affiner la fiabilité
- [ ] Faire apparaître de la documentation complémentaire dans un sous-menu du plugin
- [ ] Voir comment expliquer pourquoi on remonte tel usage ou tel autre dans le plugin (par une
      bulle sur la carte ?)
- [ ] Afficher la fiche « cheminement intellectuel »
- [ ] Faire des aplats normaux, et des aplats hachurés quand la réponse est faible et le profil
      peu discriminant
- [ ] Champ « usage prioritaire » présent deux fois, avec des libellés différents
- [ ] Revoir le nom de domaine (préciser quoi prendre)
- [ ] Idée : fiche ou atlas d'une parcelle (génération d'une fiche avec informations et graphique)
  - [ ] Fiche pour aller voir un élu, donner à voir et aider à la décision

## État connu au 2026-12-16

Rien n'est coché : ces points restent à valider ensemble.

- **CSV virgule et point-virgule** : lecture des deux séparateurs faite sur la branche
  `fix/separateur-csv` (d8930bb), non fusionnée.
- **Renommage** : `name=Mutafriches` dans `metadata.txt` sur la même branche (fdb3fb7), non
  fusionnée.
- **Versions de QGIS** : évalué le 2026-12-16 dans les images Docker officielles `qgis/qgis`
  (Linux, émulées sur Mac, API factice ; ni Windows ni macOS, ni production).
  - Telle quelle, l'extension est vue mais pas chargée sous 3.40.15 et 4.4.0 : seules les bornes
    `qgisMinimumVersion=3.44` et `qgisMaximumVersion=3.99` de `metadata.txt` l'en empêchent.
  - Tests unitaires : 62 réussis (1 ignoré) sous 3.40.15, 3.44.16 et 4.4.0, sans rien changer.
  - Parcours E2E, bornes élargies à 3.40 – 4.99 : 47 contrôles sur 47 sous 3.40 sans toucher au
    code. Sous 4.4 (Qt 6.10), le panneau ne s'ouvre pas : `QFontDatabase().families()` dans
    `ui/style.py` lève une `TypeError`. Cette seule correction faite, 47 sur 47 sous 4.4, 3.40
    et 3.44.
  - Plancher du code : QGIS 3.38 (`QgsField` avec `QMetaType`) et Python 3.10.
  - Tranché le 2026-12-17 : de QGIS 3.40 à 4.x, tests et parcours en CI sur 3.40, 3.44 et 4.4,
    veille hebdomadaire sur les images `ltr`, `stable` et `latest` (ADR-0007).
  - Fait sur la branche `feat/versions-qgis`, non fusionnée : bornes de `metadata.txt`,
    correction de `ui/style.py`, `scripts/tests-docker.sh` et `scripts/e2e-docker.sh`, CI et
    veille. Joué en local dans Docker sous 3.40.15, 3.44.16, 4.4.0 et 4.5.0 de développement :
    61 tests et 47 contrôles réussis à chaque fois. À cocher à la fusion.
  - Reste à faire : passage de la CI sur GitHub, test à la main sous Windows (3.40 du
    partenaire) et sous QGIS 4, Python du paquet macOS de la 3.40 à vérifier.
