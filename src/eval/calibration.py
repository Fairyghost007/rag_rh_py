# Calibrer le juge : comparer ses verdicts aux étiquettes de référence, sur les mêmes réponses. Tant que le juge ne
# s'accorde pas assez avec elles, ses scores ne disent rien de fiable sur Rhéa
import json

from pydantic import BaseModel, TypeAdapter


def comparer(paires: list[dict]) -> dict:
    n = len(paires)
    vraiOui = sum(1 for p in paires if p["reference"] and p["juge"])
    vraiNon = sum(1 for p in paires if not p["reference"] and not p["juge"])
    fauxOui = sum(1 for p in paires if not p["reference"] and p["juge"])  # défaut étiqueté laissé passer
    fauxNon = sum(1 for p in paires if p["reference"] and not p["juge"])  # bonne réponse condamnée
    accord = (vraiOui + vraiNon) / n
    # Le kappa de Cohen retire de l'accord celui que donnerait le hasard
    ouiReference = (vraiOui + fauxNon) / n
    ouiJuge = (vraiOui + fauxOui) / n
    hasard = ouiReference * ouiJuge + (1 - ouiReference) * (1 - ouiJuge)
    kappa = None if hasard == 1 else (accord - hasard) / (1 - hasard)
    return {
        "n": n, "vraiOui": vraiOui, "vraiNon": vraiNon, "fauxOui": fauxOui, "fauxNon": fauxNon,
        "accord": accord, "kappa": kappa,
    }


class Etiquette(BaseModel):
    id: str
    empreinte: str
    fidelite: bool
    pertinence: bool
    exactitude: bool | None = None
    note: str | None = None


def lire_etiquettes(fichier: str = "eval/etiquettes.json") -> list[dict]:
    try:
        return [e.model_dump(exclude_none=True) for e in TypeAdapter(list[Etiquette]).validate_python(json.loads(open(fichier, encoding="utf-8").read()))]
    except Exception as erreur:
        raise ValueError(f"{fichier} invalide :\n{erreur}") from None
