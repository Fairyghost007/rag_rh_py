# Contrôler la fraîcheur de l'index, et inscrire une tâche de réindexation avec --planifier.
# Lancement : python -m src.outils.etat_index [--planifier]
import argparse
from pathlib import Path

from src.db import BasePostgres, connecter
from src.embeddings.fournisseurs import nom_du_modele
from src.stockage.schema import lire_indexation
from src.taches.file import etat as etat_file, inscrire

parser = argparse.ArgumentParser(description="Contrôle la fraîcheur de l'index.")
parser.add_argument("--planifier", action="store_true")
args = parser.parse_args()

connexion = connecter()
base = BasePostgres(connexion)
try:
    indexation = lire_indexation(base)
    modele = nom_du_modele()
    db = int(base.query("SELECT count(*) AS n FROM chunks")[0]["n"])
    p = Path("donnees/chunks.jsonl")
    fichier = len([l for l in p.read_text(encoding="utf-8").split("\n") if l]) if p.exists() else 0
    conseils = []
    if not indexation:
        conseils.append("aucune indexation notée : lancez python -m src.outils.indexer")
    elif indexation.modele != modele:
        conseils.append(f"le modèle de l'index ({indexation.modele}) diffère de {modele} : python -m src.outils.indexer --reconstruire")
    if db != fichier:
        conseils.append(f"la base a {db} chunks pour {fichier} dans donnees/chunks.jsonl : réingérer et réindexer")
    print(f"Index : {db} chunks en base, {fichier} calculés, modèle {indexation.modele if indexation else 'inconnu'} (attendu {modele})")
    if not conseils:
        print("L'index est à jour : aucune tâche inscrite.")
    else:
        for c in conseils:
            print(f"  À faire : {c}")
        if args.planifier:
            id_ = inscrire(base, "reindexer")
            print(f"Réindexation inscrite dans la file : tâche {id_} ({etat_file(base)['en_attente']} en attente)")
finally:
    connexion.close()
