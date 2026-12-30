# Faire répondre un système aux questions du jeu d'évaluation : maison, langchain ou file-search.
# Lancement : python -m src.outils.evaluer_systeme --systeme maison|langchain|file-search [--traces …]
import argparse
from dataclasses import asdict, is_dataclass
import json
from pathlib import Path
import time

from src.config import config
from src.db import BasePostgres, connecter
from src.eval.comparaison import centile
from src.eval.jeu import lire_jeu
from src.eval.systemes import systeme_file_search, systeme_langchain, systeme_maison
from src.generation.systeme import lire_prompt_systeme
from src.gere.client import client_gemini
from src.gere.store import lire_store
from src.recherche.passages import aujourdhui

SYSTEMES = ("maison", "langchain", "file-search")
parser = argparse.ArgumentParser(description="Évalue un système sur le jeu d'évaluation.")
parser.add_argument("--systeme", choices=SYSTEMES, required=True)
parser.add_argument("--date", default=aujourdhui())
parser.add_argument("--traces")
parser.add_argument("--limite", type=int)
args = parser.parse_args()
fichier_traces = args.traces or f"eval/traces/{args.systeme}.json"

prompt = lire_prompt_systeme("prompts/rhea-file-search.md" if args.systeme == "file-search" else None)
connexion = connecter()
base = BasePostgres(connexion)
try:
    if args.systeme == "file-search":
        cle, base_url = client_gemini()
        systeme = systeme_file_search(cle, base_url, config.FILE_SEARCH_MODEL, lire_store()["id"], prompt)
        llm = f"gemini {config.FILE_SEARCH_MODEL}"
    else:
        systeme = systeme_maison(base, prompt) if args.systeme == "maison" else systeme_langchain(base, prompt)
        llm = f"{config.LLM_PROVIDER} {config.LLM_MODEL}"
        systeme("Combien de jours de congés ai-je par an ?", args.date, [])  # échauffe le modèle

    traces = []
    jeu = lire_jeu()
    limite = args.limite or len(jeu)
    if limite < 1:
        raise ValueError("--limite attend un entier positif")
    for q in jeu[:limite]:
        debut = time.perf_counter()
        historique = q.get("historique", []) if q["categorie"] == "couverte" else []
        r = systeme(q["question"], q.get("date") or args.date, historique)
        secondes = round(time.perf_counter() - debut, 1)
        documents = list(dict.fromkeys(p["document"] for p in r["passages"]))
        trace = {
            "id": q["id"], "categorie": q["categorie"], "question": q["question"], "appels": [],
            "resultats": [f"[{p.get('id', p['document'])}] {p['texte']}" for p in r["passages"]],
            "tours": 1, "dernierTour": False, "succes": None, "documents": documents,
            "succesDocument": None, "cites": r["cites"], "inventees": [],
            "tokens": r["usage"].entree + r["usage"].sortie, "secondes": secondes,
            "reponse": r["reponse"], "usage": asdict(r["usage"]) if is_dataclass(r["usage"]) else r["usage"],
            "recherchesFacturees": r["recherches"],
        }
        if q["categorie"] == "couverte":
            if all(p.get("id") for p in r["passages"]):
                trace["succes"] = any(q["passages"].get(p["id"]) == 2 for p in r["passages"])
            attendus = {id_.split("#")[0] for id_, note in q["passages"].items() if note == 2}
            trace["succesDocument"] = any(d in attendus for d in documents)
        traces.append(trace)
        print(f"{q['id']} {q['categorie']:<11} {len(r['passages']):>2} passage(s), {secondes:.1f} s"
              + ("" if trace["succesDocument"] is None else (" trouvé" if trace["succesDocument"] else " MANQUÉ")))
finally:
    connexion.close()

couvertes = [t for t in traces if t["categorie"] == "couverte"]
moy = lambda cle: round(sum(t["usage"][cle] for t in traces) / max(1, len(traces)))  # noqa: E731
secondes = [t["secondes"] for t in traces]
print(f"\nSystème {args.systeme} ({llm}, prompt v{prompt.version}), date {args.date}")
print(f"  le document qui répond parmi ceux lus : {sum(1 for t in couvertes if t['succesDocument'])} sur {len(couvertes)}")
print(f"  par question : {moy('entree')} tokens en entrée, {moy('sortie')} en sortie")
print(f"  durée : médiane {centile(secondes, 50):.1f} s, 95e centile {centile(secondes, 95):.1f} s")
Path(fichier_traces).parent.mkdir(parents=True, exist_ok=True)
Path(fichier_traces).write_text(
    json.dumps({"date": args.date, "prompt": f"v{prompt.version} {prompt.empreinte}", "toursMax": 1, "llm": llm, "systeme": args.systeme, "traces": traces}, ensure_ascii=False, indent=2) + "\n",
    encoding="utf-8",
)
print(f"Traces : {fichier_traces}")
