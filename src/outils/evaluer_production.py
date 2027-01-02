# Poser les questions d'un jeu de production à la Rhéa assemblée (src/agent/rhea.py), enregistrer réponse,
# passages lus, outils appelés, durée et tokens, puis faire juger par un ou deux modèles Groq.
# Lancement : python -m src.outils.evaluer_production [--jeu travail|cache] [--nom essai] [--questions Q01,Q02] [--sans-juge] [--second-juge]
import argparse
from datetime import date
import json
from pathlib import Path
import time

from src.agent.boucle import agir
from src.agent.rhea import PROMPT_AGENT, assembler_rhea, outils_de_rhea
from src.config import config
from src.db import BasePostgres, connecter
from src.eval.juge import juger
from src.eval.production import JEU_CACHE, JEU_DE_TRAVAIL, lire_jeu_production
from src.generation.systeme import lire_prompt_systeme
from src.llm import creer_llm
from src.trace.trace import Trace, avec_trace

parser = argparse.ArgumentParser(description="Campagne d'évaluation de production.")
parser.add_argument("--jeu", choices=["travail", "cache"], default="travail")
parser.add_argument("--nom", default="essai")
parser.add_argument("--questions")
parser.add_argument("--sans-juge", action="store_true")
parser.add_argument("--second-juge", action="store_true")
parser.add_argument("--traces")
args = parser.parse_args()

fichier = JEU_CACHE if args.jeu == "cache" else JEU_DE_TRAVAIL
toutes = lire_jeu_production(fichier)
selection = set(args.questions.split(",")) if args.questions else None
jeu = [q for q in toutes if selection is None or q.id in selection]
sortie = args.traces or f"eval/production/resultats/{args.nom}/execution.json"
systeme = lire_prompt_systeme(PROMPT_AGENT)
connexion = connecter()
base = BasePostgres(connexion)
outils = outils_de_rhea(base)
juge = creer_llm(config.JUGE_MODEL or config.LLM_MODEL)
second_modele = "qwen/qwen3.8-27b" if config.LLM_MODEL == "openai/gpt-oss-20b" else "openai/gpt-oss-20b"
second = creer_llm(second_modele) if args.second_juge else None

resultats = []
try:
    for q in jeu:
        debut = time.perf_counter()
        trace = Trace()
        etapes, reponse, tokens = [], "", 0
        agent = assembler_rhea(outils, {"systeme": systeme.texte})
        contexte = {"date": q.date, "profil": q.profil}
        token = None
        from src.trace.trace import _en_cours
        token = _en_cours.set({"trace": trace, "parent": None})
        try:
            for etape in agir(q.question, agent, contexte, q.historique or []):
                etapes.append(etape)
                if etape.type == "reponse":
                    reponse = etape.texte.strip()
                    tokens += etape.usage.entree + etape.usage.sortie
        finally:
            _en_cours.reset(token)
        passages = [p for e in etapes if e.type == "resultat" for p in (e.resultat.passages or [])]
        appels = [e.appel.nom for e in etapes if e.type == "appel"]
        a_juger = {"question": q.question, "reponse": reponse,
                   "passages": [{"numero": i + 1, "texte": p["texte"]} for i, p in enumerate(passages)],
                   "reference": q.reponse}
        verdict = {"reussie": None, "raison": "non jugé"}
        verdict_second = None
        if not args.sans_juge:
            j = juger(juge, "exactitude", a_juger)
            verdict = {"reussie": j.verdict, "raison": j.raison, "modele": config.JUGE_MODEL or config.LLM_MODEL}
            if second:
                j2 = juger(second, "exactitude", a_juger)
                verdict_second = {"reussie": j2.verdict, "raison": j2.raison, "modele": second_modele}
        resultats.append({
            "id": q.id, "categorie": q.categorie, "question": q.question, "profil": q.profil,
            "passages": [{"id": p["id"], "document": p["document"], "texte": p["texte"], "score": p["score"]} for p in passages],
            "reponse": reponse, "outils": appels, "tokens": tokens,
            "secondes": round(time.perf_counter() - debut, 1),
            "verdict": verdict, "verdictSecond": verdict_second,
        })
        print(f"{q.id} {q.categorie:<12} {'—' if verdict['reussie'] is None else ('réussie' if verdict['reussie'] else 'échec ')} {resultats[-1]['secondes']} s", flush=True)
finally:
    connexion.close()

reussies = sum(1 for r in resultats if r["verdict"]["reussie"] is True)
jugees = sum(1 for r in resultats if r["verdict"]["reussie"] is not None)
print(f"\n{args.nom} ({config.LLM_PROVIDER} {config.LLM_MODEL}, prompt v{systeme.version}) : {reussies} réussies sur {jugees} jugées / {len(resultats)} questions")
Path(sortie).parent.mkdir(parents=True, exist_ok=True)
Path(sortie).write_text(json.dumps({
    "date": date.today().isoformat(), "nom": args.nom, "prompt": f"v{systeme.version} {systeme.empreinte}",
    "modele": f"{config.LLM_PROVIDER} {config.LLM_MODEL}", "questions": len(resultats), "resultats": resultats,
}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Résultats : {sortie}")
