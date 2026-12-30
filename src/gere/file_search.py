# Répondre avec l'outil file_search de Gemini : le modèle cherche lui-même dans le store, lit les passages trouvés
# et répond en citant les fichiers. Une seule requête, là où Rhéa enchaîne recherche, prompt augmenté et génération.
import re

from src.gere.client import gemini_fetch
from src.llm import Usage
from src.repris import avec_reprises

MAX_TOKENS = 4096


def corps_gemini(demande: dict, reglages: dict) -> dict:
    filtre = demande.get("filtres") or reglages.get("filtre")
    return {
        "systemInstruction": {"parts": [{"text": demande["systeme"]}]},
        "contents": [
            *(
                partie
                for e in demande.get("historique") or []
                for partie in (
                    {"role": "user", "parts": [{"text": e["question"]}]},
                    {"role": "model", "parts": [{"text": e["reponse"]}]},
                )
            ),
            {"role": "user", "parts": [{"text": f"Date du jour : {demande['date']}\n\nQuestion : {demande['question']}"}]},
        ],
        "tools": [
            {
                "fileSearch": {
                    "fileSearchStoreNames": [demande["store"]],
                    "topK": reglages["k"],
                    **({"metadataFilter": filtre} if filtre else {}),
                }
            }
        ],
        "generationConfig": {"temperature": 0, "maxOutputTokens": MAX_TOKENS},
    }


def lire_reponse_gemini(reponse: dict) -> dict:
    candidat = (reponse.get("candidates") or [{}])[0]
    texte = "".join(p.get("text", "") for p in ((candidat.get("content") or {}).get("parts") or []))
    grounding = candidat.get("groundingMetadata") or {}
    passages = []
    for c in grounding.get("groundingChunks") or []:
        contexte = c.get("retrievedContext") or {}
        texte_chunk = contexte.get("text", "")
        en_tete = re.match(r"^<!--\s*([A-Z][A-Z0-9-]*)\s*·", texte_chunk.strip())
        titre = (contexte.get("title") or contexte.get("uri") or "?").removesuffix(".md").split("/")[-1]
        meta = next((m.get("stringValue") for m in (contexte.get("customMetadata") or []) if m.get("key") == "document"), None)
        nom = en_tete.group(1) if en_tete else (meta or (titre if re.fullmatch(r"[A-Z][A-Z0-9-]*", titre) else "?"))
        passages.append({"document": nom, "score": 0, "texte": texte_chunk})
    citations = []
    for s in grounding.get("groundingSupports") or []:
        for i in dict.fromkeys(s.get("groundingChunkIndices") or []):
            if i < len(passages):
                citations.append({"document": passages[i]["document"], "index": (s.get("segment") or {}).get("startIndex", len(texte))})
    u = reponse.get("usageMetadata") or {}
    return {
        "texte": texte,
        "citations": citations,
        "passages": passages,
        "recherches": 1 if citations else 0,
        "usage": Usage(u.get("promptTokenCount", 0), u.get("cachedContentTokenCount", 0), u.get("candidatesTokenCount", 0)),
    }


def repondre_avec_file_search(base: str, cle: str, modele: str, demande: dict, reglages: dict) -> dict:
    reponse = avec_reprises(
        lambda: gemini_fetch(
            base, cle, f"models/{modele}:generateContent", method="POST",
            headers={"Content-Type": "application/json"},
            json=corps_gemini(demande, reglages),
        ).json()
    )
    return lire_reponse_gemini(reponse)


def avec_citations(texte: str, citations: list[dict]) -> str:
    par_position: dict[int, set[str]] = {}
    for c in citations:
        par_position.setdefault(c["index"], set()).add(c["document"])
    resultat = texte
    for index, documents in sorted(par_position.items(), reverse=True):
        marques = "".join(f"[{d}]" for d in documents)
        resultat = resultat[:index] + marques + resultat[index:]
    return resultat
