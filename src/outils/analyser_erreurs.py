# Analyser les erreurs d'une exécution de l'évaluation : chaque question à problème, rangée selon l'étape où il apparaît
# en premier, avec ce qu'il faut relire, puis les étapes par ordre de priorité. Aucun appel au LLM ni à la base
# Lancement : python -m src.outils.analyser_erreurs --dossier eval/resultats/AAAA-MM-JJ
import argparse

from src.eval.bilan import faire_le_bilan
from src.eval.citations import lire_citations
from src.eval.erreurs import ETAPES, classer, prioriser
from src.eval.jeu import lire_jeu
from src.eval.juge import lire_jugements
from src.eval.reponses import lire_reponses

parser = argparse.ArgumentParser(description="Analyse les erreurs d'une exécution.")
parser.add_argument("--dossier", required=True)
args = parser.parse_args()
d = args.dossier

questions = lire_jeu()
jeu = {q["id"]: q for q in questions}
enregistrement = lire_reponses(f"{d}/reponses.json")
bilan = faire_le_bilan(questions, enregistrement, lire_jugements(f"{d}/jugements.json"), lire_citations(f"{d}/citations.json"))
par_bilan = {q["id"]: q for q in bilan["questions"]}

erreurs = []
for r in enregistrement["reponses"]:
    q, b = jeu[r["id"]], par_bilan[r["id"]]
    etape = classer(q, r, b)
    if not etape:
        continue
    rangs = (
        [
            f"{id_} " + ("non trouvé" if (rang := next((i + 1 for i, t in enumerate(r['trouves']) if t['id'] == id_), 0)) == 0
                         else f"rang {rang}" + ("" if any(p['id'] == id_ for p in r['passages']) else ", non envoyé au LLM"))
            for id_, note in q["passages"].items()
            if note == 2
        ]
        if q["categorie"] == "couverte"
        else []
    )
    verdicts = [
        "inexacte" if b["exactitude"] is False else None,
        "infidèle" if b["fidelite"] is False else None,
        "à côté" if b["pertinence"] is False else None,
        "source attendue non citée" if b["citations"] and b["citations"]["sourceAttendue"] is False else None,
        f"{b['citations']['nonEtablies']} phrase(s) citée(s) non établie(s)" if b["citations"] and b["citations"]["nonEtablies"] > 0 else None,
        f"abstention ({r['abstention']})" if r["abstention"] else None,
    ]
    erreurs.append(
        {
            "id": r["id"],
            "etape": etape,
            "ratee": not b["reussie"],
            "detail": f"{r['question']}\n      {'; '.join([*rangs, *(v for v in verdicts if v)])}",
        }
    )

print(f"Erreurs de {d} : {len(erreurs)} question(s) à relire, dont {sum(1 for e in erreurs if e['ratee'])} ratée(s)\n")
for i, p in enumerate(prioriser(erreurs), start=1):
    print(f"{i}. {ETAPES[p['etape']]} : {len(p['questions'])} question(s), dont {p['ratees']} ratée(s)")
    for e in (e for e in erreurs if e["etape"] == p["etape"]):
        print(f"   {e['id']}{' (ratée)' if e['ratee'] else ''}  {e['detail']}")
    print()
print("Relisez chaque cas avant de corriger : le juge se trompe aussi (voir python -m src.outils.calibrer_juge).")
