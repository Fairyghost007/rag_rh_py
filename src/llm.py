# Envoyer un prompt au LLM configuré dans .env (Groq) et lire sa réponse, avec les tokens consommés.
# Le prompt arrive en deux parties : un début qui se répète d'un appel à l'autre (le document entier), puis la fin,
# propre à chaque appel. Groq met en cache automatiquement les débuts de prompt identiques.
from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Callable

MAX_TOKENS = 1024  # plafond de la sortie (réflexion comprise chez gpt-oss), large pour une ou deux phrases


@dataclass
class Usage:
    entree: int  # tokens d'entrée
    en_cache: int  # dont tokens relus dans le cache
    sortie: int


@dataclass
class ReponseLlm:
    texte: str
    usage: Usage


Llm = Callable[[str, str], ReponseLlm]


# Le palier gratuit Groq limite à 10 requêtes/minute par modèle, et le réseau peut occasionnellement faillir :
# on réessaie quelques fois avant d'abandonner. Un quota journalier épuisé ne se résout pas par un nouvel essai
def _avec_reprises(appel):
    import groq

    for essai in range(1, 9):
        try:
            return appel()
        except (groq.APIConnectionError, groq.RateLimitError, groq.APITimeoutError) as erreur:
            message = str(erreur)
            if essai == 8 or "requests per day" in message:
                raise
            delai = 1.5 * essai if isinstance(erreur, groq.RateLimitError) else min(10, 2 ** (essai - 1))
            time.sleep(delai)


# Groq : API compatible OpenAI. Les modèles gpt-oss réfléchissent avant de répondre ; un effort faible suffit
# pour une ou deux phrases, et évite de consommer tout le plafond en réflexion.
def appel_groq(modele: str | None = None) -> Llm:
    from groq import Groq

    from src.config import config

    modele = modele or config.LLM_MODEL
    client = Groq(api_key=config.GROQ_API_KEY)
    reflechit = "gpt-oss" in modele

    def appel(debut: str, fin: str) -> ReponseLlm:
        options = {"reasoning_effort": "low"} if reflechit else {}
        reponse = _avec_reprises(
            lambda: client.chat.completions.create(
                model=modele,
                max_completion_tokens=MAX_TOKENS,
                temperature=0,  # un juge déterministe : la même réponse reçoit le même verdict
                messages=[{"role": "user", "content": f"{debut}\n\n{fin}"}],
                **options,
            )
        )
        usage = reponse.usage
        details = getattr(usage, "prompt_tokens_details", None)
        en_cache = int(getattr(details, "cached_tokens", 0) or 0)
        return ReponseLlm(
            reponse.choices[0].message.content or "",
            Usage(usage.prompt_tokens or 0, en_cache, usage.completion_tokens or 0),
        )

    return appel


def creer_llm(modele: str | None = None) -> Llm:
    # modele : celui de .env par défaut ; le juge d'évaluation peut en prendre un autre, chez Groq
    if modele is None:
        from src.config import config

        modele = config.LLM_MODEL
    return appel_groq(modele)
