# Mesures de similarité entre deux vecteurs de même dimension
import math


def _verifier_dimensions(a: list[float], b: list[float]) -> None:
    if len(a) != len(b):
        raise ValueError(f"dimensions différentes : {len(a)} et {len(b)}")


# Produit scalaire : somme des produits coordonnée par coordonnée
def produit_scalaire(a: list[float], b: list[float]) -> float:
    _verifier_dimensions(a, b)
    return sum(x * y for x, y in zip(a, b))


# Norme : la longueur du vecteur
def norme(v: list[float]) -> float:
    return math.sqrt(produit_scalaire(v, v))


# Similarité cosinus : le produit scalaire, divisé par les deux longueurs. Entre -1 et 1
def cosinus(a: list[float], b: list[float]) -> float:
    longueurs = norme(a) * norme(b)
    if longueurs == 0:
        raise ValueError("un vecteur nul n'a pas de direction")
    return produit_scalaire(a, b) / longueurs


# Distance euclidienne : la longueur du segment qui relie les deux pointes
def distance(a: list[float], b: list[float]) -> float:
    _verifier_dimensions(a, b)
    return norme([x - y for x, y in zip(a, b)])


# Normaliser : garder la direction, ramener la longueur à 1
def normaliser(v: list[float]) -> list[float]:
    longueur = norme(v)
    if longueur == 0:
        raise ValueError("un vecteur nul n'a pas de direction")
    return [x / longueur for x in v]