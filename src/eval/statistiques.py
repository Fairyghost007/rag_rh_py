# L'intervalle de confiance d'un taux : mesuré sur peu de cas, un taux peut être loin du vrai. L'intervalle à 95 %
# (méthode de Wilson, adaptée aux petits nombres) donne les valeurs plausibles
from math import sqrt


def wilson(reussites: int, n: int, z: float = 1.96) -> dict[str, float]:
    if n == 0:
        return {"bas": 0, "haut": 1}
    p = reussites / n
    centre = (p + (z * z) / (2 * n)) / (1 + (z * z) / n)
    demi_largeur = (z * sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n))) / (1 + (z * z) / n)
    return {"bas": max(0, centre - demi_largeur), "haut": min(1, centre + demi_largeur)}


# Comparer deux versions sur les mêmes questions (test exact de McNemar) : seules comptent les questions qui changent,
# gagnees (ratée avant, réussie après) et perdues (l'inverse). p est la probabilité d'un écart au moins aussi grand
def mc_nemar(gagnees: int, perdues: int) -> float:
    n = gagnees + perdues
    if n == 0:
        return 1
    queue = 0.0  # la probabilité d'un écart au moins aussi déséquilibré d'un côté
    for i in range(min(gagnees, perdues) + 1):
        queue += combinaisons(n, i) / 2**n
    return min(1, 2 * queue)


def combinaisons(n: int, k: int) -> float:
    resultat = 1.0
    for i in range(1, k + 1):
        resultat = resultat * (n - k + i) / i
    return resultat
