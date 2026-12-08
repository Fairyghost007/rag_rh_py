# Vérifie la configuration avant de travailler : clés présentes, modèles accessibles.
# Lancement : python -m src.outils.verifier_config
# Le script n'affiche jamais la valeur d'une clé.
import sys

import httpx2
import psycopg
from groq import Groq

from src.config import config


def verifier(nom, test) -> bool:
    try:
        print(f"OK     {nom} : {test()}")
        return True
    except Exception as erreur:
        print(f"ÉCHEC  {nom} : {erreur}")
        return False


# Le modèle qui rédige les réponses existe-t-il, et la clé y donne-t-elle accès ?
def tester_generation() -> str:
    modeles = [m.id for m in Groq(api_key=config.GROQ_API_KEY).models.list().data]
    if config.LLM_MODEL not in modeles:
        raise ValueError(
            f"{config.LLM_MODEL} introuvable. Modèles disponibles : {', '.join(sorted(modeles))}"
        )
    return config.LLM_MODEL


# Calcule le vecteur d'un court texte avec le fournisseur d'embeddings configuré
def vecteur_de_test() -> list[float]:
    if config.EMBEDDING_PROVIDER == "sentence_transformers":
        # Import ici : la bibliothèque est lente à charger et inutile avec Jina ou Voyage
        from sentence_transformers import SentenceTransformer

        modele = SentenceTransformer(config.EMBEDDING_MODEL)
        return modele.encode(["test"], normalize_embeddings=True)[0].tolist()

    if config.EMBEDDING_PROVIDER == "jina":
        url, cle = "https://api.jina.ai/v1/embeddings", config.JINA_API_KEY
    else:
        url, cle = "https://api.voyageai.com/v1/embeddings", config.VOYAGE_API_KEY

    reponse = httpx2.post(
        url,
        headers={"Authorization": f"Bearer {cle}"},
        json={"model": config.EMBEDDING_MODEL, "input": ["test"]},
        timeout=30,
    )
    if reponse.is_error:
        raise RuntimeError(f"HTTP {reponse.status_code} : {reponse.text}")
    return reponse.json()["data"][0]["embedding"]


# La base répond-elle, et l'extension vector y est-elle active ?
def tester_base() -> str:
    # Connexion directe : connecter() échouerait avant le message si l'extension manquait
    try:
        with psycopg.connect(config.DATABASE_URL, connect_timeout=5) as connexion:
            pg, vector = connexion.execute(
                "SELECT current_setting('server_version'), "
                "(SELECT extversion FROM pg_extension WHERE extname = 'vector')"
            ).fetchone()
    except psycopg.OperationalError as erreur:
        raise RuntimeError(f"{erreur} (la base est-elle lancée ? docker compose up -d --wait)")
    if not vector:
        raise RuntimeError("extension vector absente de la base")
    return f"PostgreSQL {pg}, pgvector {vector}"


def presence(cle) -> str:
    return "présente" if cle else "absente"


print(f"Génération : {config.LLM_PROVIDER}, modèle {config.LLM_MODEL}")
print(f"Embeddings : {config.EMBEDDING_PROVIDER}, modèle {config.EMBEDDING_MODEL}")
print(
    f"Clés       : Groq {presence(config.GROQ_API_KEY)}, "
    f"Jina {presence(config.JINA_API_KEY)}, Voyage {presence(config.VOYAGE_API_KEY)}\n"
)

# Toutes les vérifications s'exécutent, même si la première échoue
resultats = [
    verifier("modèle de génération", tester_generation),
    verifier("modèle d'embedding", lambda: f"{len(vecteur_de_test())} dimensions"),
    verifier("base de données", tester_base),
]
sys.exit(0 if all(resultats) else 1)