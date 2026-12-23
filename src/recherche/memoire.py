# Recherche sémantique exhaustive, en mémoire : la requête est comparée à chacun des passages
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from src.embeddings.similarite import produit_scalaire

if TYPE_CHECKING:
    # Import réservé aux types : il ne s'exécute pas, donc ce module (et ses tests) ne lit pas .env
    from src.embeddings.fournisseurs import Embedder


@dataclass
class Passage:
    id: str
    texte: str


@dataclass
class PassageVectorise(Passage):
    vecteur: list[float]


@dataclass
class Resultat(Passage):
    score: float


# Les k passages les plus proches de la requête, du plus proche au moins proche, au-dessus d'un score minimal.
# Les vecteurs sont normalisés : le produit scalaire est la similarité cosinus
def top_k(requete: list[float], index: list[PassageVectorise], k: int, score_min: float = -1) -> list[Resultat]:
    resultats = [Resultat(p.id, p.texte, produit_scalaire(requete, p.vecteur)) for p in index]
    resultats = [r for r in resultats if r.score >= score_min]
    resultats.sort(key=lambda r: r.score, reverse=True)
    return resultats[:k]


# L'empreinte d'un texte : elle change dès qu'un caractère change
def empreinte(texte: str) -> str:
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()


# Vectorise les passages en s'appuyant sur un cache disque : seuls les textes nouveaux ou modifiés
# partent au modèle. Le cache dépend du modèle : un autre modèle donne d'autres vecteurs, donc un autre fichier
def indexer(passages: list[Passage], vectoriser: Embedder, fichier_cache: str) -> list[PassageVectorise]:
    chemin = Path(fichier_cache)
    cache: dict[str, list[float]] = {}
    try:
        cache = json.loads(chemin.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        pass  # pas encore de cache : tout sera calculé
    manquants = [p for p in passages if empreinte(p.texte) not in cache]
    if manquants:
        vecteurs = vectoriser([p.texte for p in manquants], "document")
        for p, vecteur in zip(manquants, vecteurs):
            cache[empreinte(p.texte)] = vecteur
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(json.dumps(cache), encoding="utf-8")
    return [PassageVectorise(p.id, p.texte, cache[empreinte(p.texte)]) for p in passages]