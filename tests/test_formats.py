"""Formats de fichier acceptés à l'import : classeurs, GeoPackage, CSV enregistrés par un tableur (ADR-0008)."""

import unittest

from _fichiers import SITE_A, SITE_B, TEXTE, ecrire_table, nouveau

from mutafriches.core.cnig import MESSAGE_FORMAT, MESSAGE_XLS, lire_cnig

CLASSEURS = (".xlsx", ".ods")
INSEE_EN_NOMBRE = TEXTE.replace("comm_insee:string", "comm_insee:integer")
POLYGONE = "MULTIPOLYGON(((688000 6810000,688100 6810000,688100 6810100,688000 6810000)))"


class TestClasseurs(unittest.TestCase):
    def test_colonnes_toutes_en_texte(self) -> None:
        # Sans cellule numérique, GDAL ne reconnaît pas l'en-tête d'un .xlsx : il arrive en première ligne
        for extension in CLASSEURS:
            with self.subTest(extension=extension):
                chemin = ecrire_table(nouveau(f"texte{extension}"), "Sites", TEXTE, [SITE_A, SITE_B])
                lecture = lire_cnig(chemin)
                self.assertTrue(lecture.valide, [p.message for p in lecture.problemes])
                self.assertEqual(lecture.colonnes, [champ.split(":")[0] for champ in TEXTE.split(",")])
                self.assertEqual(
                    [(s.ligne, s.site_id, s.comm_insee) for s in lecture.sites], [(2, "A", "01004"), (3, "B", "77305")]
                )
                self.assertEqual(lecture.sites[1].parcelles, ["77305000AB0160", "77305000AB0161"])
                # Une seule feuille : rien à annoncer
                self.assertEqual(lecture.problemes, [])

    def test_code_insee_saisi_comme_un_nombre(self) -> None:
        for extension in CLASSEURS:
            with self.subTest(extension=extension):
                site = ["A", "Site A", 1004, "01004000AB0160", "POINT(5.35 45.95)"]
                chemin = ecrire_table(nouveau(f"nombre{extension}"), "Sites", INSEE_EN_NOMBRE, [site])
                lecture = lire_cnig(chemin)
                self.assertTrue(lecture.valide, [s.erreurs for s in lecture.sites])
                self.assertEqual(lecture.sites[0].comm_insee, "01004")

    def test_lignes_vides_ignorees_sans_decaler_les_numeros(self) -> None:
        for extension in CLASSEURS:
            with self.subTest(extension=extension):
                vide: list[object] = [None, None, None, None, None]
                sans_nom = ["C", None, "77305", "77305000AB0162", "POINT(2.95 48.38)"]
                chemin = ecrire_table(nouveau(f"vides{extension}"), "Sites", TEXTE, [SITE_A, vide, sans_nom, vide])
                lecture = lire_cnig(chemin)
                self.assertEqual([s.ligne for s in lecture.sites], [2, 4])
                self.assertEqual(lecture.sites_ko[0].erreurs, ["site_nom vide"])

    def test_feuille_des_sites_choisie_et_annoncee(self) -> None:
        for extension in CLASSEURS:
            with self.subTest(extension=extension):
                chemin = nouveau(f"feuilles{extension}")
                ecrire_table(chemin, "Notice", "texte:string", [["Mode d'emploi"], ["Une ligne par site"]])
                ecrire_table(chemin, "Sites", TEXTE, [SITE_A])
                lecture = lire_cnig(chemin)
                self.assertTrue(lecture.valide, [p.message for p in lecture.problemes])
                self.assertEqual(
                    [p.message for p in lecture.problemes], ["Feuille lue : « Sites » (le classeur en compte 2)."]
                )
                self.assertFalse(lecture.bloquants)

    def test_aucune_feuille_complete(self) -> None:
        for extension in CLASSEURS:
            with self.subTest(extension=extension):
                chemin = nouveau(f"incomplet{extension}")
                ecrire_table(chemin, "Notice", "texte:string", [["Mode d'emploi"]])
                sans_insee = TEXTE.replace("comm_insee:string,", "")
                ecrire_table(chemin, "Sites", sans_insee, [["A", "Site A", "01004000AB0160", "POINT(5.35 45.95)"]])
                lecture = lire_cnig(chemin)
                self.assertFalse(lecture.valide)
                self.assertEqual(
                    [p.message for p in lecture.bloquants],
                    ["Colonnes obligatoires absentes : comm_insee (feuille « Sites », la plus complète des 2)."],
                )

    def test_aucune_colonne_attendue(self) -> None:
        # Cas d'un titre ou d'une notice placés au-dessus de la ligne d'en-tête
        for extension in CLASSEURS:
            with self.subTest(extension=extension):
                chemin = ecrire_table(nouveau(f"titre{extension}"), "Sites", "Inventaire 2026:string", [["site_id"]])
                message = lire_cnig(chemin).bloquants[0].message
                self.assertTrue(message.startswith("Colonnes obligatoires absentes : site_id, site_nom,"), message)
                self.assertTrue(message.endswith("sur la première ligne de la feuille."), message)

    def test_classeur_illisible(self) -> None:
        chemin = nouveau("faux.xlsx")
        chemin.write_text("site_id;site_nom\n", encoding="utf-8")
        lecture = lire_cnig(chemin)
        self.assertEqual(
            [p.message for p in lecture.bloquants], ["Fichier illisible : QGIS n'y trouve aucune feuille."]
        )


class TestGeoPackage(unittest.TestCase):
    def test_geometrie_a_la_place_de_geompoint(self) -> None:
        chemin = nouveau("friches.gpkg")
        ecrire_table(chemin, "communes", "nom:string", [["Montereau"]], ["POLYGON((0 0,1 0,1 1,0 0))"], "Polygon")
        ecrire_table(
            chemin,
            "friches_surf",
            "site_id:string,site_nom:string,comm_insee:integer,unite_fonciere_refcad:string,site_identif_date:date",
            [
                ["77305_001", "XELLA", 77305, "{77305000AB0160,77305000AB0161}", None],
                ["01004_001", "Friche de l'Ain", 1004, "01004000AB0160", None],
                ["77305_002", "Sans géométrie", 77305, "77305000AB0162", None],
            ],
            [POLYGONE, POLYGONE, ""],
            "MultiPolygon",
        )
        ecrire_table(chemin, "friches_table", TEXTE, [SITE_A])
        lecture = lire_cnig(chemin)
        self.assertTrue(lecture.valide, [p.message for p in lecture.problemes])
        # La clé « fid » de GeoPackage n'est pas signalée comme une colonne hors standard
        self.assertEqual(
            [p.message for p in lecture.problemes], ["Couche lue : « friches_surf » (le GeoPackage en compte 3)."]
        )
        xella, ain = lecture.sites_ok
        self.assertEqual(xella.parcelles, ["77305000AB0160", "77305000AB0161"])
        self.assertEqual(ain.comm_insee, "01004")
        self.assertEqual([(s.ligne, s.erreurs) for s in lecture.sites_ko], [(4, ["geompoint vide"])])

    def test_table_sans_geometrie(self) -> None:
        # Code INSEE en nombre réel, comme en sortie d'un tableau de données à valeurs manquantes
        champs = TEXTE.replace("comm_insee:string", "comm_insee:double")
        site = ["A", "Site A", 1004.0, "01004000AB0160", "POINT(5.35 45.95)"]
        lecture = lire_cnig(ecrire_table(nouveau("table.gpkg"), "friches", champs, [site]))
        self.assertTrue(lecture.valide, [s.erreurs for s in lecture.sites])
        self.assertEqual(lecture.problemes, [])
        self.assertEqual(lecture.sites[0].comm_insee, "01004")

    def test_couche_sans_les_colonnes(self) -> None:
        chemin = ecrire_table(
            nouveau("communes.gpkg"),
            "communes",
            "nom:string",
            [["Montereau"]],
            ["POLYGON((0 0,1 0,1 1,0 0))"],
            "Polygon",
        )
        lecture = lire_cnig(chemin)
        self.assertEqual(
            [p.message for p in lecture.bloquants],
            ["Colonnes obligatoires absentes : site_id, site_nom, comm_insee, unite_fonciere_refcad."],
        )


class TestCsvDeTableur(unittest.TestCase):
    EN_TETE = "site_id;site_nom;comm_insee;unite_fonciere_refcad;geompoint"

    def test_csv_enregistre_par_excel(self) -> None:
        # « CSV (séparateur : point-virgule) » d'Excel : encodage de Windows, pas UTF-8
        chemin = nouveau("excel.csv")
        ligne = "A;Ancienne école Fénelon;77305;77305000AB0160;POINT(2.95 48.38)"
        chemin.write_bytes(f"{self.EN_TETE}\r\n{ligne}\r\n".encode("cp1252"))
        lecture = lire_cnig(chemin)
        self.assertTrue(lecture.valide, [p.message for p in lecture.problemes])
        self.assertEqual(lecture.sites[0].site_nom, "Ancienne école Fénelon")

    def test_zero_du_code_insee_retabli(self) -> None:
        chemin = nouveau("zero.csv")
        lignes = [
            self.EN_TETE,
            "A;Site A;1004;01004000AB0160;POINT(5.35 45.95)",
            "B;Site B;2A004;2A004000AB0160;POINT(8.73 41.92)",
            "C;Site C;104;01004000AB0161;POINT(5.35 45.95)",
            # Faute de frappe pour 77305, pas un zéro perdu : les parcelles ne sont pas en Ardèche
            "D;Site D;7730;77305000AB0160;POINT(2.95 48.38)",
        ]
        chemin.write_text("\n".join(lignes) + "\n", encoding="utf-8")
        lecture = lire_cnig(chemin)
        self.assertEqual([s.comm_insee for s in lecture.sites_ok], ["01004", "2A004"])
        self.assertEqual(
            [s.erreurs for s in lecture.sites_ko],
            [[f"comm_insee « {code} » invalide (5 caractères attendus)"] for code in ("104", "7730")],
        )

    def test_colonne_fid_d_un_export_qgis(self) -> None:
        chemin = nouveau("export-qgis.csv")
        chemin.write_text(
            "fid,site_id,site_nom,comm_insee,unite_fonciere_refcad,geompoint\n"
            '1,A,Site A,77305,77305000AB0160,"POINT(2.95 48.38)"\n',
            encoding="utf-8",
        )
        lecture = lire_cnig(chemin)
        self.assertTrue(lecture.valide)
        self.assertEqual(lecture.problemes, [])


class TestFormatsRefuses(unittest.TestCase):
    def test_messages(self) -> None:
        for nom, message in (("sites.xls", MESSAGE_XLS), ("sites.shp", MESSAGE_FORMAT), ("sites.pdf", MESSAGE_FORMAT)):
            with self.subTest(nom=nom):
                chemin = nouveau(nom)
                chemin.write_bytes(b"")
                self.assertEqual([p.message for p in lire_cnig(chemin).bloquants], [message])


if __name__ == "__main__":
    unittest.main()
