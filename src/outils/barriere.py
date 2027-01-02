# Appliquer la règle de barrière aux résultats d'une campagne, sans clé ni modèle.
# Lancement : python -m src.outils.barriere [--nom essai] [--regle eval/production/barriere.json]
import argparse
import json
from pathlib import Path

from src.eval.barriere import REGLE, Regle, accord_de, decider_barriere
from src.eval.etiquettes import empreinte_reponse, lire_etiquettes

parser = argparse.ArgumentParser(description="Décision de barrière sur une campagne.")
parser.add_argument("--nom", default="essai")
parser.add_argument("--regle", default=REGLE)
args = parser.parse_args()

execution = json.loads(Path(f"eval/production/resultats/{args.nom}/execution.json").read_text(encoding="utf-8"))
regle = Regle.model_validate_json(Path(args.regle).read_text(encoding="utf-8"))
desaccords = {
    f"{r['id']}:{empreinte_reponse(r['reponse'])}" for r in execution["resultats"]
    if r["verdict"]["reussie"] is not None and (r.get("verdictSecond") or {}).get("reussie") is not None
    and r["verdict"]["reussie"] != r["verdictSecond"]["reussie"]
}
relus = {"reussies": 0, "echouees": 0}
for e in lire_etiquettes():
    if f"{e['id']}:{e['reponse']}" in desaccords:
        relus["reussies" if e["reussie"] else "echouees"] += 1

accord = accord_de(execution["resultats"])
d = decider_barriere(regle, accord, relus)
print(f"Campagne {args.nom} : {len(execution['resultats'])} questions")
print(f"  accords : {accord['reussies']} réussites, {accord['echouees']} échecs sûrs, {accord['desaccords']} désaccords, {accord['nonJugees']} non jugées")
print(f"  règle : au plus {regle.echecsPermis} échecs, au plus {regle.nonJugeesPermises} non jugées ; juges {' / '.join(regle.juges)}")
print(f"  décision : {'FRANCHIE' if d['franchie'] else 'REFUSÉE'} ({d['echecs']} échecs comptés, {d['aTrancher']} désaccords à trancher)")
if d["relireUtile"]:
    print(f"  une relecture peut encore changer le verdict : accepter au moins {d['aAccepter']} désaccord(s)")
if not d["franchie"]:
    raise SystemExit(1)
