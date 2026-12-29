# Faire juger les réponses enregistrées par un LLM : fidélité aux passages, pertinence pour la question et, pour
# les questions couvertes, exactitude par rapport à la réponse de référence. Les abstentions ne sont pas jugées ici.
# Les verdicts sont enregistrés au fil de l'eau : une panne réseau ou un quota ne fait pas perdre le travail déjà fait,
# et relancer la commande reprend là où elle s'était arrêtée.
# Lancement : python -m src.outils.juger_reponses [--reponses eval/reponses.json] [--sortie eval/jugements.json]
import argparse
import json
from pathlib import Path

from src.config import config
from src.eval.jeu import lire_jeu
from src.eval.juge import CRITERES, CRITERES_JUGES, juger
from src.eval.reponses import empreinte, lire_reponses
from src.llm import creer_llm
from src.recherche.passages import aujourdhui

parser = argparse.ArgumentParser(description="Faire juger les réponses enregistrées.")
parser.add_argument("--reponses", default="eval/reponses.json")
parser.add_argument("--sortie", default="eval/jugements.json")
args = parser.parse_args()

modele = config.JUGE_MODEL or config.LLM_MODEL
llm = creer_llm(modele)
jeu = {q["id"]: q for q in lire_jeu()}
enregistrement = lire_reponses(args.reponses)
consignes = empreinte("\n".join(CRITERES[c]["consigne"] for c in CRITERES_JUGES))
juge = f"{config.LLM_PROVIDER} {modele}"
fichier = {
    "date": aujourdhui(), "juge": juge, "consignes": consignes,
    "reponses": args.reponses, "jugements": [],
}

sortie = Path(args.sortie)
if sortie.exists():
    precedent = json.loads(sortie.read_text(encoding="utf-8"))
    if precedent.get("reponses") == args.reponses and precedent.get("juge") == juge and precedent.get("consignes") == consignes:
        fichier["jugements"] = precedent["jugements"]
deja = {(j["id"], j["critere"], j["empreinte"]) for j in fichier["jugements"]}
enregistrer = lambda: sortie.write_text(json.dumps(fichier, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")  # noqa: E731

for r in enregistrement["reponses"]:
    if r["abstention"] is not None:
        continue
    q = jeu.get(r["id"])
    reference = q.get("reponse") if q and q["categorie"] == "couverte" else None
    criteres = CRITERES_JUGES if reference else ("fidelite", "pertinence")
    e = empreinte(r["texte"])
    verdicts = []
    for critere in criteres:
        cle = (r["id"], critere, e)
        if cle not in deja:
            j = juger(
                llm,
                critere,
                {"question": r.get("autonome") or r["question"], "reponse": r["texte"], "passages": r["passages"], "reference": reference},
            )
            fichier["jugements"].append(
                {"id": r["id"], "empreinte": e, "critere": critere, "verdict": j.verdict, "raison": j.raison}
            )
            deja.add(cle)
            enregistrer()  # chaque verdict est conservé dès qu'il est rendu
        j = next(x for x in fichier["jugements"] if (x["id"], x["critere"], x["empreinte"]) == cle)
        verdicts.append(f"{critere} {'?' if j['verdict'] is None else ('oui' if j['verdict'] else 'non')}")
    print(f"{r['id']}  {'  '.join(verdicts)}")

print(f"\nJuge : {juge}")
for critere in CRITERES_JUGES:
    lus = [j for j in fichier["jugements"] if j["critere"] == critere and j["verdict"] is not None]
    oui = sum(1 for j in lus if j["verdict"])
    illisibles = sum(1 for j in fichier["jugements"] if j["critere"] == critere and j["verdict"] is None)
    print(f"{critere:<11} {oui}/{len(lus)} ({round(100 * oui / len(lus)) if lus else 0} %)"
          + (f", {illisibles} illisible(s)" if illisibles else ""))

enregistrer()
print(f"\nVerdicts enregistrés dans {args.sortie}")
