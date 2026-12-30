# Écrire le texte extrait de chaque document dans un fichier Markdown, donnees/textes/<id>.md : le corpus tel qu'un
# agent de code le verrait, des fichiers à lister, parcourir et lire. Lancement : python -m src.outils.exporter_textes
import json
import shutil
from pathlib import Path

DOSSIER_TEXTES = Path("donnees/textes")

lignes = [l for l in Path("donnees/documents.jsonl").read_text(encoding="utf-8").split("\n") if l]
documents = [json.loads(l) for l in lignes]
ouverts = [d for d in documents if d["metadonnees"]["acces"] == "tous"]
shutil.rmtree(DOSSIER_TEXTES, ignore_errors=True)
DOSSIER_TEXTES.mkdir(parents=True, exist_ok=True)
for d in ouverts:
    m = d["metadonnees"]
    periode = f" · en vigueur depuis le {m['date_effet']}" if m.get("date_effet") else ""
    versions = (f" · remplace {m['remplace']}" if m.get("remplace") else "") + (
        f" · REMPLACÉ PAR {m['remplace_par']}" if m.get("remplace_par") else ""
    )
    entete = f"<!-- {d['id']} · {m['type']}{periode}{versions} -->"
    (DOSSIER_TEXTES / f"{d['id']}.md").write_text(f"{entete}\n{d['texte'].strip()}\n", encoding="utf-8")
print(f"{len(ouverts)} fichiers écrits dans {DOSSIER_TEXTES} ({len(documents) - len(ouverts)} documents réservés écartés)")
