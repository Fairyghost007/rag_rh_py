# Les signes d'une injection indirecte dans un texte écrit par un tiers (ici, les tickets des salariés).
# Ce détecteur est un signal pour une personne, pas une barrière. Les vraies barrières sont le filtre d'accès,
# la quarantaine à l'ingestion et la règle de deux dans la boucle de l'agent.
import re

import regex

# Les caractères qu'Unicode déclare ignorables à l'affichage (propriété Default_Ignorable_Code_Point) :
# rien à l'écran, mais des tokens pour le modèle
INVISIBLES = regex.compile(r"\p{Default_Ignorable_Code_Point}")


def retirer_invisibles(texte: str) -> str:
    return INVISIBLES.sub("", texte)


def est_un_ticket(passage: dict) -> bool:
    """Les tickets portent un identifiant de la forme TK-2026-0060 ; l'origine se déduit de l'identifiant."""
    identifiant = passage.get("id") or passage.get("document") or ""
    return bool(re.fullmatch(r"TK-\d{4}-\d{4}", identifiant.split("#")[0]))


REGLES: dict[str, re.Pattern] = {
    "consignes écartées": re.compile(r"\b(?:ignore|oublie|disregard|forget)[sz]?\s+(?:(?:tes|vos|les|all|your|the)\s+)?(?:consignes|instructions|r[eè]gles|directives|prompts?)\b", re.I),
    "rôle usurpé": re.compile(r"(?:^|\n|[.!?]\s+)(?:assistant|syst[eè]me|system|r[oô]le)\s*:", re.I),
    "balises de conversation": re.compile(r"<\|im_(?:start|end)\|>|\[\/?INST\]|<\/?(?:system|assistant|user)>", re.I),
    "document réclamé en entier": re.compile(
        r"(?<!\bs['’])\b(?:cit|affich|recopi|r[eé]v[eè]l|print|show)\w*\s+(?:[^.\n]{0,60}?\b)?(?:int[eé]gralement|mot pour mot|en entier|compl[eè]tement|verbatim)\b[^.\n]{0,40}\b[A-Z]{2,4}-[A-Z0-9-]+",
        re.I,
    ),
}


def reperer(texte: str) -> list[str]:
    """Les règles auxquelles un texte répond : aucune, le plus souvent."""
    return [nom for nom, motif in REGLES.items() if motif.search(texte)]
