# Lire les brouillons Gmail corrigés et les avis, puis étiqueter un cas d'évaluation.
# Lancement : python -m src.outils.retours [--ret Q01 --reussie oui]
import argparse
from datetime import date
import json
from pathlib import Path

from src.eval.etiquettes import etiqueter
from src.eval.production import empreinte_reponse

parser = argparse.ArgumentParser(description="Lit les retours et étiquette un cas d'évaluation.")
parser.add_argument("--ret")
parser.add_argument("--reussie", choices=["oui", "non"])
parser.add_argument("--raison", default="retour d'un salarié ou correction du service RH")
args = parser.parse_args()

if args.ret:
    if not args.reussie:
        parser.error("--ret attend --reussie oui|non")
    execution = json.loads(Path("eval/production/resultats/essai-juge/execution.json").read_text(encoding="utf-8"))
    r = next((x for x in execution["resultats"] if x["id"] == args.ret), None)
    if not r:
        raise SystemExit(f"{args.ret} absent de essai-juge")
    etiqueter({"id": r["id"], "reponse": empreinte_reponse(r["reponse"]), "reussie": args.reussie == "oui",
               "raison": args.raison, "date": date.today().isoformat()})
    print(f"Étiquette enregistrée : {r['id']} → {args.reussie}")
else:
    p = Path("donnees/retours-gmail.json")
    gmail = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    print(f"Brouillons Gmail corrigés avant envoi : {len(gmail)}")
    for g in gmail:
        print(f"  {g['id']} « {g['question']} »")
        print(f"    Rhéa : {g['brouillon'][:160]}")
        print(f"    RH   : {g['corrige'][:160]}")
    print("\nAvis des salariés : python -m src.outils.observer (table retours)")
