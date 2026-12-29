# Reclasser des passages (reranking) : Groq lit la question et chaque passage ensemble, et donne un ordre de pertinence.
# Pas de cross-encoder local dans ce projet (aucun modèle Transformers)
from pydantic import BaseModel, Field

from src.llm import Llm
from src.recherche.llm_json import demander_json
from src.recherche.reglages import CANDIDATS_LLM

# Un candidat qu'il oublie passe après les autres, dans l'ordre de la recherche. Le prompt doit tenir dans la fenêtre
# de contexte : sans réglage, 20 passages de 600 caractères au plus
LONGUEUR = 600
FORMAT_ORDRE = 'Réponds uniquement avec un objet JSON : {"ordre": [numéros des passages, du plus utile au moins utile]}'
CONSIGNE_ORDRE = (
    "Tu classes des passages de la documentation RH de Kalyo selon leur utilité pour répondre à la question d'un salarié.\n"
    "Le plus utile est celui qui contient la réponse ; ensuite ceux qui aident ; en dernier ceux qui n'ont rien à voir. "
    f"Ne réponds pas à la question.\n{FORMAT_ORDRE}"
)


class Ordre(BaseModel):
    ordre: list[int] = Field()


def a_lire(passage: dict) -> str:
    return f"{' > '.join(passage['titres'])}\n{passage['texte']}"


def par_le_llm(llm: Llm, maximum: int = CANDIDATS_LLM):
    def reclasseur(question: str, candidats: list[dict]) -> list[float]:
        passages = candidats[:maximum]
        liste = "\n".join(
            f'<passage numero="{i + 1}">\n{a_lire(p)[:LONGUEUR]}\n</passage>'
            for i, p in enumerate(passages)
        )
        lu = demander_json(
            llm,
            CONSIGNE_ORDRE,
            f"<question>\n{question}\n</question>\n\n<passages>\n{liste}\n</passages>",
            Ordre,
            FORMAT_ORDRE,
        )
        # Une note par candidat : le premier cité reçoit la plus haute ; les oubliés gardent 0 ou moins, dans l'ordre reçu
        notes = [-i / len(candidats) for i in range(len(candidats))]
        vus: set[int] = set()
        for numero in (lu["ordre"] if lu else []):
            if numero < 1 or numero > len(passages) or numero in vus:
                continue
            notes[numero - 1] = len(passages) - len(vus)
            vus.add(numero)
        return notes

    return reclasseur


# Reclasser : noter les passages, les trier par note, garder les k meilleurs. Le score de chaque passage reste sa
# similarité cosinus (le seuil d'abstention la compare)
def reclasser(question: str, passages: list[dict], reclasseur, k: int) -> list[dict]:
    if not passages:
        return []
    notes = reclasseur(question, passages)
    return [
        paire["passage"]
        for paire in sorted(
            ({"passage": p, "note": notes[i]} for i, p in enumerate(passages)),
            key=lambda x: -x["note"],
        )[:k]
    ]
