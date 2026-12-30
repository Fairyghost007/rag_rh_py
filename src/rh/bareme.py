# Le barème kilométrique de Kalyo : celui de la politique notes de frais (POL-NF-01, article 9). Un calcul ne se
# confie pas au LLM : le code applique la tranche, toujours de la même façon
from math import inf

# indemnité = d × taux + fixe, pour d ≤ jusqua
BAREME = {
    3: [(5000, 0.529, 0), (20000, 0.316, 1065), (inf, 0.37, 0)],
    4: [(5000, 0.606, 0), (20000, 0.34, 1330), (inf, 0.407, 0)],
    5: [(5000, 0.636, 0), (20000, 0.357, 1395), (inf, 0.427, 0)],
    6: [(5000, 0.665, 0), (20000, 0.374, 1457), (inf, 0.447, 0)],
    7: [(5000, 0.697, 0), (20000, 0.394, 1515), (inf, 0.47, 0)],
}


def ligne(cv: int) -> list[tuple]:
    return BAREME[min(7, max(3, cv))]


def annuel(d: float, cv: int) -> float:
    tranche = next(t for t in ligne(cv) if d <= t[0])
    return d * tranche[1] + tranche[2]


# Un trajet de km kilomètres, après dejaParcourus kilomètres professionnels cette année
def indemnite(km: float, cv: int, deja_parcourus: float = 0) -> float:
    return round(annuel(deja_parcourus + km, cv) - annuel(deja_parcourus, cv) + 1e-9, 2)


def detail(km: float, cv: int, deja_parcourus: float = 0) -> str:
    avant = next(t for t in ligne(cv) if deja_parcourus <= t[0])
    apres = next(t for t in ligne(cv) if deja_parcourus + km <= t[0])
    fr = lambda n: f"{n:,.3f}".replace(",", "X").replace(".", ",").replace("X", " ").rstrip("0").rstrip(",")  # noqa: E731
    if deja_parcourus == 0 and avant == apres:
        return f"{fr(km)} × {fr(avant[1])}"
    return f"barème annuel à {fr(deja_parcourus + km)} km, moins le barème annuel à {fr(deja_parcourus)} km"
