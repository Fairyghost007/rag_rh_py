# Poser une question à Rhéa version RAG géré : Gemini File Search cherche dans le store et répond.
# Lancement : python -m src.outils.store_repondre ["question"] [--date AAAA-MM-JJ] [--k 8] [--sans-filtre]
import argparse
import time

from src.config import config
from src.gere.client import client_gemini
from src.gere.file_search import avec_citations, repondre_avec_file_search
from src.gere.store import filtre_en_vigueur, lire_store
from src.generation.systeme import lire_prompt_systeme
from src.recherche.passages import aujourdhui

parser = argparse.ArgumentParser(description="Pose une question au RAG géré Gemini File Search.")
parser.add_argument("question", nargs="?", default="Combien de jours de télétravail par semaine ?")
parser.add_argument("--date", default=aujourdhui())
parser.add_argument("--k", type=int, default=8)
parser.add_argument("--sans-filtre", action="store_true")
args = parser.parse_args()
if not (1 <= args.k <= 50):
    raise ValueError("--k attend un nombre entier de 1 à 50")
systeme = lire_prompt_systeme("prompts/rhea-file-search.md")
cle, base = client_gemini()
debut = time.perf_counter()
r = repondre_avec_file_search(
    base, cle, config.FILE_SEARCH_MODEL,
    {
        "systeme": systeme.texte, "question": args.question, "date": args.date,
        "store": lire_store()["id"],
        "filtres": None if args.sans_filtre else filtre_en_vigueur(args.date),
    },
    {"k": args.k},
)
print(f"Passages lus : {len(r['passages'])}")
for p in r["passages"]:
    print(f"  {p['document']:<20} {' '.join(p['texte'].split())[:80]}…")
print(f"\n{avec_citations(r['texte'], r['citations'])}\n")
print(f"Sources citées : {', '.join(dict.fromkeys(c['document'] for c in r['citations'])) or 'aucune'}")
print(f"{r['recherches']} appel(s) de file_search, {r['usage'].entree} tokens en entrée, {r['usage'].sortie} en sortie, {time.perf_counter() - debut:.1f} s")
