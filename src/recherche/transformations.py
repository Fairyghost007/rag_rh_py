# Transformer la question avant de chercher : le LLM la réécrit, en propose plusieurs formulations, imagine un passage
# qui y répondrait (HyDE) ou la découpe en sous-questions. Chaque transformation coûte un appel au LLM avant la recherche
from pydantic import BaseModel, Field

from src.llm import Llm
from src.recherche.llm_json import demander_json

FORMAT = 'Réponds uniquement avec un objet JSON : {"requetes": ["…"]}'
CONTEXTE = "Tu aides un moteur de recherche dans la documentation RH de Kalyo, une entreprise française. Ne réponds jamais à la question."

CONSIGNES = {
    "reecrire": f"{CONTEXTE}\nRéécris la question du salarié en une requête de recherche claire, en français, avec les mots qu'emploierait un document RH : termes complets, sans abréviation ni faute.\n{FORMAT}",
    "multiplier": f"{CONTEXTE}\nPropose trois formulations différentes de la question du salarié, en français, qui pourraient chacune retrouver le passage qui y répond : change les mots, garde le sens.\n{FORMAT}",
    "hyde": f"{CONTEXTE}\nÉcris un court passage, trois phrases au plus, tel qu'il pourrait figurer dans une politique RH et qui répondrait à la question. Si tu ne connais pas les chiffres, invente-les : ce passage sert seulement à la recherche, personne ne le lira.\n{FORMAT}",
    "decomposer": f"{CONTEXTE}\nSi la question du salarié contient plusieurs questions, découpe-la en sous-questions qui se comprennent seules, en français. Sinon, rends-la telle quelle, en une seule requête.\n{FORMAT}",
}


class Requetes(BaseModel):
    requetes: list[str] = Field(min_length=1, max_length=5)


# Les requêtes à chercher. Si le LLM ne rend rien de lisible, on cherche la question telle quelle. Le passage de HyDE
# arrive souvent phrase par phrase, une phrase par élément : on recolle les phrases, pour chercher un seul passage
def transformer(question: str, transformation: str, llm: Llm) -> list[str]:
    lu = demander_json(llm, CONSIGNES[transformation], f"<question>\n{question}\n</question>", Requetes, FORMAT)
    if not lu:
        return [question]
    return [" ".join(lu["requetes"])] if transformation == "hyde" else lu["requetes"]
