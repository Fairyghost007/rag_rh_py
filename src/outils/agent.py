# Poser une question à Rhéa en agent : le LLM décide s'il cherche, et quoi. Chaque étape s'affiche : les appels
# d'outil demandés, leurs résultats, puis la réponse et ses sources.
# Lancement : python -m src.outils.agent ["votre question"] [--matricule K0101] [--date 2026-10-13] [--tours 5]
#             [--recherche secours] [--oui] [--sources fichiers]
import argparse
import re
import sys
import time

from src.agent.boucle import agir, TOURS_MAX
from src.agent.chercher import chercher_documents
from src.agent.fichiers import DOSSIER_TEXTES, outils_fichiers
from src.agent.journal import journal_jsonl
from src.agent.llm_agent import AppelOutil, creer_llm_agent
from src.agent.organigramme import consulter_organigramme
from src.agent.soldes_sql import interroger_soldes
from src.agent.outils_rh import calculer_indemnite_km, consulter_profil, consulter_solde, ouvrir_ticket
from src.agent.sources import fichiers_cites, sources_citees
from src.config import config
from src.db import BasePostgres, connecter
from src.generation.prompt import PASSAGES_DEMANDES
from src.generation.systeme import lire_prompt_systeme
from src.llm import creer_llm
from src.recherche.conversation import condenser
from src.recherche.passages import aujourdhui, trouver_passages

parser = argparse.ArgumentParser(description="Pose une question à Rhéa en agent.")
parser.add_argument("question", nargs="?", default="Combien de jours de télétravail ai-je par semaine ?")
parser.add_argument("--date", default=aujourdhui())
parser.add_argument("--matricule")
parser.add_argument("--recherche", choices=["libre", "office", "secours"], default="secours")
parser.add_argument("--tours", type=int, default=TOURS_MAX)
parser.add_argument("--oui", action="store_true")
parser.add_argument("--sources", choices=["documents", "fichiers"], default="documents")
args = parser.parse_args()

question = args.question.strip()
if not question or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date) or args.tours < 1:
    sys.exit("Attendu : une question, --date au format AAAA-MM-JJ, --tours entier positif")
if args.matricule is not None and not re.fullmatch(r"K\d{4}", args.matricule):
    sys.exit("--matricule attend un format K0101")

systeme = lire_prompt_systeme("prompts/rhea-fichiers.md" if args.sources == "fichiers" else "prompts/rhea-agent.md")
connexion = connecter()
base = BasePostgres(connexion)
recherches = (
    outils_fichiers(DOSSIER_TEXTES)
    if args.sources == "fichiers"
    else [chercher_documents(lambda requete, date, profil: trouver_passages(base, requete, PASSAGES_DEMANDES, profil, date))]
)
llm_simple = creer_llm()
outils = [
    *recherches,
    consulter_solde(base),
    consulter_profil(base),
    consulter_organigramme(base),
    interroger_soldes(base, llm_simple),
    calculer_indemnite_km(),
    ouvrir_ticket(base),
]


def confirmer(appel: AppelOutil, action: str) -> bool:
    if args.oui:
        print(f"         ? Rhéa veut {action}. Accepté d'office (--oui)")
        return True
    if not sys.stdin.isatty():
        print(f"         ? Rhéa veut {action}. Refusé : personne pour confirmer")
        return False
    reponse = input(f"         ? Rhéa veut {action}. Confirmez-vous ? (o/N) ")
    return bool(re.fullmatch(r"o(ui)?", reponse.strip(), re.IGNORECASE))


profil = profil_de_session(base, args.matricule)
agent = {
    "llm": creer_llm_agent(),
    "outils": outils,
    "systeme": systeme.texte,
    "toursMax": args.tours,
    "recherche": "libre" if args.sources == "fichiers" else args.recherche,
    "condenser": lambda q, h: condenser(q, h, llm_simple),
    "confirmer": confirmer,
    "journaliser": journal_jsonl(),
    "profil": profil,
    "appelsDOffice": [{"id": "organigramme-d-office", "nom": "consulter_organigramme", "arguments": {"personne": None}}] if args.matricule else [],
}


def resume(resultat, erreur: bool) -> str:
    if erreur:
        return f"ERREUR : {' '.join(resultat.texte.split())}"
    passages = resultat.passages or []
    if passages:
        return f"{len(passages)} passages, le premier : {passages[0]['id']} (score {passages[0]['score']:.3f})"
    ligne = " ".join(resultat.texte.split())
    return f"{ligne[:100]}…" if len(ligne) > 100 else ligne


qui = f"salarié {args.matricule}" if args.matricule else "aucun salarié connecté"
print(f"« {question} »  ({config.LLM_PROVIDER}, prompt v{systeme.version} {systeme.empreinte}, date {args.date}, {qui})\n")
vus: list[dict] = []
fichiers_vus: set[str] = set()
debut = time.perf_counter()
try:
    for etape in agir(question, agent, {"date": args.date, "matricule": args.matricule, "profil": profil}):
        if etape.type == "appel":
            quand = "D'office" if etape.tour == 0 else f"Tour {etape.tour}, secours" if etape.appel.id == "recherche-de-secours" else f"Tour {etape.tour}"
            print(f"{quand} : {etape.appel.nom}({etape.appel.arguments})")
        elif etape.type == "resultat":
            vus.extend(etape.resultat.passages or [])
            for m in re.finditer(r"^([A-Z0-9-]+)\.md(?:, lignes|:\d+:)", etape.resultat.texte, re.MULTILINE):
                fichiers_vus.add(m.group(1))
            prefixe = f"{etape.statut.upper()} : " if etape.statut in ("refusé", "limite") else ""
            print(f"         → {prefixe}{resume(etape.resultat, etape.erreur and not prefixe)} en {etape.duree:.1f} s")
            if etape.detail:
                print(f"           (cause, gardée hors du prompt : {etape.detail})")
        elif etape.type == "limite":
            raison = "budget de tokens atteint" if etape.raison == "tokens" else f"--tours {args.tours}"
            print(f"Tour {etape.tour} : dernier tour, sans outil ({raison})")
        else:
            print(f"Tour {etape.tour} : réponse, en {time.perf_counter() - debut:.1f} s au total\n\n{etape.texte.strip()}")
            if args.sources == "fichiers":
                r = fichiers_cites(etape.texte, fichiers_vus)
                print("\nFichiers cités :" + (" aucun" if not (r["cites"] or r["inventes"]) else ""))
                for id_ in r["cites"]:
                    print(f"  [{id_}.md]")
                for id_ in r["inventes"]:
                    print(f"  [{id_}.md]  INTROUVABLE : ni lu, ni trouvé par chercher_texte")
            else:
                r = sources_citees(etape.texte, vus)
                print("\nSources citées :" + (" aucune" if not (r["citees"] or r["inventees"]) else ""))
                for p in r["citees"]:
                    print(f"  [{p['id']}]  {' > '.join(p['titres'])}")
                for id_ in r["inventees"]:
                    print(f"  [{id_}]  INTROUVABLE : aucun outil n'a rendu ce passage")
            u = etape.usage
            print(f"\nTokens : {u.entree} en entrée, dont {u.en_cache} relus dans le cache ; {u.sortie} en sortie")
finally:
    connexion.close()
