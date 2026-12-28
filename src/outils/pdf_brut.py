# Ce que contient vraiment une page de PDF : le texte brut, puis les lignes avec leur position et leur taille
# Lancement : python -m src.outils.pdf_brut [corpus/politiques/POL-NF-01.pdf] [2]
# Adaptation : pdfplumber remplace unpdf ; le texte brut vient de extract_text().
import math
import sys

import pdfplumber

from src.ingestion.pdf import lire_pdf

chemin = sys.argv[1] if len(sys.argv) > 1 else "corpus/politiques/POL-NF-01.pdf"
numero = int(sys.argv[2]) if len(sys.argv) > 2 else 1


def arrondi(valeur: float) -> int:
    return math.floor(valeur + 0.5)


# 1. L'extraction la plus simple : tout le texte de la page, dans l'ordre où le PDF le range
with pdfplumber.open(chemin) as pdf:
    page = pdf.pages[numero - 1]
    print(f"--- Texte brut de la page {numero}\n{page.extract_text() or ''}")

# 2. Les lignes reconstruites : ordonnée, taille de police, puis chaque groupe de mots avec son abscisse
pages = lire_pdf(chemin)
print(f"\n--- Lignes de la page {numero} (y, taille, [x] texte)")
for ligne in pages[numero - 1]:
    groupes = "  ".join(f"[{arrondi(m.x)}] {m.texte}" for m in ligne.morceaux)
    print(f"{arrondi(ligne.y):>4}  {ligne.taille:g}".ljust(12) + groupes)
