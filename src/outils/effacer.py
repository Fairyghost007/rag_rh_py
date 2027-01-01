# Effacer un document de Rhéa : l'inscrire au registre des effacements, le retirer des fichiers dérivés et de la base,
# puis dire où il en reste des copies que cette commande n'atteint pas.
# Lancement : python -m src.outils.effacer TK-2026-0066 [--motif "demande d'effacement"] [--date 2026-10-13]
import argparse
from pathlib import Path
import re

from src.agent.fichiers import DOSSIER_TEXTES
from src.db import BasePostgres, connecter
from src.recherche.passages import aujourdhui
from src.rgpd.effacements import effacer_de_la_base, inscrire, retirer_du_jsonl

parser = argparse.ArgumentParser(description="Efface un document de toutes ses copies locales.")
parser.add_argument("id")
parser.add_argument("--motif", default="demande d'effacement (article 17 du RGPD)")
parser.add_argument("--date", default=aujourdhui())
args = parser.parse_args()
if not re.fullmatch(r"[A-Z0-9-]+", args.id) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date):
    parser.error("Attendu : un identifiant (TK-2026-0066), --date AAAA-MM-JJ")

# 1. Le registre d'abord : si la suite échoue, la prochaine ingestion écartera quand même le document
nouveau = inscrire({"id": args.id, "date": args.date, "motif": args.motif})
print(f"Registre : {args.id} {'inscrit' if nouveau else 'déjà inscrit'} dans effacements.json")

# 2. Les fichiers dérivés
lignes = [l for l in Path("donnees/documents.jsonl").read_text(encoding="utf-8").split("\n") if l] if Path("donnees/documents.jsonl").exists() else []
import json
acces = next((json.loads(l)["metadonnees"].get("acces") for l in lignes if json.loads(l)["id"] == args.id), None)
documents = retirer_du_jsonl("donnees/documents.jsonl", args.id)
chunks = retirer_du_jsonl("donnees/chunks.jsonl", args.id)
export = Path(DOSSIER_TEXTES) / f"{args.id}.md"
exporte = export.exists()
if exporte:
    export.unlink()
print(f"Fichiers : {documents} document et {chunks} chunk(s) retirés de donnees/ ; export Markdown {'supprimé' if exporte else 'absent'}")

# 3. La base : les chunks, puis VACUUM FULL (réécrit la table sans l'ancienne version) et ANALYZE
connexion = connecter()
base = BasePostgres(connexion)
try:
    supprimes = effacer_de_la_base(base, args.id)
    connexion.commit()  # VACUUM FULL ne peut pas tourner dans une transaction ouverte
    connexion.autocommit = True
    connexion.execute("VACUUM (FULL, ANALYZE) chunks")
    print(f"Base : {len(supprimes)} chunk(s) supprimé(s)" + (f" ({', '.join(supprimes)})" if supprimes else "") + ", puis VACUUM FULL et ANALYZE")
finally:
    connexion.close()
if nouveau and documents + chunks + len(supprimes) == 0:
    print(f"Aucune copie de {args.id} trouvée : vérifiez l'identifiant ; s'il est faux, retirez sa ligne de effacements.json")

# 4. Les copies hors de portée de cette commande
def mentions(dossier):
    trouves = []
    for p in sorted(Path(dossier).glob("*")) if Path(dossier).exists() else []:
        if p.is_file():
            n = p.read_text(encoding="utf-8", errors="replace").count(args.id)
            if n > 0:
                trouves.append(f"{p.name} ({n})")
    return trouves

journal, traces = mentions("journal"), mentions("eval/traces")
store = Path("donnees/store-gemini.json").exists()
pour_le_store = (
    "npm run store:creer après store:supprimer (le store ne contient que les documents ouverts à tous)"
    if acces == "tous" and store
    else "aucun store Gemini créé" if acces == "tous"
    else "rien à faire, le store ne reçoit que les documents ouverts à tous" if acces
    else "accès inconnu (le document n'est plus dans donnees/documents.jsonl)"
)
print("\nÀ effacer ailleurs :")
print(" la source : l'outil d'origine (ici, corpus/tickets/tickets.json) ; relancez cette commande après l'avoir purgée")
print(f" le journal de l'agent : {', '.join(journal) if journal else 'aucune mention'}")
print(f" les traces d'évaluation : {', '.join(traces) if traces else 'aucune mention'}")
print(f" le store Gemini : {pour_le_store}")
print(" les sauvegardes de la base : le document y reste jusqu'à leur rotation")
