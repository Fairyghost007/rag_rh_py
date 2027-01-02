# Rhéa telle qu'on la sert : l'agent, avec ses outils et ses garde-fous. Un seul endroit pour la ligne de commande,
# le serveur et l'évaluation : ce qu'on essaie au terminal est exactement ce que les salariés utilisent.
from src.config import config
from src.generation.prompt import PASSAGES_DEMANDES
from src.llm import creer_llm
from src.recherche.conversation import condenser
from src.recherche.passages import trouver_passages
from src.agent.chercher import chercher_documents
from src.agent.llm_agent import AppelOutil
from src.agent.llm_agent import creer_llm_agent
from src.agent.organigramme import consulter_organigramme
from src.agent.outils_rh import calculer_indemnite_km, consulter_profil, consulter_solde, ouvrir_ticket
from src.agent.soldes_sql import interroger_soldes

PROMPT_AGENT = "prompts/rhea-agent.md"


def outils_de_rhea(base):
    return [
        chercher_documents(lambda requete, date, profil: trouver_passages(base, requete, PASSAGES_DEMANDES, profil, date)),
        consulter_solde(base),
        consulter_profil(base),
        consulter_organigramme(base),
        interroger_soldes(base, creer_llm()),
        calculer_indemnite_km(),
        ouvrir_ticket(base),
    ]


def assembler_rhea(outils: list, options: dict) -> dict:
    llm_simple = creer_llm()
    matricule = options.get("matricule")
    return {
        "llm": creer_llm_agent(),
        "modele": {"fournisseur": config.LLM_PROVIDER, "modele": config.LLM_MODEL},
        "outils": outils,
        "systeme": options["systeme"],
        "toursMax": options.get("toursMax", 5),
        "recherche": options.get("recherche", "secours"),
        "condenser": lambda question, historique: condenser(question, historique, llm_simple),
        "confirmer": options.get("confirmer"),
        "journaliser": options.get("journaliser"),
        "appelsDOffice": [AppelOutil("organigramme-d-office", "consulter_organigramme", {"personne": None})] if matricule else [],
    }
