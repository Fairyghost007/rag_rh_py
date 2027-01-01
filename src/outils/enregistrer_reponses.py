# Poser à Rhéa les questions du jeu d'évaluation et enregistrer tout ce qu'il faut pour juger ses réponses ensuite :
# les passages trouvés, ceux envoyés au LLM, la réponse, les sources et l'abstention éventuelle
# Lancement : python -m src.outils.enregistrer_reponses [--sortie eval/reponses.json] [--k 8] [--budget 1500]
import argparse
import json
from pathlib import Path
import time

from src.api.rhea import Dependances, repondre_en_flux
from src.config import config
from src.db import BasePostgres, connecter
from src.embeddings.fournisseurs import nom_du_modele
from src.eval.jeu import lire_jeu
from src.generation.generateur import creer_generateur_en_flux
from src.generation.prompt import BUDGET_PASSAGES, PASSAGES_DEMANDES
from src.generation.systeme import lire_prompt_systeme
from src.llm import creer_llm
from src.recherche.conversation import condenser
from src.recherche.options import decrire, lire_reglages, options_recherche
from src.recherche.passages import aujourdhui, outils_par_defaut, trouver_passages
from src.recherche.vocabulaire import enrichir

parser = argparse.ArgumentParser(description="Enregistre les réponses de Rhéa au jeu d'évaluation.")
parser.add_argument("--sortie", default="eval/reponses.json")
parser.add_argument("--k", type=int, default=PASSAGES_DEMANDES)
parser.add_argument("--budget", type=int, default=BUDGET_PASSAGES)
options_recherche(parser)
args = parser.parse_args()
if args.k < 1 or args.budget < 1:
    raise ValueError("--k et --budget attendent des nombres entiers positifs")
reglages = lire_reglages(args)
description = decrire(reglages)

systeme = lire_prompt_systeme()
generer = creer_generateur_en_flux()
outils = outils_par_defaut()
llm_condensation = outils.llm or creer_llm()
jour = aujourdhui()

connexion = connecter()
base = BasePostgres(connexion)
reponses = []
try:
    for q in lire_jeu():
        date = q.get("date") or jour
        autonomie = (
            condenser(q["question"], q["historique"], llm_condensation)
            if reglages["condensation"] and q.get("historique")
            else q["question"]
        )
        mots_cles = enrichir(autonomie) if reglages["vocabulaire"] and reglages["mode"] != "vectorielle" else autonomie
        espion = {"trouves": [], "prompt": None}

        def chercher(question, jour_: str, r=reglages):
            espion["trouves"] = trouver_passages(base, question, args.k, "salarie", jour_, r, outils)
            return espion["trouves"]

        def generer_espion(prompt):
            espion["prompt"] = prompt
            return generer(prompt)

        dependances = Dependances(chercher, generer_espion, systeme, args.budget, lambda: date)
        debut = time.perf_counter()
        texte = ""
        sources = []
        abstention = False
        for evenement in repondre_en_flux(autonomie, dependances):
            if evenement["nom"] == "texte":
                texte += evenement["donnees"]["texte"]
            elif evenement["nom"] == "sources":
                sources = [
                    {"numero": s["numero"], "source": s["source"], "extraits": s["extraits"]}
                    for s in evenement["donnees"]
                ]
            elif evenement["nom"] == "abstention":
                abstention = True
        appele = espion["prompt"] is not None
        duree = round((time.perf_counter() - debut) * 1000)
        reponses.append(
            {
                "id": q["id"],
                "question": q["question"],
                "date": date,
                "trouves": [{"id": t["id"], "score": round(t["score"], 4)} for t in espion["trouves"]],
                "passages": [
                    {"numero": i + 1, "id": p["id"], "texte": p["texte"]}
                    for i, p in enumerate(espion["prompt"].passages if espion["prompt"] else [])
                ],
                "texte": texte,
                "sources": sources,
                "abstention": None if not abstention else ("sans-source" if appele else "avant-llm"),
                "duree": duree,
                **({"autonome": autonomie} if autonomie != q["question"] else {}),
                "recherche": description,
            }
        )
        etat = f"{len(sources)} source(s)" if not abstention else (
            "abstention (sans source)" if appele else "abstention (avant le LLM)"
        )
        print(f"{q['id']}  {etat:<26} {duree / 1000:.1f} s  {q['question']}")
finally:
    connexion.close()

enregistrement = {
    "date": jour,
    "llm": f"{config.LLM_PROVIDER} {config.LLM_MODEL}",
    "embeddings": nom_du_modele(),
    "prompt": f"v{systeme.version} {systeme.empreinte}",
    "k": args.k,
    "budget": args.budget,
    "reponses": reponses,
}
Path(args.sortie).parent.mkdir(parents=True, exist_ok=True)
Path(args.sortie).write_text(json.dumps(enregistrement, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"\n{len(reponses)} réponses enregistrées dans {args.sortie}")
