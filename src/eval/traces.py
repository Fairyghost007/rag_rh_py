# Les traces de la recherche : pour chaque question du jeu, les candidats que la recherche a rendus, dans l'ordre, avec
# leur score. On les enregistre une fois, puis on les analyse autant qu'on veut sans relancer la recherche
import json

from pydantic import BaseModel


class Trace(BaseModel):
    id: str
    question: str
    autonome: str | None = None
    candidats: list[dict]


class FichierDeTraces(BaseModel):
    date: str
    embeddings: str
    recherche: str
    profondeur: int
    traces: list[Trace]


def lire_traces(fichier: str) -> dict:
    try:
        return FichierDeTraces.model_validate_json(open(fichier, encoding="utf-8").read()).model_dump(exclude_none=True)
    except Exception as erreur:
        raise ValueError(f"{fichier} invalide :\n{erreur}") from None
