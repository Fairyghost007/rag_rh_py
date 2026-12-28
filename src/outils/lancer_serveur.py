# Lancer le serveur de Rhéa : la page de chat sur http://localhost:3000, et POST /ask pour les programmes
# Lancement : python -m src.outils.lancer_serveur (Ctrl+C pour l'arrêter)
import os

import uvicorn

from src.api.rhea import Dependances
from src.api.serveur import creer_serveur
from src.db import BasePostgres, connecter
from src.embeddings.fournisseurs import nom_du_modele
from src.generation.abstention import MODELE_DU_SEUIL
from src.generation.generateur import creer_generateur_en_flux
from src.generation.prompt import BUDGET_PASSAGES, PASSAGES_DEMANDES
from src.generation.systeme import lire_prompt_systeme
from src.recherche.passages import aujourdhui, trouver_passages

PORT = int(os.environ.get("PORT", "3000"))
if nom_du_modele() != MODELE_DU_SEUIL:
    print(
        f"Attention : le seuil d'abstention a été mesuré avec {MODELE_DU_SEUIL}, "
        f"pas avec {nom_du_modele()}. Relancez python -m src.outils.seuils"
    )
systeme = lire_prompt_systeme()
connexion = connecter()
base = BasePostgres(connexion)

app = creer_serveur(
    Dependances(
        chercher=lambda question, date: trouver_passages(base, question, PASSAGES_DEMANDES, date),
        generer=creer_generateur_en_flux(),
        systeme=systeme,
        budget=BUDGET_PASSAGES,
        date=aujourdhui,
    )
)
# 127.0.0.1 : le serveur ne répond qu'à cette machine, pas au reste du réseau
print(f"Rhéa écoute sur http://localhost:{PORT} (prompt v{systeme.version} {systeme.empreinte})")
try:
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
finally:
    connexion.close()
