# Les réglages de la recherche de Rhéa. Chaque étape ajoutée à la recherche a le sien ; elle n'entre
# dans RECHERCHE qu'après avoir été mesurée sur le jeu d'évaluation. Ce fichier ne fait que décrire : il ne lit pas .env
from typing import Literal

MODES = ("vectorielle", "plein-texte", "hybride")
RECLASSEURS = ("llm",)  # pas de cross-encoder local dans ce projet (aucun modèle Transformers)
CANDIDATS_LLM = 20  # le LLM lit tous ses candidats dans un seul prompt
TRANSFORMATIONS = ("reecrire", "multiplier", "hyde", "decomposer")


def reglages_par_defaut() -> dict:
    return {
        "mode": "hybride",
        "candidats": 50,
        "poids": [1, 0.5],
        "vocabulaire": False,
        "reclassement": False,
        "reclasseur": "llm",
        "transformation": None,
        "filtresExtraits": True,
        "condensation": True,
        "diversite": None,
    }
