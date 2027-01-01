# Vérifie la configuration avant de travailler : clés présentes, modèles accessibles.
# Lancement : python -m src.outils.verifier_config
# Le script n'affiche jamais la valeur d'une clé.
import sys

import psycopg
from groq import Groq

from src.config import config
from src.embeddings.fournisseurs import vectoriser
from src.rgpd.localisation import destinations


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


# Calcule le vecteur d'un court texte avec le fournisseur d'embeddings configuré.
# On passe par le même chemin que l'indexation (tâche « document », reprises) : la dimension affichée est la vraie
def vecteur_de_test() -> list[float]:
    return vectoriser(["test"], "document")[0]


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
    f"Jina {presence(config.JINA_API_KEY)}, Gemini {presence(config.GEMINI_API_KEY)}, Voyage {presence(config.VOYAGE_API_KEY)}\n"
)

print("Où partent les données :")
for d in destinations(config):
    print(f" {'ici ' if d['locale'] else 'DEHORS'} {d['brique']} : {d['ou']}")
print("")

# Toutes les vérifications s'exécutent, même si la première échoue
resultats = [
    verifier("modèle de génération", tester_generation),
    verifier("modèle d'embedding", lambda: f"{len(vecteur_de_test())} dimensions"),
    verifier("base de données", tester_base),
]
sys.exit(0 if all(resultats) else 1)
