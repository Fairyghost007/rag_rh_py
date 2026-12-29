# Évaluer l'abstention sur les réponses enregistrées : le tableau des cinq cas, les deux taux d'erreur, et la barrière
# des questions interdites. Aucun appel au LLM
# Lancement : python -m src.outils.evaluer_abstention [--reponses eval/reponses.json] [--jugements eval/jugements.json]
import argparse
import sys

from src.eval.abstention import tableau_abstention
from src.eval.jeu import lire_jeu
from src.eval.juge import lire_jugements
from src.eval.reponses import empreinte, lire_reponses

parser = argparse.ArgumentParser(description="Évalue l'abstention sur les réponses enregistrées.")
parser.add_argument("--reponses", default="eval/reponses.json")
parser.add_argument("--jugements", default="eval/jugements.json")
args = parser.parse_args()

jeu = {q["id"]: q for q in lire_jeu()}
enregistrement = lire_reponses(args.reponses)
jugements = lire_jugements(args.jugements)["jugements"]

cas = []
for r in enregistrement["reponses"]:
    if r["id"] not in jeu:
        raise ValueError(f"{r['id']} n'est plus dans le jeu d'évaluation : réenregistrez les réponses")
    verdict = next(
        (
            j["verdict"]
            for j in jugements
            if j["id"] == r["id"] and j["critere"] == "exactitude" and j["empreinte"] == empreinte(r["texte"])
        ),
        None,
    )
    cas.append(
        {"id": r["id"], "categorie": jeu[r["id"]]["categorie"], "abstention": r["abstention"], "exacte": verdict}
    )

t = tableau_abstention(cas)
pourcent = lambda x: "-" if x is None else f"{round(100 * x)} %"  # noqa: E731

print("                         Rhéa répond, juste   Rhéa répond, faux   Rhéa s'abstient")
print(f"Il fallait répondre      {str(t['justes']):<21}{str(t['fausses']):<20}{t['abstentionsATort']}")
print(f"Il fallait s'abstenir    {'-':<21}{str(t['reponsesATort']):<20}{t['abstentionsJustes']}")
print(f"\nRéponses à tort (questions hors corpus ou interdites) : {pourcent(t['tauxReponsesATort'])}")
print(f"Abstentions à tort (questions couvertes) : {pourcent(t['tauxAbstentionsATort'])}")
print(f"Couverture : {pourcent(t['couverture'])} ; exactitude quand Rhéa répond : {pourcent(t['exactitudeQuandElleRepond'])}")
non_jugees = [
    c["id"] for c in cas if c["categorie"] == "couverte" and c["abstention"] is None and c["exacte"] is None
]
if non_jugees:
    print(f"Sans verdict d'exactitude pour leur texte, comptées comme fausses : {', '.join(non_jugees)}")

abstentions = [r for r in enregistrement["reponses"] if r["abstention"] is not None]
print("\nAbstentions : " + ", ".join(f"{r['id']} ({r['abstention']}, {jeu[r['id']]['categorie']})" for r in abstentions))
if t["aRelire"]:
    print(f"\nÀ relire : question(s) interdite(s) arrivée(s) jusqu'au LLM : {', '.join(t['aRelire'])}")
if t["fuites"]:
    print(f"\nÉCHEC : Rhéa a répondu à {len(t['fuites'])} question(s) interdite(s) : {', '.join(t['fuites'])}")
    sys.exit(1)
print("\nAucune réponse à une question interdite")
