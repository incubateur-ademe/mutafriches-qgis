# Plan de la prochaine version de l'extension

Date : 2026-12-16. Liste des travaux à inclure dans la prochaine version, issue des retours de
l'équipe et des partenaires. **Méthode : on avance point par point, avec Samir** ; chaque point
est discuté et tranché avant d'être codé, puis coché ici.

## Travaux

- [x] Gérer différents formats de fichiers
  - [x] CSV séparé par des points-virgules
  - [x] CSV séparé par des virgules
  - [x] GeoPackage
  - [x] Excel (`.xlsx`) et LibreOffice (`.ods`)
- [x] Renommer « Mutafriches (maquette) » dans la liste des extensions
- [x] Voir s'il est possible de confirmer que le plugin est installé, par un message ou autre
- [x] Afficher dans l'explication qu'on peut glisser-déposer le fichier
- [x] Gérer les versions anciennes de QGIS
  - [x] 3.40 à 3.44 (et 4.x)
  - [x] Faire une veille des versions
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
- [x] Revoir le nom de domaine (préciser quoi prendre)
- [ ] Idée : fiche ou atlas d'une parcelle (génération d'une fiche avec informations et graphique)
  - [ ] Fiche pour aller voir un élu, donner à voir et aider à la décision

## État connu au 2026-12-18

- **CSV virgule et point-virgule, renommage** : fusionnés (PR 26). Le séparateur est lu sur la
  ligne d'en-tête ; l'extension s'appelle « Mutafriches » dans la liste des extensions.
- **Versions de QGIS** : fusionné (PR 27, ADR-0007). De QGIS 3.40 à 4.x ; tests unitaires et
  parcours complet en CI sous 3.40, 3.44 et 4.4 (Linux), veille chaque lundi sur les images
  `ltr`, `stable` et `latest`. La CI ne se lance plus en double sur les branches (PR 28).
  - Reste à faire : première exécution de la veille à constater, test à la main sous Windows
    (3.40 du partenaire) et sous QGIS 4, Python du paquet macOS de la 3.40 à vérifier.
- **GeoPackage, Excel et LibreOffice** : fusionné (PR 29, ADR-0008).
  Tranché le 2026-12-17 : `.xlsx` et `.ods` (pas l'ancien `.xls`), feuille ou couche choisie
  automatiquement et annoncée, zéro du code INSEE rétabli (quand les parcelles du site sont bien
  dans ce département : `7730` pour `77305` reste une erreur). S'y ajoute la lecture des CSV
  enregistrés par Excel (encodage de Windows).
  - Reste à faire : essai à la main avec un classeur enregistré par Excel et par LibreOffice, et
    sous Windows.
  - Constat hors périmètre : le GeoPackage national de Cartofriches compte 36 170 sites. Il se
    lit en quelques secondes, mais son analyse site par site prendrait une quinzaine d'heures.
    Point à ouvrir à part si le cas se présente.
- **Confirmation d'installation** : fusionné (PR 31). Tranché
  le 2026-12-17 : le panneau s'ouvre de lui-même et un message le confirme dans la barre de
  QGIS, à chaque installation (mise à jour et même version réinstallée comprises), jamais à un
  simple redémarrage. Pas de fenêtre de confirmation. Au passage, l'accueil n'est plus coupé à
  droite dans un panneau étroit (écran de portable).
  - Reste à faire : essai à la main sous Windows ; tutoriel web à aligner dans le dépôt
    Mutafriches (il dit encore de cliquer sur le bouton pour ouvrir le panneau).
- **Glisser-déposer et nom de domaine** : fusionné (PR 32).
  - Glisser-déposer, tranché le 2026-12-17 puis le 2026-12-18 : le champ vide annonce « Glissez
    votre fichier ici » et son aide le dit. Constat dans QGIS : un fichier lâché à côté du champ
    partait chez QGIS, qui l'ajoutait au projet comme simple table, sans message. D'où le second
    choix : à l'étape de l'import, tout le panneau prend le fichier, et un format non accepté
    reçoit le refus du panneau. La carte reste hors de portée : l'aide le signale.
  - Nom de domaine, tranché le 2026-12-17 : indication sous le libellé (site internet ou e-mails
    professionnels), infobulle qui dit quoi prendre et déconseille une messagerie grand public,
    message dédié quand une adresse e-mail entière est saisie.
  - Reste à faire : vrai glisser à la souris depuis le Finder et l'Explorateur de fichiers
    (les tests envoient les événements Qt) ; tutoriel web à aligner dans le dépôt Mutafriches
    (glisser-déposer à l'étape du fichier, domaine à l'accueil).
- **Version 0.6.0** (2026-12-18) : première release à porter les points cochés ci-dessus (PR 26 à
  32). Les points restants du plan iront dans les versions suivantes.
