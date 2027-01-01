# Trois façons de répondre aux questions du jeu d'évaluation, derrière une même interface, pour les comparer :
# le pipeline maison, sa réécriture avec LangChain Python et le RAG géré de Gemini File Search.
from src.agent.llm_agent import Message
from src.api.rhea import Dependances, repondre_en_flux
from src.config import config
from src.frameworks.langchain import creer_chaine, creer_magasin, filtre_langchain, lire_message, modele_langchain, vers_resultat
from src.generation.abstention import MESSAGE_ABSTENTION
from src.generation.citations import numeros_cites
from src.generation.generateur import creer_generateur_en_flux
from src.generation.prompt import BUDGET_PASSAGES, PASSAGES_DEMANDES
from src.generation.systeme import lire_prompt_systeme
from src.gere.file_search import avec_citations, lire_reponse_gemini
from src.gere.store import filtre_en_vigueur
from src.llm import Usage, creer_llm
from src.recherche.conversation import condenser
from src.recherche.passages import outils_par_defaut, trouver_passages
from src.recherche.reglages import reglages_par_defaut

ZERO = Usage(0, 0, 0)


def additionner(a: Usage, b: Usage) -> Usage:
    return Usage(a.entree + b.entree, a.en_cache + b.en_cache, a.sortie + b.sortie)


# 1. Le pipeline maison, tel qu'en production
def systeme_maison(base, systeme) -> callable:
    generer = creer_generateur_en_flux()
    llm_env = creer_llm()

    def repondre(question: str, date: str, historique: list[dict]) -> dict:
        usage = ZERO
        outils = outils_par_defaut()
        lus = []

        def llm(debut, fin):
            nonlocal usage
            r = llm_env(debut, fin)
            usage = additionner(usage, r.usage)
            return r

        outils.llm = llm
        texte = ""
        cites = []
        abstention = False
        for evenement in repondre_en_flux(
            question,
            Dependances(
                chercher=lambda q, j, p: trouver_passages(base, q, PASSAGES_DEMANDES, p, j, reglages_par_defaut(), outils),
                generer=lambda prompt: (lus.extend(prompt.passages), generer(prompt))[1],
                systeme=systeme, budget=BUDGET_PASSAGES, date=lambda: date,
                condenser=lambda q, h: condenser(q, h, llm),
            ),
            historique,
        ):
            if evenement["nom"] == "texte":
                texte += evenement["donnees"]["texte"]
            elif evenement["nom"] == "sources":
                cites = [s["source"] for s in evenement["donnees"]]
            elif evenement["nom"] == "abstention":
                abstention = True
            elif evenement["nom"] == "fin" and evenement["donnees"]["usage"]:
                u = evenement["donnees"]["usage"]
                usage = additionner(usage, Usage(u["entree"], u["en_cache"], u["sortie"]))
        return {
            "reponse": MESSAGE_ABSTENTION if abstention else texte.strip(),
            "passages": [{"id": p["id"], "document": p["document"], "texte": p["texte"]} for p in lus],
            "cites": [] if abstention else cites,
            "usage": usage,
            "recherches": 0,
        }

    return repondre


# 2. La réécriture LangChain Python : recherche vectorielle seule, filtres d'accès et de date, prompt de Rhéa
def systeme_langchain(base, systeme) -> callable:
    magasin = creer_magasin(base)
    chaine = creer_chaine(
        lambda e: magasin._get_relevant_documents(e["question"]),
        modele_langchain(),
        systeme.texte,
    )

    def repondre(question: str, date: str, historique: list[dict]) -> dict:
        magasin.k = PASSAGES_DEMANDES
        magasin.date = date
        sortie = chaine.invoke({"question": question, "date": date})
        message = sortie["message"]
        lu = lire_message(message)
        passages = [vers_resultat(d) for d in sortie["documents"]]
        return {
            "reponse": lu["texte"].strip(),
            "passages": passages,
            "cites": [passages[n - 1]["id"] for n in numeros_cites(lu["texte"], passages)],
            "usage": lu["usage"],
            "recherches": 0,
        }

    return repondre


# 3. Le RAG géré de Gemini File Search
def systeme_file_search(cle: str, base_url: str, modele: str, store: str, systeme) -> callable:
    from src.gere.client import gemini_fetch

    def repondre(question: str, date: str, historique: list[dict]) -> dict:
        r = lire_reponse_gemini(
            gemini_fetch(
                base_url, cle, f"models/{modele}:generateContent", method="POST",
                headers={"Content-Type": "application/json"},
                json={
                    "systemInstruction": {"parts": [{"text": systeme.texte}]},
                    "contents": [
                        *(partie for e in historique for partie in (
                            {"role": "user", "parts": [{"text": e["question"]}]},
                            {"role": "model", "parts": [{"text": e["reponse"]}]},
                        )),
                        {"role": "user", "parts": [{"text": f"Date du jour : {date}\n\nQuestion : {question}"}]},
                    ],
                    "tools": [{"fileSearch": {
                        "fileSearchStoreNames": [store], "topK": PASSAGES_DEMANDES,
                        "metadataFilter": filtre_en_vigueur(date),
                    }}],
                    "generationConfig": {"temperature": 0, "maxOutputTokens": 4096},
                },
            ).json()
        )
        return {
            "reponse": avec_citations(r["texte"], r["citations"]).strip(),
            "passages": [{"document": p["document"], "texte": p["texte"]} for p in r["passages"]],
            "cites": list(dict.fromkeys(c["document"] for c in r["citations"])),
            "usage": r["usage"],
            "recherches": r["recherches"],
        }

    return repondre
