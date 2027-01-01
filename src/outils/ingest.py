# Ingestion de tout le corpus : chargement, métadonnées, dédoublonnage, puis écriture de donnees/documents.jsonl
# Lancement : python -m src.outils.ingest
import sys
import time

from src.ingestion.pipeline import ingerer

debut = time.perf_counter()
bilan = ingerer()
duree = f"{time.perf_counter() - debut:.1f}".replace(".", ",")


# Les identifiants concernés, quand ils sont peu nombreux
def detail(ids: list[str]) -> str:
    return f" ({', '.join(ids)})" if 0 < len(ids) <= 5 else ""


documents, nouveaux, modifies, supprimes = bilan.documents, bilan.nouveaux, bilan.modifies, bilan.supprimes
inchanges = len(documents) - len(nouveaux) - len(modifies)
print(f"{len(documents)} documents écrits dans donnees/documents.jsonl en {duree} s")
print(
    f"  nouveaux : {len(nouveaux)}{detail(nouveaux)}, modifiés : {len(modifies)}{detail(modifies)}, "
    f"supprimés : {len(supprimes)}{detail(supprimes)}, inchangés : {inchanges}"
)
for source in bilan.doublons:
    print(f"  Doublon écarté : {source}")
for q in bilan.quarantaine:
    print(f" En quarantaine : {q['id']} ({', '.join(q['regles'])})")
for id_ in bilan.effaces:
    print(f" Effacé : {id_}, écarté par le registre des effacements")
for s in bilan.secrets:
    print(f" Secret caviardé : {s['id']} ({', '.join(s['regles'])}), à révoquer auprès de son service")

# Une erreur n'arrête pas l'ingestion, mais elle se voit : message, journal et code de sortie
for erreur in bilan.erreurs:
    print(f"  Erreur : {erreur.message}", file=sys.stderr)
if bilan.erreurs:
    print(f"Fichiers en erreur : {len(bilan.erreurs)}, voir donnees/ingestion.log", file=sys.stderr)
    sys.exit(1)
