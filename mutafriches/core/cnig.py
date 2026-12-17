"""Lecture et contrôle d'un fichier de sites au standard CNIG Friches (v2023-12 rev. 2025-12)."""

import csv
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import lecture_ogr

# Miroir de COLONNES_FRICHE_CNIG (packages/shared-types/src/cnig), TableSchema v1.0.6
COLONNES_CNIG: tuple[str, ...] = (
    "site_id",
    "site_nom",
    "site_type",
    "site_adresse",
    "site_identif_date",
    "site_actu_date",
    "site_url",
    "site_ademe_url",
    "site_securite",
    "site_occupation",
    "site_statut",
    "site_projet_url",
    "site_reconv_annee",
    "site_reconv_type",
    "activite_libelle",
    "activite_code",
    "activite_fin_annee",
    "comm_nom",
    "comm_insee",
    "bati_type",
    "bati_nombre",
    "bati_surface",
    "bati_pollution",
    "bati_vacance",
    "bati_patrimoine",
    "bati_etat",
    "local_ancien_annee",
    "local_recent_annee",
    "proprio_type",
    "proprio_personne",
    "proprio_nom",
    "sol_pollution_annee",
    "sol_pollution_existe",
    "sol_pollution_origine",
    "sol_pollution_commentaire",
    "sol_depollution_fiche",
    "unite_fonciere_surface",
    "unite_fonciere_refcad",
    "urba_zone_type",
    "urba_zone_lib",
    "urba_zone_formdomi",
    "urba_zaer",
    "urba_doc_type",
    "desserte_distance",
    "desserte_commentaire",
    "source_nom",
    "source_url",
    "source_producteur",
    "source_contact",
    "geompoint",
    "geomsurf",
)
# Colonnes dont l'extension a besoin : le standard laisse unite_fonciere_refcad facultatif, mais
# l'API n'enrichit un site qu'à partir de ses parcelles
COLONNES_OBLIGATOIRES: tuple[str, ...] = ("site_id", "site_nom", "comm_insee", "unite_fonciere_refcad", "geompoint")
EXTENSIONS = (".csv", *lecture_ogr.EXTENSIONS, ".geojson", ".json")
MESSAGE_FORMAT = (
    "Format non pris en charge : CSV, classeur (.xlsx ou .ods), GeoPackage ou GeoJSON attendu (standard CNIG Friches)."
)
MESSAGE_XLS = "Ancien format Excel (.xls) non pris en charge : enregistrez le classeur au format .xlsx."
# Excel enregistre ses CSV dans l'encodage de Windows, pas en UTF-8
ENCODAGE_EXCEL = "cp1252"
# Virgule du standard (choisie à égalité), point-virgule des tableurs et exports QGIS français, tabulation
SEPARATEURS_CSV = ",;\t"
FORMAT_IDU = re.compile(r"^(?:\d{5}|2[AB]\d{3})[0-9A-Z]{3}[0-9A-Z]{2}\d{4}$")
FORMAT_INSEE = re.compile(r"^(?:\d{5}|2[AB]\d{3})$")
# Un tableur lit 01004 comme le nombre 1004 : un code à 4 chiffres peut avoir perdu son zéro initial
INSEE_SANS_ZERO = re.compile(r"^\d{4}$")
# Clé ajoutée par GeoPackage et gardée par les exports de QGIS : hors standard, sans intérêt à signaler
COLONNES_TECHNIQUES = ("fid",)
# Tient lieu de geompoint : seule la présence d'une géométrie compte, pas sa valeur
GEOMETRIE = "GEOMETRIE"
SEPARATEUR_VALEURS = "|"
# Le standard sépare les parcelles par « | » ; les exports du Cerema (Cartofriches) écrivent
# {a,b} ou ['a', 'b'] : mêmes tolérances que parserRefcad de l'API Mutafriches
SEPARATEURS_PARCELLES = re.compile(r"[|,;]")
ENVELOPPES_PARCELLES = "{}[]()'\" \t"
# missingValues du schéma CNIG : une valeur absente, pas une parcelle
VALEURS_MANQUANTES = ("", "na", "nan", "n/a")
# Commune fictive des fichiers exemple d'avant la version 0.3 (le modèle est vide depuis) : jamais une vraie commune
INSEE_EXEMPLE = "99999"
MESSAGE_SANS_PARCELLE = "unite_fonciere_refcad vide : Mutafriches a besoin des parcelles du site pour l'analyser"
MESSAGE_SITE_EXEMPLE = "site fictif d'un ancien fichier exemple : remplacez-le par l'un de vos sites"
COLONNES_SAISIE = ("bati_etat", "bati_patrimoine", "bati_pollution", "sol_pollution_existe")
# Miroir de CHAMPS_COMPLEMENTAIRES_REQUIS (shared-types) : les 9 critères manuels, tous obligatoires
CHAMPS_COMPLEMENTAIRES = (
    "typeProprietaire",
    "etatBatiInfrastructure",
    "presencePollution",
    "valeurArchitecturaleHistorique",
    "qualitePaysage",
    "qualiteVoieDesserte",
    "trameVerteEtBleue",
    "presenceEspecesProtegees",
    "presenceZoneHumide",
)
NE_SAIT_PAS = "ne-sait-pas"
PAS_DE_BATI = "pas-de-bati"
# Inverse des correspondances de l'export CNIG de Mutafriches (friche-cnig.mapping.ts), pour les
# seules valeurs sans ambiguïté : « dégradation inexistante ou faible », « aucun » ou « pollution
# avérée » recouvrent plusieurs réponses Mutafriches et restent « ne sait pas »
BATI_ETAT = {
    "dégradation moyenne": "degradation-moyenne",
    "dégradation très importante": "degradation-tres-importante",
    "dégradation hétérogène": "degradation-heterogene",
    "sans objet": PAS_DE_BATI,
}
BATI_PATRIMOINE = {"présence d'un bâtiment d'intérêt": "interet-remarquable", "sans objet": PAS_DE_BATI}
SOL_POLLUTION = {"pollution inexistante": "non", "pollution traitée": "deja-geree"}


@dataclass(frozen=True)
class Probleme:
    # Une ligne vide désigne le fichier entier
    ligne: int
    message: str
    bloquant: bool = True


@dataclass
class SiteCnig:
    site_id: str
    site_nom: str
    comm_insee: str
    parcelles: list[str]
    ligne: int
    # Erreurs de la ligne : une ligne en erreur est écartée, pas le fichier
    erreurs: list[str] = field(default_factory=list)
    # Attributs CNIG qui renseignent un critère manuel de Mutafriches
    valeurs: dict[str, str] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.erreurs


@dataclass
class LectureCnig:
    fichier: str
    # Toutes les lignes lues, correctes ou non, dans l'ordre du fichier
    sites: list[SiteCnig] = field(default_factory=list)
    # Problèmes du fichier entier (format, colonnes) ; les erreurs de ligne sont sur les sites
    problemes: list[Probleme] = field(default_factory=list)
    colonnes: list[str] = field(default_factory=list)

    @property
    def sites_ok(self) -> list[SiteCnig]:
        return [s for s in self.sites if s.ok]

    @property
    def sites_ko(self) -> list[SiteCnig]:
        return [s for s in self.sites if not s.ok]

    @property
    def valide(self) -> bool:
        return bool(self.sites_ok) and not any(p.bloquant for p in self.problemes)

    @property
    def bloquants(self) -> list[Probleme]:
        return [p for p in self.problemes if p.bloquant]


def parcelles_depuis_refcad(refcad: str) -> list[str]:
    """Les parcelles d'une valeur de unite_fonciere_refcad, au format du standard ou du Cerema."""
    if refcad.strip().lower() in VALEURS_MANQUANTES:
        return []
    morceaux = (m.strip(ENVELOPPES_PARCELLES) for m in SEPARATEURS_PARCELLES.split(refcad))
    return [m for m in morceaux if m]


@dataclass
class _Contenu:
    colonnes: list[str]
    # Numéro de ligne dans le fichier et valeurs par colonne
    lignes: list[tuple[int, dict[str, str]]]
    # Feuille ou couche retenue, nommée seulement quand le fichier en compte plusieurs
    remarque: str = ""
    precision: str = ""
    # Ce qu'il faut vérifier quand aucune colonne attendue n'a été trouvée
    conseil: str = ""


def _texte(valeur: object) -> str:
    if valeur is None:
        return ""
    # Un tableau vaut une liste du standard, pas sa représentation Python
    if isinstance(valeur, list):
        return SEPARATEUR_VALEURS.join(_texte(v) for v in valeur)
    # Un code écrit comme un nombre réel (77305.0) reste un code
    if isinstance(valeur, float) and valeur.is_integer():
        return str(int(valeur))
    return str(valeur).strip()


def _lignes_csv(chemin: Path) -> tuple[list[str], list[dict[str, str]]]:
    octets = chemin.read_bytes()
    try:
        contenu = octets.decode("utf-8-sig")
    except UnicodeDecodeError:
        contenu = octets.decode(ENCODAGE_EXCEL)
    with io.StringIO(contenu, newline="") as flux:
        # L'en-tête seul : csv.Sniffer échoue quand son extrait coupe une longue ligne (géométries WKT)
        separateur = max(SEPARATEURS_CSV, key=flux.readline().count)
        flux.seek(0)
        lecteur = csv.DictReader(flux, delimiter=separateur)
        colonnes = [c.strip() for c in lecteur.fieldnames or []]
        lignes = []
        for ligne in lecteur:
            # Valeurs sans colonne : décalées, elles fausseraient le site au lieu d'être signalées
            en_trop = ligne.pop(None, None)
            if en_trop is not None:
                raise ValueError(
                    f"ligne {lecteur.line_num} : {len(colonnes) + len(en_trop)} valeurs pour {len(colonnes)} "
                    "colonnes. Une valeur contient sans doute le séparateur de colonnes sans être entre guillemets."
                )
            lignes.append({k.strip(): (v or "").strip() for k, v in ligne.items()})
        return colonnes, lignes


def _lignes_geojson(chemin: Path) -> tuple[list[str], list[dict[str, str]]]:
    collection = json.loads(chemin.read_text(encoding="utf-8-sig"))
    entites = collection.get("features") if isinstance(collection, dict) else None
    if not isinstance(entites, list):
        raise ValueError("Le fichier n'est pas une FeatureCollection GeoJSON.")
    colonnes: list[str] = []
    lignes = []
    for entite in entites:
        proprietes = entite.get("properties") or {}
        for cle in proprietes:
            if cle not in colonnes:
                colonnes.append(cle)
        ligne = {k: _texte(v) for k, v in proprietes.items()}
        # Une géométrie GeoJSON vaut le geompoint obligatoire du CSV
        if entite.get("geometry") and "geompoint" not in ligne:
            ligne["geompoint"] = GEOMETRIE
            if "geompoint" not in colonnes:
                colonnes.append("geompoint")
        lignes.append(ligne)
    return colonnes, lignes


def _insee(valeur: str, parcelles: list[str]) -> str:
    """Le code commune, zéro initial rétabli quand un tableur l'a lu comme un nombre."""
    # Les parcelles tranchent : sans elles, 7730 saisi pour 77305 deviendrait une commune de l'Ardèche
    if INSEE_SANS_ZERO.match(valeur) and any(p.startswith("0" + valeur[0]) for p in parcelles):
        return "0" + valeur
    return valeur


def _colonnes_ogr(table: lecture_ogr.Table) -> list[str]:
    # La géométrie d'une couche vaut le geompoint obligatoire du CSV
    if table.spatiale and "geompoint" not in table.colonnes:
        return [*table.colonnes, "geompoint"]
    return table.colonnes


def _contenu_ogr(chemin: Path) -> _Contenu:
    classeur = chemin.suffix.lower() in lecture_ogr.EXTENSIONS_CLASSEUR
    feuille, fichier = ("feuille", "le classeur") if classeur else ("couche", "le GeoPackage")
    tables = lecture_ogr.tables(chemin)
    if not tables:
        raise ValueError(f"QGIS n'y trouve aucune {feuille}.")

    def manquantes(table: lecture_ogr.Table) -> int:
        colonnes = _colonnes_ogr(table)
        return sum(c not in colonnes for c in COLONNES_OBLIGATOIRES)

    # La première table complète ; à défaut la plus proche, pour dire ce qui lui manque
    table = min(tables, key=manquantes)
    contenu = _Contenu(_colonnes_ogr(table), [])
    if classeur:
        contenu.conseil = " Les noms de colonnes sont attendus sur la première ligne de la feuille."
    if len(tables) > 1:
        contenu.remarque = f"{feuille.capitalize()} lue : « {table.nom} » ({fichier} en compte {len(tables)})."
        contenu.precision = f" ({feuille} « {table.nom} », la plus complète des {len(tables)})"
    if manquantes(table):
        return contenu
    for ligne in table.lignes():
        valeurs = {colonne: _texte(valeur) for colonne, valeur in ligne.valeurs.items()}
        if ligne.geometrie and not valeurs.get("geompoint"):
            valeurs["geompoint"] = GEOMETRIE
        contenu.lignes.append((ligne.numero, valeurs))
    return contenu


def _contenu(chemin: Path) -> _Contenu:
    suffixe = chemin.suffix.lower()
    if suffixe in lecture_ogr.EXTENSIONS:
        return _contenu_ogr(chemin)
    colonnes, lignes = _lignes_csv(chemin) if suffixe == ".csv" else _lignes_geojson(chemin)
    # L'en-tête occupe la ligne 1
    return _Contenu(colonnes, list(enumerate(lignes, start=2)))


def lire_cnig(chemin: Path) -> LectureCnig:
    lecture = LectureCnig(fichier=chemin.name)
    if not chemin.exists():
        lecture.problemes.append(Probleme(0, "Fichier introuvable."))
        return lecture
    suffixe = chemin.suffix.lower()
    if suffixe not in EXTENSIONS:
        lecture.problemes.append(Probleme(0, MESSAGE_XLS if suffixe == ".xls" else MESSAGE_FORMAT))
        return lecture
    try:
        contenu = _contenu(chemin)
    except (UnicodeDecodeError, ValueError, json.JSONDecodeError) as erreur:
        lecture.problemes.append(Probleme(0, f"Fichier illisible : {erreur}"))
        return lecture
    colonnes, lignes = contenu.colonnes, contenu.lignes
    lecture.colonnes = colonnes
    manquantes = [c for c in COLONNES_OBLIGATOIRES if c not in colonnes]
    if manquantes:
        message = "Colonnes obligatoires absentes : " + ", ".join(manquantes) + contenu.precision + "."
        if len(manquantes) == len(COLONNES_OBLIGATOIRES):
            message += contenu.conseil
        lecture.problemes.append(Probleme(0, message))
        return lecture
    if contenu.remarque:
        lecture.problemes.append(Probleme(0, contenu.remarque, False))
    inconnues = [
        c for c in colonnes if c not in COLONNES_CNIG and c not in COLONNES_TECHNIQUES and not c.startswith("mf_")
    ]
    if inconnues:
        lecture.problemes.append(
            Probleme(
                0,
                "Colonnes hors standard ignorées : "
                + ", ".join(inconnues[:6])
                + ("…" if len(inconnues) > 6 else "")
                + ".",
                False,
            )
        )
    if not lignes:
        lecture.problemes.append(Probleme(0, "Le fichier ne contient aucun site."))
        return lecture

    identifiants: dict[str, int] = {}
    for numero, ligne in lignes:
        site_id = ligne.get("site_id", "")
        nom = ligne.get("site_nom", "")
        parcelles = parcelles_depuis_refcad(ligne.get("unite_fonciere_refcad", ""))
        insee = _insee(ligne.get("comm_insee", ""), parcelles)
        site = SiteCnig(site_id, nom, insee, parcelles, numero)
        site.valeurs = {c: ligne.get(c, "") for c in COLONNES_SAISIE}
        if not site_id:
            site.erreurs.append("site_id vide")
        elif site_id in identifiants:
            site.erreurs.append(f"site_id déjà utilisé ligne {identifiants[site_id]}")
        else:
            identifiants[site_id] = numero
        if not nom:
            site.erreurs.append("site_nom vide")
        if not FORMAT_INSEE.match(insee):
            site.erreurs.append(f"comm_insee « {insee} » invalide (5 caractères attendus)")
        if not parcelles:
            site.erreurs.append(MESSAGE_SANS_PARCELLE)
        else:
            mal_formees = [p for p in parcelles if not FORMAT_IDU.match(p)]
            if mal_formees:
                site.erreurs.append(
                    f"parcelle « {mal_formees[0]} » mal formée (14 caractères, ex. 77305000AB0160 ; "
                    "plusieurs parcelles séparées par |)"
                )
        if not ligne.get("geompoint"):
            site.erreurs.append("geompoint vide")
        # Les sites fictifs des anciens fichiers exemple n'existent pas au cadastre
        if insee == INSEE_EXEMPLE or any(p.startswith(INSEE_EXEMPLE) for p in parcelles):
            site.erreurs = [MESSAGE_SITE_EXEMPLE]
        lecture.sites.append(site)
    return lecture


def complementaires_depuis_cnig(site: SiteCnig) -> dict[str, str]:
    """Les 9 critères manuels attendus par l'API, renseignés depuis le CNIG quand c'est sûr."""
    reponses = dict.fromkeys(CHAMPS_COMPLEMENTAIRES, NE_SAIT_PAS)
    valeurs = {cle: valeur.strip().lower() for cle, valeur in site.valeurs.items()}
    reponses["etatBatiInfrastructure"] = BATI_ETAT.get(valeurs.get("bati_etat", ""), NE_SAIT_PAS)
    reponses["valeurArchitecturaleHistorique"] = BATI_PATRIMOINE.get(valeurs.get("bati_patrimoine", ""), NE_SAIT_PAS)
    if valeurs.get("sol_pollution_existe") == "pollution avérée" and valeurs.get("bati_pollution") == "amiante":
        reponses["presencePollution"] = "oui-amiante"
    else:
        reponses["presencePollution"] = SOL_POLLUTION.get(valeurs.get("sol_pollution_existe", ""), NE_SAIT_PAS)
    # « Pas de bâti » vaut pour les deux critères du bâti (normaliserBati du web)
    if PAS_DE_BATI in (reponses["etatBatiInfrastructure"], reponses["valeurArchitecturaleHistorique"]):
        reponses["etatBatiInfrastructure"] = PAS_DE_BATI
        reponses["valeurArchitecturaleHistorique"] = PAS_DE_BATI
    return reponses
