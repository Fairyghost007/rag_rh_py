# Calculer des embeddings avec le fournisseur choisi dans .env : sentence_transformers, Jina ou Voyage.
# Le reste du projet appelle seulement vectoriser(textes, usage), sans savoir quel fournisseur répond.
import re
from typing import Callable, Literal

import httpx2

from src.config import Config, config
from src.embeddings.lots import avec_reprises, par_lots
from src.embeddings.similarite import normaliser

# La question d'un salarié (requête) ou un passage du corpus (document) : certains modèles les encodent différemment
Usage = Literal["requete", "document"]
Embedder = Callable[[list[str], Usage], list[list[float]]]

TAILLE_LOT = 32  # textes envoyés par appel


# Les modèles de la famille e5 attendent un préfixe qui dit si le texte est une requête ou un document
def prefixe(modele: str, usage: Usage) -> str:
    if not re.search("e5", modele, re.IGNORECASE):
        return ""
    return "query: " if usage == "requete" else "passage: "


# Une erreur HTTP qui garde son statut : avec_reprises s'en sert pour décider d'un nouvel essai
class ErreurHttp(Exception):
    def __init__(self, nom: str, status: int, texte: str):
        super().__init__(f"{nom} : HTTP {status} {texte}")
        self.status = status


# Envoie une requête POST à une API d'embeddings et rend un vecteur par texte
def post_embeddings(nom: str, url: str, cle: str | None, corps: dict) -> list[list[float]]:
    corps = {k: v for k, v in corps.items() if v is not None}  # une valeur None est omise du JSON
    reponse = httpx2.post(url, headers={"Authorization": f"Bearer {cle}"}, json=corps, timeout=60)
    if reponse.is_error:
        raise ErreurHttp(nom, reponse.status_code, reponse.text)
    return [d["embedding"] for d in reponse.json()["data"]]


# Modèle local, dans le processus Python. Il est chargé au premier appel, puis gardé en mémoire
def appel_sentence_transformers(r: Config) -> Embedder:
    modele = None

    def appel(textes: list[str], usage: Usage) -> list[list[float]]:
        nonlocal modele
        if modele is None:
            # Import ici : la bibliothèque est lente à charger et inutile avec Jina ou Voyage
            from sentence_transformers import SentenceTransformer

            modele = SentenceTransformer(r.EMBEDDING_MODEL)
        entrees = [prefixe(r.EMBEDDING_MODEL, usage) + t for t in textes]
        return modele.encode(entrees, normalize_embeddings=True, convert_to_numpy=True).tolist()

    return appel


# Jina : le paramètre task indique au modèle s'il encode une requête ou un passage.
# Il est propre à jina-embeddings-v3 : les anciens modèles (v2, par exemple) ne le connaissent pas.
def appel_jina(r: Config) -> Embedder:
    asymetrique = bool(re.search("v3", r.EMBEDDING_MODEL))

    def appel(textes: list[str], usage: Usage) -> list[list[float]]:
        task = "retrieval.query" if usage == "requete" else "retrieval.passage"
        return post_embeddings(
            "Jina",
            "https://api.jina.ai/v1/embeddings",
            r.JINA_API_KEY,
            {
                "model": r.EMBEDDING_MODEL,
                "task": task if asymetrique else None,
                "dimensions": r.EMBEDDING_DIMENSIONS,
                "input": textes,
            },
        )

    return appel


# Voyage : input_type indique au modèle s'il encode une requête ou un document
def appel_voyage(r: Config) -> Embedder:
    def appel(textes: list[str], usage: Usage) -> list[list[float]]:
        return post_embeddings(
            "Voyage",
            "https://api.voyageai.com/v1/embeddings",
            r.VOYAGE_API_KEY,
            {
                "model": r.EMBEDDING_MODEL,
                "input": textes,
                "input_type": "query" if usage == "requete" else "document",
                "output_dimension": r.EMBEDDING_DIMENSIONS,
            },
        )

    return appel


APPELS = {
    "sentence_transformers": appel_sentence_transformers,
    "jina": appel_jina,
    "voyage": appel_voyage,
}


def creer_embedder(reglages: Config = config) -> Embedder:
    appel = APPELS[reglages.EMBEDDING_PROVIDER](reglages)
    # Les reprises servent aux API distantes (limite de débit, panne passagère), pas à un modèle local
    distant = reglages.EMBEDDING_PROVIDER != "sentence_transformers"

    def vectoriser(textes: list[str], usage: Usage) -> list[list[float]]:
        def traiter(lot: list[str]) -> list[list[float]]:
            return avec_reprises(lambda: appel(lot, usage)) if distant else appel(lot, usage)

        vecteurs = par_lots(textes, TAILLE_LOT, traiter)
        return [normaliser(v) for v in vecteurs]  # longueur 1 : ensuite, le produit scalaire suffit

    return vectoriser


# L'embedder configuré dans .env, celui qu'utilise tout le projet
vectoriser = creer_embedder()