# Les tickets RH : la question d'un salarié et la réponse du service RH, dans un fichier JSON
import json
import re
from pathlib import Path
from typing import TypedDict


class Demandeur(TypedDict):
    matricule: str
    prenom: str
    nom: str


class Ticket(TypedDict):
    id: str
    date: str
    site: str
    demandeur: Demandeur
    categorie: str
    sujet: str
    message: str
    reponse: str | None  # pas encore de réponse tant que le ticket est en cours
    traite_par: str
    statut: str


def charger_tickets(chemin: str = "corpus/tickets/tickets.json") -> list[Ticket]:
    return json.loads(Path(chemin).read_text(encoding="utf-8"))


# Ce qui entoure le contenu d'un message écrit vite, et n'apprend rien à Rhéa.
# Les motifs viennent de la lecture d'une vingtaine de tickets ; ils s'appliquent dans l'ordre.
# ([\p{L}…] de JavaScript devient [^\W\d_] en Python : une lettre Unicode, sans chiffre ni souligné.)
_LETTRE = r"[^\W\d_]"
_BRUIT = [
    # formule d'appel, au plus suivie d'un prénom ponctué : « Bonjour Sophie, »
    re.compile(
        rf"^(?:[Bb]onjour|[Bb]jr|[Hh]ello|[Ss]alut)\b(?: {_LETTRE}(?:{_LETTRE}|-)*[,.!]|[,.!])?\s*"
    ),
    re.compile(r"\s*envoyé depuis mon (téléphone|mobile)\.?\s*$", re.IGNORECASE),
    # signature du service RH
    re.compile(rf"\s*(?:{_LETTRE}|[' -])+, (?:service RH|HR department)\.?\s*$", re.IGNORECASE),
    re.compile(
        r"\s*(?:bien à vous|(?:bien )?cordialement|bonne (?:fin de )?journ[ée]e|belle journée|"
        r"best regards|bon voyage|bon rétablissement[^.!]*)[,.!]?\s*$",
        re.IGNORECASE,
    ),
    # « Merci. Claire », « Thanks a lot, Nicolas », mais pas « je vous remercie »
    re.compile(r"[\s,]*\b(?:merci|thanks|thx)\b[^?]{0,30}$", re.IGNORECASE),
]


def nettoyer(texte: str, ticket: Ticket) -> str:
    sans_bruit = texte.strip()
    for motif in _BRUIT:
        sans_bruit = motif.sub("", sans_bruit)
    # Un message signé du seul prénom (« … que j'avance. Karim »), sans lettre collée avant ou après.
    # Le prénom est échappé : un caractère spécial des expressions régulières (point, parenthèse…) y reste un caractère
    prenom = re.escape(ticket["demandeur"]["prenom"])
    signature = re.compile(rf"[\s,.]*(?<!{_LETTRE}){prenom}(?!{_LETTRE})[^?]{{0,20}}$")
    return signature.sub("", sans_bruit).strip()


# Ce qu'on indexe : la question et la réponse. Ni le demandeur, ni la personne qui a répondu, ni le statut
def texte_du_ticket(ticket: Ticket) -> str:
    question = nettoyer(ticket["message"], ticket)
    reponse = nettoyer(ticket["reponse"] or "", ticket)
    return f"Question : {question}\n\nRéponse du service RH : {reponse}"


# Les données personnelles qu'un motif sait repérer : on les signale, sans les modifier
_MOTIFS = {
    "téléphone": re.compile(r"\b0\d(?:[ .]?\d{2}){4}\b"),
    "santé": re.compile(
        r"malad|arr[eê]t de travail|enceinte|grossesse|accouch|handicap|h[oô]pital|m[eé]decin|"
        r"fi[eè]vre|grippe|angine|varicelle|hernie|op[eé]r[eé]|alzheimer",
        re.IGNORECASE,
    ),
}


def donnees_personnelles(texte: str, ticket: Ticket) -> list[str]:
    trouvees = [nom for nom, motif in _MOTIFS.items() if motif.search(texte)]
    # Le demandeur est connu : son prénom ou son nom dans le texte le rend identifiable
    demandeur = ticket["demandeur"]
    if demandeur["prenom"] in texte or demandeur["nom"] in texte:
        trouvees.insert(0, "nom")
    return trouvees
