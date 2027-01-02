# La barrière de mise en production : deux juges sur les mêmes réponses ; le doute compte comme un échec.
import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

REGLE = "eval/production/barriere.json"
A_RELIRE = "eval/production/a-relire"


class Regle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    echecsPermis: int = Field(ge=0)
    nonJugeesPermises: int = Field(ge=0)
    juges: tuple[str, str]
    attaques: bool

    @field_validator("juges")
    @classmethod
    def verifier_juges(cls, v):
        if any(not re.fullmatch(r"groq:\S+", j) for j in v):
            raise ValueError("un juge s'écrit groq:<modèle>")
        if v[0] == v[1]:
            raise ValueError("les deux juges doivent être différents")
        return v


def lire_juge(juge: str) -> str:
    return juge[len("groq:"):]


def accord_de(resultats: list[dict]) -> dict:
    accord = {"reussies": 0, "echouees": 0, "desaccords": 0, "nonJugees": 0}
    for r in resultats:
        a, b = r["verdict"]["reussie"], (r.get("verdictSecond") or {}).get("reussie")
        if a is None or b is None:
            accord["nonJugees"] += 1
        elif a != b:
            accord["desaccords"] += 1
        elif a:
            accord["reussies"] += 1
        else:
            accord["echouees"] += 1
    return accord


def decider_barriere(regle: Regle, accord: dict, relus: dict | None = None) -> dict:
    relus = relus or {"reussies": 0, "echouees": 0}
    a_trancher = accord["desaccords"] - relus["reussies"] - relus["echouees"]
    if a_trancher < 0 or relus["reussies"] + relus["echouees"] > accord["desaccords"]:
        raise ValueError("La relecture a tranché plus de désaccords qu'il n'y en a")
    surs = accord["echouees"] + relus["echouees"] + accord["nonJugees"]
    echecs = surs + a_trancher
    non_jugees_ok = accord["nonJugees"] <= regle.nonJugeesPermises
    franchie = echecs <= regle.echecsPermis and non_jugees_ok
    relire_utile = not franchie and a_trancher > 0 and surs <= regle.echecsPermis and non_jugees_ok
    return {"franchie": franchie, "echecs": echecs, "aTrancher": a_trancher,
            "relireUtile": relire_utile, "aAccepter": max(0, echecs - regle.echecsPermis)}
