# Comparer des systèmes sur le jeu d'évaluation : la latence par centiles, et le coût de chaque question à partir
# des tokens et des appels de recherche, aux tarifs notés dans eval/tarifs.json (0 en palier gratuit).
import json
from math import ceil

from pydantic import BaseModel


def centile(valeurs: list[float], p: float) -> float:
    if not valeurs:
        return 0
    triees = sorted(valeurs)
    rang = max(1, ceil((p / 100) * len(triees)))
    return triees[rang - 1]


class ModeleTarif(BaseModel):
    entree: float
    enCache: float
    ecritureCache: float | None = None
    sortie: float


class Tarifs(BaseModel):
    date: str
    source: str
    modeles: dict[str, ModeleTarif]
    fileSearchPour1000: float


def lire_tarifs(fichier: str = "eval/tarifs.json") -> Tarifs:
    return Tarifs.model_validate_json(open(fichier, encoding="utf-8").read())


def cout(usage, recherches: int, modele: str, tarifs: Tarifs) -> dict | None:
    t = tarifs.modeles.get(modele)
    if t is None:
        return None
    entree, en_cache, sortie = usage.entree, usage.en_cache, usage.sortie
    non_relus = entree - en_cache
    base = (
        non_relus * t.entree + en_cache * t.enCache + sortie * t.sortie
    ) / 1_000_000 + (recherches * tarifs.fileSearchPour1000) / 1000
    surcout = ((t.ecritureCache if t.ecritureCache is not None else t.entree) - t.entree) / 1_000_000
    ecrit = getattr(usage, "ecrit_cache", None)
    if ecrit is not None:
        return {"min": base + ecrit * surcout, "max": base + ecrit * surcout}
    return {"min": base, "max": base + non_relus * surcout}
