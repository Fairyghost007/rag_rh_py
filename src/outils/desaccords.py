# Afficher les désaccords entre deux campagnes (ou les deux juges d'une même campagne) et étiqueter une réponse.
# Lancement : python -m src.outils.desaccords <A> <B> [--etiqueter Q01 --reussie oui]
import argparse
from datetime import date
import json
from pathlib import Path

from src.eval.etiquettes import empreinte_reponse, etiqueter

parser = argparse.ArgumentParser(description="Désaccords entre deux jugements.")
parser.add_argument("a")
parser.add_argument("b")
parser.add_argument("--etiqueter")
parser.add_argument("--reussie", choices=["oui", "non"])
parser.add_argument("--raison", default="relecture indépendante")
args = parser.parse_args()

lire = lambda nom: json.loads(Path(f"eval/production/resultats/{nom}/execution.json").read_text(encoding="utf-8"))  # noqa: E731
ea, meme = lire(args.a), args.a == args.b
eb = ea if meme else lire(args.b)
par_b = {r["id"]: r for r in eb["resultats"]}
def autre(r):
    if meme:
        return {"verdict": r.get("verdictSecond") or {"reussie": None, "raison": "pas de second juge"}}
    return {"verdict": par_b.get(r["id"], {}).get("verdict", {"reussie": None, "raison": "absent"})}
desaccords = [r for r in ea["resultats"] if r["verdict"]["reussie"] is not None and autre(r)["verdict"]["reussie"] is not None
              and r["verdict"]["reussie"] != autre(r)["verdict"]["reussie"]]
print(f"{len(desaccords)} désaccord(s) entre {'les deux juges de ' + args.a if meme else args.a + ' et ' + args.b}")
for r in desaccords:
    v2 = autre(r)["verdict"]
    print(f"\n{r['id']} ({r['categorie']}) — {r['question']}")
    print(f"  {args.a} : {r['verdict']['reussie']} ({r['verdict']['raison']})")
    print(f"  {'second juge' if meme else args.b} : {v2['reussie']} ({v2['raison']})")
    print(f"  réponse : {r['reponse'][:240]}")
if args.etiqueter:
    r = next((x for x in ea["resultats"] if x["id"] == args.etiqueter), None)
    if not r or not args.reussie:
        raise SystemExit("Attendu --etiqueter <id présent> --reussie oui|non")
    e = empreinte_reponse(r["reponse"])
    etiqueter({"id": r["id"], "reponse": e, "reussie": args.reussie == "oui", "raison": args.raison, "date": date.today().isoformat()})
    print(f"Étiquette enregistrée : {r['id']} (empreinte {e}) → {'réussie' if args.reussie == 'oui' else 'échouée'}")
