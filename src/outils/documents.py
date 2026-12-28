# Tout le corpus au format commun : les documents par dossier, les doublons écartés, un document en exemple
# Lancement : python -m src.outils.documents [POL-NF-01]
import json
import sys
from pathlib import Path

from src.ingestion.chargeurs import charger, lister_fichiers
from src.ingestion.document import dedoublonner

documents = [document for fichier in lister_fichiers() for document in charger(fichier)]
uniques, doublons = dedoublonner(documents)


def ligne(a: str, b: int | str, c: int | str) -> str:
    return f"{a:<11} {str(b):>9} {str(c):>11}"


# 1. Les documents, par dossier d'origine
print(ligne("Dossier", "Documents", "Caractères"))
par_dossier: dict[str, list] = {}
for document in uniques:
    par_dossier.setdefault(Path(document.source).parent.name, []).append(document)
for dossier, liste in par_dossier.items():
    print(ligne(dossier, len(liste), sum(len(document.texte) for document in liste)))
print(ligne("Total", len(uniques), sum(len(document.texte) for document in uniques)))

# 2. Les doublons : même empreinte, donc même texte
for doublon in doublons:
    print(f"Doublon écarté : {doublon.doublon.source} (même texte que {doublon.original.source})")
if not doublons:
    print("Aucun doublon")

# 3. Un document au format commun (texte abrégé)
identifiant = sys.argv[1] if len(sys.argv) > 1 else "POL-NF-01"
exemple = next((document for document in uniques if document.id == identifiant), None)
if exemple:
    donnees = exemple.vers_json()
    donnees["texte"] = f"{exemple.texte[:200]}…"
    print(json.dumps(donnees, ensure_ascii=False, indent=2))
