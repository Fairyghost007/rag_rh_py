# Dimensionner un jeu d'évaluation : ce qu'un score prouve selon le nombre de questions, et la chance de franchir
# une barrière. Ni base, ni modèle. Lancement : python -m src.outils.dimensionner
import argparse
import re

from src.eval.statistiques import au_plus, borne_des_echecs, mc_nemar, regle_de_trois

parser = argparse.ArgumentParser(description="Dimensionne un jeu d'évaluation.")
parser.add_argument("--questions", default="40,62,160,240,300")
parser.add_argument("--echecs", default="0,1,2,3")
parser.add_argument("--barriere", default="3/160")
parser.add_argument("--taux", default="0.2,0.5,1,2,3,5")
args = parser.parse_args()

entiers = lambda t: [int(x.strip()) for x in t.split(",")]  # noqa: E731
tailles, echecs = entiers(args.questions), entiers(args.echecs)
m = re.fullmatch(r"(\d+)/(\d+)", args.barriere)
if not m or any(n < 0 for n in tailles + echecs):
    parser.error("--questions et --echecs : entiers positifs ; --barriere : k/n")
taux = [float(x.strip()) / 100 for x in args.taux.split(",")]
pourcent = lambda x: f"{100 * x:.1f} %".replace(".", ",")  # noqa: E731

print("Taux d'échec réel au plus (95 %, unilatéral, Clopper-Pearson), selon les échecs observés")
print(f"{'questions':<11}" + "".join(f"{str(k) + ' échec' + ('s' if k > 1 else ''):>12}" for k in echecs))
for n in tailles:
    print(f"{str(n):<11}" + "".join((pourcent(borne_des_echecs(k, n)) if k < n else "—").rjust(12) for k in echecs))
k, n = int(m[1]), int(m[2])
print(f"\nChance de franchir la barrière « au plus {k} échec{'s' if k > 1 else ''} sur {n} » selon le taux réel :")
for p in taux:
    print(f" {pourcent(p):>7} d'échecs réels : {pourcent(au_plus(k, n, p))}")
gains = next(g for g in range(1, 31) if mc_nemar(g, 0) <= 0.05)
print(f"\nSans aucune perte, il faut au moins {gains} gains pour prouver un progrès (McNemar p <= 0,05)")
print(f"Règle de trois : sans échec sur {n} questions, au plus {pourcent(regle_de_trois(n))} d'échecs réels")
