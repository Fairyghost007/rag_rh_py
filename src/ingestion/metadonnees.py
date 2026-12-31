# Les métadonnées d'un document : lues dans chaque format, puis validées par un schéma commun
from __future__ import annotations

from datetime import date
import os
from pathlib import Path
import re
from typing import Literal

from bs4 import BeautifulSoup
from pydantic import BaseModel, Field, ValidationError, field_validator
import yaml

from src.ingestion.tickets import Ticket, donnees_personnelles


class Metadonnees(BaseModel):
    id: str = Field(pattern=r"^[A-Z0-9-]+$")
    titre: str = Field(min_length=1)
    type: Literal["politique", "accord", "faq", "intranet", "ticket"]
    date_effet: str  # à partir de quand le document s'applique : 2026-03-01
    remplace: str | None = None  # l'identifiant de la version précédente
    remplace_par: str | None = None  # ajouté par lier_versions
    acces: Literal["tous", "manager", "rh"]  # qui a le droit de lire le document
    langue: Literal["fr", "en"]
    site: list[Literal["lyon", "nantes"]] = Field(min_length=1)
    categorie: str | None = None  # tickets seulement
    donnees_personnelles: list[str] | None = None  # tickets seulement

    @field_validator("date_effet")
    @classmethod
    def date_valide(cls, valeur: str) -> str:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", valeur):
            raise ValueError("date attendue au format AAAA-MM-JJ")
        try:
            date.fromisoformat(valeur)
        except ValueError:
            raise ValueError("date invalide") from None
        return valeur


def _message_erreur(erreur: dict) -> str:
    genre = erreur["type"]
    champ = erreur["loc"][-1] if erreur["loc"] else ""
    if genre in ("missing", "string_too_short", "too_short"):
        return "valeur obligatoire"
    if genre == "string_pattern_mismatch":
        if champ == "id":
            return "majuscules, chiffres et tirets"
        return "format invalide"
    if genre == "literal_error":
        return f"option invalide, valeur attendue : {erreur['ctx']['expected']}"
    return erreur["msg"].removeprefix("Value error, ")


# Valide les métadonnées lues dans un fichier ; en cas d'erreur, dit lesquelles et pourquoi
def valider(brutes: object, source: str) -> Metadonnees:
    try:
        return Metadonnees.model_validate(brutes)
    except ValidationError as exception:
        details = "\n".join(
            f"✖ {'.'.join(str(partie) for partie in erreur['loc'])} : {_message_erreur(erreur)}"
            for erreur in exception.errors(include_input=False)
        )
        raise ValueError(f"{source} : métadonnées invalides\n{details}") from None


# YAML : les dates restent des chaînes « 2026-01-01 » (YAML 1.2 comme dans le cours), pas des objets date
class _ChargeurYaml(yaml.SafeLoader):
    pass


_ChargeurYaml.yaml_implicit_resolvers = {
    initiale: [(tag, motif) for tag, motif in resolveurs if tag != "tag:yaml.org,2002:timestamp"]
    for initiale, resolveurs in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


def _charger_yaml(texte: str) -> object:
    return yaml.load(texte, Loader=_ChargeurYaml)


# PDF et image scannée : un fichier YAML voisin, du même nom
def lire_yaml_voisin(chemin_pdf: str) -> object:
    stem, ext = os.path.splitext(chemin_pdf)
    chemin_yaml = f"{stem}.yaml" if ext.lower() in (".pdf", ".jpg", ".jpeg", ".png") else f"{chemin_pdf}.yaml"
    try:
        return _charger_yaml(Path(chemin_yaml).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"{chemin_pdf} : métadonnées manquantes (pas de fichier {chemin_yaml})") from None


# Markdown : l'en-tête YAML, en haut du fichier
def lire_entete_yaml(entete: str) -> object:
    return _charger_yaml(entete)


# HTML : les balises <meta name="kalyo:…">, et le titre de la page
def lire_balises_meta(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")

    def meta(nom: str) -> str | None:
        balise = soup.find("meta", attrs={"name": f"kalyo:{nom}"})
        return balise.get("content") if balise else None

    titre = soup.find("title")
    site = meta("site")
    return {
        "id": meta("id"),
        "titre": (titre.get_text() if titre else "").split(" | ")[0],  # « Qui contacter ? | Intranet Kalyo »
        "type": meta("type"),
        "date_effet": meta("date_effet"),
        "acces": meta("acces"),
        "langue": meta("langue"),
        "site": site.split(",") if site else None,
    }


# La langue d'un texte, d'après ses mots les plus courants
_COURANTS = {
    "fr": ["le", "la", "les", "de", "des", "et", "est", "pour", "vous", "je"],
    "en": ["the", "and", "is", "for", "you", "to", "of", "my", "it", "in"],
}


def detecter_langue(texte: str) -> Literal["fr", "en"]:
    mots = re.findall(r"[^\W\d_]+", texte.lower())  # \p{L}+ en JavaScript
    compter = lambda langue: sum(1 for mot in mots if mot in _COURANTS[langue])  # noqa: E731
    return "en" if compter("en") > compter("fr") else "fr"


# Tickets : les champs du ticket ; seul le service RH y a accès
def metadonnees_du_ticket(ticket: Ticket, texte: str) -> dict:
    return {
        "id": ticket["id"],
        "titre": ticket["sujet"],
        "type": "ticket",
        "date_effet": ticket["date"],
        "acces": "rh",
        "langue": detecter_langue(texte),
        "site": [ticket["site"]],
        "categorie": ticket["categorie"],
        "donnees_personnelles": donnees_personnelles(texte, ticket),
    }


# Les versions : quand un document en remplace un autre, l'ancien reçoit le lien inverse
def lier_versions(liste: list) -> None:
    for element in liste:
        metadonnees = element.metadonnees
        ancien = next((autre for autre in liste if autre.metadonnees.id == metadonnees.remplace), None)
        if ancien:
            ancien.metadonnees.remplace_par = metadonnees.id
