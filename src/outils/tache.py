# Inscrire une tâche lente dans la file, ou consulter son état : le serveur ne fait jamais le travail lui-même.
# Lancement : python -m src.outils.tache reindexer | effacer TK-2026-0066 | etat
import argparse
import re

from src.db import BasePostgres, connecter
from src.taches.file import etat, inscrire

parser = argparse.ArgumentParser(description="File de tâches lentes de Rhéa.")
parser.add_argument("commande", choices=["reindexer", "effacer", "etat"])
parser.add_argument("document", nargs="?")
parser.add_argument("--motif", default="demande d'effacement (article 17 du RGPD)")
args = parser.parse_args()

connexion = connecter()
base = BasePostgres(connexion)
try:
    if args.commande == "etat":
        s = etat(base)
        print(f"File : {s['en_attente']} en attente, {s['en_cours']} en cours, {s['terminee']} terminée(s), {s['echec']} en échec")
        for t in s["recentes"]:
            print(f"  #{t['id']} {t['nom']} {t['statut']}" + (f" ({t['erreur']})" if t["erreur"] else ""))
    elif args.commande == "reindexer":
        print(f"Tâche #{inscrire(base, 'reindexer')} inscrite (le travailleur la prendra)")
    elif args.commande == "effacer" and args.document and re.fullmatch(r"[A-Z0-9-]+", args.document):
        print(f"Tâche #{inscrire(base, 'effacer', {'document': args.document, 'motif': args.motif})} inscrite")
    else:
        parser.error("effacer attend un identifiant au format TK-2026-0066")
finally:
    connexion.close()
