# Les documents produits par l'ingestion du chapitre 4, et les chunks du découpage, relus depuis leur fichier JSON Lines
import json
from pathlib import Path

from src.decoupage.chunk import Chunk
from src.ingestion.document import Document
from src.ingestion.metadonnees import Metadonnees


def _lire_jsonl(fichier: str, commande: str) -> list:
    chemin = Path(fichier)
    try:
        contenu = chemin.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise FileNotFoundError(
            f"{fichier} introuvable : lancez d'abord {commande}"
        ) from None
    return [json.loads(ligne) for ligne in contenu.split("\n") if ligne]


def lire_documents(fichier: str = "donnees/documents.jsonl") -> list[Document]:
    return [
        Document(
            id=donnees["id"],
            source=donnees["source"],
            titre=donnees["titre"],
            texte=donnees["texte"],
            metadonnees=Metadonnees.model_validate(donnees["metadonnees"]),
        )
        for donnees in _lire_jsonl(fichier, "python -m src.outils.ingest")
    ]


def lire_chunks(fichier: str = "donnees/chunks.jsonl") -> list[Chunk]:
    return [Chunk(**donnees) for donnees in _lire_jsonl(fichier, "python -m src.outils.decouper")]
