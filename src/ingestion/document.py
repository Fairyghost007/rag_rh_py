# Le modèle commun : quel que soit son format d'origine, chaque source devient un Document
from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass

from src.ingestion.injection import retirer_invisibles
from src.ingestion.metadonnees import Metadonnees


@dataclass
class Document:
    id: str  # l'identifiant cité dans les réponses : POL-NF-01, TK-2026-0038…
    source: str  # d'où il vient : le fichier, et pour un ticket, sa place dans le fichier
    titre: str
    texte: str  # en Markdown
    metadonnees: Metadonnees

    def vers_json(self) -> dict:
        return {
            "id": self.id,
            "source": self.source,
            "titre": self.titre,
            "texte": self.texte,
            "metadonnees": self.metadonnees.model_dump(exclude_none=True),
        }


@dataclass
class Doublon:
    doublon: Document
    original: Document


# Un même texte doit toujours s'écrire avec les mêmes caractères
def normaliser(texte: str) -> str:
    texte = retirer_invisibles(texte)
    texte = unicodedata.normalize("NFC", texte)  # « é » : un seul caractère, jamais « e » suivi d'un accent
    texte = texte.replace("\u00a0", " ").replace("\u202f", " ")  # espaces insécables
    texte = re.sub(r"\r\n?", "\n", texte)  # fins de ligne Windows
    texte = re.sub(r"[ \t]+", " ", texte)  # espaces et tabulations répétés
    texte = re.sub(r" ?\n ?", "\n", texte)
    texte = re.sub(r"\n{3,}", "\n\n", texte)  # lignes vides répétées
    return texte.strip()


# L'empreinte d'un texte : deux documents de même empreinte ont exactement le même texte
def empreinte(texte: str) -> str:
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()


# Garde le premier document de chaque empreinte, et liste les doublons écartés
def dedoublonner(documents: list[Document]) -> tuple[list[Document], list[Doublon]]:
    par_empreinte: dict[str, Document] = {}
    doublons: list[Doublon] = []
    for document in documents:
        cle = empreinte(document.texte)
        original = par_empreinte.get(cle)
        if original:
            doublons.append(Doublon(document, original))
        else:
            par_empreinte[cle] = document
    return list(par_empreinte.values()), doublons
