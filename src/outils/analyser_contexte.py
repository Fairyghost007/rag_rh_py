# Ce qui entre dans le prompt : pour chaque question couverte du jeu, les passages que garde le budget du prompt, les
# documents différents, et si le passage qui répond y est. Avec --voisins, deux morceaux qui se suivent dans un même
# document sont recollés avant le budget
# Lancement : python -m src.outils.analyser_contexte [--diversite 0.7] [--voisins] [--k 8] [--budget 1500]
import argparse

from src.db import BasePostgres, connecter
from src.eval.jeu import lire_jeu
from src.generation.prompt import BUDGET_PASSAGES, PASSAGES_DEMANDES, choisir, estimer_tokens
from src.recherche.conversation import condenser
from src.recherche.diversite import fusionner_voisins, ids_du_passage
from src.recherche.options import decrire, lire_reglages, options_recherche
from src.recherche.passages import outils_par_defaut, trouver_passages

parser = argparse.ArgumentParser(description="Analyse ce qui entre dans le prompt.")
parser.add_argument("--k", type=int, default=PASSAGES_DEMANDES)
parser.add_argument("--budget", type=int, default=BUDGET_PASSAGES)
parser.add_argument("--voisins", action="store_true")
options_recherche(parser)
args = parser.parse_args()

if args.k < 1 or args.budget < 1:
    raise ValueError("--k et --budget attendent des nombres entiers positifs")
reglages = lire_reglages(args)
outils = outils_par_defaut()
couvertes = [q for q in lire_jeu() if q["categorie"] == "couverte"]

connexion = connecter()
base = BasePostgres(connexion)
passages = chunks = documents = ecartes = 0
manques = []
try:
    for q in couvertes:
        question = (
            condenser(q["question"], q["historique"], outils.llm)
            if reglages["condensation"] and q.get("historique") and outils.llm
            else q["question"]
        )
        trouves = trouver_passages(base, question, args.k, "salarie", q.get("date"), reglages, outils)
        prompt = choisir(fusionner_voisins(trouves) if args.voisins else trouves, args.budget, estimer_tokens)
        envoyes = [id_ for p in prompt["passages"] for id_ in ids_du_passage(p["id"])]
        passages += len(prompt["passages"])
        chunks += len(envoyes)
        documents += len({p["document"] for p in prompt["passages"]})
        if prompt["ecartes"]:
            ecartes += 1
        if not any(q["passages"].get(id_) == 2 for id_ in envoyes):
            manques.append(q["id"])
        print(
            f"{q['id']}  {len(prompt['passages'])} passages ({len(envoyes)} chunks), "
            f"{len({p['document'] for p in prompt['passages']})} documents : "
            f"{' '.join(p['id'] for p in prompt['passages'])}"
        )
finally:
    connexion.close()

n = len(couvertes)
print(f"\n{n} questions couvertes, recherche {decrire(reglages)}{', voisins recollés' if args.voisins else ''}, k = {args.k}, budget {args.budget}")
print(f"Dans le prompt, en moyenne : {passages / n:.1f} passages, {chunks / n:.1f} chunks, {documents / n:.1f} documents différents")
print(f"Le budget écarte au moins un passage pour {ecartes} question(s) sur {n}")
print(f"Aucun passage qui répond dans le prompt : {', '.join(manques) if manques else 'aucune question'}")
