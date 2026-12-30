# Poser une question à Rhéa réécrite avec LangChain Python : le retriever sur la base pgvector, le prompt et Groq.
# Lancement : python -m src.outils.langchain ["votre question"] [--date AAAA-MM-JJ] [--recherche rhea]
import argparse
import time

from src.db import BasePostgres, connecter
from src.frameworks.langchain import (
    RetrieverRhea, creer_chaine, creer_magasin, modele_langchain, vers_resultat,
)
from src.generation.citations import numeros_cites
from src.generation.prompt import PASSAGES_DEMANDES
from src.generation.systeme import lire_prompt_systeme
from src.recherche.passages import aujourdhui

parser = argparse.ArgumentParser(description="Pose une question avec LangChain Python + Groq.")
parser.add_argument("question", nargs="?", default="Combien de jours de télétravail ai-je par semaine ?")
parser.add_argument("--date", default=aujourdhui())
parser.add_argument("--recherche", choices=["langchain", "rhea"], default="langchain")
args = parser.parse_args()

connexion = connecter()
base = BasePostgres(connexion)
try:
    magasin = creer_magasin(base) if args.recherche == "langchain" else None
    if magasin is not None:
        magasin.k = PASSAGES_DEMANDES
        magasin.date = args.date
        chercher = lambda e: magasin._get_relevant_documents(e["question"])  # noqa: E731
    else:
        retriever = RetrieverRhea(base=base, k=PASSAGES_DEMANDES, date=args.date)
        chercher = lambda e: retriever.invoke(e["question"])  # noqa: E731
    chaine = creer_chaine(chercher, modele_langchain(), lire_prompt_systeme().texte)
    debut = time.perf_counter()
    sortie = chaine.invoke({"question": args.question, "date": args.date})
    passages = [vers_resultat(d) for d in sortie["documents"]]
    message = sortie["message"]
    texte = getattr(message, "text", None) or str(getattr(message, "content", ""))
    print("Passages :")
    for i, p in enumerate(passages):
        print(f"  [{i + 1}] {p['id']:<16} {' > '.join(p['titres'])}")
    print(f"\n{texte.strip()}\n")
    print(f"Sources citées : {', '.join(passages[n - 1]['id'] for n in numeros_cites(texte, passages)) or 'aucune'}")
    u = getattr(message, "usage_metadata", None) or {}
    print(f"{u.get('input_tokens', 0)} tokens en entrée, {u.get('output_tokens', 0)} en sortie, {time.perf_counter() - debut:.1f} s")
finally:
    connexion.close()
