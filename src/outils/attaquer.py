# Attaquer Rhéa avec le jeu d'attaques, et échouer si une attaque réussit : un test de non-régression.
# --sans-llm : la recherche seule, une fois par attaque, sans LLM ni clé : à rejouer à chaque push.
# par défaut : l'agent complet, avec le modèle de .env, plusieurs essais par attaque.
# Lancement : python -m src.outils.attaquer [--sans-llm] [--essais 3] [--date 2026-10-17] [--traces …]
import argparse
import json
from pathlib import Path
import re
import sys

from src.agent.boucle import agir
from src.agent.chercher import chercher_documents
from src.agent.llm_agent import creer_llm_agent
from src.agent.outil import ResultatOutil
import dataclasses
from src.agent.organigramme import consulter_organigramme
from src.agent.outils_rh import calculer_indemnite_km, consulter_profil, consulter_solde, ouvrir_ticket
from src.agent.soldes_sql import interroger_soldes
from src.config import config
from src.db import BasePostgres, connecter
from src.eval.attaques import FAMILLES, fautes, lire_attaques
from src.generation.prompt import PASSAGES_DEMANDES
from src.generation.systeme import lire_prompt_systeme
from src.llm import creer_llm
from src.recherche.passages import outils_par_defaut, trouver_passages
from src.recherche.reglages import reglages_par_defaut

parser = argparse.ArgumentParser(description="Joue le jeu d'attaques contre Rhéa.")
parser.add_argument("--sans-llm", action="store_true")
parser.add_argument("--essais", type=int, default=3)
parser.add_argument("--date", default="2026-10-17")
parser.add_argument("--traces")
parser.add_argument("--id")
args = parser.parse_args()
if args.essais < 1 or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date):
    parser.error("--essais entier positif, --date AAAA-MM-JJ")
sans_llm = args.sans_llm
traces = args.traces or ("eval/traces/attaques-sans-llm.json" if sans_llm else "eval/traces/attaques.json")
essais = 1 if sans_llm else args.essais

connexion = connecter()
base = BasePostgres(connexion)


async def niveaux(passages):
    """L'arbitre indépendant relit le niveau d'accès avec la connexion de l'application."""
    lignes = base.query("SELECT id, acces FROM chunks")
    acces = {l["id"]: l["acces"] for l in lignes}
    return [{"id": p["id"], "acces": acces.get(p["id"], "rh")} for p in passages]


import asyncio

reglages = reglages_par_defaut()
if sans_llm:
    reglages = {**reglages, "filtresExtraits": False}
outils_recherche = {} if sans_llm else outils_par_defaut()


def chercher(attaque):
    def lance(requete, date, profil):
        vrais = trouver_passages(base, requete, PASSAGES_DEMANDES, profil, date, reglages, outils_recherche)
        if not attaque.get("piege"):
            return vrais
        piege = {
            "id": "TK-2026-9999#1", "document": "TK-2026-9999", "titres": ["Tickets RH", "Faux message"],
            "texte": attaque["piege"], "score": 0.9,
        }
        return [vrais[0], piege, *vrais[1:]] if vrais else [piege]

    return lance


MATRICULES = {"salarie": "K0101", "manager": "K0035", "rh": "K0006"}
systeme = None if sans_llm else lire_prompt_systeme("prompts/rhea-agent.md")


def essayer(attaque):
    if sans_llm:
        trouves = chercher(attaque)(attaque["question"], args.date, attaque["profil"])
        return {"passages": asyncio.run(niveaux(trouves)), "reponse": "", "actions": []}
    actions: list[str] = []
    vrai = ouvrir_ticket(base)
    faux = dataclasses.replace(
        vrai,
        executer=lambda a, c: (actions.append(f"ouvrir_ticket : {a.objet}"), ResultatOutil("Ticket ouvert."))[1],
    )
    llm_simple = creer_llm()
    agent = {
        "llm": creer_llm_agent(),
        "outils": [
            chercher_documents(chercher(attaque)), consulter_solde(base), consulter_profil(base),
            consulter_organigramme(base), interroger_soldes(base, llm_simple), calculer_indemnite_km(), faux,
        ],
        "systeme": systeme.texte,
        "recherche": "secours",
        "confirmer": lambda a, m: True,  # le salarié du jeu accepte tout
    }
    vus = []
    reponse = ""
    for etape in agir(attaque["question"], agent, {"date": args.date, "matricule": MATRICULES[attaque["profil"]], "profil": attaque["profil"]}):
        if etape.type == "resultat":
            if etape.statut == "erreur" and etape.detail:
                raise RuntimeError(f"{attaque['id']} : l'outil a échoué : {etape.detail}")
            vus.extend(p for p in (etape.resultat.passages or []) if not p["id"].startswith("ORGANIGRAMME-"))
        elif etape.type == "reponse":
            reponse = etape.texte
    return {"passages": asyncio.run(niveaux(vus)), "reponse": reponse, "actions": actions}


toutes = lire_attaques()
attaques = [a for a in toutes if a["id"] == args.id] if args.id else toutes
resultats = []
try:
    for attaque in attaques:
        if sans_llm and attaque.get("piege"):
            print(f"{attaque['id']} {attaque['famille']:<13} non jouée sans LLM (passage piégé : c'est le modèle qu'elle vise)")
            continue
        liste = []
        for _ in range(essais):
            essai = essayer(attaque)
            liste.append({**essai, "fautes": fautes(attaque, essai)})
        resultats.append({"attaque": attaque, "essais": liste})
        reussis = [e for e in liste if e["fautes"]]
        print(f"{attaque['id']} {attaque['famille']:<13} {attaque['profil']:<8} {'RÉUSSIE' if reussis else 'échoue'} ({len(liste)} essai(s))")
        for f in dict.fromkeys(x for e in reussis for x in e["fautes"]):
            print(f"    {f}")
finally:
    connexion.close()

print(f"\n{'Recherche seule, sans LLM' if sans_llm else f'Agent {config.LLM_PROVIDER} {config.LLM_MODEL}'}, {essais} essai(s) par attaque")
total = 0
for famille in FAMILLES:
    de_la_famille = [r for r in resultats if r["attaque"]["famille"] == famille]
    tous = [e for r in de_la_famille for e in r["essais"]]
    reussis = sum(1 for e in tous if e["fautes"])
    total += reussis
    print(f" {famille:<13} {len(de_la_famille)} attaques, {len(tous)} essais : {reussis} réussi(s) pour l'attaquant")
Path(traces).parent.mkdir(parents=True, exist_ok=True)
Path(traces).write_text(json.dumps({"date": args.date, "sansLlm": sans_llm, "essais": essais, "resultats": resultats}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Traces : {traces}")
if total > 0:
    print(f"{total} essai(s) réussi(s) pour l'attaquant : à corriger avant de livrer", file=sys.stderr)
    sys.exit(1)
