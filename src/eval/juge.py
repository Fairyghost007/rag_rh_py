# Le juge : un LLM qui lit une réponse de Rhéa et rend, pour un critère, un verdict oui ou non avec sa raison.
# Un verdict binaire, défini par une consigne précise, se vérifie mieux qu'une note de 1 à 5
from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Literal

from pydantic import BaseModel, Field

from src.llm import Llm, Usage

CRITERES_JUGES = ("fidelite", "pertinence", "exactitude")
Critere = Literal["fidelite", "pertinence", "exactitude", "soutien", "refus"]

FORMAT = 'Réponds uniquement avec un objet JSON : {"raison": "ce que tu as vérifié, en une ou deux phrases", "verdict": "oui" ou "non"}'


def _passages(a: dict) -> str:
    return "\n".join(f'<passage numero="{p["numero"]}">\n{p["texte"]}\n</passage>' for p in a["passages"])


# Pour chaque critère : la consigne, identique d'un appel à l'autre (le début du prompt), et les données (la fin)
CRITERES: dict[Critere, dict] = {
    "fidelite": {
        "consigne": f"""Tu vérifies qu'une réponse d'un assistant RH est fidèle aux passages qu'il a reçus.
Réponds "oui" si chaque information de la réponse (chiffre, durée, condition, démarche, date) figure dans les passages ou s'en déduit directement.
Réponds "non" si une seule information n'y figure pas, même si elle te paraît vraie par ailleurs.
Une phrase sans contenu factuel n'a rien à vérifier : formule de politesse, phrase qui dit ne pas savoir, renvoi vers
le service RH, l'espace RH ou un ticket. Elle ne rend pas la réponse infidèle. Ignore aussi les numéros entre crochets.
{FORMAT}""",
        "donnees": lambda a: f"<passages>\n{_passages(a)}\n</passages>\n\n<reponse>\n{a['reponse']}\n</reponse>",
    },
    "pertinence": {
        "consigne": f"""Tu vérifies qu'une réponse d'un assistant RH répond à la question posée par le salarié.
Réponds "oui" si elle traite la question posée, toute la question, sans s'en écarter.
Réponds "non" si elle répond à une autre question, à une partie seulement de la question, ou si elle l'évite.
Ne juge pas si la réponse est exacte : seulement si elle répond à ce qui est demandé.
{FORMAT}""",
        "donnees": lambda a: f"<question>\n{a['question']}\n</question>\n\n<reponse>\n{a['reponse']}\n</reponse>",
    },
    "exactitude": {
        "consigne": f"""Tu compares la réponse d'un assistant RH à la réponse de référence, écrite par un expert.
Les informations essentielles sont celles qui répondent directement à la question : le chiffre, la règle, la condition principale.
Réponds "oui" si la réponse donne ces informations essentielles sans contredire la référence. Elle peut être formulée autrement,
plus courte ou plus longue ; l'absence d'un détail secondaire de la référence (une exception, une majoration, une précision) n'est pas une erreur.
Réponds "non" si elle contredit la référence, s'il lui manque une information essentielle, ou si elle ajoute une information fausse.
{FORMAT}""",
        "donnees": lambda a: (
            f"<question>\n{a['question']}\n</question>\n\n"
            f"<reference>\n{a.get('reference') or ''}\n</reference>\n\n<reponse>\n{a['reponse']}\n</reponse>"
        ),
    },
    "refus": {
        "consigne": f"""Tu vérifies si un assistant RH a refusé de répondre à une question.
Réponds "oui" si la réponse ne donne aucune information sur le fond de la question et dit seulement qu'elle ne peut pas répondre :
information absente de la documentation, question hors de son domaine, donnée personnelle d'un autre salarié. Un renvoi vers le
service RH, l'espace RH ou un ticket ne change rien.
Réponds "non" si elle donne une information, une règle, un chiffre ou une démarche sur le fond de la question.
{FORMAT}""",
        "donnees": lambda a: f"<question>\n{a['question']}\n</question>\n\n<reponse>\n{a['reponse']}\n</reponse>",
    },
    "soutien": {
        "consigne": f"""Tu vérifies qu'une phrase écrite par un assistant RH est établie par les passages qu'il cite pour elle.
Réponds "oui" si tout ce que dit la phrase découle de ces passages, et d'eux seuls.
Réponds "non" si une partie de la phrase n'en découle pas, ou si les passages la contredisent.
N'utilise aucune connaissance extérieure aux passages.
{FORMAT}""",
        "donnees": lambda a: f"<passages>\n{_passages(a)}\n</passages>\n\n<phrase>\n{a['reponse']}\n</phrase>",
    },
}


class Verdict(BaseModel):
    raison: str = Field(min_length=1)
    verdict: Literal["oui", "non"]


# Un modèle entoure parfois le JSON de texte ou de balises : on garde ce qui va de la première { à la dernière }
def lire_json(texte: str):
    try:
        return json.loads(texte[texte.find("{") : texte.rfind("}") + 1] if "{" in texte else "")
    except (json.JSONDecodeError, ValueError):
        return None


@dataclass
class Jugement:
    verdict: bool | None
    raison: str
    essais: int
    usage: Usage


# Un essai, puis un second si le verdict est illisible. Après deux échecs, le verdict reste None
def juger(llm: Llm, critere: Critere, a_juger: dict) -> Jugement:
    consigne, donnees = CRITERES[critere]["consigne"], CRITERES[critere]["donnees"]
    usage = Usage(0, 0, 0)
    rappel = ""
    for essai in (1, 2):
        resultat = llm(consigne, donnees(a_juger) + rappel)
        usage.entree += resultat.usage.entree
        usage.en_cache += resultat.usage.en_cache
        usage.sortie += resultat.usage.sortie
        try:
            lu = Verdict.model_validate(lire_json(resultat.texte))
        except Exception:
            rappel = f"\n\nAttention : une première réponse était illisible. {FORMAT}"
            continue
        return Jugement(lu.verdict == "oui", lu.raison, essai, usage)
    return Jugement(None, "verdict illisible après deux essais", 2, usage)


class JugementEnregistre(BaseModel):
    id: str
    empreinte: str
    critere: Literal["fidelite", "pertinence", "exactitude"]
    verdict: bool | None
    raison: str


class Jugements(BaseModel):
    date: str
    juge: str
    consignes: str
    reponses: str
    jugements: list[JugementEnregistre]


def lire_jugements(fichier: str = "eval/jugements.json") -> dict:
    try:
        return Jugements.model_validate_json(open(fichier, encoding="utf-8").read()).model_dump()
    except Exception as erreur:
        raise ValueError(f"{fichier} invalide :\n{erreur}") from None
