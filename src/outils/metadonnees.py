# Les métadonnées de tout le corpus : ce qu'on sait de chaque document, en plus de son texte
# Lancement : python -m src.outils.metadonnees [POL-TT-01]
import json
import sys

from src.ingestion.chargeurs import charger, lister_fichiers
from src.ingestion.metadonnees import lier_versions

documents = [document for fichier in lister_fichiers() for document in charger(fichier)]
lier_versions(documents)

# 1. Les documents selon trois métadonnées : leur type, qui peut les lire, leur langue
for champ in ("type", "acces", "langue"):
    groupes: dict[str, list] = {}
    for document in documents:
        valeur = getattr(document.metadonnees, champ)
        groupes.setdefault(valeur, []).append(document)
    detail = ", ".join(f"{valeur} {len(liste)}" for valeur, liste in groupes.items())
    print(f"{champ:<7} {detail}")


# 2. Ce qui demandera un traitement particulier
def avec(filtre) -> str:
    return ", ".join(document.id for document in documents if filtre(document))


print(f"\nRéservés aux managers : {avec(lambda d: d.metadonnees.acces == 'manager')}")
print(f"En anglais : {avec(lambda d: d.metadonnees.langue == 'en')}")
print(f"Remplacés par une version plus récente : {avec(lambda d: d.metadonnees.remplace_par)}")

# 3. Les métadonnées d'un document
identifiant = sys.argv[1] if len(sys.argv) > 1 else "POL-TT-01"
exemple = next((document for document in documents if document.id == identifiant), None)
if exemple:
    print(
        f"\n{exemple.id} ({exemple.source})\n"
        + json.dumps(exemple.metadonnees.model_dump(exclude_none=True), ensure_ascii=False, indent=2)
    )
