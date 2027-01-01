# Mesurer la récupération de Rhéa sur le jeu d'évaluation : pour chaque question couverte, les passages trouvés
# comparés aux passages attendus, puis la moyenne de chaque métrique. Les options de recherche changent les réglages
# le temps d'une exécution ; --traces enregistre les candidats pour les analyser ensuite sans relancer la recherche
# Lancement : python -m src.outils.evaluer_recherche [--k 8] [--minimums eval/minimums.json] [--sans-llm] [--traces …]
import argparse
import json
from pathlib import Path
import sys

from src.db import BasePostgres, connecter
from src.eval.jeu import lire_jeu
from src.eval.recuperation import Minimums, mesurer_recuperation, moyennes, sous_le_minimum
from src.generation.prompt import PASSAGES_DEMANDES
from src.recherche.conversation import condenser
from src.recherche.options import decrire, lire_reglages, options_recherche
from src.recherche.passages import outils_par_defaut, trouver_passages
from src.recherche.vocabulaire import enrichir

parser = argparse.ArgumentParser(description="Mesure la récupération sur le jeu d'évaluation.")
parser.add_argument("--k", type=int, default=PASSAGES_DEMANDES)
parser.add_argument("--minimums")
parser.add_argument("--sans-llm", action="store_true")
parser.add_argument("--traces", help="fichier où enregistrer les candidats de chaque question")
options_recherche(parser)
args = parser.parse_args()

minimums = None
if args.minimums:
    try:
        minimums = Minimums.model_validate_json(open(args.minimums, encoding="utf-8").read())
    except Exception as erreur:
        sys.exit(f"{args.minimums} invalide :\n{erreur}")
try:
    reglages = lire_reglages(args)
except ValueError as erreur:
    sys.exit(str(erreur))
if args.k < 1:
    sys.exit("--k attend un nombre entier positif, par exemple --k 8")

PROFONDEUR = max(args.k, 20, reglages["candidats"])  # on regarde plus loin que k pour dire où sont tombés les manqués
if args.sans_llm:
    if reglages["transformation"] or (reglages["reclassement"] and reglages["reclasseur"] == "llm"):
        sys.exit("--sans-llm : ces options demandent le LLM")
    reglages["filtresExtraits"] = False
    reglages["condensation"] = False
outils = outils_par_defaut()
if args.sans_llm:
    outils.llm = None
couvertes = [q for q in lire_jeu() if q["categorie"] == "couverte"]
connexion = connecter()
base = BasePostgres(connexion)
mesures = []
traces = []
try:
    for q in couvertes:
        question = q["question"]
        if reglages["condensation"] and q.get("historique") and outils.llm:
            question = condenser(question, q["historique"], outils.llm)
        mots_cles = enrichir(question) if reglages["vocabulaire"] and reglages["mode"] != "vectorielle" else question
        candidats = trouver_passages(base, mots_cles, args.k, "salarie", q.get("date"), reglages, outils, PROFONDEUR)
        trouves = [c["id"] for c in candidats]
        m = mesurer_recuperation(trouves, q["passages"], args.k)
        mesures.append(m)
        traces.append(
            {
                "id": q["id"],
                "question": q["question"],
                **({"autonome": question} if question != q["question"] else {}),
                "candidats": [{"id": c["id"], "score": c["score"]} for c in candidats],
            }
        )
        manques = [
            f"{id_} ({note}, {f'rang {trouves.index(id_) + 1}' if id_ in trouves else f'au-delà de {PROFONDEUR}'})"
            for id_, note in q["passages"].items()
            if id_ not in trouves[: args.k]
        ]
        print(
            f"{q['id']}  succès {m['succes']}  rappel {m['rappel']:.2f}  précision {m['precision']:.2f}  "
            f"RR {m['rangReciproque']:.2f}  nDCG {m['ndcg']:.2f}  {q['question']}"
            + (f"\n      manqués : {', '.join(manques)}" if manques else "")
        )
finally:
    connexion.close()

moy = moyennes(mesures)
print(f"\n{len(couvertes)} questions couvertes, recherche {decrire(reglages)}, k = {args.k}")
print(
    f"succès@{args.k} {moy['succes']:.3f}  rappel@{args.k} {moy['rappel']:.3f}  "
    f"précision@{args.k} {moy['precision']:.3f}  MRR {moy['rangReciproque']:.3f}  nDCG@{args.k} {moy['ndcg']:.3f}"
)

if args.traces:
    from datetime import date

    from src.embeddings.fournisseurs import nom_du_modele

    chemin = Path(args.traces)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(
        json.dumps(
            {
                "date": date.today().isoformat(),
                "embeddings": nom_du_modele(),
                "recherche": decrire(reglages),
                "profondeur": PROFONDEUR,
                "traces": traces,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"Traces enregistrées dans {args.traces}")

if minimums:
    echecs = sous_le_minimum(moy, minimums)
    for e in echecs:
        print(f"ÉCHEC : {e['cle']} {e['valeur']:.3f}, sous le minimum {e['minimum']}")
    if echecs:
        sys.exit(1)
    print(f"Toutes les moyennes atteignent leur minimum ({args.minimums})")
