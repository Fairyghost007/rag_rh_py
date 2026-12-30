# Le client du RAG géré : Gemini API File Search (palier gratuit). Entrée unique HTTP pour les outils store-*.py
# et gere/file_search.py ; si la clé manque, l'erreur dit quoi ajouter dans .env.
import os

import httpx2

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"


def client_gemini() -> tuple[str, str]:
    cle = os.environ.get("GEMINI_API_KEY")
    if not cle:
        raise ValueError("GEMINI_API_KEY manque dans .env : créez une clé gratuite dans Google AI Studio pour le RAG géré")
    return cle, GEMINI_BASE


def gemini_fetch(base: str, cle: str, chemin: str, **kwargs) -> httpx2.Response:
    racine = base.removesuffix("/v1beta") if chemin.startswith("upload/") else base
    reponse = httpx2.request(
        kwargs.pop("method", "GET"),
        f"{racine}/{chemin.lstrip('/')}",
        headers={"x-goog-api-key": cle, **kwargs.pop("headers", {})},
        timeout=120,
        **kwargs,
    )
    if reponse.is_error:
        raise RuntimeError(f"Gemini : HTTP {reponse.status_code} {reponse.text}")
    return reponse
