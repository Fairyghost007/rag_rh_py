# L'évaluation complète de Rhéa, en une commande : les réponses aux questions du jeu, les verdicts du juge, les
# citations, puis le bilan, comparé à la ligne de base si elle existe. Chaque exécution garde ses fichiers dans son
# propre dossier
# Lancement : python -m src.outils.evaluer [--nom AAAA-MM-JJ] [--k 8] [--budget 1500] [--ligne-de-base]
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

from src.generation.prompt import BUDGET_PASSAGES, PASSAGES_DEMANDES
from src.recherche.options import options_recherche
from src.recherche.passages import aujourdhui

LIGNE_DE_BASE = "eval/ligne-de-base.json"
parser = argparse.ArgumentParser(description="Évaluation complète de Rhéa.")
parser.add_argument("--nom", default=aujourdhui())
parser.add_argument("--k", type=int, default=PASSAGES_DEMANDES)
parser.add_argument("--budget", type=int, default=BUDGET_PASSAGES)
parser.add_argument("--ligne-de-base", action="store_true")
options_recherche(parser)
args = parser.parse_args()

if not re.fullmatch(r"[\w-][\w.-]*", args.nom):
    raise ValueError("--nom attend un nom simple, par exemple --nom budget-2500")
dossier = Path("eval/resultats") / args.nom
dossier.mkdir(parents=True, exist_ok=True)

# Les options de recherche données, telles quelles : --mode plein-texte, --no-vocabulaire…
CHOIX = ("mode", "poids", "candidats", "vocabulaire", "reclassement", "reclasseur", "transformation", "filtresExtraits", "condensation", "diversite")
recherche = []
for cle in CHOIX:
    valeur = getattr(args, cle, None)
    if valeur is None:
        continue
    if isinstance(valeur, bool):
        recherche.append(f"--{cle}" if valeur else f"--no-{cle}")
    else:
        recherche.extend([f"--{cle}", str(valeur)])


def etape(outil: str, options: list[str]):
    print(f"\n=== python -m src.outils.{outil} {' '.join(options)}")
    resultat = subprocess.run([sys.executable, "-m", f"src.outils.{outil}", *options], env=os.environ.copy())
    if resultat.returncode != 0:
        print(f"\nL'étape {outil} a échoué : évaluation arrêtée.", file=sys.stderr)
        sys.exit(1)


etape("enregistrer_reponses", ["--sortie", f"{dossier}/reponses.json", "--k", str(args.k), "--budget", str(args.budget), *recherche])
etape("juger_reponses", ["--reponses", f"{dossier}/reponses.json", "--sortie", f"{dossier}/jugements.json"])
etape("evaluer_citations", ["--reponses", f"{dossier}/reponses.json", "--sortie", f"{dossier}/citations.json"])
etape(
    "faire_le_bilan",
    [
        "--dossier",
        str(dossier),
        *(["--comparer", LIGNE_DE_BASE] if Path(LIGNE_DE_BASE).exists() else []),
        *(["--ligne-de-base"] if args.ligne_de_base else []),
    ],
)
