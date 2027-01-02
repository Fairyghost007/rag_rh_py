# Synchroniser ou suivre le dossier Drive de Kalyo dans le miroir corpus/drive/.
# Lancement : python -m src.outils.drive synchroniser|suivre|etat [--reindexer] [--relire]
import argparse
import json
import os
from pathlib import Path

from src.db import BasePostgres, connecter
from src.sources.drive.api import ClientDrive
from src.sources.drive.synchroniser import lire_etat, suivre_changements, synchroniser_tout
from src.taches.file import inscrire

parser = argparse.ArgumentParser(description="Synchronise le dossier Drive de Kalyo.")
parser.add_argument("commande", choices=["synchroniser", "suivre", "etat"])
parser.add_argument("--reindexer", action="store_true")
parser.add_argument("--relire", action="store_true")
args = parser.parse_args()

dossier = os.environ.get("DRIVE_DOSSIER", "kalyo-rh")
annuaire = json.loads(Path("config/drive.json").read_text(encoding="utf-8"))
client = ClientDrive()
connexion = connecter()
base = BasePostgres(connexion)
try:
    if args.commande == "etat":
        etat = lire_etat()
        if not etat:
            print("Aucune synchronisation Drive enregistrée.")
        else:
            print(f"Drive « {etat['dossier']} » : {len(etat['fichiers'])} fichiers suivis, {len(etat['ecartes'])} écartés, repère {etat['jeton']}")
            for id_, raison in etat["ecartes"].items():
                print(f"  Écarté {id_} : {raison}")
            if etat["dernier"]:
                d = etat["dernier"]
                print(f"  Dernier passage ({d['type']}, {d['date']}) : +{d['ajoutes']}, ~{d['modifies']}, -{d['retires']}, {d['ecartes']} écarté(s)")
    else:
        bilan = synchroniser_tout(client, annuaire, dossier, args.relire) if args.commande == "synchroniser" else suivre_changements(client, annuaire, dossier)
        print(f"Drive {args.commande} : {len(bilan['ajoutes'])} ajouté(s), {len(bilan['modifies'])} modifié(s), "
              f"{len(bilan['retires'])} retiré(s), {len(bilan['ecartes'])} écarté(s), repère {bilan['jeton']}")
        for e in bilan["ecartes"]:
            print(f"  Écarté : {e}")
        if args.reindexer and (bilan["ajoutes"] or bilan["modifies"] or bilan["retires"]):
            print(f"Tâche #{inscrire(base, 'reindexer')} inscrite pour le travailleur")
finally:
    connexion.close()
