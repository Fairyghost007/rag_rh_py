# Les protections de charge de Rhéa, à un seul endroit : un disjoncteur devant les appels LLM et un limiteur
# de concurrence sur le serveur. Pas de fournisseur de repli : Groq uniquement (voir AVANCEMENT.md).
import os

from src.charge.disjoncteur import Disjoncteur
from src.charge.limiteur import Limiteur

disjoncteur_llm = Disjoncteur()
limiteur = Limiteur(int(os.environ.get("QUESTIONS_SIMULTANEES", "4")), int(os.environ.get("QUESTIONS_EN_ATTENTE", "20")))


def sante() -> dict:
    return {
        "statut": "dégradé" if disjoncteur_llm.etat == "ouvert" else "ok",
        "disjoncteur": disjoncteur_llm.etat,
        **limiteur.occupation,
    }
