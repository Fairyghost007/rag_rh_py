# Demander au LLM un objet JSON validé par un schéma Pydantic, comme le juge de l'évaluation : un essai, puis un
# second qui rappelle le format. None après deux réponses illisibles : l'appelant continue sans l'aide du LLM
from typing import Any, Callable, TypeVar

from pydantic import BaseModel, ValidationError

from src.eval.juge import lire_json
from src.llm import Llm

T = TypeVar("T", bound=BaseModel)


def demander_json(
    llm: Llm, consigne: str, donnees: str, schema: type[T], format_json: str
) -> Any | None:
    rappel = ""
    for _ in (1, 2):
        resultat = llm(consigne, donnees + rappel)
        try:
            return schema.model_validate(lire_json(resultat.texte)).model_dump()
        except (ValidationError, ValueError, TypeError):
            rappel = f"\n\nAttention : une première réponse était illisible. {format_json}"
    return None
