# Diversité et budget du prompt. Les passages les plus proches se ressemblent souvent : la FAQ, le guide et l'article
# de l'avenant disent la même chose. MMR choisit des passages pertinents ET différents ; la fusion des voisins recolle
# deux morceaux d'un même texte
import math
import re

from src.embeddings.similarite import produit_scalaire


# 1. MMR (maximal marginal relevance) : à chaque tour, chaque candidat reçoit lambda × sa pertinence, moins
# (1 − lambda) × sa plus forte similarité avec un passage déjà choisi (sa redondance)
def mmr(candidats: list[dict], k: int, lam: float = 0.7) -> list[dict]:
    n = len(candidats)
    pertinence = [(n - i) / n for i in range(n)]
    redondance = [0.0] * n
    restants = set(range(n))
    choisis: list[int] = []
    while len(choisis) < k and restants:
        meilleur = max(restants, key=lambda i: (lam * pertinence[i] - (1 - lam) * redondance[i], -i))
        restants.remove(meilleur)
        choisis.append(meilleur)
        for i in restants:
            redondance[i] = max(redondance[i], produit_scalaire(candidats[i]["vecteur"], candidats[meilleur]["vecteur"]))
    return [{k_: v for k_, v in candidats[i].items() if k_ != "vecteur"} for i in choisis]


# 2. Fusionner les voisins : deux passages qui se suivent dans le même document ne font plus qu'un, dans l'ordre du
# document. Le passage fusionné garde l'identifiant de ses morceaux (« POL-CA-01#16+17 ») et les titres du premier
def position(id_: str) -> int:
    parties = id_.split("#")
    if len(parties) < 2 or not re.fullmatch(r"\d+", parties[1]):
        return -1
    return int(parties[1])


def fusionner_voisins(passages: list[dict]) -> list[dict]:
    par_id = {p["id"]: p for p in passages}
    traites: set[str] = set()
    resultat: list[dict] = []
    for passage in passages:
        if passage["id"] in traites:
            continue
        pos = position(passage["id"])
        if pos < 0:
            resultat.append(passage)
            continue
        voisin = lambda n: par_id.get(f"{passage['document']}#{n}")  # noqa: E731
        debut = pos
        while voisin(debut - 1):
            debut -= 1
        fin = pos
        while voisin(fin + 1):
            fin += 1
        suite = [voisin(debut + i) for i in range(fin - debut + 1)]
        for p in suite:
            traites.add(p["id"])
        if len(suite) == 1:
            resultat.append(passage)
        else:
            fusion = dict(suite[0])
            fusion["id"] = suite[0]["id"] + "".join(f"+{position(p['id'])}" for p in suite[1:])
            fusion["texte"] = "\n\n".join(p["texte"] for p in suite)
            fusion["score"] = max(p["score"] for p in suite)
            resultat.append(fusion)
    return resultat


# Les identifiants des chunks d'un passage, fusionné ou non : « POL-CA-01#16+17 » donne POL-CA-01#16 et POL-CA-01#17
def ids_du_passage(id_: str) -> list[str]:
    document, sep, positions = id_.partition("#")
    if not sep:
        return [id_]
    return [f"{document}#{p}" for p in positions.split("+")]
