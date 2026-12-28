# Affiche le texte extrait d'un fichier du corpus, en Markdown
# Lancement : python -m src.outils.extraire corpus/intranet/qui-contacter.html
import os
from pathlib import Path
import sys

from src.ingestion.html import html_vers_markdown
from src.ingestion.markdown import separer_entete
from src.ingestion.pdf import pdf_vers_markdown


# Chaque format a son extracteur ; tous rendent du Markdown
def extraire(chemin: str) -> str:
    extension = os.path.splitext(chemin)[1]
    if extension == ".html":
        return html_vers_markdown(Path(chemin).read_text(encoding="utf-8"))
    if extension == ".md":
        return separer_entete(Path(chemin).read_text(encoding="utf-8"))[1]
    if extension == ".pdf":
        return pdf_vers_markdown(chemin)
    raise ValueError(f"{chemin} : format non pris en charge")


chemin = sys.argv[1] if len(sys.argv) > 1 else "corpus/intranet/qui-contacter.html"
try:
    taille = Path(chemin).stat().st_size
    texte = extraire(chemin)
    print(texte)
    print(f"\nFichier de {taille} octets, {len(texte)} caractères extraits")
except Exception as erreur:
    print(erreur, file=sys.stderr)
    sys.exit(1)
