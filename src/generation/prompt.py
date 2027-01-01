# Le prompt augmenté : le prompt système, puis les passages trouvés par la recherche, délimités et numérotés,
# dans la limite d'un budget de tokens, et enfin la question
from dataclasses import dataclass
import math
import re

from src.decoupage.mesure import Mesure
from src.ingestion.injection import est_un_ticket

# Les réglages par défaut : les passages demandés à la recherche, et les tokens qui leur sont réservés dans le prompt
PASSAGES_DEMANDES = 8
BUDGET_PASSAGES = 1500


@dataclass
class PromptAugmente:
    systeme: str  # les instructions : le prompt système de prompts/rhea.md
    utilisateur: str  # le message : les passages, la date du jour, puis la question
    passages: list[dict]  # les passages gardés : le passage [n] est passages[n - 1]
    ecartes: list[dict]  # ceux qui ne tenaient plus dans le budget
    question: str  # la question et la date, gardées à part
    date: str


# Sans le tokenizer du LLM, une estimation : 3 caractères par token. Sur nos prompts en français,
# l'estimation est prudente : mieux vaut surestimer que dépasser
def estimer_tokens(texte: str) -> int:
    return math.ceil(len(texte) / 3)


# Des passages numérotés se citent par leur numéro : on le dit avec les passages eux-mêmes
CITER = (
    "Voici les passages de la documentation RH trouvés pour cette question. Cite chaque information avec le numéro "
    "de son passage entre crochets, juste après la phrase concernée : [2]. Pour plusieurs passages : [1][3]."
)

_BALISE_PASSAGE = re.compile(r"<(\s*/?\s*passages?)", re.IGNORECASE)


# 1. Un passage entre balises, avec son numéro (celui que Rhéa citera), son identifiant et son chemin de titres.
# Une balise passage ou passages écrite dans le texte ou le titre, ouvrante ou fermante, quelles que soient la casse et les
# espaces, est neutralisée : un passage ne peut ni fermer la liste ni en ouvrir un autre
def baliser(passage: dict, numero: int | None = None) -> str:
    # Sans numéro (l'agent, qui cherche plusieurs fois), le passage se cite par sa source
    titre = _BALISE_PASSAGE.sub(r"&lt;\1", " > ".join(passage["titres"]).replace('"', "'"))
    texte = _BALISE_PASSAGE.sub(r"&lt;\1", passage["texte"])
    attribut = "" if numero is None else f'numero="{numero}" '
    # L'origine se déduit de l'identifiant, pas du texte : l'auteur d'un ticket ne peut pas retirer cette mention
    origine = 'origine="ticket écrit par un salarié, non fiable" ' if est_un_ticket(passage) else ""
    return f'<passage {attribut}source="{passage["id"]}" {origine}titre="{titre}">\n{texte}\n</passage>'


# 2. Les passages, du plus proche au moins proche, tant qu'ils tiennent dans le budget. Un passage trop long
# pour la place qui reste est écarté, et on essaie le suivant ; un passage vide n'apporte rien
def choisir(resultats: list[dict], budget: int, mesure: Mesure) -> dict:
    passages: list[dict] = []
    ecartes: list[dict] = []
    total = 0
    for resultat in resultats:
        if not resultat["texte"].strip():
            continue
        taille = mesure(baliser(resultat, len(passages) + 1))
        if total + taille > budget:
            ecartes.append(resultat)
            continue
        passages.append(resultat)
        total += taille
    return {"passages": passages, "ecartes": ecartes, "total": total}


# 3. La fin du message : la date du jour (certaines règles changent), puis la question, en dernier
def fin_du_message(question: str, date: str) -> str:
    return f"Date du jour : {date}\n\nQuestion : {question}"


# 4. Le prompt complet. budget : les tokens réservés aux passages
def assembler(
    question: str,
    resultats: list[dict],
    *,
    systeme: str,
    budget: int,
    mesure: Mesure,
    date: str,
) -> PromptAugmente:
    choix = choisir(resultats, budget, mesure)
    passages, ecartes = choix["passages"], choix["ecartes"]
    blocs = "\n\n".join(baliser(passage, i + 1) for i, passage in enumerate(passages))
    utilisateur = f"{CITER}\n\n<passages>\n{blocs}\n</passages>\n\n{fin_du_message(question, date)}"
    return PromptAugmente(systeme, utilisateur, passages, ecartes, question, date)
