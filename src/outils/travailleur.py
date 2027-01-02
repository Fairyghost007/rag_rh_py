# Le travailleur : le processus qui fait les tâches lentes de la file (src/taches/file.ts), sans faire attendre
# le serveur. Ctrl+C : il finit sa tâche en cours, puis s'arrête.
# Lancement : python -m src.outils.travailleur
import signal
import subprocess
import sys
import time

from src.db import BasePostgres, connecter
from src.taches.file import echec, prendre, terminer

arret = False
signal.signal(signal.SIGINT, lambda *_: globals().__setitem__("arret", True))
signal.signal(signal.SIGTERM, lambda *_: globals().__setitem__("arret", True))

connexion = connecter()
base = BasePostgres(connexion)


def executer_commande(args: list[str]) -> None:
    resultat = subprocess.run([sys.executable, "-m", *args])
    if resultat.returncode != 0:
        raise RuntimeError(f"commande {' '.join(args)} : code {resultat.returncode}")


def faire(tache: dict) -> None:
    args = tache["arguments"]
    if isinstance(args, str):
        import json
        args = json.loads(args)
    print(f"Tâche #{tache['id']} : {tache['nom']} {args}", flush=True)
    try:
        if tache["nom"] == "reindexer":
            executer_commande(["src.outils.ingest"])
            executer_commande(["src.outils.decouper"])
            executer_commande(["src.outils.indexer"])
        elif tache["nom"] in ("drive", "gmail"):
            executer_commande(["src.outils.drive", "suivre"])
            executer_commande(["src.outils.gmail", "preparer"])
        elif tache["nom"] == "effacer":
            import re
            document = str(args.get("document", ""))
            if not re.fullmatch(r"[A-Z0-9-]+", document):
                raise ValueError("identifiant de document invalide")
            executer_commande(["src.outils.effacer", document, "--motif", str(args.get("motif", "demande d'effacement (article 17 du RGPD)"))])
        else:
            raise ValueError(f"tâche inconnue : {tache['nom']}")
        terminer(base, tache["id"])
        print(f"Tâche #{tache['id']} terminée", flush=True)
    except Exception as erreur:
        echec(base, tache["id"], str(erreur))
        print(f"Tâche #{tache['id']} en échec : {erreur}", file=sys.stderr, flush=True)


print("Le travailleur attend des tâches (python -m src.outils.tache reindexer)", flush=True)
try:
    while not arret:
        tache = prendre(base)
        if tache:
            faire(tache)
        else:
            time.sleep(1)
finally:
    connexion.close()
