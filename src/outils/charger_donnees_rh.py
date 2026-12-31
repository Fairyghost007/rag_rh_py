# Charger les données RH dans la base : les salariés fictifs de Kalyo et leurs soldes (corpus/soldes/soldes.sql), puis
# la table des demandes que Rhéa ouvre dans l'espace RH.
# Lancement : python -m src.outils.charger_donnees_rh [--reconstruire]
import argparse
from pathlib import Path

from src.db import BasePostgres, connecter
from src.rh.donnees import SCHEMA_DEMANDES
from src.sql.acces import preparer_acces

parser = argparse.ArgumentParser(description="Charge les salariés et leurs soldes dans la base.")
parser.add_argument("--reconstruire", action="store_true")
args = parser.parse_args()

connexion = connecter()
base = BasePostgres(connexion)
try:
    if args.reconstruire:
        base.query("DROP TABLE IF EXISTS demandes_rh, soldes, salaries CASCADE")
    existe = base.query("SELECT to_regclass('salaries') IS NOT NULL AS existe")[0]["existe"]
    if existe:
        print("Les salariés sont déjà chargés (relancez avec --reconstruire pour tout recharger).")
    else:
        sql = Path("corpus/soldes/soldes.sql").read_text(encoding="utf-8")
        with connexion.cursor() as curseur:
            curseur.execute(sql)
        connexion.commit()
    base.query(SCHEMA_DEMANDES)
    preparer_acces(base)
    print("Accès en lecture du text-to-SQL prêt : rôle rhea_lecture, sécurité par ligne, vue soldes_visibles")
    compte = base.query(
        "SELECT (SELECT count(*) FROM salaries) AS salaries, (SELECT count(*) FROM soldes) AS soldes, "
        "(SELECT count(*) FROM demandes_rh) AS demandes"
    )[0]
    print(f"Salariés : {compte['salaries']} ; soldes : {compte['soldes']} ; demandes ouvertes par Rhéa : {compte['demandes']}")
finally:
    connexion.close()
