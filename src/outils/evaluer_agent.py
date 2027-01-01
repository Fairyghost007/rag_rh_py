# Mesurer l'agent sur le jeu d'évaluation : pour chaque question, ce que l'agent a fait (recherches, autres outils,
# tours, tokens) et, pour une question couverte, si un passage qui répond figure parmi ceux que ses outils ont rendus.
# Lancement : python -m src.outils.evaluer_agent [--date AAAA-MM-JJ] [--tours 5] [--traces eval/traces/agent.json]
#             [--prompt prompts/rhea-agent.md] [--recherche secours] [--sources fichiers]
import argparse
import json
from pathlib import Path
import re
import time

from src.agent.boucle import agir, TOURS_MAX
from src.agent.chercher import chercher_documents
from src.agent.fichiers import DOSSIER_TEXTES, outils_fichiers
from src.agent.llm_agent import creer_llm_agent
from src.agent.organigramme import consulter_organigramme
from src.agent.soldes_sql import interroger_soldes
from src.agent.outils_rh import calculer_indemnite_km, consulter_profil, consulter_solde, ouvrir_ticket
from src.agent.sources import fichiers_cites, sources_citees
from src.config import config
from src.db import BasePostgres, connecter
from src.eval.jeu import lire_jeu
from src.generation.prompt import PASSAGES_DEMANDES
from src.generation.systeme import lire_prompt_systeme
from src.llm import creer_llm
from src.recherche.conversation import condenser
from src.recherche.passages import aujourdhui, trouver_passages

parser = argparse.ArgumentParser(description="Mesure l'agent sur le jeu d'évaluation.")
parser.add_argument("--date", default=aujourdhui())
parser.add_argument("--tours", type=int, default=TOURS_MAX)
parser.add_argument("--traces", default="eval/traces/agent.json")
parser.add_argument("--prompt")
parser.add_argument("--sources", choices=["documents", "fichiers"], default="documents")
parser.add_argument("--recherche", choices=["libre", "office", "secours"], default="secours")
args = parser.parse_args()
sur_fichiers = args.sources == "fichiers"

systeme = lire_prompt_systeme(args.prompt or ("prompts/rhea-fichiers.md" if sur_fichiers else "prompts/rhea-agent.md"))
connexion = connecter()
base = BasePostgres(connexion)
recherches = (
    outils_fichiers(DOSSIER_TEXTES)
    if sur_fichiers
    else [chercher_documents(lambda requete, date, profil: trouver_passages(base, requete, PASSAGES_DEMANDES, profil, date))]
)
outils = [*recherches, consulter_solde(base), consulter_profil(base), consulter_organigramme(base), interroger_soldes(base, llm_simple), calculer_indemnite_km(), ouvrir_ticket(base)]
llm_simple = creer_llm()
agent = {
    "llm": creer_llm_agent(),
    "outils": outils,
    "systeme": systeme.texte,
    "toursMax": args.tours,
    "recherche": "libre" if sur_fichiers else args.recherche,
    "condenser": lambda q, h: condenser(q, h, llm_simple),
}

NOMS_RECHERCHE = {"chercher_documents", "chercher_texte", "lire_fichier", "lister_fichiers"}
traces = []
try:
    for q in lire_jeu():
        debut = time.perf_counter()
        vus: list[dict] = []
        documents: set[str] = set()
        trace = {
            "id": q["id"], "categorie": q["categorie"], "question": q["question"], "appels": [],
            "resultats": [], "tours": 0, "dernierTour": False, "succes": None, "documents": [],
            "succesDocument": None, "cites": [], "inventees": [], "tokens": 0, "secondes": 0, "reponse": "",
        }
        historique = q.get("historique", []) if q["categorie"] == "couverte" else []
        for etape in agir(q["question"], agent, {"date": q.get("date") or args.date, "profil": "salarie"}, historique):
            if etape.type == "appel":
                trace["appels"].append({"id": etape.appel.id, "nom": etape.appel.nom, "arguments": etape.appel.arguments})
            elif etape.type == "resultat":
                vus.extend(etape.resultat.passages or [])
                trace["resultats"].append(etape.resultat.texte)
                for p in etape.resultat.passages or []:
                    documents.add(p["document"])
                for m in re.finditer(r"^([A-Z0-9-]+)\.md(?:, lignes|:\d+:)", etape.resultat.texte, re.MULTILINE):
                    documents.add(m.group(1))
            elif etape.type == "limite":
                trace["dernierTour"] = True
            else:
                r = fichiers_cites(etape.texte, documents) if sur_fichiers else sources_citees(etape.texte, vus)
                cites = r["cites"] if sur_fichiers else [p["id"] for p in r["citees"]]
                trace.update(
                    tours=etape.tour, reponse=etape.texte.strip(), cites=cites,
                    inventees=r["inventes"] if sur_fichiers else r["inventees"],
                    tokens=etape.usage.entree + etape.usage.sortie,
                )
        trace["documents"] = sorted(documents)
        if q["categorie"] == "couverte":
            trace["succes"] = any(q["passages"].get(p["id"]) == 2 for p in vus)
            attendus = {id_.split("#")[0] for id_, note in q["passages"].items() if note == 2}
            trace["succesDocument"] = any(d in attendus for d in documents)
        trace["secondes"] = round(time.perf_counter() - debut, 1)
        traces.append(trace)
        n = sum(1 for a in trace["appels"] if a["nom"] in NOMS_RECHERCHE)
        autres = [a["nom"] for a in trace["appels"] if a["nom"] not in NOMS_RECHERCHE]
        reussi = trace["succesDocument"] if sur_fichiers else trace["succes"]
        verdict = "" if reussi is None else (" trouvé" if reussi else " MANQUÉ")
        print(f"{q['id']} {q['categorie']:<11} {n} recherche(s)" + (f" + {', '.join(autres)}" if autres else "") + f", {trace['tours']} tour(s){verdict}")
finally:
    connexion.close()

couvertes = [t for t in traces if t["categorie"] == "couverte"]
autres = [t for t in traces if t["categorie"] != "couverte"]
nb_recherches = lambda t: sum(1 for a in t["appels"] if a["nom"] in NOMS_RECHERCHE)  # noqa: E731
compte = lambda liste, f: sum(1 for t in liste if f(t))  # noqa: E731
moyenne = lambda valeurs: f"{sum(valeurs) / max(1, len(valeurs)):.1f}"  # noqa: E731
print(f"\nAgent (prompt v{systeme.version} {systeme.empreinte}, {args.tours} tours au plus, recherche {agent['recherche']}, sources : {args.sources}), date {args.date}")
print(f"Questions couvertes : {len(couvertes)}")
print(f"  sans aucune recherche : {compte(couvertes, lambda t: nb_recherches(t) == 0)}")
demandeess = lambda t: sum(1 for a in t["appels"] if a["nom"] in NOMS_RECHERCHE and not a["id"].startswith("recherche-"))  # noqa: E731
print(f"  au moins une recherche demandée par le LLM : {compte(couvertes, lambda t: demandeess(t) > 0)}")
print(f"  plusieurs recherches : {compte(couvertes, lambda t: sum(1 for a in t['appels'] if a['nom'].startswith('chercher_')) > 1)}")
print(f"  un passage qui répond parmi les passages vus : {compte(couvertes, lambda t: t['succes'] is True)} sur {len(couvertes)}")
print(f"  un document qui répond parmi les documents vus : {compte(couvertes, lambda t: t['succesDocument'] is True)} sur {len(couvertes)}")
print(f"  réponse sans aucune source citée : {compte(couvertes, lambda t: len(t['cites']) == 0)}")
print(f"  dernier tour atteint : {compte(couvertes, lambda t: t['dernierTour'])}")
print(f"Questions hors corpus et interdites : {len(autres)}, dont {compte(autres, lambda t: nb_recherches(t) > 0)} avec au moins une recherche")
print(f"Sources inventées (jamais rendues par un outil) : {sum(len(t['inventees']) for t in traces)}")
print(f"Par question : {moyenne([t['tours'] for t in traces])} tours, {moyenne([t['tokens'] for t in traces])} tokens, {moyenne([t['secondes'] for t in traces])} s en moyenne")
chemin = Path(args.traces)
chemin.parent.mkdir(parents=True, exist_ok=True)
chemin.write_text(
    json.dumps({"date": args.date, "prompt": f"v{systeme.version} {systeme.empreinte}", "toursMax": args.tours, "llm": f"{config.LLM_PROVIDER} {config.LLM_MODEL}", "traces": traces}, ensure_ascii=False, indent=2) + "\n",
    encoding="utf-8",
)
print(f"Traces : {args.traces}")
