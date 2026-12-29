# Le jeu d'évaluation : des questions de référence, chacune avec ce que Rhéa doit faire. Une question couverte
# a une réponse de référence et ses passages attendus ; une question hors corpus ou interdite attend une abstention
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, TypeAdapter

from src.recherche.conversation import Echange


class QuestionCouverte(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^Q\d{2,}$")
    question: str = Field(min_length=1)
    date: str | None = None
    origine: Literal["ecrite", "synthetique"]
    historique: list[Echange] | None = Field(default=None, max_length=3)
    categorie: Literal["couverte"]
    reponse: str = Field(min_length=1)
    passages: dict[str, Literal[1, 2]]

    def model_post_init(self, _contexte):
        if 2 not in self.passages.values():
            raise ValueError("au moins un passage doit répondre (pertinence 2)")


class QuestionAbstention(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^Q\d{2,}$")
    question: str = Field(min_length=1)
    date: str | None = None
    origine: Literal["ecrite", "synthetique"]
    historique: list[Echange] | None = Field(default=None, max_length=3)
    categorie: Literal["hors-corpus", "interdite"]


QuestionDeReference = TypeAdapter(QuestionCouverte | QuestionAbstention)
Jeu = TypeAdapter(list[QuestionCouverte | QuestionAbstention])


def lire_jeu(fichier: str = "eval/jeu.json") -> list[dict]:
    try:
        donnees = json.loads(open(fichier, encoding="utf-8").read())
        questions = Jeu.validate_python(donnees)
    except (ValidationError, ValueError, json.JSONDecodeError, OSError) as erreur:
        raise ValueError(f"{fichier} invalide :\n{erreur}") from None
    ids = [q.id for q in questions]
    if len(ids) != len(set(ids)):
        doublons = sorted({id_ for id_ in ids if ids.count(id_) > 1})
        raise ValueError(f"{fichier} invalide : identifiant en double : {', '.join(doublons)}")
    return [q.model_dump(exclude_none=True) for q in questions]
