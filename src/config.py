# Lecture et validation de la configuration du projet, lue dans le fichier .env
import os
import sys
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator


class Config(BaseModel):
    LLM_PROVIDER: Literal["groq"] = "groq"
    LLM_MODEL: str = Field(min_length=1)
    EMBEDDING_PROVIDER: Literal["sentence_transformers", "jina", "voyage"] = "sentence_transformers"
    EMBEDDING_MODEL: str = Field(min_length=1)
    GROQ_API_KEY: str | None = None
    JINA_API_KEY: str | None = None
    VOYAGE_API_KEY: str | None = None
    # Taille réduite des vecteurs, si le modèle le permet (Jina v3, Voyage) : à laisser vide sinon
    EMBEDDING_DIMENSIONS: int | None = Field(default=None, gt=0)
    DATABASE_URL: str = Field(pattern=r"^postgres(ql)?://")

    # Une ligne « EMBEDDING_DIMENSIONS= » laissée vide équivaut à une variable absente
    @field_validator("EMBEDDING_DIMENSIONS", mode="before")
    @classmethod
    def dimensions_vides(cls, valeur):
        return None if valeur == "" else valeur

    # Chaque fournisseur utilisé doit avoir sa clé
    @model_validator(mode="after")
    def verifier_cles(self):
        cles = {"groq": "GROQ_API_KEY", "jina": "JINA_API_KEY", "voyage": "VOYAGE_API_KEY"}
        manquantes = []
        for fournisseur in (self.LLM_PROVIDER, self.EMBEDDING_PROVIDER):
            if fournisseur == "sentence_transformers":
                continue  # modèle local : pas de clé
            cle = cles[fournisseur]
            if not getattr(self, cle):
                manquantes.append(f"{cle} : clé requise, car le fournisseur {fournisseur} est utilisé")
        # sentence_transformers renvoie toujours la dimension native du modèle
        if self.EMBEDDING_DIMENSIONS and self.EMBEDDING_PROVIDER == "sentence_transformers":
            manquantes.append("EMBEDDING_DIMENSIONS : non pris en charge avec sentence_transformers : retirez la ligne")
        if manquantes:
            raise ValueError("\n✖ ".join(manquantes))
        return self


def message_francais(erreur) -> str:
    if erreur["type"] in ("missing", "string_too_short"):
        return "valeur obligatoire"
    if erreur["type"] == "greater_than":
        return "un entier positif est attendu"
    if erreur["type"] == "int_parsing":
        return "un nombre entier est attendu"
    if erreur["type"] == "string_pattern_mismatch":
        return "attendu : postgres://utilisateur:mot-de-passe@hôte:port/base"
    if erreur["type"] == "literal_error":
        return f"option invalide, valeur attendue : {erreur['ctx']['expected'].replace(' or ', ' ou ')}"
    return erreur["msg"].removeprefix("Value error, ")


def charger_config() -> Config:
    load_dotenv()  # ne remplace pas les variables déjà définies dans le terminal
    try:
        return Config.model_validate(dict(os.environ))
    except ValidationError as exception:
        print("Configuration invalide dans .env :", file=sys.stderr)
        # include_input=False : ne jamais afficher la valeur d'une clé
        for erreur in exception.errors(include_input=False):
            champ = "".join(f"{partie} : " for partie in erreur["loc"])
            print(f"✖ {champ}{message_francais(erreur)}", file=sys.stderr)
        sys.exit(1)


config = charger_config()