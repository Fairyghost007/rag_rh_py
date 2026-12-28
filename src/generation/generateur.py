# Le générateur Groq : il reçoit le prompt augmenté et rend la réponse de Rhéa, avec les tokens consommés.
# json : la réponse est demandée en JSON, au format de structure.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterator

from src.generation.prompt import PromptAugmente
from src.generation.structure import DemandeJson
from src.llm import Usage


@dataclass
class Citation:
    numero: int  # le numéro du passage cité
    texte_cite: str  # le texte qu'il en cite


@dataclass
class Generation:
    texte: str
    usage: Usage
    citations: list[Citation] | None = None


# En flux : la réponse arrive en morceaux, puis une fin avec les tokens consommés
@dataclass
class MorceauTexte:
    texte: str


@dataclass
class MorceauCitation:
    citation: Citation


@dataclass
class MorceauFin:
    usage: Usage


Morceau = MorceauTexte | MorceauCitation | MorceauFin
Generateur = Callable[[PromptAugmente, DemandeJson | None], Generation]
GenerateurEnFlux = Callable[[PromptAugmente], Iterator[Morceau]]


def creer_generateur() -> Generateur:
    from groq import Groq

    from src.config import config
    from src.generation.groq import repondre_avec_groq

    client = Groq(api_key=config.GROQ_API_KEY)
    effort = "low" if "gpt-oss" in config.LLM_MODEL else None

    def generer(prompt: PromptAugmente, json: DemandeJson | None = None) -> Generation:
        return repondre_avec_groq(client, config.LLM_MODEL, prompt, json, effort)

    return generer


def creer_generateur_en_flux() -> GenerateurEnFlux:
    from groq import Groq

    from src.config import config
    from src.generation.groq import streamer_avec_groq

    client = Groq(api_key=config.GROQ_API_KEY)
    effort = "low" if "gpt-oss" in config.LLM_MODEL else None

    def generer(prompt: PromptAugmente) -> Iterator[Morceau]:
        return streamer_avec_groq(client, config.LLM_MODEL, prompt, effort)

    return generer
