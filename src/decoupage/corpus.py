# Les documents produits par l'ingestion du chapitre 4, relus depuis leur fichier JSON Lines
import json
from pathlib import Path

from src.ingestion.document import Document
from src.ingestion.metadonnees import Metadonnees


def lire_documents(fichier: str = "donnees/documents.jsonl") -> list[Document]:
    chemin = Path(fichier)
    try:
        contenu = chemin.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise FileNotFoundError(
            f"{fichier} introuvable : lancez d'abord python -m src.outils.ingest"
        ) from None
    documents = []
    for ligne in contenu.split("\n"):
        if not ligne:
            continue
        donnees = json.loads(ligne)
        documents.append(
            Document(
                id=donnees["id"],
                source=donnees["source"],
                titre=donnees["titre"],
                texte=donnees["texte"],
                metadonnees=Metadonnees.model_validate(donnees["metadonnees"]),
            )
        )
    return documents
