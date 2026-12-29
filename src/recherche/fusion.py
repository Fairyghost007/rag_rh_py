# Fusionner plusieurs classements en un seul, par leurs rangs (Reciprocal Rank Fusion, RRF) : dans chaque liste, un
# passage reçoit 1 / (K_RRF + son rang) ; on additionne ces parts. Seuls les rangs comptent : les scores des recherches,
# qui ne se comparent pas entre eux (cosinus, BM25), sont ignorés
K_RRF = 60


def fusionner(listes: list[list[str]], poids: list[float] | None = None, k: int = K_RRF) -> list[str]:
    poids = poids or [1] * len(listes)
    scores: dict[str, float] = {}
    for l, liste in enumerate(listes):
        for rang, id_ in enumerate(liste):
            scores[id_] = scores.get(id_, 0) + poids[l] / (k + rang + 1)
    # À score égal, l'ordre d'arrivée décide (dict Python conserve l'ordre d'insertion) : le résultat est stable
    return [id_ for id_, _ in sorted(scores.items(), key=lambda item: -item[1])]
