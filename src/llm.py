# Envoyer un prompt au LLM configuré dans .env (Groq) et lire sa réponse, avec les tokens consommés.
# Le prompt arrive en deux parties : un début qui se répète d'un appel à l'autre (le document entier), puis la fin,
# propre à chaque appel. Groq met en cache automatiquement les débuts de prompt identiques.
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from src.repris import avec_reprises
from src.trace.trace import Description, apercu, etape

MAX_TOKENS = 1024  # plafond de la sortie (réflexion comprise chez gpt-oss), large pour une ou deux phrases


@dataclass
class Usage:
    entree: int  # tokens d'entrée
    en_cache: int  # dont tokens relus dans le cache
    sortie: int
    ecrit_cache: int | None = None  # tokens écrits dans le cache, facturés à part par certains fournisseurs


@dataclass
class ReponseLlm:
    texte: str
    usage: Usage


Llm = Callable[[str, str], ReponseLlm]


# Groq : API compatible OpenAI. Les modèles gpt-oss réfléchissent avant de répondre ; un effort faible suffit
# pour une ou deux phrases, et évite de consommer tout le plafond en réflexion.
def appel_groq(modele: str | None = None) -> Llm:
    from groq import Groq

    from src.config import config

    modele = modele or config.LLM_MODEL
    client = Groq(api_key=config.GROQ_API_KEY)
    reflechit = "gpt-oss" in modele

    def calculer(debut: str, fin: str) -> ReponseLlm:
        options = {"reasoning_effort": "low"} if reflechit else {}
        reponse = avec_reprises(
            lambda: client.chat.completions.create(
                model=modele,
                max_completion_tokens=MAX_TOKENS,
                temperature=0,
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

    def appel(debut: str, fin: str) -> ReponseLlm:
        return etape("appel-llm", "Appel au LLM", lambda: calculer(debut, fin),
                     lambda r: Description(f"{r.usage.entree} tokens en entrée, {r.usage.sortie} en sortie",
                                           {"consigne": apercu(debut, 4000), "message": apercu(fin, 4000), "reponse": apercu(r.texte, 2000)},
                                           r.usage, {"fournisseur": config.LLM_PROVIDER, "modele": modele}))

    return appel


def creer_llm(modele: str | None = None) -> Llm:
    # modele : celui de .env par défaut ; le juge d'évaluation peut en prendre un autre, chez Groq
    if modele is None:
        from src.config import config

        modele = config.LLM_MODEL
    return appel_groq(modele)
