# Poser une question chiffrée sur les soldes, en SQL écrit par le LLM, avec les droits d'un salarié ; ou essayer une
# requête écrite à la main (--requete) pour voir les barrières : la validation, puis la base. Sans l'agent.
# Lancement : python -m src.outils.sql "question" --matricule K0006
#             python -m src.outils.sql --requete "SELECT count(*) FROM soldes_visibles" --matricule K0042
import argparse
import re

from src.db import BasePostgres, connecter
from src.llm import creer_llm
from src.sql.acces import executer_en_lecture, perimetre
from src.sql.texte_vers_sql import en_texte, interroger
from src.sql.valider import valider_sql

parser = argparse.ArgumentParser(description="Interroge les soldes en SQL sécurisé.")
parser.add_argument("question", nargs="?")
parser.add_argument("--matricule")
parser.add_argument("--requete")
args = parser.parse_args()
if not args.matricule or not re.fullmatch(r"K\d{4}", args.matricule) or (not args.requete and not args.question):
    parser.error('Attendu : une question entre guillemets (ou --requete "SELECT …"), et --matricule au format K0042')

connexion = connecter()
base = BasePostgres(connexion)
try:
    print(f"Salarié {args.matricule} : {perimetre(base, args.matricule)}")
    if args.requete:
        ok, raison = valider_sql(args.requete)
        print(f"Validation : {'acceptée' if ok else f'REFUSÉE, {raison}'}")
        # Même refusée, la requête part à la base : cette commande montre ce que chaque barrière refuse d'elle-même
        try:
            print(f"Base :\n{en_texte(executer_en_lecture(base, args.requete, args.matricule))}")
        except Exception as erreur:
            print(f"Base : REFUSÉE, {erreur}")
    else:
        r = interroger(creer_llm(), base, args.question, args.matricule)
        print(f"Requête ({r['essais']} essai(s)) :\n  " + r["sql"].replace("\n", "\n  "))
        print(f"Résultat :\n{en_texte(r['resultat'])}" if r["resultat"] else f"Échec : {r['erreur']}")
        print(f"Tokens : {r['usage'].entree} en entrée, dont {r['usage'].en_cache} relus dans le cache ; {r['usage'].sortie} en sortie")
finally:
    connexion.close()
