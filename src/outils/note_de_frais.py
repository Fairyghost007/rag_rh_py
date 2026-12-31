# Lire une note de frais scannée avec l'OCR local puis un LLM pour remplir les champs, et la contrôler : somme des
# lignes, champs illisibles, plafonds de la politique notes de frais. Une aide à la relecture, pas une validation.
# Lancement : python -m src.outils.note_de_frais corpus/formulaires/NDF-03-K0101-2026-10.jpg [--matricule K0101] [--date 2026-10-17]
import argparse
from pathlib import Path
import re
import time

from src.recherche.passages import aujourdhui
from src.vision.note_de_frais import controler, lire_note
from src.vision.regarder import lire_image

parser = argparse.ArgumentParser(description="Lit et contrôle une note de frais scannée.")
parser.add_argument("image")
parser.add_argument("--matricule")
parser.add_argument("--date", default=aujourdhui())
args = parser.parse_args()
if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date) or (args.matricule and not re.fullmatch(r"K\d{4}", args.matricule)):
    parser.error("Attendu : le chemin d'une image, --date AAAA-MM-JJ, --matricule K0101")

debut = time.perf_counter()
texte_ocr = lire_image(Path(args.image).read_bytes())
note, essais, usage = lire_note(texte_ocr)
montant = lambda n: "illisible" if n is None else f"{n:,.2f} €".replace(",", " ").replace(".", ",")  # noqa: E731
print(f"OCR + lecture ({time.perf_counter() - debut:.1f} s, {essais} essai(s), {usage.entree + usage.sortie} tokens) : "
      f"{note.prenom or '?'} {note.nom or '?'} ({note.matricule or 'matricule illisible'}), {note.objet or 'objet illisible'}")
for l in note.lignes:
    print(f"  {l.date or 'date ?'}  {(l.nature or '?').ljust(10)} {(l.detail or '').ljust(28)} {montant(l.montant)}")
print(f"  Total écrit : {montant(note.total)}")
controles = controler(note, args.date, args.matricule)
print("\nContrôles : rien à signaler." if not controles else "\nContrôles :")
for niveau, texte in controles:
    print(f"  [{niveau}] {texte}")
print("\nÀ relire sur l'image avant de valider : l'OCR et le LLM peuvent se tromper sur un chiffre manuscrit.")
