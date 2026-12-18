"""Parcours du prototype dans une vraie session QGIS (lancé par scripts/e2e.sh).

Accueil, fichier refusé, exemple de Montereau, analyse, couches et tables, tableau de bord.
Les clics passent par de vrais événements Qt ; le navigateur n'est pas ouvert (fichier vérifié).
"""

import json
import os
import traceback
from collections.abc import Callable
from pathlib import Path

import qgis.utils
from qgis.core import (
    Qgis,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsCoordinateTransformContext,
    QgsFeature,
    QgsGeometry,
    QgsProject,
    QgsRectangle,
    QgsSettings,
    QgsVectorFileWriter,
    QgsVectorLayer,
)
from qgis.PyQt.QtCore import QMimeData, QPoint, QPointF, Qt, QTimer, QUrl
from qgis.PyQt.QtGui import QDragEnterEvent, QDropEvent
from qgis.PyQt.QtTest import QTest
from qgis.PyQt.QtWidgets import QApplication, QDockWidget, QLabel, QLineEdit, QPushButton, QScrollArea, QWidget

from mutafriches.ui.widgets import Encadre

SORTIE = Path(os.environ["MF_E2E_SORTIE"])
# Captures PNG dans un dossier dédié (partagées), rapport et journal dans la sortie E2E
CAPTURES = Path(os.environ.get("MF_E2E_CAPTURES", str(SORTIE)))
PHASE = os.environ.get("MF_E2E_PHASE", "prototype")
# Jeux d'essai du dépôt (tests/donnees), hors du ZIP installé dans le profil
DONNEES = Path(os.environ["MF_DONNEES"])
FICHIER_CNIG_EXEMPLE = DONNEES / "friches-cnig-montereau.csv"
FICHIER_CNIG_ERREURS = DONNEES / "friches-cnig-erreurs.csv"
# Le ZIP du paquet, réinstallé en fin de parcours par l'installateur de QGIS
ZIP = Path(os.environ["MF_E2E_ZIP"])
iface = qgis.utils.iface
rapport: dict[str, object] = {"phase": PHASE, "controles": [], "erreurs": []}
etapes: list[tuple[int, Callable[[], None]]] = []
contexte: dict[str, object] = {}


def controler(nom: str, condition: bool, detail: object = "") -> None:
    rapport["controles"].append({"nom": nom, "ok": bool(condition), "detail": str(detail)})  # type: ignore[union-attr]


def capture(nom: str) -> None:
    QApplication.processEvents()
    iface.mainWindow().grab().save(str(CAPTURES / f"{nom}.png"))


def plugin():  # type: ignore[no-untyped-def]
    return qgis.utils.plugins["mutafriches"]


def parcours():  # type: ignore[no-untyped-def]
    return plugin().parcours


def dock() -> QWidget:
    return plugin().dock


def confirmations() -> list[str]:
    """Messages de confirmation d'installation encore affichés dans la barre de QGIS."""
    version = qgis.utils.pluginMetadata("mutafriches", "version")
    return [
        m.text()
        for m in iface.messageBar().items()
        if m.level() == Qgis.MessageLevel.Success and "installée" in m.text() and version in m.text()
    ]


def boutons(libelle: str, racine: QWidget | None = None) -> list[QPushButton]:
    # Les widgets ajoutés par un rafraîchissement ne sont visibles qu'après traitement des événements
    QApplication.processEvents()
    return [
        b
        for b in (racine or dock()).findChildren(QPushButton)
        if b.isVisible() and b.text().strip().startswith(libelle)
    ]


def cliquer_accessible(nom: str) -> None:
    QApplication.processEvents()
    b = next((b for b in dock().findChildren(QPushButton) if b.isVisible() and b.accessibleName() == nom), None)
    if b is None:
        raise AssertionError(f"Bouton introuvable : {nom}")
    QTest.mouseClick(b, Qt.MouseButton.LeftButton)


def cliquer(libelle: str, racine: QWidget | None = None) -> None:
    candidats = [b for b in boutons(libelle, racine) if b.isEnabled()]
    if not candidats:
        raise AssertionError(f"Bouton visible et actif introuvable : {libelle}")
    QTest.mouseClick(candidats[0], Qt.MouseButton.LeftButton)


def deposer(cible: QWidget, chemin: Path) -> bool:
    """Lâche un fichier sur un widget par les événements Qt d'un glisser-déposer.

    Comme Qt : l'entrée remonte les parents jusqu'à celui qui l'accepte, fenêtre de QGIS comprise.
    """
    donnees = QMimeData()
    donnees.setUrls([QUrl.fromLocalFile(str(chemin))])
    action, souris, clavier = Qt.DropAction.CopyAction, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    entree = QDragEnterEvent(QPoint(5, 5), action, donnees, souris, clavier)
    QApplication.sendEvent(cible, entree)
    if entree.isAccepted():
        QApplication.sendEvent(cible, QDropEvent(QPointF(5, 5), action, donnees, souris, clavier))
    QApplication.processEvents()
    return entree.isAccepted()


def etape(delai_ms: int = 300) -> Callable[[Callable[[], None]], Callable[[], None]]:
    def decorer(fonction: Callable[[], None]) -> Callable[[], None]:
        etapes.append((delai_ms, fonction))
        return fonction

    return decorer


def dock_titre(fragment: str) -> QDockWidget | None:
    QApplication.processEvents()
    ancre = next(
        (d for d in iface.mainWindow().findChildren(QDockWidget) if d.isVisible() and fragment in d.windowTitle()), None
    )
    if ancre is not None:
        return ancre
    # Table ouverte en fenêtre malgré le réglage : on l'ancre en bas pour la capture
    fenetre = next(
        (
            w
            for w in QApplication.topLevelWidgets()
            if w.isVisible() and w is not iface.mainWindow() and fragment in w.windowTitle()
        ),
        None,
    )
    if fenetre is None:
        return None
    ancre = QDockWidget(fenetre.windowTitle(), iface.mainWindow())
    ancre.setObjectName("mfTableCapture")
    ancre.setWidget(fenetre)
    iface.mainWindow().addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, ancre)
    QApplication.processEvents()
    return ancre


@etape(1500)
def preparer() -> None:
    """Disposition des captures : carte au centre, couches à gauche, panneau à droite, tables en bas."""
    iface.mainWindow().resize(1600, 1000)
    QgsSettings().remove("plugins/mutafriches/utilisateur")
    QgsSettings().setValue("qgis/dockAttributeTable", True)
    for nom in ("Browser", "Browser2"):
        explorateur = iface.mainWindow().findChild(QDockWidget, nom)
        if explorateur is not None:
            explorateur.hide()
    # Profil neuf : au démarrage, l'extension a ouvert son panneau et confirmé son installation
    controler(
        "installation confirmée : panneau ouvert de lui-même",
        plugin().action.isChecked() and dock() is not None and dock().isVisible(),
    )
    controler("installation confirmée : un message, avec la version", len(confirmations()) == 1, confirmations())
    iface.messageBar().clearWidgets()
    # Sans effet sur un panneau déjà ouvert, quand trigger() le refermerait
    plugin().action.setChecked(True)


@etape(1500)
def ouvrir_panneau() -> None:
    noms = [c.name() for c in QgsProject.instance().mapLayers().values()]
    controler(
        "fond de carte ajouté à l'ouverture sur un projet vide",
        noms == ["Fond de carte OpenStreetMap"],
        noms,
    )
    largeur = iface.mapCanvas().extent().width()
    controler("carte cadrée sur la France", 1_000_000 < largeur < 4_000_000, largeur)
    vers_carte = QgsCoordinateTransform(
        QgsCoordinateReferenceSystem("EPSG:4326"),
        iface.mapCanvas().mapSettings().destinationCrs(),
        QgsProject.instance(),
    )
    iface.mapCanvas().setExtent(vers_carte.transformBoundingBox(QgsRectangle(2.93, 48.375, 2.98, 48.40)))
    iface.mapCanvas().refresh()


@etape(600)
def retrecir_panneau() -> None:
    # Largeur du panneau sur un écran de portable, où il s'ouvre à l'installation
    iface.mainWindow().resizeDocks([dock()], [320], Qt.Orientation.Horizontal)


@etape(600)
def accueil_etroit() -> None:
    zone = next(z for z in dock().findChildren(QScrollArea) if z.isVisible())
    libelle = dock().pages[0].accepte_contact.libelle
    mesures = (
        dock().width(),
        zone.widget().width(),
        zone.viewport().width(),
        libelle.height(),
        libelle.heightForWidth(libelle.width()),
    )
    # Le bandeau de test borne la largeur du panneau selon la police (320 px sous macOS, 351 sous Linux).
    # Hauteur du libellé à 2 px près (arrondi des dispositions imbriquées) : rogné, il perdrait une ligne entière
    controler(
        "accueil dans un panneau étroit : formulaire à sa largeur, libellé de la case entier",
        mesures[1] <= mesures[2] and mesures[3] >= mesures[4] - 2,
        mesures,
    )
    capture("01a-accueil-etroit")


@etape(1500)
def accueil() -> None:
    iface.mainWindow().resizeDocks([dock()], [440], Qt.Orientation.Horizontal)
    iface.messageBar().clearWidgets()
    controler("panneau ouvert sur l'accueil", dock().isVisible() and parcours().etape == 0)
    capture("01-accueil")
    page = dock().pages[0]
    page.mail.setText("sig-sans-arobase")
    page.domaine.setText("intranet")
    cliquer("Suivant")
    QApplication.processEvents()
    visibles = sorted(cle for cle, erreur in page.erreurs.items() if erreur.isVisible())
    controler(
        "accueil refusé : chaque champ obligatoire ou invalide signalé, accord compris",
        parcours().etape == 0
        and visibles == ["accepte_contact", "domaine", "mail", "nom", "prenom", "structure", "type_structure"],
        visibles,
    )
    capture("01b-accueil-erreur")
    from mutafriches.ui import contenus
    from mutafriches.ui.widgets import BoutonAide

    aides = [b.accessibleDescription() for b in page.contenu.findChildren(BoutonAide) if b.isVisible()]
    indications = [e.text() for e in page.contenu.findChildren(QLabel) if e.isVisible()]
    controler(
        "domaine : indication sous le libellé et infobulle qui disent quoi prendre",
        aides == [contenus.INFOBULLE_DOMAINE] and contenus.AIDE_DOMAINE in indications,
        aides,
    )
    page.domaine.setText("sig@cc-montereau.fr")
    cliquer("Suivant")
    QApplication.processEvents()
    controler(
        "adresse e-mail saisie comme domaine : le message dit de garder ce qui suit le @",
        parcours().etape == 0
        and page.erreurs["domaine"].isVisible()
        and "ce qui suit le @" in page.erreurs["domaine"].text(),
        page.erreurs["domaine"].text(),
    )
    capture("01c-domaine-adresse-e-mail")
    page.prenom.setText("Camille")
    page.nom.setText("Martin")
    page.structure.setText("CC du Pays de Montereau")
    page.type_structure.setCurrentIndex(page.type_structure.findData("collectivite"))
    page.domaine.setText("https://www.cc-montereau.fr/")
    page.mail.setText("sig@exemple.fr")
    case = page.accepte_contact.case
    controler("consentement : case décochée par défaut", not case.isChecked() and case.isVisible())
    # Le libellé, long, coche sa case comme le texte d'une case ordinaire
    QTest.mouseClick(page.accepte_contact.libelle, Qt.MouseButton.LeftButton)
    coche = case.isChecked()
    QTest.mouseClick(page.accepte_contact.libelle, Qt.MouseButton.LeftButton)
    controler("consentement : le libellé coche et décoche la case", coche and not case.isChecked())
    # Coordonnées complètes sans accord : refusé, seule la case est signalée
    cliquer("Suivant")
    QApplication.processEvents()
    visibles = sorted(cle for cle, erreur in page.erreurs.items() if erreur.isVisible())
    controler(
        "accord de contact obligatoire : accueil refusé sans la case",
        parcours().etape == 0 and visibles == ["accepte_contact"],
        visibles,
    )
    QTest.mouseClick(page.accepte_contact.libelle, Qt.MouseButton.LeftButton)
    controler(
        "case cochée : son erreur disparaît", case.isChecked() and not page.erreurs["accepte_contact"].isVisible()
    )
    capture("02-accueil-rempli")
    cliquer("Suivant")


@etape(1500)
def panneau_vide() -> None:
    from mutafriches.core import reglages
    from mutafriches.core.client_api import url_api
    from mutafriches.core.declaration import origine_declaree

    controler(
        "structure déclarée à l'API locale, utilisateur enregistré",
        parcours().etape == 1
        and parcours().utilisateur.structure == "CC du Pays de Montereau"
        and parcours().utilisateur.resume.startswith("Camille Martin · ")
        and parcours().utilisateur.domaine == "www.cc-montereau.fr"
        and parcours().utilisateur.accepte_contact
        and origine_declaree(url_api(), parcours().utilisateur.declaration()) == "https://www.cc-montereau.fr",
        reglages.DECLARATIONS.value(),
    )
    controler("bouton Analyser inactif", not any(b.isEnabled() for b in boutons("Analyser mes")))
    controler(
        "structure déclarée : coordonnées verrouillées, plus de lien « Modifier »",
        parcours().coordonnees_verrouillees and not boutons("Modifier"),
    )
    controler("accueil : pas de pied vide", not dock().pages[0].pied.isVisible())
    # Le modèle de fichier se télécharge depuis l'infobulle du champ, ouverte au clic
    from mutafriches.ui.widgets import BoutonAide

    aide = next(b for b in dock().pages[1].contenu.findChildren(BoutonAide) if b.isVisible())
    QTest.mouseClick(aide, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    liens = [b.text() for b in aide.bulle.findChildren(QPushButton)] if aide.bulle is not None else []
    controler(
        "infobulle du fichier : lien de téléchargement du modèle vide",
        liens == ["Télécharger un modèle de fichier vide"],
        liens,
    )
    if aide.bulle is not None:
        # Fenêtre à part : absente d'une capture de la fenêtre principale
        aide.bulle.grab().save(str(CAPTURES / "03b-infobulle-fichier-exemple.png"))
        aide.bulle.close()
    capture("03-import-vide")


@etape()
def fichier_avec_erreurs() -> None:
    from mutafriches.ui import contenus

    contexte["couches_avant_depot"] = len(QgsProject.instance().mapLayers())
    champ = dock().pages[1].fichier.lineEdit()
    controler(
        "champ de fichier vide : il annonce le glisser-déposer",
        champ.text() == "" and champ.placeholderText() == contenus.DEPOT_FICHIER and champ.acceptDrops(),
        champ.placeholderText(),
    )
    accepte = deposer(champ, FICHIER_CNIG_EXEMPLE)
    controler(
        "fichier CNIG lâché dans le champ : lu comme un fichier choisi",
        accepte and parcours().fichier == FICHIER_CNIG_EXEMPLE and champ.text() == str(FICHIER_CNIG_EXEMPLE),
        (accepte, parcours().fichier, champ.text()),
    )
    # Un format refusé par le champ remonte au panneau, qui répond lui-même : QGIS n'en fait pas une couche
    notes = SORTIE / "notes.txt"
    notes.write_text("Ce fichier n'est pas un inventaire.", encoding="utf-8")
    accepte = deposer(champ, notes)
    lecture = parcours().lecture
    refus = [p.message for p in lecture.bloquants] if lecture is not None else []
    controler(
        "fichier d'un autre format lâché sur le panneau : refusé par le panneau, en clair",
        accepte and parcours().fichier == notes and any("Format non pris en charge" in r for r in refus),
        (accepte, parcours().fichier, refus),
    )
    # À côté du champ, sur le logo : tout le panneau prend le fichier à l'étape de l'import
    logo = next(e for e in dock().findChildren(QLabel) if e.accessibleName() == "Mutafriches")
    accepte = deposer(logo, FICHIER_CNIG_ERREURS)
    controler(
        "fichier CNIG lâché à côté du champ : lu par le panneau, affiché dans le champ",
        accepte and parcours().fichier == FICHIER_CNIG_ERREURS and champ.text() == str(FICHIER_CNIG_ERREURS),
        (accepte, parcours().fichier, champ.text()),
    )
    lecture = parcours().lecture
    controler(
        "lignes en erreur écartées, fichier envoyable",
        lecture is not None and lecture.valide and len(lecture.sites_ko) == 6,
    )


@etape(800)
def modele() -> None:
    capture("04-fichier-lignes-en-erreur")
    # QGIS ouvre un fichier qu'il reçoit après un court délai : contrôlé une étape plus tard
    messages = [m.text() for m in iface.messageBar().items()]
    controler(
        "fichiers lâchés sur le panneau : QGIS n'en a fait ni couche ni message",
        len(QgsProject.instance().mapLayers()) == contexte["couches_avant_depot"]
        and not any("notes.txt" in m for m in messages),
        (len(QgsProject.instance().mapLayers()), messages),
    )
    libelles = [b.text() for b in boutons("") if b.isVisible()]
    controler(
        "sites KO : envoi sous la liste, avec rechargement du fichier",
        "Analyser les 4 sites OK" in libelles
        and "Charger de nouveau le fichier" in libelles
        and not any(x.startswith("Analyser mes") for x in libelles),
        libelles,
    )
    titres = [e.titre.text() for e in dock().findChildren(Encadre) if e.isVisible()]
    controler(
        "contrôle : un encadré pour les sites KO, un pour les sites OK",
        titres == ["6 sites KO (comportant des erreurs)", "4 sites OK"],
        titres,
    )
    chemin = parcours().enregistrer_modele(str(SORTIE / "modele-friches-cnig.csv"))
    controler(
        "modèle CNIG copié : colonnes seules",
        chemin is not None and len(chemin.read_text(encoding="utf-8-sig").strip().splitlines()) == 1,
    )
    parcours().choisir_fichier(str(chemin))
    controler(
        "modèle vide envoyé tel quel : refusé au contrôle",
        not parcours().pret_a_envoyer and not parcours().lecture.sites and bool(parcours().lecture.bloquants),
    )
    capture("04b-modele-vide-refuse")
    refuse = parcours().enregistrer_modele(str(SORTIE / "dossier-absent" / "modele.csv"))
    controler("dossier inaccessible : message, pas d'exception", refuse is None)
    iface.messageBar().clearWidgets()


def ecrire_table(chemin: Path, nom: str, definition: str, valeurs: list[object], wkt: str = "") -> None:
    """Ajoute une feuille ou une couche d'une entité, écrite par QGIS comme le ferait un export."""
    memoire = QgsVectorLayer(definition, nom, "memory")
    entite = QgsFeature(memoire.fields())
    entite.setAttributes(valeurs)
    if wkt:
        entite.setGeometry(QgsGeometry.fromWkt(wkt))
    memoire.dataProvider().addFeatures([entite])
    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName = {".xlsx": "XLSX", ".gpkg": "GPKG"}[chemin.suffix]
    options.layerName = nom
    if chemin.exists():
        options.actionOnExistingFile = QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer
    QgsVectorFileWriter.writeAsVectorFormatV3(memoire, str(chemin), QgsCoordinateTransformContext(), options)


@etape()
def geopackage() -> None:
    # Couche de polygones sans colonne geompoint, comme le fichier national de Cartofriches
    chemin = SORTIE / "friches.gpkg"
    chemin.unlink(missing_ok=True)
    champs = "&".join(f"field={c}:string" for c in ("site_id", "site_nom", "comm_insee", "unite_fonciere_refcad"))
    polygone = "MULTIPOLYGON(((688000 6810000,688100 6810000,688100 6810100,688000 6810000)))"
    site: list[object] = ["77305_1", "XELLA", "77305", "{77305000AB0160,77305000AB0161}"]
    ecrire_table(chemin, "friches_surfaces", f"MultiPolygon?crs=EPSG:2154&{champs}", site, polygone)
    parcours().choisir_fichier(str(chemin))
    lecture = parcours().lecture
    controler(
        "GeoPackage : la géométrie tient lieu de geompoint",
        lecture is not None
        and lecture.valide
        and [s.parcelles for s in lecture.sites_ok] == [["77305000AB0160", "77305000AB0161"]]
        and not lecture.problemes,
        ([p.message for p in lecture.problemes], [s.erreurs for s in lecture.sites]) if lecture is not None else None,
    )


@etape()
def classeur() -> None:
    # Une notice, puis la feuille des sites, toutes cellules en texte : l'en-tête que GDAL ne reconnaît pas
    chemin = SORTIE / "friches.xlsx"
    chemin.unlink(missing_ok=True)
    colonnes = ("site_id", "site_nom", "comm_insee", "unite_fonciere_refcad", "geompoint")
    site: list[object] = ["77305_1", "XELLA", "77305", "77305000AB0160", "POINT(2.95 48.38)"]
    ecrire_table(chemin, "Notice", "none?field=texte:string", ["Une ligne par site"])
    ecrire_table(chemin, "Sites", "none?" + "&".join(f"field={c}:string" for c in colonnes), site)
    parcours().choisir_fichier(str(chemin))
    lecture = parcours().lecture
    controler(
        "classeur Excel à deux feuilles : la feuille des sites est lue",
        lecture is not None and lecture.valide and [s.site_id for s in lecture.sites_ok] == ["77305_1"],
        [p.message for p in lecture.problemes] if lecture is not None else None,
    )


@etape(800)
def feuille_annoncee() -> None:
    capture("04c-classeur-feuille-lue")
    remarques = [e.contenu.text() for e in dock().findChildren(Encadre) if e.isVisible()]
    controler(
        "contrôle : la feuille lue est annoncée",
        remarques == ["Feuille lue : « Sites » (le classeur en compte 2)."],
        remarques,
    )
    formats = [e.text() for e in dock().pages[1].contenu.findChildren(QLabel) if e.isVisible()]
    controler("formats acceptés affichés sous le champ", any("Excel (.xlsx)" in f for f in formats), formats[:6])


@etape()
def exemple() -> None:
    parcours().nouvelle_analyse()
    parcours().choisir_fichier(str(FICHIER_CNIG_EXEMPLE))
    lecture = parcours().lecture
    controler("28 sites lus", lecture is not None and lecture.valide and len(lecture.sites_ok) == 28)


@etape(800)
def origine_refusee() -> None:
    capture("05-fichier-valide")
    titres = [e.titre.text() for e in dock().findChildren(Encadre) if e.isVisible()]
    controler("fichier sans erreur : le seul encadré des sites OK", titres == ["28 sites OK"], titres)
    controler(
        "API locale désignée au lancement, signalée au bandeau",
        "Environnement de test" in dock().bandeau.text() and dock().bandeau.isVisible(),
        dock().bandeau.text(),
    )
    from mutafriches.core.client_api import url_api
    from mutafriches.core.declaration import memoriser

    # Origine mémorisée que l'API ne connaît pas (domaine révoqué, registre vidé)
    memoriser(url_api(), parcours().utilisateur.declaration(), "https://autre.exemple.fr")
    cliquer("Analyser mes 28 sites")


@etape(2500)
def acces_refuse() -> None:
    erreur = parcours().erreur_api
    controler(
        "accès refusé signalé, retour à l'import",
        erreur is not None and "Accès refusé" in erreur.message and parcours().etape == 1,
        erreur,
    )
    capture("05b-acces-refuse")
    from mutafriches.core.client_api import url_api
    from mutafriches.core.declaration import origine_declaree

    controler(
        "origine refusée oubliée : la prochaine analyse redéclare",
        origine_declaree(url_api(), parcours().utilisateur.declaration()) == "",
    )
    controler(
        "accès refusé : le domaine redevient modifiable par le lien « Modifier »",
        not parcours().coordonnees_verrouillees and bool(boutons("Modifier")),
    )
    cliquer("Analyser mes 28 sites")


@etape(900)
def attente() -> None:
    traites, total = parcours().avancement
    controler(
        "analyse réelle en cours avec avancement",
        parcours().analyse_en_cours and total == 28 and 0 < traites < 28,
        (traites, total),
    )
    # Lâché en pleine analyse : le panneau le garde pour lui (QGIS n'en fait pas une table) sans changer de fichier
    en_cours = parcours().fichier
    logo = next(e for e in dock().findChildren(QLabel) if e.accessibleName() == "Mutafriches")
    accepte = deposer(logo, FICHIER_CNIG_ERREURS)
    controler(
        "fichier lâché pendant l'analyse : sans effet sur l'analyse en cours",
        accepte and parcours().fichier == en_cours and parcours().analyse_en_cours,
        (accepte, parcours().fichier),
    )
    capture("06-analyse-en-cours")


@etape(9000)
def resultats() -> None:
    p = parcours()
    controler("résultats affichés", p.etape == 2 and p.synthese is not None and p.synthese.nombre_sites == 28)
    noms = [c.name() for c in QgsProject.instance().mapLayers().values()]
    controler(
        "deux couches créées", any("Mutabilité" in n for n in noms) and any("Qualification" in n for n in noms), noms
    )
    controler("étiquettes activées", p.couche_mutabilite.labelsEnabled())
    regles = p.couche_qualification.conditionalStyles().fieldStyles("pollution")
    controler("table de qualification : critères inconnus mis en évidence", len(regles) == 1)
    libelles = [b.text() for b in boutons("")]
    controler(
        "tableau de bord : lien de fiabilité, tables au pied, autre inventaire près du logo",
        "Améliorer la fiabilité" in libelles
        and "Voir table de mutabilité" in libelles
        and "Voir table de qualification" in libelles
        and dock().autre_inventaire.isVisible(),
        libelles,
    )
    # Lien suivi : intercepté au lieu d'ouvrir le navigateur du poste
    from qgis.PyQt.QtCore import QObject, QUrl, pyqtSlot
    from qgis.PyQt.QtGui import QDesktopServices

    class Capteur(QObject):
        def __init__(self) -> None:
            super().__init__()
            self.urls: list[str] = []

        @pyqtSlot(QUrl)
        def ouvrir(self, url: QUrl) -> None:
            self.urls.append(url.toString())

    capteur = Capteur()
    contexte["capteur"] = capteur
    QDesktopServices.setUrlHandler("https", capteur, "ouvrir")
    try:
        cliquer("Comprendre les résultats")
    finally:
        QDesktopServices.unsetUrlHandler("https")
    controler(
        "comprendre les résultats : doc web de production, visite marquée qgis",
        capteur.urls == ["https://mutafriches.beta.gouv.fr/comprendre-les-analyses?source=qgis&ref=tableau-de-bord"],
        capteur.urls,
    )
    textes = [e.text() for e in dock().pages[2].contenu.findChildren(QLabel) if e.isVisible()]
    controler(
        "tableau de bord : ni commune, ni provenance, ni bloc « attention »",
        not any("77305" in t or "analyse du" in t or "attention" in t for t in textes),
    )


@etape(4000)
def table_mutabilite() -> None:
    capture("07-resultats-carte")
    barre = dock().defilement.verticalScrollBar()
    for numero, position in enumerate((0.5, 1.0), start=1):
        barre.setValue(int(barre.maximum() * position))
        capture(f"07{'abc'[numero - 1]}-tableau-de-bord-{numero}")
    barre.setValue(0)
    cliquer("Voir table de mutabilité")


@etape(1500)
def site_sur_la_carte() -> None:
    table = dock_titre("Mutabilité")
    if table is not None:
        table.close()
    premier = parcours().synthese.sites_forte_compatibilite[0]
    avant = iface.mapCanvas().scale()
    cliquer_accessible(f"Voir sur la carte : {premier.nom}")
    couche = parcours().couche_mutabilite
    controler(
        "site sélectionné sur la carte",
        couche.selectedFeatureCount() == 1 and iface.mapCanvas().scale() < avant,
        (couche.selectedFeatureCount(), avant, iface.mapCanvas().scale()),
    )


@etape(2500)
def capture_site() -> None:
    capture("07d-site-selectionne")
    parcours().couche_mutabilite.removeSelection()
    parcours().zoomer()
    cliquer("Voir table de mutabilité")


@etape(1500)
def capture_table() -> None:
    table = dock_titre("Mutabilité")
    controler(
        "table attributaire mutabilité ancrée en bas",
        table is not None,
        [d.windowTitle() for d in iface.mainWindow().findChildren(QDockWidget) if d.isVisible()],
    )
    if table is not None:
        iface.mainWindow().resizeDocks([table], [360], Qt.Orientation.Vertical)
        capture("08-table-mutabilite")
        table.close()
    cliquer("Voir table de qualification")


@etape(1500)
def capture_table_qualification() -> None:
    table = dock_titre("Qualification")
    controler("table attributaire qualification ancrée en bas", table is not None)
    if table is not None:
        iface.mainWindow().resizeDocks([table], [360], Qt.Orientation.Vertical)
        capture("09-table-qualification")
        table.close()
    cliquer("Améliorer la fiabilité")


@etape(1500)
def capture_ameliorer_fiabilite() -> None:
    table = dock_titre("Qualification")
    colonnes = [c.name for c in parcours().couche_qualification.attributeTableConfig().columns()]
    controler(
        "améliorer la fiabilité : table de qualification ouverte, critères de terrain en tête",
        table is not None and colonnes[:3] == ["site_id", "site_nom", "proprietaire"],
        colonnes[:4],
    )
    if table is not None:
        iface.mainWindow().resizeDocks([table], [360], Qt.Orientation.Vertical)
        capture("09b-ameliorer-la-fiabilite")
        table.close()
    iface.messageBar().clearWidgets()


@etape()
def nouvelle_analyse() -> None:
    cliquer("Analyser un autre inventaire")
    controler("retour à l'import", parcours().etape == 1 and parcours().lecture is None)


# --- Second passage : fichier avec lignes en erreur, pour l'alerte « attention » -------------


@etape()
def envoyer_fichier_erreurs() -> None:
    parcours().choisir_fichier(str(FICHIER_CNIG_ERREURS))
    cliquer("Analyser les 4 sites OK")


@etape(4000)
def resultats_avec_alertes() -> None:
    p = parcours()
    controler(
        "4 sites analysés, 6 lignes écartées",
        p.etape == 2 and p.synthese.nombre_sites == 4 and len(p.lignes_ecartees) == 6,
    )
    alertes = [m.text() for m in iface.messageBar().items() if m.level() == Qgis.MessageLevel.Warning]
    controler(
        "sites non analysés signalés dans la barre de messages de QGIS",
        any("6 sites non analysés" in a for a in alertes),
        alertes,
    )
    iface.messageBar().clearWidgets()


@etape(2500)
def capture_alertes() -> None:
    capture("10-resultats-avec-alertes")
    barre = dock().defilement.verticalScrollBar()
    barre.setValue(barre.maximum())
    capture("10b-sites-a-reprendre")
    cliquer("Analyser un autre inventaire")


@etape()
def reglages_en_lecture_seule() -> None:
    from mutafriches.core import reglages
    from mutafriches.ui import contenus

    p = parcours()
    page = plugin().options.createWidget(None)
    contexte["page"] = page
    controler(
        "page d'options : ni environnement, ni mode développeur, ni champ de saisie",
        not hasattr(page, "environnement") and not hasattr(page, "dev") and not page.findChildren(QLineEdit),
    )
    controler(
        "page d'options : coordonnées déclarées affichées, verrou expliqué",
        page.structure.text() == "CC du Pays de Montereau"
        and page.type_structure.text() == "Collectivité territoriale"
        and page.domaine.text() == "www.cc-montereau.fr"
        and page.mail.text() == "sig@exemple.fr"
        and page.accepte_contact.text() == contenus.ACCORD_DONNE
        and page.aide_informations.text() == contenus.AIDE_OPTION_INFORMATIONS,
        (page.structure.text(), page.domaine.text(), page.accepte_contact.text(), page.aide_informations.text()),
    )
    # Le fond de carte est le seul réglage modifiable
    page.fond_osm.setChecked(False)
    page.apply()
    controler(
        "réglages appliqués : fond de carte enregistré, coordonnées inchangées et verrouillées",
        p.utilisateur.accepte_contact
        and p.utilisateur.structure == "CC du Pays de Montereau"
        and p.coordonnees_verrouillees
        and p.etape == 1
        and not boutons("Modifier")
        and not reglages.FOND_OSM.value(),
        (p.utilisateur.accepte_contact, p.coordonnees_verrouillees, p.etape),
    )
    controler("production : aucun lien de mode ni de réglages dans le panneau", not boutons("Passer en mode"))


@etape()
def accord_exige_apres_coup() -> None:
    from mutafriches.core import reglages
    from mutafriches.ui.accueil import charger_utilisateur

    # Structure déclarée par une version où l'accord était facultatif
    p = parcours()
    reglages.ACCEPTE_CONTACT.setValue(False)
    p.utilisateur = charger_utilisateur()
    p.choisir_fichier(str(FICHIER_CNIG_ERREURS))
    cliquer("Analyser les 4 sites OK")
    page = dock().pages[0]
    controler(
        "accord manquant : retour à l'accueil, coordonnées verrouillées, seule la case à cocher",
        p.etape == 0
        and p.coordonnees_verrouillees
        and not page.structure.isEnabled()
        and not page.mail.isEnabled()
        and page.accepte_contact.case.isEnabled()
        and page.erreurs["accepte_contact"].isVisible(),
        (p.etape, p.coordonnees_verrouillees),
    )
    capture("12-accord-a-donner")
    QTest.mouseClick(page.accepte_contact.libelle, Qt.MouseButton.LeftButton)
    cliquer("Suivant")


@etape(1500)
def accord_donne() -> None:
    p = parcours()
    controler(
        "accord donné : retour à l'envoi, structure redéclarée avec l'accord",
        p.etape == 1 and p.utilisateur.accepte_contact and p.coordonnees_verrouillees,
        (p.etape, p.utilisateur.accepte_contact),
    )


@etape(600)
def options_dans_qgis() -> None:
    # La vraie fenêtre Options de QGIS, ouverte comme par le menu Extensions › Mutafriches
    def saisir() -> None:
        fenetre = QApplication.activeModalWidget()
        controler(
            "fenêtre Options ouverte sur la page Mutafriches",
            fenetre is not None and fenetre.findChild(QWidget, "mutafrichesOptions") is not None,
        )
        if fenetre is not None:
            fenetre.resize(1300, 900)
            QApplication.processEvents()
            fenetre.grab().save(str(CAPTURES / "11-page-options.png"))
            fenetre.reject()

    QTimer.singleShot(1500, saisir)
    parcours().ouvrir_reglages()


@etape(600)
def remise_a_zero() -> None:
    from mutafriches.core import reglages

    reglages.effacer_utilisateur()
    reglages.FOND_OSM.remove()


@etape(600)
def reinstaller() -> None:
    """Même version réinstallée par l'installateur de QGIS, comme par l'écran « Installer depuis un ZIP »."""
    import pyplugin_installer

    iface.messageBar().clearWidgets()
    plugin().action.setChecked(False)
    contexte["extension_avant"] = plugin()
    pyplugin_installer.instance().installFromZipFile(str(ZIP))


@etape(1500)
def reinstallation_confirmee() -> None:
    # QGIS 3.40 ne renvoie rien de l'installation : la preuve est une extension rechargée
    controler("réinstallation par QGIS : extension rechargée", plugin() is not contexte["extension_avant"])
    controler(
        "réinstallation de la même version : panneau rouvert et message",
        plugin().action.isChecked() and dock() is not None and dock().isVisible() and len(confirmations()) == 1,
        confirmations(),
    )
    capture("13-installation-confirmee")


def terminer() -> None:
    (SORTIE / f"rapport-{PHASE}.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8")
    # Les couches mémoire déclenchent sinon une question à la fermeture
    QgsProject.instance().removeAllMapLayers()
    QgsProject.instance().setDirty(False)
    iface.actionExit().trigger()


def suivante(index: int = 0) -> None:
    if index >= len(etapes):
        terminer()
        return
    delai, fonction = etapes[index]

    def executer() -> None:
        try:
            fonction()
        except Exception:
            rapport["erreurs"].append({"etape": fonction.__name__, "trace": traceback.format_exc()})  # type: ignore[union-attr]
            capture(f"erreur-{fonction.__name__}")
            terminer()
            return
        suivante(index + 1)

    QTimer.singleShot(delai, executer)


suivante()
