# Vérifier chaque réponse avant de la rendre : un LLM découpe la réponse en affirmations et dit si chacune est établie
# par les passages lus. Une affirmation importante sans preuve déclenche une unique relance ; sinon Rhéa s'abstient.
# Option coupée par défaut (VERIFICATION=oui), la mesure de production décide si elle est retenue.
import json

from pydantic import BaseModel, Field

CONSIGNE_VERIFICATION = """Tu vérifies la réponse d'un assistant RH contre les passages que ses outils ont lus.
Découpe la réponse en affirmations. Pour chacune, dis si elle est appuyée par les passages, et si elle est importante.
Une affirmation dont l'importance n'est pas précisée compte comme importante.
Réponds uniquement par un objet JSON conforme au schéma."""


class Affirmation(BaseModel):
    affirmation: str
    appuyee: bool
    importante: bool = True
    raison: str


class Lue(BaseModel):
    affirmations: list[Affirmation]


def demander_json(llm, consigne: str, schema) -> object:
    rappel = ""
    for _ in range(2):
        reponse = llm(consigne + "\n" + rappel, "")
        try:
            return schema.model_validate_json(reponse.texte)
        except Exception as erreur:
            rappel = f"Attention : la réponse précédente était invalide ({str(erreur).splitlines()[0]}). Rends uniquement l'objet JSON attendu."
    raise ValueError("JSON invalide après deux essais")


def verifier_reponse(llm, question: str, reponse: str, passages: list[dict]) -> dict:
    blocs = "\n\n".join(f'<passage source="{p["id"]}">\n{p["texte"]}\n</passage>' for p in passages)
    donnees = f"<question>\n{question}\n</question>\n\n<passages>\n{blocs}\n</passages>\n\n<reponse>\n{reponse}\n</reponse>"
    try:
        lu = demander_json(
            lambda debut, fin: llm(debut, fin),
            f"{CONSIGNE_VERIFICATION}\nSchéma : {json.dumps(Lue.model_json_schema())}\n{donnees}",
            Lue,
        )
    except Exception:
        return {"appuyee": True, "affirmations": [], "illisible": True}
    affirmations = [a.model_dump() for a in lu.affirmations]
    return {"appuyee": all(a["appuyee"] or not a["importante"] for a in affirmations), "affirmations": affirmations, "illisible": False}


def relance(v: dict) -> str:
    mauvaises = "\n".join(f"- « {a['affirmation']} » : {a['raison']}" for a in v["affirmations"] if not a["appuyee"] and a["importante"])
    return ("Ta réponse contient des affirmations que tes outils n'ont pas établies :\n" + mauvaises +
            "\nRéécris ta réponse en t'en tenant à ce que disent les passages. N'affirme pas ce qu'ils n'établissent pas, ou propose d'ouvrir un ticket.")
