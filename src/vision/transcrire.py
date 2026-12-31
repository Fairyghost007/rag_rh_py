# Transcrire un document scanné pour l'indexer. Deux façons de chercher dans des images : en extraire le texte, puis
# l'indexer comme le reste ; ou indexer l'image elle-même avec des embeddings visuels. Rhéa prend la première : ses
# passages, sa recherche hybride et ses citations restent les mêmes. L'OCR local recopie le texte ; la transcription
# s'écrit à côté de l'image, avec les métadonnées du document, l'empreinte de l'image et le modèle, et relue: false.
# Une personne la relit et la corrige avant de passer relue à true : l'OCR peut sauter une ligne ou changer un chiffre
import hashlib
import re

import yaml

CONSIGNE_TRANSCRIPTION = """Transcris fidèlement tout le texte de ce document scanné, dans l'ordre de lecture, en Markdown : le titre avec #, puis les paragraphes séparés par une ligne vide.
N'ajoute rien, ne résume rien, ne corrige rien. Un passage illisible : écris [illisible].
Une signature ou un tampon : décris-le entre crochets, [signature : …] ou [tampon : …], avec le nom ou le texte qu'on y lit."""


def empreinte_image(image: bytes) -> str:
    return hashlib.sha256(image).hexdigest()


def fichier_transcription(metadonnees: dict, infos: dict, texte: str) -> str:
    """Le fichier Markdown : un en-tête YAML (métadonnées + provenance de la transcription), le texte."""
    entete = {
        **metadonnees,
        "source_image": infos["image"],
        "empreinte_image": infos["empreinte"],
        "transcrit_par": infos["modele"],
        "transcrit_le": infos["date"],
        "relue": False,
    }
    return f"---\n{yaml.safe_dump(entete, allow_unicode=True, sort_keys=False).strip()}\n---\n\n{texte.strip()}\n"


def empreinte_transcrite(fichier: str) -> str | None:
    m = re.search(r"^empreinte_image: ([0-9a-f]{64})$", fichier, re.MULTILINE)
    return m.group(1) if m else None
