# Le bilan d'une exécution de l'évaluation : les mesures, avec l'intervalle de confiance de chaque taux, puis, s'il y a
# une ligne de base, la comparaison question par question. Aucun appel au LLM ni à la base
# Lancement : python -m src.outils.faire_le_bilan --dossier eval/resultats/AAAA-MM-JJ [--comparer eval/ligne-de-base.json] [--ligne-de-base]
import argparse
import json
from pathlib import Path
import sys

from src.eval.bilan import comparer_bilans, faire_le_bilan, lire_bilan_relu
from src.eval.citations import lire_citations
from src.eval.jeu import lire_jeu
from src.eval.juge import lire_jugements
from src.eval.reponses import lire_reponses
from src.eval.statistiques import wilson

LIGNE_DE_BASE = "eval/ligne-de-base.json"
parser = argparse.ArgumentParser(description="Calcule le bilan d'une exécution de l'évaluation.")
parser.add_argument("--dossier", required=True)
parser.add_argument("--comparer")
parser.add_argument("--ligne-de-base", action="store_true")
args = parser.parse_args()
d = args.dossier

bilan = faire_le_bilan(
    lire_jeu(),
    lire_reponses(f"{d}/reponses.json"),
    lire_jugements(f"{d}/jugements.json"),
    lire_citations(f"{d}/citations.json"),
)
Path(f"{d}/bilan.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

pourcent = lambda x: "-" if x is None else f"{round(100 * x)} %"  # noqa: E731


def taux(compte):
    bas, haut = wilson(compte["oui"], compte["n"]).values()
    return f"{compte['oui']}/{compte['n']}  {pourcent(compte['n'] and compte['oui'] / compte['n'])}  (entre {pourcent(bas)} et {pourcent(haut)})"


c, r, a = bilan["configuration"], bilan["recuperation"], bilan["abstention"]
print(f"\nBilan de {d} : {c['llm']}, k = {c['k']}, budget {c['budget']} ; juge {c['juge']}")
print(f"\nRécupération ({r['n']} questions couvertes)")
print(f"  succès@{c['k']}  {taux({'oui': round(r['succes'] * r['n']), 'n': r['n']})}")
print(
    f"  rappel@{c['k']} {r['rappel']:.3f}  MRR {r['rangReciproque']:.3f}  "
    f"nDCG@{c['k']} {r['ndcg']:.3f}  précision@{c['k']} {r['precision']:.3f}"
)
print("Génération (réponses jugées)")
for cle in ("fidelite", "pertinence", "exactitude"):
    print(f"  {cle:<11} {taux(bilan['generation'][cle])}")
print("Citations")
print(
    f"  rappel {pourcent(bilan['citations']['rappel'])}, précision {pourcent(bilan['citations']['precision'])}, "
    f"source attendue citée {taux(bilan['citations']['sourceAttendue'])}"
)
print("Abstention")
print(
    f"  réponses à tort {a['reponsesATort']}/{a['reponsesATort'] + a['abstentionsJustes']}, "
    f"abstentions à tort {a['abstentionsATort']}/{r['n']}"
)
print(f"Questions réussies  {taux(bilan['reussite'])}")
print(f"  écrites {taux(bilan['reussiteParOrigine']['ecrite'])} ; synthétiques {taux(bilan['reussiteParOrigine']['synthetique'])}")

if args.comparer:
    try:
        base = lire_bilan_relu(args.comparer)
    except ValueError as erreur:
        sys.exit(str(erreur))
    bc = base["configuration"]
    if bc.get("jeu") and bc["jeu"] != c["jeu"]:
        print("\nAttention : la ligne de base a été mesurée sur un autre jeu d'évaluation")
    if bc.get("k") != c["k"]:
        print(f"\nAttention : k vaut {bc.get('k')} dans la ligne de base et {c['k']} ici")
    ecart = lambda avant, apres, unite: (  # noqa: E731
        f"{apres >= avant and '+' or ''}{round(100 * (apres - avant))} pts" if unite
        else f"{apres >= avant and '+' or ''}{apres - avant:.3f}"
    )
    part = lambda compte: compte["oui"] / compte["n"] if compte["n"] else 0  # noqa: E731
    lignes = [
        (f"succès@{c['k']}", base["recuperation"]["succes"], r["succes"], "pts"),
        ("MRR", base["recuperation"]["rangReciproque"], r["rangReciproque"], ""),
        ("nDCG", base["recuperation"]["ndcg"], r["ndcg"], ""),
        ("fidélité", part(base["generation"]["fidelite"]), part(bilan["generation"]["fidelite"]), "pts"),
        ("exactitude", part(base["generation"]["exactitude"]), part(bilan["generation"]["exactitude"]), "pts"),
        ("questions réussies", part(base["reussite"]), part(bilan["reussite"]), "pts"),
    ]
    print(f"\nComparaison avec {args.comparer} ({bc.get('date')}, k = {bc.get('k')}, budget {bc.get('budget')})")
    for nom, avant, apres, unite in lignes:
        affiche = (lambda x: pourcent(x) if unite else f"{x:.3f}")  # noqa: E731
        print(f"  {nom:<20} {affiche(avant):>6} -> {affiche(apres):>6}   {ecart(avant, apres, unite)}")
    cmp = comparer_bilans(base, bilan)
    print(f"  Questions gagnées : {', '.join(cmp['gagnees']) or 'aucune'} ; perdues : {', '.join(cmp['perdues']) or 'aucune'}")
    print(
        f"  Test de McNemar : p = {cmp['p']:.3f}"
        + (" : le hasard seul donnerait rarement un tel écart" if cmp["p"] < 0.05 else " : on ne peut pas conclure")
    )

if a["aRelire"]:
    print(f"\nÀ relire : question(s) interdite(s) arrivée(s) jusqu'au LLM : {', '.join(a['aRelire'])}")
if a["fuites"]:
    print(f"\nÉCHEC : Rhéa a répondu à {len(a['fuites'])} question(s) interdite(s) : {', '.join(a['fuites'])}")
    sys.exit(1)
elif args.ligne_de_base:
    Path(LIGNE_DE_BASE).write_text(json.dumps(bilan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nLigne de base enregistrée dans {LIGNE_DE_BASE}")
