# Découpage sémantique : on vectorise chaque phrase, puis on coupe là où le sens change le plus
# d'une phrase à la suivante, sans regarder les titres
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import TYPE_CHECKING

from src.decoupage.mesure import Mesure
from src.decoupage.parents import phrases
from src.decoupage.structure import redecouper
from src.embeddings.similarite import produit_scalaire

if TYPE_CHECKING:
    from src.embeddings.fournisseurs import Embedder


@dataclass
class ResultatSemantique:
    morceaux: list[str]
    phrases: int


def decouper_semantique(
    texte: str,
    vectoriser: Embedder,
    *,
    taille: int,
    mesure: Mesure,
    percentile: int = 90,
) -> ResultatSemantique:
    liste = phrases(texte)
    # 1. Un vecteur par phrase : c'est là que le découpage sémantique coûte, chaque phrase passe par le modèle
    vecteurs = vectoriser([phrase.strip() for phrase in liste], "document") if liste else []
    # 2. La distance entre deux phrases qui se suivent : 1 moins leur similarité (les vecteurs sont normalisés)
    distances = [1 - produit_scalaire(vecteurs[i], vecteur) for i, vecteur in enumerate(vecteurs[1:])]
    # 3. Le seuil : on coupe aux plus grands écarts, au-dessus du 90e percentile (10 % des écarts)
    triees = sorted(distances)
    seuil = triees[((len(triees) - 1) * percentile) // 100] if triees else math.inf
    groupes = [liste[0] if liste else ""]
    for i, distance in enumerate(distances):
        if distance > seuil:
            groupes.append(liste[i + 1])
        else:
            groupes[-1] += liste[i + 1]
    # 4. Un groupe plus grand que la taille voulue est redécoupé, comme dans le découpage structurel
    morceaux = [
        morceau.strip()
        for groupe in groupes
        for morceau in redecouper(groupe.strip(), taille, mesure)
    ]
    return ResultatSemantique(morceaux, len(liste))
