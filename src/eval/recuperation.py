# Les métriques de récupération : les passages trouvés par la recherche, dans leur ordre, comparés aux passages
# attendus du jeu d'évaluation. Un passage est pertinent s'il a une note (1 ou 2) ; le nDCG tient compte de la note,
# et le succès@k ne compte que les passages qui répondent (note 2)
from math import log2

from pydantic import BaseModel, ConfigDict, Field

Notes = dict[str, int]


# Succès@k : 1 si au moins un passage qui répond (noté 2) est dans les k premiers résultats, 0 sinon
def succes(trouves: list[str], notes: Notes, k: int) -> int:
    return 1 if any(notes.get(id_) == 2 for id_ in trouves[:k]) else 0


# Rappel@k : la part des passages pertinents que la recherche a trouvés dans ses k premiers résultats
def rappel(trouves: list[str], notes: Notes, k: int) -> float:
    premiers = set(trouves[:k])
    return sum(1 for id_ in notes if id_ in premiers) / len(notes)


# Précision@k : la part des k premiers résultats qui sont pertinents (les places vides comptent inutiles)
def precision(trouves: list[str], notes: Notes, k: int) -> float:
    return sum(1 for id_ in trouves[:k] if id_ in notes) / k


# Rang réciproque : 1 si le premier résultat est pertinent, 1/2 si c'est le deuxième… ; 0 si aucun ne l'est
def rang_reciproque(trouves: list[str], notes: Notes, k: int) -> float:
    for rang, id_ in enumerate(trouves[:k], start=1):
        if id_ in notes:
            return 1 / rang
    return 0


# nDCG@k (normalized discounted cumulative gain) : chaque passage trouvé rapporte sa note, atténuée par son rang
def ndcg(trouves: list[str], notes: Notes, k: int) -> float:
    def dcg(gains: list[int]) -> float:
        return sum(gain / log2(i + 2) for i, gain in enumerate(gains[:k]))

    ideal = dcg(sorted(notes.values(), reverse=True))
    return dcg([notes.get(id_, 0) for id_ in trouves]) / ideal


def mesurer_recuperation(trouves: list[str], notes: Notes, k: int) -> dict:
    return {
        "succes": succes(trouves, notes, k),
        "rappel": rappel(trouves, notes, k),
        "precision": precision(trouves, notes, k),
        "rangReciproque": rang_reciproque(trouves, notes, k),
        "ndcg": ndcg(trouves, notes, k),
    }


# La moyenne de chaque métrique sur un ensemble de questions ; celle du rang réciproque est le MRR
def moyennes(mesures: list[dict]) -> dict:
    return {cle: sum(m[cle] for m in mesures) / len(mesures) for cle in mesures[0]}


# Les minimums de l'intégration continue (eval/minimums.json) : strict refuse une clé inconnue (« mrr »…)
class Minimums(BaseModel):
    model_config = ConfigDict(extra="forbid")

    succes: float | None = Field(default=None, ge=0, le=1)
    rappel: float | None = Field(default=None, ge=0, le=1)
    precision: float | None = Field(default=None, ge=0, le=1)
    rangReciproque: float | None = Field(default=None, ge=0, le=1)
    ndcg: float | None = Field(default=None, ge=0, le=1)


def sous_le_minimum(moy: dict, minimums: Minimums) -> list[dict]:
    return [
        {"cle": cle, "valeur": moy[cle], "minimum": minimum}
        for cle, minimum in minimums.model_dump().items()
        if minimum is not None and not (moy[cle] >= minimum)
    ]
