# Lire les observations de production : combien de questions, de réponses sans source, d'abstentions,
# de retours des salariés, et l'évolution par jour. Lancement : python -m src.outils.observer [--jours 30] [--purger]
import argparse

from src.db import BasePostgres, connecter
from src.observabilite.observations import lire_observations, purger_observations

parser = argparse.ArgumentParser(description="Lit les observations de production.")
parser.add_argument("--jours", type=int, default=30)
parser.add_argument("--purger", action="store_true")
args = parser.parse_args()
if args.jours < 1:
    parser.error("--jours attend un entier positif")

connexion = connecter()
base = BasePostgres(connexion)
try:
    if args.purger:
        print(f"{purger_observations(base, 184)} observation(s) ancienne(s) effacée(s)")
    o = lire_observations(base, args.jours)
    print(f"Observations des {args.jours} derniers jours :")
    print(f"  {o['questions']} questions, {o['sans_source']} sans source, {o['abstentions']} abstentions")
    print(f"  {o['retours']} retours des salariés" + (f", note moyenne {o['note_moyenne']:.1f}/5" if o["note_moyenne"] is not None else ""))
    for j in o["par_jour"]:
        print(f"  {j['jour']} : {j['questions']} questions, {j['sans_source']} sans source, "
              f"{j['tokens_entree']} tokens en entrée, {j['tokens_sortie']} en sortie, {j['secondes_moy']} s en moyenne")
finally:
    connexion.close()
