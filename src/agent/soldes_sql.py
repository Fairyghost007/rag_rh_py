# L'outil statistique de Rhéa : les questions chiffrées sur les soldes (combien, quelle moyenne, qui a le plus)
# passent par une requête SQL, écrite par un LLM et exécutée avec les droits du salarié connecté. Le
# LLM de l'agent ne voit ni la base ni le SQL des autres : il reçoit le périmètre, la requête et son résultat
from pydantic import BaseModel, Field

from src.agent.outil import ResultatOutil, definir_outil
from src.sql.acces import perimetre
from src.sql.texte_vers_sql import en_texte, interroger


class ParamsSoldes(BaseModel):
    question: str = Field(description="La question chiffrée, en français, telle que le salarié la pose", min_length=5, max_length=300)


def interroger_soldes(base, llm):
    def executer(args: ParamsSoldes, contexte: dict) -> ResultatOutil:
        if not contexte.get("matricule"):
            return ResultatOutil("Aucun salarié n'est connecté : les soldes ne peuvent pas être consultés. Proposez de se connecter à l'espace RH.")
        portee = perimetre(base, contexte["matricule"])
        r = interroger(llm, base, args.question, contexte["matricule"])
        if not r["resultat"]:
            return ResultatOutil(f"La requête n'a pas pu être exécutée ({r['erreur']}). Dites au salarié que cette question n'a pas de réponse.")
        return ResultatOutil(
            f"Périmètre : {portee}.\nRequête : {' '.join(r['sql'].split())}\nRésultat :\n{en_texte(r['resultat'])}"
        )

    return definir_outil(
        "interroger_soldes",
        "Répond aux questions chiffrées sur les soldes de congés payés et de RTT : combien de salariés, quelle moyenne, quel "
        "total, qui a le plus ou le moins. Écrit une requête SQL en lecture seule et l'exécute avec les droits du salarié "
        "connecté : ses propres soldes, ceux de son équipe s'il est manager, ceux de tous s'il est au service RH. Pour son "
        "seul solde, consulter_solde suffit.",
        ParamsSoldes,
        executer,
    )
