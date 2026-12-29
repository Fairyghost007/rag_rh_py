# Diagnostiquer la récupération à partir d'un fichier de traces (python -m src.outils.evaluer_recherche -- --traces …) :
# pour chaque question couverte, où tombe le premier passage qui répond ? Avec --comparer, ce qui change d'une recherche.
# Aucun appel à la base ni au LLM : les traces suffisent
# Lancement : python -m src.outils.diagnostiquer eval/traces/vectorielle.json [--k 8] [--comparer eval/traces/autre.json]
import argparse

from src.eval.diagnostic import DIAGNOSTICS, comparer_diagnostics, diagnostiquer_traces
from src.eval.jeu import lire_jeu
from src.eval.recuperation import moyennes
from src.eval.traces import lire_traces
from src.generation.prompt import PASSAGES_DEMANDES

parser = argparse.ArgumentParser(description="Diagnostique la récupération à partir de traces.")
parser.add_argument("traces")
parser.add_argument("--k", type=int, default=PASSAGES_DEMANDES)
parser.add_argument("--comparer")
args = parser.parse_args()
if args.k < 1:
    raise ValueError("--k attend un nombre entier positif")

jeu = lire_jeu()
fichier = lire_traces(args.traces)
lignes = diagnostiquer_traces(fichier, jeu, args.k)
decrire = lambda l: DIAGNOSTICS["absent"] if l["verdict"]["rang"] is None else f"{DIAGNOSTICS[l['verdict']['diagnostic']]}, rang {l['verdict']['rang']}"  # noqa: E731

print(f"{args.traces} : recherche {fichier['recherche']}, {fichier['profondeur']} candidats par question, k = {args.k} ({fichier['date']})\n")
detail = {
    "trouve": lambda l: "",
    "noye": lambda l: f"{l['id']} (rang {l['verdict']['rang']}, {l['verdict']['devant']} non pertinents devant)",
    "mal-classe": lambda l: f"{l['id']} (rang {l['verdict']['rang']})",
    "absent": lambda l: l["id"],
}
for d, nom in DIAGNOSTICS.items():
    liste = [l for l in lignes if l["verdict"]["diagnostic"] == d]
    print(f"{nom:<11} {len(liste):>3}  {'  '.join(x for l in liste if (x := detail[d](l)))}")
moy = moyennes([l["mesures"] for l in lignes])
reussies = sum(1 for l in lignes if l["mesures"]["succes"] == 1)
print(f"\n{len(lignes)} questions couvertes : succès@{args.k} {reussies}/{len(lignes)}, MRR {moy['rangReciproque']:.3f}, nDCG@{args.k} {moy['ndcg']:.3f}")

if args.comparer:
    reference = lire_traces(args.comparer)
    c = comparer_diagnostics(diagnostiquer_traces(reference, jeu, args.k), lignes)
    print(f"\nComparaison avec {args.comparer} (recherche {reference['recherche']}) : {len(c['changees'])} question(s) changent")
    for p in c["changees"]:
        print(f"  {p['apres']['id']}  {decrire(p['avant'])} -> {decrire(p['apres'])}")
    a, b = c["moyennesAvant"], c["moyennesApres"]
    print(f"  MRR {a['rangReciproque']:.3f} -> {b['rangReciproque']:.3f}  nDCG@{args.k} {a['ndcg']:.3f} -> {b['ndcg']:.3f}  rappel@{args.k} {a['rappel']:.3f} -> {b['rappel']:.3f}")
    print(f"  Questions gagnées : {', '.join(c['gagnees']) or 'aucune'} ; perdues : {', '.join(c['perdues']) or 'aucune'} ; test de McNemar : p = {c['p']:.3f}")
