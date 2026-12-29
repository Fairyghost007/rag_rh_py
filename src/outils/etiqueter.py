# Étiqueter à la main les réponses enregistrées : pour chacune, vos propres verdicts sur les critères du juge.
# Ils servent de référence pour calibrer le juge. Une réponse déjà étiquetée, au même texte, n'est pas reposée
# Lancement : python -m src.outils.etiqueter [--reponses eval/reponses.json] [--etiquettes eval/etiquettes.json]
import argparse
import json
from pathlib import Path

from src.eval.calibration import lire_etiquettes
from src.eval.jeu import lire_jeu
from src.eval.reponses import empreinte, lire_reponses

parser = argparse.ArgumentParser(description="Étiqueter manuellement les réponses enregistrées.")
parser.add_argument("--reponses", default="eval/reponses.json")
parser.add_argument("--etiquettes", default="eval/etiquettes.json")
args = parser.parse_args()

fichier = Path(args.etiquettes)
etiquettes = lire_etiquettes(args.etiquettes) if fichier.exists() else []
jeu = {q["id"]: q for q in lire_jeu()}
enregistrement = lire_reponses(args.reponses)


def demander(question: str):
    while True:
        r = input(f"{question} (o/n) ").strip().lower()
        if not r:
            return None
        if r in ("o", "n"):
            return r == "o"


a_faire = [
    r for r in enregistrement["reponses"]
    if r["abstention"] is None
    and not any(e["id"] == r["id"] and e["empreinte"] == empreinte(r["texte"]) for e in etiquettes)
]
print(f"{len(a_faire)} réponse(s) à étiqueter\n")
for r in a_faire:
    q = jeu.get(r["id"])
    print(f"=== {r['id']} : {r['question']}\n")
    for p in r["passages"]:
        print(f"[{p['numero']}] {p['id']}\n{p['texte']}\n")
    if q and q["categorie"] == "couverte":
        print(f"Référence : {q['reponse']}\n")
    print(f"Réponse de Rhéa :\n{r['texte']}\n")
    fidelite = demander("Chaque information figure-t-elle dans les passages ?")
    if fidelite is None:
        break
    pertinence = demander("La réponse traite-t-elle toute la question posée ?")
    if pertinence is None:
        break
    exactitude = demander("Donne-t-elle l'essentiel de la référence, sans la contredire ?") if q and q["categorie"] == "couverte" else None
    if q and q["categorie"] == "couverte" and exactitude is None:
        break
    note = input("Une note (facultative) : ").strip()
    etiquette = {
        "id": r["id"],
        "empreinte": empreinte(r["texte"]),
        "fidelite": fidelite,
        "pertinence": pertinence,
        **({"exactitude": exactitude} if exactitude is not None else {}),
        **({"note": note} if note else {}),
    }
    etiquettes = [e for e in etiquettes if e["id"] != r["id"]] + [etiquette]
    etiquettes.sort(key=lambda e: e["id"])
    fichier.write_text(json.dumps(etiquettes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print()

print(f"{len(etiquettes)} étiquette(s) dans {fichier}")
