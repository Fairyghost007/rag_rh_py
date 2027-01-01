# Un outil que le LLM peut appeler : un nom, une description, des paramètres décrits par un modèle Pydantic, et la
# fonction qui fait le travail. Le LLM ne fait que demander l'appel ; notre code l'exécute
from dataclasses import dataclass
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, TypeAdapter

Contexte = dict  # {"date": "AAAA-MM-JJ", "matricule": "K0101"?} : jamais choisi par le LLM


@dataclass
class ResultatOutil:
    texte: str
    passages: list[dict] | None = None
    nonFiable: bool = False


@dataclass
class Outil:
    nom: str
    description: str
    parametres: type[BaseModel]
    executer: Callable[[Any, Contexte], ResultatOutil]
    aConfirmer: Callable[[Any], str] | None = None

    def valider(self, arguments: Any):
        return TypeAdapter(self.parametres).validate_python(arguments)  # un modèle Pydantic, pas un dict

    def schema_json(self) -> dict:
        sch = self.parametres.model_json_schema()
        sch.pop("$defs", None)
        sch.pop("title", None)
        for propriete in sch.get("properties", {}).values():
            for cle in ("minLength", "maxLength", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"):
                propriete.pop(cle, None)
        return sch


def definir_outil(nom: str, description: str, parametres: type[BaseModel], executer, aConfirmer=None) -> Outil:
    return Outil(nom, description, parametres, executer, aConfirmer)
