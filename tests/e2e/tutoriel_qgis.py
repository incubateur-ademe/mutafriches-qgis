"""Captures du tutoriel web, jouées dans une vraie session QGIS contre l'API réelle.

Lancé par scripts/captures-tutoriel.sh. Parcours nominal seulement : installation, accueil,
modèle de fichier, contrôle, analyse, carte, tables, fiabilité, site sur la carte, réglages.
Images en WebP, 1600 px de large, noms stables repris par la page web.
"""

import json
import os
import traceback
from collections.abc import Callable
from pathlib import Path

import qgis.utils
from qgis.core import QgsProject, QgsSettings
from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtGui import QPainter, QPixmap
from qgis.PyQt.QtTest import QTest
from qgis.PyQt.QtWidgets import QApplication, QDockWidget, QPushButton, QWidget

SORTIE = Path(os.environ["MF_TUTORIEL_SORTIE"])
RAPPORT = Path(os.environ["MF_TUTORIEL_RAPPORT"])
# Captures hors tutoriel (bandeau de l'environnement de test, réservé à l'équipe) : jamais dans la page web
HORS_PAGE = Path(os.environ.get("MF_TUTORIEL_HORS_PAGE", str(RAPPORT.parent)))
# Jeux d'essai du dépôt (tests/donnees), hors du ZIP installé dans le profil
DONNEES = Path(os.environ["MF_DONNEES"])
FICHIER_CNIG_EXEMPLE = DONNEES / "friches-cnig-montereau.csv"
FICHIER_CNIG_ERREURS = DONNEES / "friches-cnig-erreurs.csv"
LARGEUR = 1600
DELAI_ANALYSE_S = 600
iface = qgis.utils.iface
rapport: dict[str, object] = {"captures": [], "erreurs": [], "notes": []}
etapes: list[tuple[int, Callable[[], None]]] = []


def plugin():  # type: ignore[no-untyped-def]
    return qgis.utils.plugins["mutafriches"]


def parcours():  # type: ignore[no-untyped-def]
    return plugin().parcours


def dock() -> QWidget:
    return plugin().dock


def enregistrer(image: QPixmap, nom: str) -> None:
    reduite = image.scaledToWidth(LARGEUR, Qt.TransformationMode.SmoothTransformation)
    reduite.setDevicePixelRatio(1)
    chemin = SORTIE / f"{nom}.webp"
    if not reduite.save(str(chemin), "webp", 82):
        raise RuntimeError(f"Capture non enregistrée : {chemin}")
    rapport["captures"].append(chemin.name)  # type: ignore[union-attr]


def fenetre_principale(avec_bandeau: bool = False) -> QPixmap:
    taille = iface.mainWindow().size()
    if (taille.width(), taille.height()) != (1600, 1000):
        raise AssertionError(f"Fenêtre QGIS en {taille.width()}x{taille.height()}, 1600x1000 attendu")
    # Le tutoriel montre l'extension telle qu'en production : pas de bandeau d'environnement
    dock().bandeau.setVisible(avec_bandeau)
    QApplication.processEvents()
    return iface.mainWindow().grab()


def capture(nom: str) -> None:
    enregistrer(fenetre_principale(), nom)


def capture_hors_page(nom: str, avec_bandeau: bool) -> None:
    image = fenetre_principale(avec_bandeau).scaledToWidth(LARGEUR, Qt.TransformationMode.SmoothTransformation)
    HORS_PAGE.mkdir(parents=True, exist_ok=True)
    if not image.save(str(HORS_PAGE / f"{nom}.png")):
        raise RuntimeError(f"Capture non enregistrée : {nom}")
    rapport["notes"].append(f"Hors tutoriel : {HORS_PAGE / (nom + '.png')}")  # type: ignore[union-attr]


def cliquer(libelle: str) -> None:
    QApplication.processEvents()
    bouton = next(
        (
            b
            for b in dock().findChildren(QPushButton)
            if b.isVisible() and b.isEnabled() and b.text().strip().startswith(libelle)
        ),
        None,
    )
    if bouton is None:
        raise AssertionError(f"Bouton introuvable : {libelle}")
    QTest.mouseClick(bouton, Qt.MouseButton.LeftButton)


def cliquer_accessible(nom: str) -> None:
    QApplication.processEvents()
    bouton = next((b for b in dock().findChildren(QPushButton) if b.isVisible() and b.accessibleName() == nom), None)
    if bouton is None:
        raise AssertionError(f"Bouton introuvable : {nom}")
    QTest.mouseClick(bouton, Qt.MouseButton.LeftButton)


def table_ancree(fragment: str) -> QDockWidget | None:
    QApplication.processEvents()
    ancre = next(
        (d for d in iface.mainWindow().findChildren(QDockWidget) if d.isVisible() and fragment in d.windowTitle()), None
    )
    if ancre is not None:
        return ancre
    # Table ouverte en fenêtre malgré le réglage du profil : on l'ancre en bas pour la capture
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
    ancre.setWidget(fenetre)
    iface.mainWindow().addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, ancre)
    QApplication.processEvents()
    return ancre


def etape(delai_ms: int = 600) -> Callable[[Callable[[], None]], Callable[[], None]]:
    def decorer(fonction: Callable[[], None]) -> Callable[[], None]:
        etapes.append((delai_ms, fonction))
        return fonction

    return decorer


@etape(1500)
def preparer() -> None:
    # Taille fixe, même si QGIS s'ouvre maximisé ou en plein écran : sinon le texte des captures rétrécit
    fenetre = iface.mainWindow()
    fenetre.showNormal()
    fenetre.setFixedSize(1600, 1000)
    QgsSettings().remove("plugins/mutafriches/utilisateur")
    QgsSettings().setValue("qgis/dockAttributeTable", True)
    for nom in ("Browser", "Browser2"):
        explorateur = iface.mainWindow().findChild(QDockWidget, nom)
        if explorateur is not None:
            explorateur.hide()
    iface.messageBar().clearWidgets()


@etape(1500)
def installation() -> None:
    # Fenêtre modale du gestionnaire d'extensions, onglet « Installer depuis un ZIP »
    def saisir() -> None:
        fenetre = QApplication.activeModalWidget()
        try:
            if fenetre is None:
                rapport["notes"].append("Gestionnaire d'extensions non capturé (fenêtre absente).")  # type: ignore[union-attr]
                return
            fenetre.resize(1100, 700)
            QApplication.processEvents()
            enregistrer(fenetre.grab(), "01-installer-depuis-un-zip")
        finally:
            if fenetre is not None:
                fenetre.close()

    QTimer.singleShot(2500, saisir)
    try:
        # Onglets : toutes, installées, non installées, à mettre à jour, nouvelles, invalides, ZIP
        iface.pluginManagerInterface().showPluginManager(6)
    except Exception:
        rapport["notes"].append("Gestionnaire d'extensions non capturé : " + traceback.format_exc(limit=1))  # type: ignore[union-attr]


@etape(1500)
def ouvrir() -> None:
    # Aucun cadrage forcé : les captures montrent ce que voit l'utilisateur à l'ouverture.
    # Profil neuf : l'extension a déjà ouvert son panneau, trigger() le refermerait
    plugin().action.setChecked(True)


@etape(2500)
def accueil() -> None:
    iface.mainWindow().resizeDocks([dock()], [440], Qt.Orientation.Horizontal)
    iface.messageBar().clearWidgets()
    page = dock().pages[0]
    page.prenom.setText("Camille")
    page.nom.setText("Martin")
    page.structure.setText("CC du Pays de Montereau")
    page.type_structure.setCurrentIndex(page.type_structure.findData("collectivite"))
    page.domaine.setText("cc-montereau.fr")
    page.mail.setText("sig@exemple.fr")
    # Exigée pour passer l'accueil
    page.accepte_contact.case.setChecked(True)
    capture("02-se-presenter")
    # Reprise de cette seule capture (MF_TUTORIEL_ETAPES=4) : aucune déclaration envoyée à l'API
    if etapes[-1][1] is not accueil:
        cliquer("Suivant")


def attendre_import() -> None:
    """Patiente jusqu'à la page d'envoi : la déclaration à l'API n'a pas de durée garantie."""
    p = parcours()
    contexte["attente_import"] = contexte.get("attente_import", 0) + 1
    if p.etape == 1 and not p.declaration_en_cours:
        suivante(contexte["index"] + 1)
    elif p.erreur_declaration or p.erreurs_accueil or contexte["attente_import"] > 30:
        raise AssertionError(f"Accueil non validé : {p.erreur_declaration or p.erreurs_accueil or 'délai dépassé'}")
    else:
        QTimer.singleShot(1000, lambda: garder(attendre_import))


etapes.append((500, attendre_import))


@etape(1000)
def modele_de_fichier() -> None:
    from mutafriches.ui.widgets import BoutonAide

    dock().bandeau.hide()
    QApplication.processEvents()
    aide = next(b for b in dock().pages[1].contenu.findChildren(BoutonAide) if b.isVisible())
    QTest.mouseClick(aide, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    image = fenetre_principale()
    if aide.bulle is None:
        raise AssertionError("Infobulle du fichier de sites non ouverte")
    # La bulle est une fenêtre à part, absente de la capture de la fenêtre principale :
    # elle y est reportée à sa position réelle
    position = aide.bulle.mapToGlobal(aide.bulle.rect().topLeft()) - iface.mainWindow().mapToGlobal(
        iface.mainWindow().rect().topLeft()
    )
    peintre = QPainter(image)
    peintre.drawPixmap(position, aide.bulle.grab())
    peintre.end()
    aide.bulle.close()
    enregistrer(image, "03-modele-de-fichier")


@etape()
def fichier_avec_erreurs() -> None:
    parcours().choisir_fichier(str(FICHIER_CNIG_ERREURS))


@etape(1000)
def controle() -> None:
    capture("04-controle-ligne-a-ligne")
    parcours().choisir_fichier(str(FICHIER_CNIG_EXEMPLE))


@etape(1000)
def envoyer() -> None:
    capture("05-fichier-pret")
    capture_hors_page("bandeau-test-avec", avec_bandeau=True)
    capture_hors_page("bandeau-test-sans", avec_bandeau=False)
    cliquer("Analyser mes 28 sites")
    contexte["captures_analyse"] = 0
    contexte["depart"] = 0


contexte: dict[str, int] = {}


def attendre_resultats() -> None:
    """Patiente jusqu'aux résultats de l'API, en capturant l'avancement une fois vers le tiers."""
    p = parcours()
    contexte["depart"] += 1
    traites, total = p.avancement
    if p.analyse_en_cours and not contexte["captures_analyse"] and total and traites >= max(1, total // 3):
        capture("06-analyse-en-cours")
        contexte["captures_analyse"] = 1
    if p.etape == 2:
        suivante(contexte["index"] + 1)
    elif p.erreur_api is not None or not p.analyse_en_cours or contexte["depart"] > DELAI_ANALYSE_S:
        raise AssertionError(f"Analyse non aboutie : {p.erreur_api.message if p.erreur_api else 'délai dépassé'}")
    else:
        QTimer.singleShot(1000, lambda: garder(attendre_resultats))


etapes.append((1000, attendre_resultats))


@etape(5000)
def resultats() -> None:
    p = parcours()
    rapport["notes"].append(f"{p.synthese.nombre_sites} sites analysés, {len(p.echecs)} en échec : {p.echecs[:3]}")  # type: ignore[union-attr]
    capture("07-carte-et-tableau-de-bord")
    cliquer("Voir table de mutabilité")


@etape(2000)
def table_mutabilite() -> None:
    table = table_ancree("Mutabilité")
    if table is not None:
        iface.mainWindow().resizeDocks([table], [360], Qt.Orientation.Vertical)
        capture("10-table-mutabilite")
        table.close()
    cliquer("Voir table de qualification")


@etape(2000)
def table_qualification() -> None:
    table = table_ancree("Qualification")
    # Pas de capture : la page web montre cette table par « Améliorer la fiabilité » (13)
    if table is not None:
        table.close()
    cliquer("Améliorer la fiabilité")


@etape(2000)
def ameliorer_la_fiabilite() -> None:
    table = table_ancree("Qualification")
    if table is None:
        raise AssertionError("Table de qualification non ouverte par « Améliorer la fiabilité »")
    iface.mainWindow().resizeDocks([table], [360], Qt.Orientation.Vertical)
    capture("13-ameliorer-la-fiabilite")
    table.close()
    iface.messageBar().clearWidgets()
    barre = dock().defilement.verticalScrollBar()
    barre.setValue(barre.maximum())
    premier = parcours().synthese.sites_forte_compatibilite
    if premier:
        cliquer_accessible(f"Voir sur la carte : {premier[0].nom}")


@etape(3500)
def site_sur_la_carte() -> None:
    capture("12-site-sur-la-carte")
    parcours().couche_mutabilite.removeSelection()


@etape(1000)
def reglages() -> None:
    def saisir() -> None:
        fenetre = QApplication.activeModalWidget()
        try:
            if fenetre is None or fenetre.findChild(QWidget, "mutafrichesOptions") is None:
                raise AssertionError("Fenêtre Options absente ou hors de la page Mutafriches")
            fenetre.resize(1400, 875)
            QApplication.processEvents()
            enregistrer(fenetre.grab(), "14-reglages")
        finally:
            if fenetre is not None:
                fenetre.reject()

    QTimer.singleShot(2000, lambda: garder(saisir))
    cliquer("Analyser un autre inventaire")
    parcours().ouvrir_reglages()
    QgsSettings().remove("plugins/mutafriches/utilisateur")


def terminer() -> None:
    RAPPORT.write_text(json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8")
    QgsProject.instance().removeAllMapLayers()
    QgsProject.instance().setDirty(False)
    iface.actionExit().trigger()


def garder(fonction: Callable[[], None]) -> None:
    try:
        fonction()
    except Exception:
        rapport["erreurs"].append({"etape": fonction.__name__, "trace": traceback.format_exc()})  # type: ignore[union-attr]
        terminer()


def suivante(index: int = 0) -> None:
    if index >= len(etapes):
        terminer()
        return
    delai, fonction = etapes[index]
    contexte["index"] = index

    def executer() -> None:
        try:
            fonction()
        except Exception:
            rapport["erreurs"].append({"etape": fonction.__name__, "trace": traceback.format_exc()})  # type: ignore[union-attr]
            terminer()
            return
        # Les attentes enchaînent elles-mêmes, une fois la page d'envoi ou les résultats affichés
        if fonction not in (attendre_import, attendre_resultats):
            suivante(index + 1)

    QTimer.singleShot(delai, executer)


# Reprise d'une seule capture sans rejouer l'analyse : MF_TUTORIEL_ETAPES=2 s'arrête après l'installation
if os.environ.get("MF_TUTORIEL_ETAPES"):
    del etapes[int(os.environ["MF_TUTORIEL_ETAPES"]) :]
suivante()
