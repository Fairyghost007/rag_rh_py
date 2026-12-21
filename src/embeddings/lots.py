# Appeler une API d'embeddings sur beaucoup de textes : par lots, et avec des reprises après une erreur passagère
import sys
import time
from typing import Callable, TypeVar

T = TypeVar("T")
R = TypeVar("R")


# Découpe la liste en lots de taille fixe et les traite l'un après l'autre, dans l'ordre
def par_lots(elements: list[T], taille: int, traiter: Callable[[list[T]], list[R]]) -> list[R]:
    resultats: list[R] = []
    for debut in range(0, len(elements), taille):
        resultats.extend(traiter(elements[debut : debut + taille]))
    return resultats


# Une erreur passagère vaut un nouvel essai : limite de débit (429), panne du serveur (5xx),
# ou pas de statut HTTP du tout, ce qui signale le plus souvent une coupure réseau
def passagere(erreur: Exception) -> bool:
    statut = getattr(erreur, "status", None)
    return statut is None or statut == 429 or statut >= 500


# Relance l'appel après une erreur passagère, en doublant l'attente à chaque fois : 1 s, 2 s, 4 s
def avec_reprises(appel: Callable[[], R], essais: int = 4, attente_ms: float = 1000) -> R:
    essai = 1
    while True:
        try:
            return appel()
        except Exception as erreur:
            if essai == essais or not passagere(erreur):
                raise
            attente = attente_ms * 2 ** (essai - 1)
            print(f"Essai {essai} échoué ({erreur}), nouvel essai dans {attente:g} ms", file=sys.stderr)
            time.sleep(attente / 1000)
            essai += 1