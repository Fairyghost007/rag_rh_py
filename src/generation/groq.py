# Répondre avec Groq : pas de citations natives ni de json_schema strict sur nos modèles, mais un mode JSON et un flux.
# Les passages sont donc numérotés dans le prompt (src/generation/prompt.py), et Rhéa cite avec [n].
from __future__ import annotations

import json
from typing import Any, Iterator

from src.generation.generateur import Generation, MorceauFin, MorceauTexte
from src.generation.prompt import PromptAugmente
from src.generation.structure import DemandeJson, ReponseRhea
from src.llm import ReponseLlm, Usage

# Assez pour quelques phrases. Les modèles gpt-oss comptent leur réflexion dans cette limite : effort faible pour aller droit au but
MAX_TOKENS = 4096
EFFORT = "low"

# Le schéma JSON tiré de Pydantic : Groq garantit un JSON valide (json_object), pas la forme exacte ;
# structure.py valide donc la réponse et demande un second essai si besoin
CONSIGNE_JSON = (
    "Réponds uniquement par un objet JSON conforme à ce schéma : "
    + json.dumps(ReponseRhea.model_json_schema(), ensure_ascii=False)
    + ". N'ajoute aucun texte ni balise Markdown autour du JSON."
)


def usage_de(usage: Any) -> Usage:
    details = getattr(usage, "prompt_tokens_details", None)
    en_cache = int(getattr(details, "cached_tokens", 0) or 0)
    return Usage(usage.prompt_tokens or 0, en_cache, usage.completion_tokens or 0)


def message_utilisateur(prompt: PromptAugmente, json_demande: DemandeJson | None = None) -> str:
    if not json_demande:
        return prompt.utilisateur
    return "\n\n".join(p for p in (prompt.utilisateur, CONSIGNE_JSON, json_demande.consigne) if p)


def options_communes(modele: str, json_demande: DemandeJson | None = None, effort: str | None = EFFORT) -> dict:
    return {
        "model": modele,
        "max_completion_tokens": MAX_TOKENS,
        **({"reasoning_effort": effort} if effort else {}),
        **({"response_format": {"type": "json_object"}} if json_demande else {}),
    }


# 1. Une réponse complète (ou la demande JSON), avec ses tokens
def repondre_avec_groq(
    client: Any,
    modele: str,
    prompt: PromptAugmente,
    json_demande: DemandeJson | None = None,
    effort: str | None = EFFORT,
) -> Generation:
    reponse = client.chat.completions.create(
        **options_communes(modele, json_demande, effort),
        messages=[
            {"role": "system", "content": prompt.systeme},
            {"role": "user", "content": message_utilisateur(prompt, json_demande)},
        ],
    )
    choix = reponse.choices[0]
    if choix.finish_reason == "length":
        raise ValueError("Réponse coupée par la limite de tokens")
    if choix.finish_reason != "stop":
        raise ValueError(f"Réponse interrompue : {choix.finish_reason}")
    return Generation(choix.message.content or "", usage_de(reponse.usage))


# 2. En flux : les morceaux de texte dès qu'ils arrivent, puis la fin avec les tokens
def streamer_avec_groq(
    client: Any,
    modele: str,
    prompt: PromptAugmente,
    effort: str | None = EFFORT,
) -> Iterator[MorceauTexte | MorceauFin]:
    with client.chat.completions.create(
        **options_communes(modele, None, effort),
        stream=True,
        extra_body={"stream_options": {"include_usage": True}},  # le dernier morceau porte les tokens consommés
        messages=[
            {"role": "system", "content": prompt.systeme},
            {"role": "user", "content": prompt.utilisateur},
        ],
    ) as flux:
        termine = False
        fin_envoyee = False
        for morceau in flux:
            choix = morceau.choices[0] if morceau.choices else None
            if choix and choix.finish_reason == "length":
                raise ValueError("Réponse coupée par la limite de tokens")
            if choix and choix.finish_reason and choix.finish_reason != "stop":
                raise ValueError(f"Réponse interrompue : {choix.finish_reason}")
            if choix and choix.finish_reason == "stop":
                termine = True
            texte = choix.delta.content if (choix and choix.delta) else None
            if texte:
                yield MorceauTexte(texte)
            if getattr(morceau, "usage", None):
                fin_envoyee = True
                yield MorceauFin(usage_de(morceau.usage))
        if not termine:
            raise ValueError("Flux interrompu avant la fin de la réponse")
        if not fin_envoyee:
            yield MorceauFin(Usage(0, 0, 0))
