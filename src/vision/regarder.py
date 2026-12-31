# Lire une image avec Tesseract en local : pas de modèle de vision dans le cloud ni de service payant (voir AVANCEMENT.md).
# Tesseract reçoit l'image sur stdin et rend le texte reconnu sur stdout ; la langue française vient du paquet
# tesseract-lang (brew install tesseract tesseract-lang). Le texte est ensuite traité comme du texte : transcription
# Markdown relue avant ingestion, ou extraction JSON d'une note de frais contrôlée par le code.
import os
import subprocess


def langue_ocr() -> str:
    return os.environ.get("OCR_LANGUE", "fra")


def modele_vision() -> str:
    return f"tesseract {langue_ocr()}"  # Trace dans l'en-tête des transcriptions


def lire_image(image: bytes, langue: str | None = None, psm: str = "3") -> str:
    """Renvoie le texte reconnu par Tesseract ; psm 3 : segmentation automatique, meilleur sur les formulaires manuscrits."""
    try:
        resultat = subprocess.run(
            [os.environ.get("TESSERACT_BIN", "tesseract"), "stdin", "stdout", "-l", langue or langue_ocr(), "--psm", psm],
            input=image,
            capture_output=True,
            check=True,
            timeout=120,
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as erreur:
        raise RuntimeError(f"Tesseract a échoué : {erreur}") from erreur
    return resultat.stdout.decode("utf-8", errors="replace").strip()


regarder = lire_image
