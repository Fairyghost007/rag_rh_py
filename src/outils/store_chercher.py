# Chercher dans le store Gemini sans générer de réponse libre : les passages trouvés avec file_search.
# Lancement : python -m src.outils.store_chercher ["question"] [--date AAAA-MM-JJ] [--type faq] [--k 8] [--sans-filtre]
import argparse
import re

from src.config import config
from src.gere.client import client_gemini, gemini_fetch
from src.gere.file_search import lire_reponse_gemini
from src.gere.store import filtre_en_vigueur, lire_store, SANS_FIN
from src.recherche.passages import aujourdhui

parser = argparse.ArgumentParser(description="Cherche dans le store Gemini File Search.")
parser.add_argument("question", nargs="?", default="Combien de jours de télétravail par semaine ?")
parser.add_argument("--date", default=aujourdhui())
parser.add_argument("--type")
parser.add_argument("--k", type=int, default=8)
parser.add_argument("--sans-filtre", action="store_true")
args = parser.parse_args()
if not (1 <= args.k <= 50):
    raise ValueError("--k attend un nombre entier de 1 à 50")
cle, base = client_gemini()
store = lire_store()
filtre = None if args.sans_filtre else filtre_en_vigueur(args.date, args.type.split(",") if args.type else [])
r = lire_reponse_gemini(
    gemini_fetch(
        base, cle, f"models/{config.FILE_SEARCH_MODEL}:generateContent", method="POST",
        headers={"Content-Type": "application/json"},
        json={
            "systemInstruction": {"parts": [{"text": "Cherche dans la documentation RH les passages qui répondent à la question. Cite les fichiers."}]},
            "contents": [{"role": "user", "parts": [{"text": f"Date du jour : {args.date}\n\nQuestion : {args.question}"}]}],
            "tools": [{"fileSearch": {"fileSearchStoreNames": [store["id"]], "topK": args.k, **({"metadataFilter": filtre} if filtre else {})}}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": 256},
        },
    ).json()
)
print(f"{len(r['passages'])} passage(s) pour « {args.question} »" + ("" if filtre else " (sans filtre)") + "\n")
for i, p in enumerate(r["passages"], 1):
    print(f"{i:>2}. {p['document']:<20} {' '.join(p['texte'].split())[:110]}…")
print(f"\nHorodatage de la fin « jamais remplacé » : {SANS_FIN}")
