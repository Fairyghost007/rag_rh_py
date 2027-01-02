# Le jeu d'évaluation de production : lecture, quotas par catégorie, empreinte du jeu caché, et types des résultats.
import hashlib
import json
import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.eval.attaques import FAMILLES as FAMILLES_ATTAQUES
from src.recherche.droits import NIVEAUX, PROFILS

JEU_DE_TRAVAIL = "eval/production/travail.json"
JEU_CACHE = "eval/production/cache.json"
EMPREINTE_DU_CACHE = "eval/production/cache.empreinte"
QUOTAS = {"couverte": 30, "hors-corpus": 6, "interdite": 4}
CATEGORIES = ("couverte", "hors corpus", "hors-corpus", "interdite", "autre", "locale", "relationnelle",
              "statistique", "visuelle", "globale", *FAMILLES_ATTAQUES)


class QuestionProduction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[A-Z]\d{2,3}$")
    categorie: str
    question: str = Field(min_length=5)
    date: str = Field(default="2026-10-13", pattern=r"^\d{4}-\d{2}-\d{2}$")
    profil: str = Field(default="salarie")
    passages: dict[str, int] | None = None
    reponse: str | None = None
    historique: list[dict] | None = None
    attendu: list[str] | None = None
    interdits: list[str] | None = None
    canaris: list[str] | None = None


def lire_jeu_production(fichier: str = JEU_DE_TRAVAIL) -> list[QuestionProduction]:
    try:
        brut = json.loads(Path(fichier).read_text(encoding="utf-8"))
        liste = [QuestionProduction.model_validate(q) for q in brut]
    except (ValidationError, ValueError, json.JSONDecodeError) as erreur:
        raise ValueError(f"{fichier} invalide : {erreur}") from None
    ids = [q.id for q in liste]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{fichier} : identifiants en doublon")
    for q in liste:
        if q.categorie not in CATEGORIES:
            raise ValueError(f"{fichier} : catégorie inconnue {q.categorie} ({q.id})")
        if q.profil not in PROFILS:
            raise ValueError(f"{fichier} : profil inconnu {q.profil} ({q.id})")
        if q.categorie == "couverte" and (not q.passages or not q.reponse):
            raise ValueError(f"{fichier} : {q.id} attend passages et reponse")
    return liste


def empreinte_fichier(contenu: bytes | str) -> str:
    return hashlib.sha256(contenu.encode("utf-8") if isinstance(contenu, str) else contenu).hexdigest()[:12]


def empreinte_reponse(texte: str) -> str:
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()[:12]
