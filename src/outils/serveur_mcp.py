# Lancer Rhéa comme serveur MCP sur stdio : un client MCP lance cette commande et lui parle en JSON-RPC, une ligne par
# message. La sortie standard appartient au protocole : les messages de Rhéa partent sur la sortie d'erreur.
# Lancement (par le client, depuis la racine du projet) : python -m src.outils.serveur_mcp
import asyncio
import sys

from src.agent.chercher import chercher_documents
from src.agent.outils_rh import calculer_indemnite_km
from src.db import BasePostgres, connecter
from src.generation.prompt import PASSAGES_DEMANDES
from src.mcp.serveur import creer_serveur_mcp, servir_stdio
from src.recherche.passages import aujourdhui, trouver_passages

# Une bibliothèque qui écrirait avec print casserait le protocole
print = lambda *a, **kw: sys.stderr.write(" ".join(map(str, a)) + "\n")  # noqa: E731

# Les outils de lecture qui ne dépendent d'aucun salarié : la recherche, le calcul d'indemnité
connexion = connecter()
base = BasePostgres(connexion)
outils = [chercher_documents(lambda requete, date, profil: trouver_passages(base, requete, PASSAGES_DEMANDES, profil, date)), calculer_indemnite_km()]
serveur = creer_serveur_mcp(outils, lambda: {"date": aujourdhui(), "profil": "salarie"})
print("Rhéa écoute en MCP sur stdio (outils : chercher_documents, calculer_indemnite_km)")
try:
    asyncio.run(servir_stdio(serveur))
finally:
    connexion.close()
