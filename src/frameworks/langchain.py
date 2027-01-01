# Le pipeline de Rhéa réécrit avec LangChain Python : le même prompt, un retriever sur la base pgvector existante
# (sans rien revectoriser), et ChatOpenAI pointé sur l'API compatible OpenAI de Groq.
from __future__ import annotations

from typing import Any

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.retrievers import BaseRetriever
from langchain_core.runnables import Runnable
from langchain_openai import ChatOpenAI

from src.config import config
from src.embeddings.fournisseurs import vectoriser
from src.generation.prompt import BUDGET_PASSAGES, CITER, baliser
from src.llm import Usage
from src.recherche.passages import trouver_passages
from src.stockage.base import Base

VUE = """
  CREATE OR REPLACE VIEW chunks_langchain AS
  SELECT id, texte, embedding,
         jsonb_build_object(
           'document', document, 'titres', titres, 'type', type, 'acces', acces,
           'debut', to_char(date_effet, 'YYYYMMDD')::int,
           'fin', coalesce(to_char(date_fin, 'YYYYMMDD')::int, 99991231)
         ) AS metadata
  FROM chunks"""


class EmbeddingsRhea(Embeddings):
    def embed_documents(self, textes: list[str]) -> list[list[float]]:
        return vectoriser(textes, "document")

    def embed_query(self, texte: str) -> list[float]:
        return vectoriser([texte], "requete")[0]


def creer_magasin(base: Base) -> "MagasinLangChain":
    base.query(VUE)
    return MagasinLangChain(base=base)


def filtre_langchain(date: str) -> dict:
    import re

    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise ValueError(f"Date attendue au format AAAA-MM-JJ, reçu : {date}")
    jour = int(date.replace("-", ""))
    return {"acces": "tous", "debut": {"lte": jour}, "fin": {"gt": jour}}


class MagasinLangChain(BaseRetriever):
    """Retriever LangChain lisant la vue chunks_langchain : recherche vectorielle seule, avec filtres d'accès et de date."""

    base: Any = None
    k: int = 8
    date: str = "2026-01-01"

    def _get_relevant_documents(self, question: str, **kwargs) -> list[Document]:
        (vecteur,) = vectoriser([question], "requete")
        from src.stockage.chunks import vecteur_sql

        jour = int(self.date.replace("-", ""))
        lignes = self.base.query(
            """SELECT id, texte, metadata->>'document' AS document, metadata->'titres' AS titres,
                      1 - (embedding <=> %s) AS score
                 FROM chunks_langchain
                 WHERE metadata->>'acces' = 'tous'
                   AND (metadata->>'debut')::int <= %s AND (metadata->>'fin')::int > %s
                 ORDER BY embedding <=> %s LIMIT %s""",
            [vecteur_sql(vecteur), jour, jour, vecteur_sql(vecteur), self.k],
        )
        return [
            Document(
                page_content=l["texte"],
                metadata={"id": l["id"], "document": l["document"], "titres": l["titres"], "score": l["score"]},
            )
            for l in lignes
        ]


class RetrieverRhea(BaseRetriever):
    """La recherche complète de Rhéa, branchée dans LangChain."""

    base: Any = None
    k: int = 8
    date: str = "2026-01-01"

    def _get_relevant_documents(self, question: str, **kwargs) -> list[Document]:
        return [vers_document(r) for r in trouver_passages(self.base, question, self.k, "salarie", self.date)]


def vers_document(r: dict) -> Document:
    return Document(
        page_content=r["texte"],
        metadata={"id": r["id"], "document": r["document"], "titres": r["titres"], "score": r["score"]},
    )


def vers_resultat(d: Document) -> dict:
    return {
        "id": str(d.metadata.get("id", "")),
        "document": str(d.metadata.get("document", "")),
        "titres": d.metadata.get("titres") or [],
        "texte": d.page_content,
        "score": float(d.metadata.get("score") or 0),
    }


def modele_langchain():
    return ChatOpenAI(
        model=config.LLM_MODEL,
        temperature=0,
        max_tokens=4096,
        max_retries=0,
        api_key=config.GROQ_API_KEY,
        base_url="http://127.0.0.1:1/v1" if config.LLM_MODEL == "faux-modele" else "https://api.groq.com/openai/v1",

    )


PROMPT = ChatPromptTemplate.from_messages([
    ("system", "{systeme}"),
    ("human", "{consigne}\n\n<passages>\n{passages}\n</passages>\n\nDate du jour : {date}\n\nQuestion : {question}"),
])


def creer_chaine(chercher, modele, systeme: str) -> Runnable:
    from langchain_core.runnables import RunnableLambda

    def executer(entree: dict) -> dict:
        documents = chercher(entree)
        prompt = PROMPT.invoke({
            "systeme": systeme,
            "consigne": CITER,
            "passages": "\n\n".join(baliser(vers_resultat(d), i + 1) for i, d in enumerate(documents)),
            "date": entree["date"],
            "question": entree["question"],
        })
        return {
            "question": entree["question"],
            "date": entree["date"],
            "documents": documents,
            "message": modele.invoke(prompt),
        }

    return RunnableLambda(executer)


def lire_message(message) -> dict:
    u = getattr(message, "usage_metadata", None) or {}
    details = u.get("input_token_details") or {}
    return {
        "texte": message.text if hasattr(message, "text") else str(message.content),
        "usage": Usage(u.get("input_tokens", 0), details.get("cache_read", 0), u.get("output_tokens", 0)),
    }
