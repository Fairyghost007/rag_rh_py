# Afficher le prompt augmenté qu'on enverrait au LLM pour une question, sans l'envoyer
# Lancement : python -m src.outils.afficher_prompt ["votre question"] [--k 8] [--budget 1500] [--date 2026-01-15]
import argparse
import re
import sys

from src.db import BasePostgres, connecter
from src.generation.prompt import BUDGET_PASSAGES, PASSAGES_DEMANDES, assembler, baliser, estimer_tokens
from src.generation.systeme import lire_prompt_systeme
from src.recherche.passages import aujourdhui, outils_par_defaut, trouver_passages

parser = argparse.ArgumentParser(description="Affiche le prompt augmenté sans appeler le LLM.")
parser.add_argument("question", nargs="?", default="Combien de jours de télétravail ai-je par semaine ?")
parser.add_argument("--k", type=int, default=PASSAGES_DEMANDES)
parser.add_argument("--budget", type=int, default=BUDGET_PASSAGES)
parser.add_argument("--date", default=aujourdhui())
args = parser.parse_args()

question = args.question.strip()
if (
    not question
    or args.k < 1
    or args.budget < 1
    or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date)
):
    sys.exit("Attendu : une question, --k et --budget entiers positifs, --date au format AAAA-MM-JJ")

systeme = lire_prompt_systeme()
connexion = connecter()
base = BasePostgres(connexion)
try:
    resultats = trouver_passages(base, question, args.k, "salarie", args.date)
finally:
    connexion.close()

prompt = assembler(
    question, resultats, systeme=systeme.texte, budget=args.budget, mesure=estimer_tokens, date=args.date
)
print(
    f"« {question} » : {len(resultats)} passages trouvés, {len(prompt.passages)} gardés "
    f"dans un budget de {args.budget} tokens"
)
for i, p in enumerate(prompt.passages):
    print(f"  [{i + 1}]  {p['score']:.3f}  {p['id']:<18} {estimer_tokens(baliser(p, i + 1))} tokens")
for p in prompt.ecartes:
    print(f"  écarté {p['score']:.3f}  {p['id']:<18} {estimer_tokens(baliser(p, 0))} tokens, plus de place")
tokens = estimer_tokens(prompt.systeme) + estimer_tokens(prompt.utilisateur)
print(f"Prompt complet : environ {tokens} tokens (estimation prudente, 3 caractères par token)\n")
print(f"=== Prompt système : prompts/rhea.md, version {systeme.version}, empreinte {systeme.empreinte} ===\n{prompt.systeme}\n")
print(f"=== Message (rôle utilisateur) ===\n{prompt.utilisateur}")
