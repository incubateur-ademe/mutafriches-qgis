import os
import unittest
from dataclasses import replace

import serveur_factice
from _donnees import FICHIER_CNIG_EXEMPLE
from _qgis import RACINE  # noqa: F401  (initialise QGIS)
from qgis.core import QgsSettings
from qgis.PyQt.QtCore import QEventLoop, QTimer

from mutafriches.core import reglages
from mutafriches.core.attributaire import site_depuis_api, synthese
from mutafriches.core.client_api import AnalyseInventaire, ErreurApi, ResultatSite, url_api
from mutafriches.core.cnig import SiteCnig, complementaires_depuis_cnig, lire_cnig
from mutafriches.core.declaration import (
    Declaration,
    DeclarationIntegrateur,
    ErreurDeclaration,
    hote_de_domaine,
    memoriser,
    origine_declaree,
    oublier,
)
from mutafriches.ui.accueil import Utilisateur, coordonnees_verrouillees

DECLARATION = Declaration(
    structure="CC du Pays de Montereau",
    type_structure="collectivite",
    domaine="cc-montereau.fr",
    prenom="Camille",
    nom="Martin",
    email="sig@exemple.fr",
)


def analyser(
    sites: list[SiteCnig], origine: str = reglages.ORIGINE_HISTORIQUE
) -> tuple[list[ResultatSite], ErreurApi | None, list[tuple[int, int]]]:
    boucle = QEventLoop()
    sortie: dict[str, object] = {}
    etapes: list[tuple[int, int]] = []

    def termine(resultats: list[ResultatSite], erreur: ErreurApi | None) -> None:
        sortie["resultats"], sortie["erreur"] = resultats, erreur
        boucle.quit()

    analyse = AnalyseInventaire(sites, lambda a, b: etapes.append((a, b)), termine, origine, "test", intervalle_ms=0)
    analyse.demarrer()
    QTimer.singleShot(20000, boucle.quit)
    boucle.exec()
    return sortie.get("resultats", []), sortie.get("erreur"), etapes  # type: ignore[return-value]


class TestClientApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.serveur = serveur_factice.demarrer()
        # Une autre API que la production ne se désigne que par l'environnement du processus
        os.environ[reglages.VARIABLE_API] = f"http://127.0.0.1:{cls.serveur.server_address[1]}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.serveur.shutdown()
        os.environ.pop(reglages.VARIABLE_API, None)

    def setUp(self) -> None:
        self.sites = lire_cnig(FICHIER_CNIG_EXEMPLE).sites_ok

    def test_inventaire_analyse_site_par_site(self) -> None:
        resultats, erreur, etapes = analyser(self.sites[:5])
        self.assertIsNone(erreur)
        self.assertEqual(len(resultats), 5)
        self.assertTrue(all(r.ok for r in resultats))
        self.assertEqual(etapes[0], (0, 5))
        self.assertEqual(etapes[-1], (5, 5))
        r = resultats[0]
        site = site_depuis_api(
            r.site.site_id, r.site.site_nom, r.site.parcelles, r.enrichissement, r.mutabilite, r.complementaires
        )
        self.assertEqual(site.code_insee, "77305")
        self.assertEqual(len(site.indices), 7)
        self.assertEqual(site.indice_max, max(v for u, v in site.indices.items() if u not in site.usages_exclus))
        self.assertTrue(site.fiabilite_niveau)
        self.assertIsNotNone(site.geometrie)
        s = synthese([site], {"provenance": "API"})
        self.assertEqual((s.commune, s.provenance), ("Montereau-Fault-Yonne", "API"))
        # L'extension se nomme à l'API, qui préfixe ses statistiques de « qgis: » (ADR-0055)
        self.assertEqual(serveur_factice.CLIENTS[-1], "qgis/test")

    def test_echec_d_un_site_sans_arreter_les_autres(self) -> None:
        inconnu = SiteCnig("X", "Site inconnu", "77305", [serveur_factice.PARCELLE_EN_ECHEC], 99)
        resultats, erreur, _ = analyser([self.sites[0], inconnu, self.sites[1]])
        self.assertIsNone(erreur)
        self.assertEqual([r.ok for r in resultats], [True, False, True])
        self.assertIn("Parcelle introuvable", resultats[1].erreur)

    def test_delai_depasse_reessaye_puis_ecarte_le_site_seul(self) -> None:
        from qgis.core import QgsNetworkAccessManager

        ancien = QgsNetworkAccessManager.timeout()
        QgsNetworkAccessManager.setTimeout(1000)
        try:
            lent = SiteCnig("L", "Site lent", "77305", [serveur_factice.PARCELLE_TROP_LENTE], 98)
            rattrape = SiteCnig("R", "Site rattrapé", "77305", [serveur_factice.PARCELLE_LENTE_UNE_FOIS], 97)
            resultats, erreur, _ = analyser([lent, rattrape, self.sites[0]])
        finally:
            QgsNetworkAccessManager.setTimeout(ancien)
        self.assertIsNone(erreur)
        self.assertEqual([r.ok for r in resultats], [False, True, True])
        self.assertIn("Délai dépassé", resultats[0].erreur)

    def test_erreur_serveur_expliquee_et_limitee_au_site(self) -> None:
        inconnu = SiteCnig("I", "Site inconnu du cadastre", "77305", [serveur_factice.PARCELLE_INCONNUE], 96)
        resultats, erreur, _ = analyser([inconnu, self.sites[0]])
        self.assertIsNone(erreur)
        self.assertEqual([r.ok for r in resultats], [False, True])
        self.assertIn("parcelles introuvables au cadastre", resultats[0].erreur)
        self.assertNotIn("500", resultats[0].erreur)

    def test_origine_non_autorisee_arrete_l_inventaire(self) -> None:
        resultats, erreur, _ = analyser(self.sites[:3], "https://autre.exemple.fr")
        self.assertEqual(resultats, [])
        self.assertIsNotNone(erreur)
        self.assertTrue(erreur.bloquante and erreur.acces_refuse)
        self.assertIn("Accès refusé", erreur.message)

    def test_api_injoignable(self) -> None:
        os.environ[reglages.VARIABLE_API] = "http://127.0.0.1:9"
        try:
            resultats, erreur, _ = analyser(self.sites[:1])
        finally:
            os.environ[reglages.VARIABLE_API] = f"http://127.0.0.1:{self.serveur.server_address[1]}"
        self.assertEqual(resultats, [])
        self.assertTrue(erreur is not None and erreur.bloquante)


def declarer(url: str, declaration: Declaration = DECLARATION) -> tuple[str, ErreurDeclaration | None]:
    boucle = QEventLoop()
    sortie: dict[str, object] = {}

    def termine(origine: str, erreur: ErreurDeclaration | None) -> None:
        sortie["origine"], sortie["erreur"] = origine, erreur
        boucle.quit()

    appel = DeclarationIntegrateur(url, declaration, "test", termine)
    appel.demarrer()
    QTimer.singleShot(10000, boucle.quit)
    boucle.exec()
    return str(sortie.get("origine", "")), sortie.get("erreur")  # type: ignore[return-value]


class TestDeclaration(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.serveur = serveur_factice.demarrer()
        cls.url = f"http://127.0.0.1:{cls.serveur.server_address[1]}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.serveur.shutdown()

    def setUp(self) -> None:
        reglages.DECLARATIONS.remove()
        serveur_factice.REGISTRE["actif"] = True

    tearDown = setUp

    def test_declaration_puis_analyse_avec_le_domaine(self) -> None:
        origine, erreur = declarer(self.url)
        self.assertIsNone(erreur)
        self.assertEqual(origine, "https://cc-montereau.fr")
        envoyee = serveur_factice.DECLARATIONS[-1]
        self.assertEqual((envoyee["canal"], envoyee["typeStructure"]), ("qgis", "collectivite"))
        self.assertEqual(origine_declaree(self.url, DECLARATION), origine)
        # Une saisie modifiée n'a plus d'origine connue : elle sera redéclarée
        autre = Declaration(**{**DECLARATION.__dict__, "nom": "Durand"})
        self.assertEqual(origine_declaree(self.url, autre), "")
        self.assertEqual(origine_declaree("https://autre-api.fr", DECLARATION), "")

    def test_consentement_envoye_seulement_s_il_est_donne(self) -> None:
        declarer(self.url)
        self.assertNotIn("accepteContact", serveur_factice.DECLARATIONS[-1])
        # Cocher la case après une déclaration : nouvel envoi, avec l'accord en booléen
        accord = replace(DECLARATION, accepte_contact=True)
        self.assertEqual(origine_declaree(self.url, accord), "")
        origine, erreur = declarer(self.url, accord)
        self.assertIsNone(erreur)
        self.assertIs(serveur_factice.DECLARATIONS[-1]["accepteContact"], True)
        self.assertEqual(origine_declaree(self.url, accord), origine)
        # La décocher ne renvoie rien : l'API ne retire jamais un accord donné
        self.assertEqual(origine_declaree(self.url, DECLARATION), origine)
        # Une autre modification, case décochée, est envoyée sans la clé
        autre = replace(DECLARATION, nom="Durand")
        self.assertEqual(origine_declaree(self.url, autre), "")

    def test_empreinte_inchangee_sans_consentement(self) -> None:
        # Les déclarations d'avant la case ne sont pas renvoyées : corps identique sans accord
        self.assertEqual(
            set(DECLARATION.corps()), {"canal", "structure", "typeStructure", "domaine", "prenom", "nom", "email"}
        )
        # Valeur calculée avec le code de la v0.4.1 (`git show v0.4.1:mutafriches/core/declaration.py`)
        self.assertEqual(DECLARATION.empreinte, "273118f02169c9f6")

    def test_domaine_revoque(self) -> None:
        origine, erreur = declarer(self.url, Declaration(**{**DECLARATION.__dict__, "domaine": "revoque.fr"}))
        self.assertEqual(origine, "")
        self.assertIsNotNone(erreur)
        self.assertIn("suspendu", erreur.message)
        self.assertEqual(reglages.DECLARATIONS.value(), "")

    def test_api_sans_registre_garde_l_origine_historique(self) -> None:
        serveur_factice.REGISTRE["actif"] = False
        origine, erreur = declarer(self.url)
        self.assertIsNone(erreur)
        self.assertEqual(origine, reglages.ORIGINE_HISTORIQUE)
        self.assertEqual(origine_declaree(self.url, DECLARATION), "")

    def test_refus_explique(self) -> None:
        origine, erreur = declarer(self.url, Declaration(**{**DECLARATION.__dict__, "prenom": ""}))
        self.assertEqual(origine, "")
        self.assertIsNotNone(erreur)
        self.assertIn("prenom manquant", erreur.message)
        _, injoignable = declarer("http://127.0.0.1:9")
        self.assertIsNotNone(injoignable)
        self.assertIn("injoignable", injoignable.message)


class TestSaisieDeclaration(unittest.TestCase):
    def test_hote_de_domaine(self) -> None:
        # Cas de declaration-integrateur.spec.ts (shared-types)
        for saisie, hote in (
            ("exemple.fr", "exemple.fr"),
            ("  https://www.Exemple.fr/outil?x=1 ", "www.exemple.fr"),
            ("xn--bcher-kva.example", "xn--bcher-kva.example"),
            ("intranet", None),
            ("http://exemple.fr", None),
            ("exemple.fr:8080", None),
            ("user@exemple.fr", None),
            ("192.168.0.1", None),
            ("exemple.f", None),
            ("-exemple.fr", None),
            ("", None),
        ):
            self.assertEqual(hote_de_domaine(saisie), hote, saisie)

    def test_tout_est_obligatoire(self) -> None:
        coordonnees = {"structure", "type_structure", "domaine", "prenom", "nom", "mail"}
        self.assertEqual(set(Utilisateur().erreurs_coordonnees()), coordonnees)
        self.assertEqual(set(Utilisateur().erreurs()), coordonnees | {"accepte_contact"})
        sans_accord = Utilisateur(
            "Camille", "Martin", "CC du Pays de Montereau", "collectivite", "cc-montereau.fr", "sig@exemple.fr"
        )
        # L'API n'exige que les coordonnées ; l'extension exige aussi l'accord de contact
        self.assertEqual(set(sans_accord.erreurs()), {"accepte_contact"})
        self.assertFalse(sans_accord.valide)
        complet = replace(sans_accord, accepte_contact=True)
        self.assertTrue(complet.valide)
        self.assertIs(complet.declaration().corps()["accepteContact"], True)
        self.assertEqual(complet.resume, "Camille Martin · CC du Pays de Montereau · cc-montereau.fr")
        self.assertEqual(complet.declaration().corps()["email"], "sig@exemple.fr")

    def test_adresse_e_mail_saisie_comme_domaine(self) -> None:
        complet = Utilisateur(
            "Camille", "Martin", "CC du Pays de Montereau", "collectivite", "cc-montereau.fr", "sig@exemple.fr", True
        )
        # L'adresse entière au lieu du domaine : le message dit quoi en garder
        adresse = replace(complet, domaine="sig@cc-montereau.fr").erreurs()
        self.assertEqual(set(adresse), {"domaine"})
        self.assertIn("ce qui suit le @", adresse["domaine"])
        incomplet = replace(complet, domaine="intranet").erreurs()
        self.assertEqual(set(incomplet), {"domaine"})
        self.assertIn("nom de domaine complet", incomplet["domaine"])
        self.assertNotIn("@", incomplet["domaine"])


class TestReglages(unittest.TestCase):
    def setUp(self) -> None:
        self.entrees = (
            reglages.STRUCTURE,
            reglages.TYPE_STRUCTURE,
            reglages.DOMAINE,
            reglages.PRENOM,
            reglages.NOM,
            reglages.MAIL,
            reglages.ACCEPTE_CONTACT,
            reglages.DECLARATIONS,
            reglages.INSTALLATION_CONFIRMEE,
        )
        for entree in self.entrees:
            entree.remove()
        for variable in (reglages.VARIABLE_API, reglages.VARIABLE_INTERVALLE):
            os.environ.pop(variable, None)

    tearDown = setUp

    def test_reglages_declares_dans_l_arbre_de_qgis(self) -> None:
        self.assertEqual(reglages.DOMAINE.key(), "/plugins/mutafriches/utilisateur/domaine")
        self.assertTrue(reglages.FOND_OSM.value())

    def test_chaque_installation_confirmee_une_fois(self) -> None:
        self.assertEqual(reglages.INSTALLATION_CONFIRMEE.key(), "/plugins/mutafriches/installation_confirmee")
        self.assertTrue(reglages.installation_a_confirmer("1765965600000000000"))
        # Au redémarrage de QGIS, les fichiers n'ont pas bougé
        self.assertFalse(reglages.installation_a_confirmer("1765965600000000000"))
        # Réinstaller la même version réécrit les fichiers ; une empreinte illisible ne confirme rien
        self.assertTrue(reglages.installation_a_confirmer("1765969200000000000"))
        self.assertFalse(reglages.installation_a_confirmer(""))
        self.assertEqual(reglages.INSTALLATION_CONFIRMEE.value(), "1765969200000000000")

    def test_production_seule_sans_variable_d_environnement(self) -> None:
        self.assertEqual(url_api(), "https://mutafriches.beta.gouv.fr")
        self.assertEqual(reglages.intervalle_ms(), reglages.INTERVALLE_DEFAUT_MS)
        # Le délai ne se raccourcit jamais face à la production
        os.environ[reglages.VARIABLE_INTERVALLE] = "0"
        self.assertEqual(reglages.intervalle_ms(), reglages.INTERVALLE_DEFAUT_MS)

    def test_api_de_test_par_variable_d_environnement(self) -> None:
        os.environ[reglages.VARIABLE_API] = "http://127.0.0.1:1/"
        self.assertEqual(url_api(), "http://127.0.0.1:1")
        os.environ[reglages.VARIABLE_INTERVALLE] = "100"
        self.assertEqual(reglages.intervalle_ms(), 100)
        os.environ[reglages.VARIABLE_API] = "ftp://exemple.fr"
        self.assertEqual(url_api(), "https://mutafriches.beta.gouv.fr")

    def test_aucun_reglage_ne_change_d_api(self) -> None:
        # Réglages des versions 0.4.x : ignorés, puis effacés
        anciens = QgsSettings()
        anciens.setValue("plugins/mutafriches/api/environnement", "staging")
        anciens.setValue("plugins/mutafriches/api/url", "http://127.0.0.1:1")
        anciens.setValue("plugins/mutafriches/dev", "true")
        self.assertEqual(url_api(), "https://mutafriches.beta.gouv.fr")
        reglages.migrer_anciens_reglages()
        for cle in ("api/environnement", "api/url", "dev"):
            self.assertFalse(anciens.contains(f"plugins/mutafriches/{cle}"), cle)

    def test_reprise_des_reglages_0_1(self) -> None:
        anciens = QgsSettings()
        anciens.setValue("mutafriches/utilisateur/structure", "CC du Pays de Montereau")
        anciens.setValue("mutafriches/utilisateur/mail", "sig@exemple.fr")
        anciens.setValue("mutafriches/dev", "true")
        anciens.setValue("mutafriches/api/environnement", "demo")
        self.assertEqual(reglages.migrer_anciens_reglages(), 2)
        self.assertEqual(
            (reglages.STRUCTURE.value(), reglages.MAIL.value()), ("CC du Pays de Montereau", "sig@exemple.fr")
        )
        self.assertFalse(anciens.contains("mutafriches/utilisateur/mail"))
        self.assertFalse(anciens.contains("mutafriches/dev"))
        self.assertEqual(reglages.migrer_anciens_reglages(), 0)

    def test_coordonnees_verrouillees_une_fois_la_structure_declaree(self) -> None:
        complet = Utilisateur(
            "Camille", "Martin", "CC du Pays de Montereau", "collectivite", "cc-montereau.fr", "sig@exemple.fr"
        )
        self.assertFalse(coordonnees_verrouillees(Utilisateur()))
        self.assertFalse(coordonnees_verrouillees(complet))
        memoriser(url_api(), complet.declaration(), "https://cc-montereau.fr")
        self.assertTrue(coordonnees_verrouillees(complet))
        # Structure déclarée avant que l'accord soit exigé : verrouillée avec ou sans la case
        self.assertTrue(coordonnees_verrouillees(replace(complet, accepte_contact=True)))
        self.assertFalse(coordonnees_verrouillees(replace(complet, domaine="autre-structure.fr")))
        # Un refus d'accès de l'API oublie la déclaration : la saisie redevient modifiable
        oublier(url_api())
        self.assertFalse(coordonnees_verrouillees(complet))


class TestComplementairesCnig(unittest.TestCase):
    def site(self, **valeurs: str) -> SiteCnig:
        return SiteCnig("A", "A", "77305", ["77305000AB0160"], 2, valeurs=valeurs)

    def test_neuf_criteres_toujours_presents(self) -> None:
        reponses = complementaires_depuis_cnig(self.site())
        self.assertEqual(len(reponses), 9)
        self.assertEqual(set(reponses.values()), {"ne-sait-pas"})

    def test_valeurs_sans_ambiguite_seulement(self) -> None:
        reponses = complementaires_depuis_cnig(
            self.site(
                bati_etat="Dégradation moyenne", bati_patrimoine="aucun", sol_pollution_existe="pollution traitée"
            )
        )
        self.assertEqual(reponses["etatBatiInfrastructure"], "degradation-moyenne")
        self.assertEqual(reponses["valeurArchitecturaleHistorique"], "ne-sait-pas")
        self.assertEqual(reponses["presencePollution"], "deja-geree")

    def test_pas_de_bati_vaut_pour_les_deux_criteres(self) -> None:
        reponses = complementaires_depuis_cnig(self.site(bati_etat="sans objet"))
        self.assertEqual(reponses["etatBatiInfrastructure"], "pas-de-bati")
        self.assertEqual(reponses["valeurArchitecturaleHistorique"], "pas-de-bati")

    def test_amiante(self) -> None:
        reponses = complementaires_depuis_cnig(
            self.site(sol_pollution_existe="pollution avérée", bati_pollution="amiante")
        )
        self.assertEqual(reponses["presencePollution"], "oui-amiante")
        reponses = complementaires_depuis_cnig(self.site(sol_pollution_existe="pollution avérée"))
        self.assertEqual(reponses["presencePollution"], "ne-sait-pas")


if __name__ == "__main__":
    unittest.main()
