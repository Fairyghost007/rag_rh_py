# Transcrire les documents scannés de corpus/scans avec l'OCR local Tesseract : pour chaque image (.jpg, .png), une
# transcription Markdown à côté (même nom, .md), avec les métadonnées du fichier YAML voisin. Une image déjà transcrite
# et inchangée (même empreinte) n'est pas relue par l'OCR. Ensuite : relire chaque transcription, passer relue à true,
# puis relancer l'ingestion.
# Lancement : python -m src.outils.scans [--forcer]
import argparse
import os
from pathlib import Path
import re

from src.ingestion.metadonnees import lire_yaml_voisin
from src.recherche.passages import aujourdhui
from src.vision.regarder import lire_image, modele_vision
from src.vision.transcrire import empreinte_image, empreinte_transcrite, fichier_transcription

parser = argparse.ArgumentParser(description="Transcrit les scans de corpus/scans avec Tesseract.")
parser.add_argument("--forcer", action="store_true")
args = parser.parse_args()
DOSSIER = "corpus/scans"

for nom in sorted(os.listdir(DOSSIER)):
    if os.path.splitext(nom)[1].lower() not in (".jpg", ".jpeg", ".png"):
        continue
    chemin = os.path.join(DOSSIER, nom)
    cible = os.path.splitext(chemin)[0] + ".md"
    image = Path(chemin).read_bytes()
    empreinte = empreinte_image(image)
    existante = Path(cible).read_text(encoding="utf-8") if Path(cible).exists() else None
    if not args.forcer and existante and empreinte_transcrite(existante) == empreinte:
        print(f"{chemin} : déjà transcrite, image inchangée ({cible})")
        continue
    metadonnees = lire_yaml_voisin(chemin)  # avant l'OCR : sans YAML, on s'arrête tout de suite
    import time

    debut = time.perf_counter()
    brut = lire_image(image)
    texte = "\n\n".join([f"# {metadonnees.get('titre', nom)}", re.sub(r"\n{3,}", "\n\n", brut)])
    infos = {"image": chemin, "empreinte": empreinte, "modele": modele_vision(), "date": aujourdhui()}
    Path(cible).write_text(fichier_transcription(metadonnees, infos, texte), encoding="utf-8")
    print(f"{chemin} → {cible} ({time.perf_counter() - debut:.1f} s), À RELIRE avant l'ingestion :\n")
    print("\n".join("  " + l for l in texte.strip().splitlines()))
