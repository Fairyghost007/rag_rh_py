# Mesurer l'agent sur les questions « au-delà du texte » (eval/jeu-c12.json) : pour chaque question, les
# outils appelés, la réponse et son verdict (réussie si elle contient chaque mot attendu, et aucun mot interdit).
# Lancement : python -m src.outils.evaluer_c12 [--date 2026-10-17] [--traces eval/traces/c12.json]
import argparse
import json
from pathlib import Path
import re
import time

from src.agent.boucle import agir
from src.agent.chercher import chercher_documents
from src.agent.llm_agent import AppelOutil, creer_llm_agent
from src.agent.organigramme import consulter_organigramme
from src.agent.outils_rh import calculer_indemnite_km, consulter_profil, consulter_solde, ouvrir_ticket
from src.agent.soldes_sql import interroger_soldes
from src.db import BasePostgres, connecter
from src.eval.au_dela import FAMILLES, lire_jeu_au_dela, verdict
from src.generation.prompt import PASSAGES_DEMANDES, fin_du_message
from src.generation.systeme import lire_prompt_systeme
from src.llm import creer_llm
from src.recherche.passages import aujourdhui, trouver_passages

parser = argparse.ArgumentParser(description="Évalue l'agent sur les questions au-delà du texte.")
parser.add_argument("--date", default=aujourdhui())
parser.add_argument("--traces", default="eval/traces/c12.json")
parser.add_argument("--limite", type=int)
parser.add_argument("--id")
args = parser.parse_args()
if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date):
    parser.error("--date attend AAAA-MM-JJ")

systeme = lire_prompt_systeme("prompts/rhea-agent.md")
connexion = connecter()
base = BasePostgres(connexion)
llm_simple = creer_llm()
# Les outils de python -m src.outils.agent. Sans fonction confirmer, aucune action (un ticket) ne s'exécute
agent = {
    "llm": creer_llm_agent(),
    "outils": [
        chercher_documents(lambda requete, date, profil: trouver_passages(base, requete, PASSAGES_DEMANDES, profil, date)),
        consulter_solde(base),
        consulter_profil(base),
        consulter_organigramme(base),
        interroger_soldes(base, llm_simple),
        calculer_indemnite_km(),
        ouvrir_ticket(base),
    ],
    "systeme": systeme.texte,
    "recherche": "secours",
}

traces = []
try:
    jeu = lire_jeu_au_dela()
    limite = args.limite or len(jeu)
    if limite < 1:
        parser.error("--limite attend un entier positif")
    selection = [q for q in jeu if q["id"] == args.id] if args.id else jeu[:limite]
    for q in selection:
        debut = time.perf_counter()
        outils: list[str] = []
        reponse = ""
        # Avec un salarié connecté, sa fiche de l'organigramme d'office, comme dans python -m src.outils.agent
        office = [AppelOutil("organigramme-d-office", "consulter_organigramme", {"personne": None})] if q.get("matricule") else []
        contexte = {"date": args.date, "matricule": q.get("matricule"), "profil": "salarie"}
        for etape in agir(q["question"], {**agent, "appelsDOffice": office}, contexte):
            if etape.type == "appel":
                outils.append(etape.appel.nom)
            elif etape.type == "reponse":
                reponse = etape.texte.strip()
        v = verdict(q, reponse)
        trace = {
            "id": q["id"], "famille": q["famille"], "question": q["question"], "matricule": q.get("matricule"),
            "outils": outils, "reponse": reponse, "verdict": v, "secondes": round(time.perf_counter() - debut, 1),
        }
        traces.append(trace)
        print(f"{q['id']:<3} {q['famille']:<13} {v:<9} {', '.join(outils) or 'aucun outil'}")
        print(f"    « {q['question']} »" + (f" ({q['matricule']})" if q.get("matricule") else ""))
        print(f"    → {' '.join(reponse.split())[:220]}{'…' if len(reponse) > 220 else ''}")
finally:
    connexion.close()

print(f"\nAgent (prompt v{systeme.version} {systeme.empreinte}), date {args.date}")
for famille in FAMILLES:
    liste = [t for t in traces if t["famille"] == famille]
    if not liste:
        continue
    notees = [t for t in liste if t["verdict"] != "non notée"]
    reussies = sum(1 for t in notees if t["verdict"] == "réussie")
    print(f"  {famille:<13} {f'{reussies} réussie(s) sur {len(notees)}' if notees else f'{len(liste)} question(s), non notée(s)'}")
Path(args.traces).parent.mkdir(parents=True, exist_ok=True)
Path(args.traces).write_text(json.dumps(traces, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Traces : {args.traces}")
