# Inventaire de la base documentaire : les formats de chaque dossier, les documents réservés, les données structurées.
# Lancement : python -m src.outils.inventaire_corpus
import json
import re
from collections import Counter
from pathlib import Path

RACINE = Path("corpus")

# 1. Chaque dossier : ses fichiers regroupés par extension, et sa taille
for dossier in sorted(chemin for chemin in RACINE.iterdir() if chemin.is_dir()):
    # Les fichiers cachés, comme .DS_Store sur macOS, ne sont pas comptés
    fichiers = sorted(f for f in dossier.iterdir() if not f.name.startswith("."))
    par_extension = Counter(f.suffix for f in fichiers)
    detail = ", ".join(f"{nombre} {extension}" for extension, nombre in par_extension.items())
    octets = sum(f.stat().st_size for f in fichiers)
    print(f"{dossier.name:<11} {detail:<20} {round(octets / 1024)} Ko")

# 2. Les documents réservés aux managers, repérés par leur métadonnée « acces »
reserves = [
    chemin.relative_to(RACINE).as_posix()
    for chemin in sorted(RACINE.rglob("*.yaml"))
    if re.search(r"^acces: manager$", chemin.read_text(encoding="utf-8"), re.MULTILINE)
]
print(f"\nRéservés aux managers : {', '.join(reserves)}")

# 3. Les données structurées : les tickets RH et la table des salariés
tickets = json.loads((RACINE / "tickets" / "tickets.json").read_text(encoding="utf-8"))
sql = (RACINE / "soldes" / "soldes.sql").read_text(encoding="utf-8")
salaries = re.findall(r"^ {2}\('K\d{4}', '", sql, re.MULTILINE)
print(f"Tickets RH : {len(tickets)}. Salariés fictifs, avec leurs soldes de congés : {len(salaries)}")