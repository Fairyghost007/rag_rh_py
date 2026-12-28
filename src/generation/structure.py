# Une réponse structurée : au lieu d'un texte libre, Rhéa renvoie un objet JSON que le programme peut lire et contrôler :
# la réponse, ses sources (numéro du passage et phrase citée) et un niveau de confiance. Pydantic le décrit et le valide
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.llm import ReponseLlm, Usage


class SourceRhea(BaseModel):
    model_config = ConfigDict(extra="forbid")

    passage: int = Field(description="Le numéro du passage cité")
    citation: str = Field(description="La phrase du passage qui justifie la réponse, recopiée mot pour mot, sans l'abréger")


class ReponseRhea(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reponse: str = Field(description="La réponse au salarié, en texte brut, avec les numéros des passages entre crochets")
    sources: list[SourceRhea] = Field(
        description="Une entrée par passage cité ; une liste vide si les passages ne permettent pas de répondre"
    )
    confiance: Literal["haute", "moyenne", "basse"] = Field(
        description="haute : les passages répondent clairement ; moyenne : ils répondent en partie ; basse : ils répondent mal ou pas du tout"
    )


# Demander du JSON : la consigne du second essai s'ajoute à la fin du message
@dataclass
class DemandeJson:
    consigne: str | None = None


# 1. Valider le texte reçu : du JSON, conforme au schéma, et dont les sources ne citent que des passages fournis
def valider(texte: str, nombre_de_passages: int) -> dict:
    try:
        donnees = ReponseRhea.model_validate_json(texte)
    except ValidationError as erreur:
        if any(e["type"] == "json_invalid" for e in erreur.errors()):
            return {"ok": False, "erreur": "la réponse n'est pas du JSON valide"}
        details = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'])} : {e['msg'].removeprefix('Value error, ')}"
            for e in erreur.errors(include_input=False)
        )
        return {"ok": False, "erreur": details}
    inconnus = [s.passage for s in donnees.sources if s.passage < 1 or s.passage > nombre_de_passages]
    if inconnus:
        return {
            "ok": False,
            "erreur": f"passage {', '.join(map(str, inconnus))} inexistant : les passages vont de 1 à {nombre_de_passages}",
        }
    return {"ok": True, "reponse": donnees}


# Un appel au LLM qui doit rendre du JSON, avec la consigne du second essai s'il y en a une
AppelJson = Callable[[str | None], ReponseLlm]


@dataclass
class ResultatJson:
    reponse: ReponseRhea
    essais: int
    usage: Usage


# 2. Un essai, puis un second si la réponse est invalide. Le LLM ne garde aucun souvenir d'un appel à l'autre :
# le second essai renvoie tout le prompt, plus une phrase qui dit ce qui n'allait pas
def repondre_en_json(appeler: AppelJson, nombre_de_passages: int) -> ResultatJson:
    usage = Usage(0, 0, 0)
    consigne = None
    for essai in (1, 2):
        resultat = appeler(consigne)
        usage.entree += resultat.usage.entree
        usage.en_cache += resultat.usage.en_cache
        usage.sortie += resultat.usage.sortie
        validation = valider(resultat.texte, nombre_de_passages)
        if validation["ok"]:
            return ResultatJson(validation["reponse"], essai, usage)
        consigne = (
            f"Attention : une première réponse à cette question était invalide ({validation['erreur']}). "
            "Réponds avec un objet JSON conforme au schéma."
        )
    raise ValueError(f"Réponse invalide après deux essais. {consigne}")
