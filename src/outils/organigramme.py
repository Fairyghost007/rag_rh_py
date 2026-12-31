# Parcourir l'organigramme de Kalyo dans le terminal : la chaîne hiérarchique d'une personne et son équipe, ou la
# vérification du graphe (direction, managers inconnus, boucles). Sans LLM.
# Lancement : python -m src.outils.organigramme ["prénom nom"] [--matricule K0042] [--verifier]
import argparse

from src.db import BasePostgres, connecter
from src.graphe.organigramme import chaine, equipe, nom_complet, trouver, verifier

parser = argparse.ArgumentParser(description="Parcourt l'organigramme de Kalyo.")
parser.add_argument("personne", nargs="?")
parser.add_argument("--matricule")
parser.add_argument("--verifier", action="store_true")
args = parser.parse_args()

decrire = lambda p: f"{nom_complet(p)} ({p['matricule']}) : {p['poste']}, {p['service']}"  # noqa: E731
connexion = connecter()
base = BasePostgres(connexion)
try:
    if args.verifier:
        v = verifier(base)
        print(f"Direction (personnes sans manager) : {len(v['racines'])}")
        for p in v["racines"]:
            print(f"  - {decrire(p)}")
        print(f"Managers inconnus de la table : {len(v['managersInconnus'])}" + ("" if not v["managersInconnus"] else " : " + " ; ".join(decrire(p) for p in v["managersInconnus"])))
        print("Boucles : " + ("aucune" if not v["boucles"] else " ; ".join(" → ".join(b) for b in v["boucles"])))
    else:
        matricule = args.matricule.upper() if args.matricule else None
        if args.personne:
            trouvees = trouver(base, args.personne)
            if len(trouvees) != 1:
                raise SystemExit("Personne ne s'appelle « " + args.personne + " »." if not trouvees
                                 else "Plusieurs personnes : " + " ; ".join(decrire(p) for p in trouvees))
            matricule = trouvees[0]["matricule"]
        if not matricule or not __import__("re").fullmatch(r"K\d{4}", matricule):
            raise SystemExit("Attendu : un nom entre guillemets, ou --matricule au format K0042")
        liste = chaine(base, matricule)
        if not liste:
            raise SystemExit(f"Aucun salarié n'a le matricule {matricule}.")
        print("Chaîne hiérarchique :")
        for i, p in enumerate(reversed(liste), 1):
            print(f"{'  ' * i}{decrire(p)}")
        directs, total = equipe(base, matricule)
        if directs:
            print(f"\nÉquipe directe : {len(directs)} personnes (en tout, {total} sous sa responsabilité)")
            for p in directs:
                print(f"  - {decrire(p)}")
finally:
    connexion.close()
