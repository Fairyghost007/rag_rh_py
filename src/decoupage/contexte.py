# Contextualiser un chunk : lui rendre ce que le découpage lui a fait perdre, avant de le vectoriser
from __future__ import annotations

from dataclasses import dataclass, replace

from src.decoupage.chunk import Chunk
from src.ingestion.document import Document
from src.llm import Llm, Usage


# 1. Le texte qu'on vectorise : le chemin de titres (où se trouve le chunk), le contexte s'il y en a un, puis le chunk
def texte_a_vectoriser(chunk: Chunk) -> str:
    return "\n\n".join(partie for partie in (" > ".join(chunk.titres), chunk.contexte, chunk.texte) if partie)


# 2. Le prompt qui demande au LLM de situer le chunk dans son document (d'après la méthode « Contextual Retrieval »
# d'Anthropic). Il commence par le document entier, identique pour tous ses chunks.
def prompt_de_contexte(document: Document, chunk: Chunk) -> tuple[str, str]:
    debut = f"<document>\n{document.texte}\n</document>"
    fin = "\n".join(
        [
            "Voici un passage de ce document :",
            f"<chunk>\n{chunk.texte}\n</chunk>",
            "Rédige une ou deux phrases courtes qui situent ce passage dans le document, pour aider à le retrouver lors d'une recherche.",
            "Réponds seulement par ces phrases, en français.",
        ]
    )
    return debut, fin


@dataclass
class ResultatContexte:
    chunks: list[Chunk]
    usage: Usage


# 3. Un appel par chunk, l'un après l'autre : le premier met le document en cache, les suivants le relisent
def contextualiser(document: Document, chunks: list[Chunk], llm: Llm) -> ResultatContexte:
    usage = Usage(entree=0, en_cache=0, sortie=0)
    resultat: list[Chunk] = []
    for chunk in chunks:
        debut, fin = prompt_de_contexte(document, chunk)
        reponse = llm(debut, fin)
        resultat.append(replace(chunk, contexte=reponse.texte.strip()))
        usage.entree += reponse.usage.entree
        usage.en_cache += reponse.usage.en_cache
        usage.sortie += reponse.usage.sortie
    return ResultatContexte(resultat, usage)
