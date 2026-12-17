import csv
import json
import unittest
from pathlib import Path

from _donnees import FICHIER_CNIG_ERREURS, FICHIER_CNIG_EXEMPLE, charger_table
from _qgis import RACINE
from qgis.core import QgsCategorizedSymbolRenderer, QgsProject

from mutafriches.carto.couches import NOM_COUCHE_MUTABILITE, champs_mutabilite, creer_couches
from mutafriches.core.attributaire import (
    FICHIER_MODELE_CNIG,
    ORDRE_USAGES,
    profil_ecart,
    synthese,
)
from mutafriches.core.cnig import MESSAGE_SANS_PARCELLE, lire_cnig, parcelles_depuis_refcad


class TestCnig(unittest.TestCase):
    def test_exemple_montereau_valide(self) -> None:
        lecture = lire_cnig(FICHIER_CNIG_EXEMPLE)
        self.assertTrue(lecture.valide, [p.message for p in lecture.problemes])
        self.assertEqual(len(lecture.sites), 28)
        self.assertEqual(len(lecture.colonnes), 51)
        self.assertEqual(lecture.sites[0].comm_insee, "77305")
        self.assertTrue(all(s.parcelles for s in lecture.sites))

    def test_lignes_en_erreur_ecartees_sans_refuser_le_fichier(self) -> None:
        lecture = lire_cnig(FICHIER_CNIG_ERREURS)
        self.assertTrue(lecture.valide)
        self.assertEqual((len(lecture.sites_ok), len(lecture.sites_ko)), (4, 6))
        erreurs = {s.ligne: s.erreurs for s in lecture.sites_ko}
        self.assertIn("déjà utilisé ligne 3", erreurs[4][0])
        self.assertIn("mal formée", erreurs[5][0])
        self.assertEqual(erreurs[7], ["site_nom vide"])
        self.assertIn("comm_insee", erreurs[8][0])
        self.assertEqual(erreurs[9], ["geompoint vide"])
        self.assertEqual(erreurs[10], [MESSAGE_SANS_PARCELLE])

    def _modele_avec(self, nom: str, **valeurs: str) -> Path:
        """Le modèle vide, complété d'une ligne : ce que fait l'utilisateur dans son tableur."""
        colonnes = FICHIER_MODELE_CNIG.read_text(encoding="utf-8-sig").strip().split(",")
        ligne = {
            "site_id": "77305_001",
            "site_nom": "Friche de test",
            "comm_insee": "77305",
            "unite_fonciere_refcad": "77305000AB0160",
            "geompoint": "POINT(2.9555 48.3895)",
        } | valeurs
        chemin = Path(RACINE) / "dist" / nom
        chemin.parent.mkdir(exist_ok=True)
        with chemin.open("w", encoding="utf-8", newline="") as sortie:
            ecrivain = csv.DictWriter(sortie, fieldnames=colonnes)
            ecrivain.writeheader()
            ecrivain.writerow(ligne)
        return chemin

    def test_modele_vide_refuse_tel_quel(self) -> None:
        lecture = lire_cnig(FICHIER_MODELE_CNIG)
        self.assertEqual(len(lecture.colonnes), 51)
        self.assertEqual(lecture.sites, [])
        self.assertFalse(lecture.valide)
        self.assertEqual([p.message for p in lecture.bloquants], ["Le fichier ne contient aucun site."])

    def test_modele_rempli_accepte(self) -> None:
        lecture = lire_cnig(self._modele_avec("test-modele-rempli.csv"))
        self.assertTrue(lecture.valide)
        self.assertEqual([s.parcelles for s in lecture.sites_ok], [["77305000AB0160"]])

    def test_ancien_fichier_exemple_refuse(self) -> None:
        # Les fichiers exemple d'avant le modèle vide portaient des sites fictifs (commune 99999)
        chemin = self._modele_avec(
            "test-ancien-exemple.csv", comm_insee="99999", unite_fonciere_refcad="99999000ZZ0010"
        )
        lecture = lire_cnig(chemin)
        self.assertFalse(lecture.valide)
        self.assertIn("ancien fichier exemple", lecture.sites_ko[0].erreurs[0])

    def test_erreurs_ligne_a_ligne(self) -> None:
        chemin = Path(RACINE) / "dist" / "test-cnig.csv"
        chemin.parent.mkdir(exist_ok=True)
        chemin.write_text(
            "site_id,site_nom,comm_insee,unite_fonciere_refcad,geompoint\n"
            "A,Site A,77305,77305000AB0160|77305000AB0161,POINT(48 2)\n"
            "A,,7730,AB 160,\n",
            encoding="utf-8",
        )
        lecture = lire_cnig(chemin)
        self.assertTrue(lecture.valide)
        self.assertEqual([s.ligne for s in lecture.sites_ko], [3])
        self.assertEqual(len(lecture.sites_ko[0].erreurs), 5)

    def test_point_virgule_et_geometries_wkt(self) -> None:
        # Export QGIS : la détection du séparateur échouait quand son extrait coupait une ligne en deux
        polygone = "Polygon ((" + ", ".join(f"437{i:03d}.6571712077 6715084.3808866795" for i in range(40)) + "))"
        lignes = ["site_id;geom_surf;site_nom;comm_insee;unite_fonciere_refcad;geompoint"] + [
            f"49267_000{i};{polygone};Site {i};49267;49267000ZB0056, 49267000ZB0057;Point (437678.48 6715060.05)"
            for i in range(5)
        ]
        chemin = Path(RACINE) / "dist" / "test-cnig-point-virgule.csv"
        chemin.parent.mkdir(exist_ok=True)
        chemin.write_text("\r\n".join(lignes) + "\r\n", encoding="utf-8-sig")
        lecture = lire_cnig(chemin)
        self.assertTrue(lecture.valide, [p.message for p in lecture.problemes])
        self.assertEqual(len(lecture.sites_ok), 5)
        self.assertEqual(lecture.sites_ok[0].parcelles, ["49267000ZB0056", "49267000ZB0057"])

    def test_valeur_contenant_le_separateur_sans_guillemets(self) -> None:
        chemin = Path(RACINE) / "dist" / "test-cnig-valeur-en-trop.csv"
        chemin.parent.mkdir(exist_ok=True)
        chemin.write_text(
            "site_id;site_nom;comm_insee;unite_fonciere_refcad;geompoint\n"
            "A;Site A;77305;77305000AB0160;POINT(48 2)\n"
            "B;Site B;77305;77305000AB0160;77305000AB0161;POINT(48 2)\n",
            encoding="utf-8",
        )
        lecture = lire_cnig(chemin)
        self.assertFalse(lecture.valide)
        self.assertIn("ligne 3", lecture.bloquants[0].message)

    def test_listes_de_parcelles_du_cerema(self) -> None:
        # Formes relevées dans le fichier national et l'API Cartofriches, à côté de celle du standard
        deux = ["72334000AB0071", "72334000AB0072"]
        for refcad, attendu in (
            ("72334000AB0071|72334000AB0072", deux),
            ("{72334000AB0071,72334000AB0072}", deux),
            ("['72334000AB0071', '72334000AB0072']", deux),
            ('["72334000AB0071", "72334000AB0072"]', deux),
            ("72334000AB0071 ; 72334000AB0072", deux),
            ("{72334000AC0064}", ["72334000AC0064"]),
            ("{}", []),
            ("NA", []),
            ("", []),
        ):
            with self.subTest(refcad=refcad):
                self.assertEqual(parcelles_depuis_refcad(refcad), attendu)

    def test_geojson_listes_et_parcelles_absentes(self) -> None:
        def entite(site_id: str, refcad: object) -> dict[str, object]:
            proprietes = {"site_id": site_id, "site_nom": site_id, "comm_insee": "72334"}
            return {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [-0.12, 48.18]},
                "properties": proprietes | {"unite_fonciere_refcad": refcad},
            }

        entites = [
            entite("accolades", "{72334000AB0071,72334000AB0072}"),
            entite("tableau", ["72334000AB0071", "72334000AB0072"]),
            entite("nul", None),
            entite("separateur", "72334000AB0071/72334000AB0072"),
        ]
        chemin = Path(RACINE) / "dist" / "test-cnig-cerema.geojson"
        chemin.parent.mkdir(exist_ok=True)
        chemin.write_text(json.dumps({"type": "FeatureCollection", "features": entites}), encoding="utf-8")
        lecture = lire_cnig(chemin)
        self.assertEqual([s.site_id for s in lecture.sites_ok], ["accolades", "tableau"])
        self.assertTrue(all(len(s.parcelles) == 2 for s in lecture.sites_ok))
        nul, separateur = lecture.sites_ko
        self.assertEqual(nul.erreurs, [MESSAGE_SANS_PARCELLE])
        self.assertIn("séparées par |", separateur.erreurs[0])

    def test_fichier_introuvable(self) -> None:
        lecture = lire_cnig(Path("sites-absents.csv"))
        self.assertFalse(lecture.valide)
        self.assertEqual([p.message for p in lecture.problemes], ["Fichier introuvable."])


class TestAttributaire(unittest.TestCase):
    def test_table_figee_et_synthese(self) -> None:
        sites, meta = charger_table()
        self.assertEqual(len(sites), 28)
        s = synthese(sites, meta)
        self.assertEqual(s.commune, "Montereau-Fault-Yonne")
        self.assertEqual(sum(s.par_usage.values()), 28)
        self.assertEqual(sum(s.par_fiabilite.values()), 28)
        self.assertEqual(sum(s.par_profil.values()), 28)
        self.assertEqual(list(s.par_usage), list(ORDRE_USAGES))
        self.assertTrue(all(s.indice_max >= 70 for s in s.sites_forte_compatibilite))
        self.assertEqual(s.version_algorithme, "v1.19")

    def test_profils(self) -> None:
        self.assertEqual(profil_ecart(5)[0], "Profil plat")
        self.assertEqual(profil_ecart(24.9)[0], "Contraste net")
        self.assertEqual(profil_ecart(40)[0], "Fort contraste")


class TestCouches(unittest.TestCase):
    def test_colonnes_mutabilite_dans_l_ordre_demande(self) -> None:
        noms = [c.name() for c in champs_mutabilite()]
        self.assertEqual(
            noms[:5],
            ["site_id", "site_nom", "mf_usage_prioritaire", "mf_usage_prioritaire_lib", "mf_indice_prioritaire"],
        )
        self.assertEqual(noms[5:12], [f"mf_indice_{u}" for u in ORDRE_USAGES])
        self.assertEqual(
            noms[12:],
            [
                "mf_fiabilite",
                "mf_fiabilite_niveau",
                "mf_usages_exclus",
                "nb_parcelles",
                "unite_fonciere_refcad",
                "comm_insee",
                "mf_version_algorithme",
            ],
        )

    def test_couches_et_symbologie(self) -> None:
        sites, _ = charger_table()
        mutabilite, qualification = creer_couches(sites, "test")
        self.assertEqual(mutabilite.featureCount(), 28)
        self.assertEqual(qualification.featureCount(), 28)
        rendu = mutabilite.renderer()
        self.assertIsInstance(rendu, QgsCategorizedSymbolRenderer)
        self.assertEqual(len(rendu.categories()), 8)
        self.assertTrue(mutabilite.labelsEnabled())
        self.assertEqual(mutabilite.name(), f"{NOM_COUCHE_MUTABILITE} (test)")
        entite = next(mutabilite.getFeatures())
        self.assertTrue(entite["mf_usage_prioritaire"])
        self.assertTrue(QgsProject.instance().mapLayersByName(mutabilite.name()))


if __name__ == "__main__":
    unittest.main()
