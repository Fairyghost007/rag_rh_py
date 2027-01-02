# Lancer le serveur de production de Rhéa : page de chat sur /, vue Trace sur /trace, POST /ask en flux.
# C'est la même Rhéa que la ligne de commande (src/agent/rhea.py).
import os
import uvicorn

from src.api.serveur_rhea import creer_serveur_rhea
from src.db import BasePostgres, connecter

PORT = int(os.environ.get("PORT", "3000"))
connexion = connecter()
base = BasePostgres(connexion)
app = creer_serveur_rhea(base)
print(f"Rhéa écoute sur http://localhost:{PORT} (vue trace sur /trace)")
try:
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
finally:
    connexion.close()
