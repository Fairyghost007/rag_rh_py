# Poser une question à l'agent Rhéa construit avec LangGraph (stand-in Python de Mastra).
# Lancement : python -m src.outils.mastra ["votre question"] [--date AAAA-MM-JJ]
import argparse
import time

from src.agent.chercher import chercher_documents
from src.agent.llm_agent import Message
from src.db import BasePostgres, connecter
from src.frameworks.mastra import agent_mastra
from src.generation.prompt import PASSAGES_DEMANDES, fin_du_message
from src.generation.systeme import lire_prompt_systeme
from src.recherche.passages import aujourdhui, trouver_passages

parser = argparse.ArgumentParser(description="Pose une question à l'agent Rhéa (LangGraph).")
parser.add_argument("question", nargs="?", default="Combien de jours de télétravail ai-je par semaine ?")
parser.add_argument("--date", default=aujourdhui())
args = parser.parse_args()

connexion = connecter()
base = BasePostgres(connexion)
recherche = chercher_documents(lambda requete, date, profil: trouver_passages(base, requete, PASSAGES_DEMANDES, profil, date))
systeme = lire_prompt_systeme("prompts/rhea-agent.md")
graphe = agent_mastra([recherche], {"date": args.date, "profil": "salarie"}, systeme.texte)
try:
    debut = time.perf_counter()
    etat = graphe.invoke({"messages": [Message("utilisateur", fin_du_message(args.question, args.date))], "reponse": ""})
    for m in etat["messages"]:
        for appel in m.appels or []:
            print(f"Appel : {appel.nom} {appel.arguments}")
    print(f"\n{etat['reponse'].strip()}\n")
    print(f"{time.perf_counter() - debut:.1f} s")
finally:
    connexion.close()
