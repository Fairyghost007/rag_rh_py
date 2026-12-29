# Les filtres que la question précise elle-même (auto-requête) : une période (« en janvier 2026 ») ou un type de document
# (« dans la FAQ », « selon l'accord »). Le LLM les extrait dans un objet JSON validé ; la recherche les applique ensuite
import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.llm import Llm
from src.recherche.llm_json import demander_json

TYPES = ("politique", "accord", "faq", "intranet")
FORMAT = 'Réponds uniquement avec un objet JSON : {"date": "AAAA-MM-JJ" ou null, "types": ["…"] ou null}'


def consigne(aujourdhui: str) -> str:
    return f"""Tu extrais d'une question de salarié les filtres de recherche qu'elle précise elle-même. Nous sommes le {aujourdhui}.
- date : si la question porte sur une autre période qu'aujourd'hui (« en janvier 2026 », « l'an dernier », « avant mars »), une date située dans cette période, au format AAAA-MM-JJ ; sinon null.
- types : si la question demande un type de document précis, parmi {', '.join(TYPES)} (« dans la FAQ » : faq ; « selon l'accord » : accord) ; sinon null.
N'invente rien : au moindre doute, null.
{FORMAT}"""


class Extraits(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: str | None = None
    types: list[str] | None = None

    @field_validator("date")
    @classmethod
    def date_valide(cls, valeur):
        if valeur is not None and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", valeur):
            raise ValueError("date attendue au format AAAA-MM-JJ")
        return valeur

    @field_validator("types")
    @classmethod
    def types_valides(cls, valeur):
        if valeur is not None:
            for t in valeur:
                if t not in TYPES:
                    raise ValueError(f"type invalide : {t}")
        return valeur or None


MOIS = "janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[uû]t|septembre|octobre|novembre|d[ée]cembre"
PERIODE = "(?:an|ann[ée]e|mois|semaine)s? (?:derni[eè]re?s?|pass[ée]e?s?)"
INDICES = re.compile(
    rf"(?<![\w])(?:{MOIS}|(?:19|20)\d\d|{PERIODE}|ancienn?e?s?|faq|accords?|politiques?|intranet)(?![\w])",
    re.IGNORECASE,
)


def a_des_indices(question: str) -> bool:
    return INDICES.search(question) is not None


def extraire_filtres(question: str, aujourdhui: str, llm: Llm) -> dict:
    if not a_des_indices(question):
        return {}
    lu = demander_json(llm, consigne(aujourdhui), f"<question>\n{question}\n</question>", Extraits, FORMAT)
    if not lu:
        return {}
    return {**({"enVigueurLe": lu["date"]} if lu["date"] else {}), **({"types": lu["types"]} if lu["types"] else {})}
