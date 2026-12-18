"""Utilisateur de l'extension : déclarant de sa structure (ADR-0055 de Mutafriches), mémorisé dans QGIS."""

import re
from dataclasses import dataclass, replace

from ..core import reglages
from ..core.client_api import url_api
from ..core.declaration import TYPES_STRUCTURE, Declaration, hote_de_domaine, origine_declaree

# Miroir de FORMAT_EMAIL (formulaire de déclaration web)
FORMAT_MAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass
class Utilisateur:
    prenom: str = ""
    nom: str = ""
    structure: str = ""
    type_structure: str = ""
    domaine: str = ""
    mail: str = ""
    # Jamais coché par défaut, mais exigé pour utiliser l'extension (ADR-0006) : l'accueil ne se
    # valide pas sans lui
    accepte_contact: bool = False

    def erreurs_coordonnees(self) -> dict[str, str]:
        """Miroir de validerDeclaration (formulaire web) : tout est obligatoire pour l'API."""
        erreurs: dict[str, str] = {}
        if len(self.structure.strip()) < 2:
            erreurs["structure"] = "Indiquez le nom de votre structure."
        if self.type_structure not in TYPES_STRUCTURE:
            erreurs["type_structure"] = "Choisissez un type de structure."
        # Plus précis que le formulaire web : une adresse e-mail entière est ici l'erreur la plus probable
        if "@" in self.domaine:
            erreurs["domaine"] = "Indiquez seulement ce qui suit le @, par exemple ma-collectivite.fr."
        elif not hote_de_domaine(self.domaine):
            erreurs["domaine"] = (
                "Indiquez un nom de domaine complet, avec son extension, par exemple ma-collectivite.fr."
            )
        if not self.prenom.strip():
            erreurs["prenom"] = "Indiquez votre prénom."
        if not self.nom.strip():
            erreurs["nom"] = "Indiquez votre nom."
        if not FORMAT_MAIL.match(self.mail.strip()):
            erreurs["mail"] = "Indiquez une adresse e-mail valide, par exemple nom@domaine.fr."
        return erreurs

    def erreurs(self) -> dict[str, str]:
        """Coordonnées et accord de contact : l'extension exige les deux, l'API seulement les premières."""
        erreurs = self.erreurs_coordonnees()
        if not self.accepte_contact:
            erreurs["accepte_contact"] = "Cochez cette case pour utiliser l'extension."
        return erreurs

    @property
    def valide(self) -> bool:
        return not self.erreurs()

    @property
    def resume(self) -> str:
        identite = " ".join(valeur.strip() for valeur in (self.prenom, self.nom) if valeur.strip())
        return " · ".join(valeur.strip() for valeur in (identite, self.structure, self.domaine) if valeur.strip())

    def declaration(self) -> Declaration:
        return Declaration(
            structure=self.structure,
            type_structure=self.type_structure,
            domaine=self.domaine,
            prenom=self.prenom,
            nom=self.nom,
            email=self.mail,
            accepte_contact=self.accepte_contact,
        )


def charger_utilisateur() -> Utilisateur:
    return Utilisateur(
        prenom=reglages.PRENOM.value(),
        nom=reglages.NOM.value(),
        structure=reglages.STRUCTURE.value(),
        type_structure=reglages.TYPE_STRUCTURE.value(),
        domaine=reglages.DOMAINE.value(),
        mail=reglages.MAIL.value(),
        accepte_contact=reglages.ACCEPTE_CONTACT.value(),
    )


def enregistrer_utilisateur(utilisateur: Utilisateur) -> None:
    reglages.PRENOM.setValue(utilisateur.prenom.strip())
    reglages.NOM.setValue(utilisateur.nom.strip())
    reglages.STRUCTURE.setValue(utilisateur.structure.strip())
    reglages.TYPE_STRUCTURE.setValue(utilisateur.type_structure)
    # Une adresse collée (https://www.exemple.fr/outil) est ramenée à son hôte, celui qui est déclaré
    reglages.DOMAINE.setValue(hote_de_domaine(utilisateur.domaine) or utilisateur.domaine.strip())
    reglages.MAIL.setValue(utilisateur.mail.strip())
    reglages.ACCEPTE_CONTACT.setValue(utilisateur.accepte_contact)


def coordonnees_verrouillees(utilisateur: Utilisateur) -> bool:
    """Structure déclarée à l'API : ses coordonnées ne se modifient plus dans l'extension (ADR-0006)."""
    if utilisateur.erreurs_coordonnees():
        return False
    # Une structure déclarée avant que l'accord soit exigé reste verrouillée : seule la case manque
    return bool(origine_declaree(url_api(), replace(utilisateur.declaration(), accepte_contact=False)))
