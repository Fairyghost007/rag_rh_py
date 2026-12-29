# Une conversation : « Combien de RTT ai-je par an ? », puis « Et à 80 % ? ». Seule, la seconde question ne dit pas de
# quoi elle parle : le LLM la condense avec l'historique en une question autonome, que l'on cherche à sa place
from typing import TypedDict

from pydantic import BaseModel, Field


class Echange(TypedDict):
    question: str
    reponse: str

from src.llm import Llm
from src.recherche.llm_json import demander_json

TOURS = 3  # le nombre d'échanges remis au LLM, les plus récents
FORMAT = 'Réponds uniquement avec un objet JSON : {"question": "la question autonome"}'
CONSIGNE = (
    "Tu reformules la dernière question d'un salarié pour qu'elle se comprenne seule, sans l'historique de la conversation : "
    "remplace « et pour… », « il », « ça », « les » par ce qu'ils désignent dans les échanges précédents.\n"
    "Garde la langue et le sens de la question. Ne réponds pas à la question. Si elle se comprend déjà seule, rends-la telle quelle.\n"
    f"{FORMAT}"
)


class Condensee(BaseModel):
    question: str = Field(min_length=1)


def condenser(question: str, historique: list[dict], llm: Llm, tours: int = TOURS) -> str:
    if not historique:
        return question  # première question : rien à condenser, pas d'appel au LLM
    echanges = "\n\n".join(f"Salarié : {e['question']}\nRhéa : {e['reponse']}" for e in historique[-tours:])
    lu = demander_json(
        llm, CONSIGNE, f"<historique>\n{echanges}\n</historique>\n\n<question>\n{question}\n</question>", Condensee, FORMAT
    )
    return lu["question"] if lu else question
