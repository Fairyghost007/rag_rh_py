# Le LLM de l'agent : il reçoit la conversation et la liste des outils, et rend soit une réponse, soit des demandes
# d'appel d'outil. La conversation suit un format commun ; l'adaptateur Groq la traduit pour l'API Chat Completions
from dataclasses import dataclass, field
from typing import Any, Callable

from src.llm import Usage


@dataclass
class AppelOutil:
    id: str
    nom: str
    arguments: Any


@dataclass
class Message:
    role: str  # "utilisateur" | "assistant" | "outil"
    texte: str
    appels: list[AppelOutil] = field(default_factory=list)
    id: str | None = None
    erreur: bool = False
    brut: Any = None


@dataclass
class ReponseAgent:
    texte: str
    appels: list[AppelOutil]
    usage: Usage
    brut: Any = None


# (systeme, messages, outils, options) -> ReponseAgent ; sansOutil : le dernier tour
LlmAgent = Callable[[str, list[Message], list, dict], ReponseAgent]


def creer_llm_agent(modele: str | None = None) -> LlmAgent:
    from src.agent.groq import agent_groq

    return agent_groq(modele)
