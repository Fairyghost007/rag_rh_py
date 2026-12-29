# Évaluer les citations d'une réponse : les passages cités suffisent-ils à établir chaque phrase, et chaque citation
# sert-elle à quelque chose ? (le rappel et la précision des citations, définis par le banc d'essai ALCE).
# À ne pas confondre avec generation/citations.py, qui vérifie qu'un extrait cité figure bien dans son passage
from __future__ import annotations

import json
import re
from typing import Callable

from pydantic import BaseModel

CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


# 1. Découper la réponse en phrases, chacune avec les numéros de passage qu'elle cite : « Trois jours [1][2]. »
def decouper_en_phrases(reponse: str) -> list[dict]:
    reponse = re.sub(r"([.!?…])((?:\s*\[\d+(?:\s*,\s*\d+)*\])+)", r"\2\1 ", reponse)
    phrases = []
    for brute in re.split(r"(?<=[.!?…])\s+", reponse):
        texte = re.sub(r"\s*\[\d+(?:\s*,\s*\d+)*\]", "", brute).strip()
        numeros = sorted({int(n) for m in CITATION.finditer(brute) for n in m.group(1).split(",")})
        if texte:
            phrases.append({"texte": texte, "numeros": numeros})
    return phrases


# Le juge de soutien : ces passages, et eux seuls, établissent-ils toute la phrase ?
Soutien = Callable[[str, list[int]], bool]


# 2. Pour chaque phrase qui cite : est-elle appuyée par l'ensemble de ses passages cités ? Puis, pour chaque citation :
# elle est inutile si son passage seul n'établit pas la phrase et que les autres l'établissent sans lui
def evaluer_citations(reponse: str, soutien: Soutien) -> dict:
    verdicts: dict[str, bool] = {}

    def soutient(phrase: str, numeros: list[int]) -> bool:
        if not numeros:
            return False  # aucun passage n'établit rien
        cle = f"{','.join(map(str, sorted(numeros)))}|{phrase}"
        if cle not in verdicts:
            verdicts[cle] = soutien(phrase, numeros)
        return verdicts[cle]

    phrases = []
    for phrase in decouper_en_phrases(reponse):
        if not phrase["numeros"]:
            phrases.append({**phrase, "appuyee": None, "utiles": []})
            continue
        appuyee = soutient(phrase["texte"], phrase["numeros"])
        utiles = []
        for n in phrase["numeros"]:
            if not appuyee:
                utiles.append(False)
            elif len(phrase["numeros"]) == 1:
                utiles.append(True)
            else:
                autres = [m for m in phrase["numeros"] if m != n]
                inutile = not soutient(phrase["texte"], [n]) and soutient(phrase["texte"], autres)
                utiles.append(not inutile)
        phrases.append({**phrase, "appuyee": appuyee, "utiles": utiles})

    citantes = [p for p in phrases if p["appuyee"] is not None]
    citations = [u for p in citantes for u in p["utiles"]]
    return {
        "phrases": phrases,
        # Comme dans ALCE : toutes les phrases comptent, et une phrase qui ne cite rien n'est pas établie
        "rappel": sum(1 for p in phrases if p["appuyee"] is True) / len(phrases) if phrases else None,
        "precision": sum(citations) / len(citations) if citations else None,
        "sansCitation": len(phrases) - len(citantes),
    }


class ResultatCitations(BaseModel):
    id: str
    empreinte: str
    phrases: list[dict]
    rappel: float | None
    precision: float | None
    sansCitation: int
    sourceAttendue: bool | None


class FichierDeCitations(BaseModel):
    date: str
    juge: str
    consignes: str
    reponses: str
    resultats: list[ResultatCitations]


def lire_citations(fichier: str = "eval/citations.json") -> dict:
    try:
        return FichierDeCitations.model_validate_json(open(fichier, encoding="utf-8").read()).model_dump()
    except Exception as erreur:
        raise ValueError(f"{fichier} invalide :\n{erreur}") from None
