# Mesurer la taille d'un texte : en caractères, ou en tokens, comme les compte le modèle d'embedding
from dataclasses import dataclass
import math
from typing import Callable

Mesure = Callable[[str], int]

en_caracteres: Mesure = len


# Jina est une API distante sans tokenizer public : on estime, environ 4 caractères par token (même règle qu'en TS)
def tokens_estimes(texte: str) -> int:
    return math.ceil(len(texte) / 4)


@dataclass(frozen=True)
class ModeleMesure:
    mesure: Mesure
    limite: float
    estimee: bool


# La mesure du modèle d'embedding configuré, et le nombre maximal de tokens qu'il lit.
# Aucun modèle local n'est chargé : la mesure reste une estimation, et aucune limite n'est connue.
def mesure_du_modele(_reglages=None) -> ModeleMesure:
    return ModeleMesure(mesure=tokens_estimes, limite=math.inf, estimee=True)
