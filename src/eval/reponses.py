# Les réponses de Rhéa enregistrées pour le jeu d'évaluation : pour chaque question, ce que la recherche a trouvé,
# ce qui a été envoyé au LLM et ce qu'il a répondu. Le juge et les métriques travaillent ensuite sur ce fichier
import hashlib
import json
from typing import Literal

from pydantic import BaseModel, Field

from src.generation.prompt import BUDGET_PASSAGES, PASSAGES_DEMANDES


class ReponseEnregistree(BaseModel):
    id: str
    question: str
    date: str  # la date du jour donnée à Rhéa
    trouves: list[dict]  # {id, score}, dans l'ordre de la recherche
    passages: list[dict]  # {numero, id, texte} : ceux envoyés au LLM
    texte: str
    sources: list[dict]
    abstention: Literal["avant-llm", "sans-source"] | None
    duree: float  # en millisecondes
    autonome: str | None = None  # question de suite condensée avec l'historique
    recherche: str | None = None  # réglages de recherche en clair


class Enregistrement(BaseModel):
    date: str
    llm: str
    embeddings: str
    prompt: str  # la version du prompt système et son empreinte
    k: int = PASSAGES_DEMANDES
    budget: int = BUDGET_PASSAGES
    reponses: list[ReponseEnregistree]


def lire_reponses(fichier: str = "eval/reponses.json") -> dict:
    try:
        donnees = json.loads(open(fichier, encoding="utf-8").read())
        return Enregistrement.model_validate(donnees).model_dump()
    except Exception as erreur:
        raise ValueError(f"{fichier} invalide :\n{erreur}") from None


# L'empreinte d'une réponse : une étiquette ou un verdict du juge ne vaut que pour le texte exact qui a été jugé
def empreinte(texte: str) -> str:
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()[:12]
