# Évaluer les citations des réponses enregistrées : rappel et précision des citations (juge de soutien), et, sans LLM,
# si la réponse cite au moins un passage qui répond à la question (noté 2 dans le jeu d'évaluation).
# Les résultats sont enregistrés au fil de l'eau et repris là où ils s'étaient arrêtés.
# Lancement : python -m src.outils.evaluer_citations [--reponses eval/reponses.json] [--sortie eval/citations.json]
import argparse
import json
from pathlib import Path

from src.config import config
from src.eval.citations import evaluer_citations
from src.eval.jeu import lire_jeu
from src.eval.juge import CRITERES, juger
from src.eval.reponses import empreinte, lire_reponses
from src.llm import creer_llm
from src.recherche.passages import aujourdhui

parser = argparse.ArgumentParser(description="Évalue les citations des réponses enregistrées.")
parser.add_argument("--reponses", default="eval/reponses.json")
parser.add_argument("--sortie", default="eval/citations.json")
args = parser.parse_args()

modele = config.JUGE_MODEL or config.LLM_MODEL
llm = creer_llm(modele)
jeu = {q["id"]: q for q in lire_jeu()}
enregistrement = lire_reponses(args.reponses)
pourcent = lambda x: "-" if x is None else f"{round(100 * x)} %"  # noqa: E731
consignes = empreinte(CRITERES["soutien"]["consigne"])
juge = f"{config.LLM_PROVIDER} {modele}"
sortie = Path(args.sortie)
fichier = {
    "date": aujourdhui(), "juge": juge, "consignes": consignes,
    "reponses": args.reponses, "resultats": [],
}

if sortie.exists():
    precedent = json.loads(sortie.read_text(encoding="utf-8"))
    if precedent.get("reponses") == args.reponses and precedent.get("juge") == juge and precedent.get("consignes") == consignes:
        fichier["resultats"] = precedent["resultats"]
deja = {r["id"]: r for r in fichier["resultats"]}
enregistrer = lambda: sortie.write_text(json.dumps(fichier, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")  # noqa: E731
appels = 0
illisibles = 0

for r in enregistrement["reponses"]:
    if r["abstention"] is not None:
        continue
    e = empreinte(r["texte"])
    if r["id"] in deja and deja[r["id"]]["empreinte"] == e:
        ancien = deja[r["id"]]
        print(
            f"{r['id']}  rappel {pourcent(ancien['rappel']):>5}  précision {pourcent(ancien['precision']):>5}"
            f"  sans citation {ancien['sansCitation']}  (déjà évalué)"
        )
        continue
    fichier["resultats"] = [x for x in fichier["resultats"] if x["id"] != r["id"]]
    indexes = {p["numero"]: p for p in r["passages"]}

    def soutien(phrase, numeros):
        global appels, illisibles
        cites = [indexes[n] for n in numeros if n in indexes]
        if len(cites) < len(numeros):
            return False  # un numéro qui ne désigne aucun passage reçu n'établit rien
        appels += 1
        j = juger(llm, "soutien", {"question": r.get("autonome") or r["question"], "reponse": phrase, "passages": cites})
        if j.verdict is None:
            illisibles += 1
        return j.verdict is True

    citations = evaluer_citations(r["texte"], soutien)
    q = jeu.get(r["id"])
    source_attendue = (
        any(q["passages"].get(s["source"]) == 2 for s in r["sources"])
        if q and q["categorie"] == "couverte"
        else None
    )
    fichier["resultats"].append({"id": r["id"], "empreinte": e, **citations, "sourceAttendue": source_attendue})
    deja[r["id"]] = fichier["resultats"][-1]
    enregistrer()  # chaque réponse est conservée dès qu'elle est jugée
    print(
        f"{r['id']}  rappel {pourcent(citations['rappel']):>5}  précision {pourcent(citations['precision']):>5}"
        f"  sans citation {citations['sansCitation']}  source attendue "
        f"{'-' if source_attendue is None else ('oui' if source_attendue else 'non')}"
    )

moyenne = lambda valeurs: (sum(v for v in valeurs if v is not None) / len([v for v in valeurs if v is not None])) if any(v is not None for v in valeurs) else None  # noqa: E731
resultats = fichier["resultats"]
attendues = [r for r in resultats if r["sourceAttendue"] is not None]
print(
    f"\nJuge : {juge}, {appels} appels"
    + (f", {illisibles} verdict(s) illisible(s)" if illisibles else "")
)
print(
    f"rappel des citations {pourcent(moyenne([r['rappel'] for r in resultats]))}, "
    f"précision {pourcent(moyenne([r['precision'] for r in resultats]))}"
)
print(f"phrases sans citation : {sum(r['sansCitation'] for r in resultats)}")
print(f"source attendue citée : {sum(1 for r in attendues if r['sourceAttendue'])}/{len(attendues)}")

enregistrer()
print(f"\nRésultats enregistrés dans {args.sortie}")
