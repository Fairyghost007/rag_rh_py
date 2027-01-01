# Où partent les questions et les passages, brique par brique. Il suffit d'une seule brique en ligne pour que
# des données fictives de Kalyo sortent de cette machine : on les passe toutes en revue.
from urllib.parse import urlparse

SERVEURS = {"groq": "les serveurs de Groq", "jina": "les serveurs de Jina", "voyage": "les serveurs de Voyage"}


def _local(url: str) -> bool:
    return urlparse(url.replace("postgres:", "http:").replace("postgresql:", "http:")).hostname in ("localhost", "127.0.0.1", "::1")


def destinations(c) -> list[dict]:
    llm = lambda brique, modele: {  # noqa: E731
        "brique": brique, "ou": f"{SERVEURS.get(c.LLM_PROVIDER, c.LLM_PROVIDER)} ({modele})", "locale": False,
    }
    local_base = _local(c.DATABASE_URL)
    return [
        llm("génération", c.LLM_MODEL),
        llm("juge d'évaluation", c.JUGE_MODEL or c.LLM_MODEL),
        {"brique": "embeddings", "ou": f"{SERVEURS.get(c.EMBEDDING_PROVIDER, c.EMBEDDING_PROVIDER)} ({c.EMBEDDING_MODEL})", "locale": False},
        {"brique": "reclassement", "ou": f"{SERVEURS.get(c.LLM_PROVIDER, c.LLM_PROVIDER)} ({c.LLM_MODEL})", "locale": False},
        {"brique": "OCR (Tesseract)", "ou": "cette machine (Tesseract, langue fra)", "locale": True},
        *(
            [{"brique": "file_search (python -m src.outils.store_*)",
              "ou": f"les serveurs de Google ({c.FILE_SEARCH_MODEL})", "locale": False}]
            if c.GEMINI_API_KEY else []
        ),
        {"brique": "base de données", "ou": "cette machine (PostgreSQL)" if local_base else "un serveur PostgreSQL distant", "locale": local_base},
    ]
