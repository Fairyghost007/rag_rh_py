# L'agent avec Groq (API Chat Completions). Un outil se déclare en type function ; une demande d'appel revient dans
# tool_calls, et son résultat repart en message role: "tool", relié à la demande par tool_call_id.
import json

from src.agent.llm_agent import AppelOutil, LlmAgent, Message, ReponseAgent
from src.llm import Usage
from src.repris import avec_reprises

MAX_TOKENS = 4096  # la réflexion des modèles gpt-oss compte dans cette limite


def outil_groq(outil) -> dict:
    return {
        "type": "function",
        "function": {
            "name": outil.nom,
            "description": outil.description,
            "parameters": outil.schema_json(),
        },
    }


def vers_groq(systeme: str, messages: list[Message]) -> list[dict]:
    liste: list[dict] = [{"role": "system", "content": systeme}]
    for m in messages:
        if m.role == "utilisateur":
            liste.append({"role": "user", "content": m.texte})
        elif m.role == "outil":
            liste.append({"role": "tool", "tool_call_id": m.id, "content": m.texte})
        else:
            liste.append(
                {
                    "role": "assistant",
                    "content": m.texte or None,
                    **(
                        {
                            "tool_calls": [
                                {
                                    "id": a.id,
                                    "type": "function",
                                    "function": {"name": a.nom, "arguments": json.dumps(a.arguments)},
                                }
                                for a in m.appels
                            ]
                        }
                        if m.appels else {}
                    ),
                }
            )
    return liste


def lire_arguments(texte: str):
    try:
        return json.loads(texte)
    except (json.JSONDecodeError, TypeError):
        return texte  # la boucle validera les arguments avec Pydantic


def agent_groq(modele: str | None = None, client=None) -> LlmAgent:
    def llm(systeme: str, messages: list[Message], outils: list, options: dict | None = None) -> ReponseAgent:
        from src.config import config
        from groq import Groq

        modele_choisi = modele or config.LLM_MODEL
        groq = client or Groq(api_key=config.GROQ_API_KEY)
        options = options or {}
        reponse = avec_reprises(
            lambda: groq.chat.completions.create(
                model=modele_choisi,
                max_completion_tokens=MAX_TOKENS,
                temperature=0,
                **({"reasoning_effort": "low"} if "gpt-oss" in modele_choisi else {}),
                messages=vers_groq(systeme, messages),
                tools=[outil_groq(o) for o in outils],
                tool_choice="none" if options.get("sansOutil") else "auto",
            )
        )
        choix = reponse.choices[0]
        if choix.finish_reason == "length":
            raise ValueError("Réponse coupée par la limite de tokens")
        if choix.finish_reason not in ("stop", "tool_calls"):
            raise ValueError(f"Réponse interrompue : {choix.finish_reason}")
        appels = [
            AppelOutil(a.id, a.function.name, lire_arguments(a.function.arguments))
            for a in (choix.message.tool_calls or [])
        ]
        u = reponse.usage
        details = getattr(u, "prompt_tokens_details", None)
        usage = Usage(u.prompt_tokens or 0, int(getattr(details, "cached_tokens", 0) or 0), u.completion_tokens or 0)
        return ReponseAgent(choix.message.content or "", appels, usage, [])

    return llm
