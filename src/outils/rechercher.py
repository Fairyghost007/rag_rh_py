# Chercher dans PostgreSQL les chunks les plus proches d'une question, avec des filtres sur les métadonnées
# Lancement : python -m src.outils.rechercher ["votre question"] [--k 5] [--site lyon] [--type politique]
#             [--langue fr] [--plan] [--date 2026-01-15] (par défaut aujourd'hui) [--toutes-versions]
#             options de démonstration : --index (passer par l'index HNSW), --sans-iteratif
import argparse
from datetime import date
import re
import sys
import time

from src.db import BasePostgres, connecter
from src.embeddings.fournisseurs import nom_du_modele, vectoriser
from src.recherche.vectorielle import Filtres, chercher, requete
from src.stockage.schema import lire_indexation

parser = argparse.ArgumentParser(description="Recherche vectorielle dans PostgreSQL.")
parser.add_argument("question", nargs="?", default="Combien de jours de télétravail par semaine ?")
parser.add_argument("--k", type=int, default=5)
parser.add_argument("--site", action="append", help="--site lyon --site nantes")
parser.add_argument("--type", dest="types", action="append", help="--type politique --type accord")
parser.add_argument("--langue")
parser.add_argument("--date", default=date.today().isoformat(), help="date AAAA-MM-JJ (par défaut aujourd'hui)")
parser.add_argument("--toutes-versions", action="store_true", help="garder aussi les textes remplacés")
parser.add_argument("--plan", action="store_true", help="afficher le plan d'exécution")
parser.add_argument("--index", action="store_true", help="forcer le passage par l'index HNSW")
parser.add_argument("--sans-iteratif", action="store_true", help="désactiver hnsw.iterative_scan")
args = parser.parse_args()

if args.k < 1:
    sys.exit(f"--k attend un nombre entier positif, pas « {args.k} »")
if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date):
    sys.exit(f"--date attend une date au format AAAA-MM-JJ, pas « {args.date} »")

filtres = Filtres(sites=args.site, types=args.types, langue=args.langue)
if not args.toutes_versions:
    filtres.en_vigueur_le = args.date
apercu = lambda texte: re.sub(r"\n+", " ↵ ", texte)[:70]  # noqa: E731

connexion = connecter()
base = BasePostgres(connexion)
try:
    # Sur quelques centaines de lignes, PostgreSQL estime plus rapide de lire toute la table que de passer par l'index.
    # enable_seqscan = off l'en dissuade s'il a un autre choix : il passe alors par l'index,
    # comme il le ferait de lui-même sur une grande table
    if args.index:
        base.query("SET enable_seqscan = off")
    if args.sans_iteratif:
        base.query("SET hnsw.iterative_scan = off")

    # La question doit être vectorisée par le modèle qui a calculé les vecteurs de la base
    indexation = lire_indexation(base)
    if indexation and indexation.modele != nom_du_modele():
        sys.exit(
            f"La base a été indexée avec {indexation.modele}, le projet est réglé sur {nom_du_modele()} : "
            "relancez python -m src.outils.indexer --reconstruire"
        )

    (vecteur,) = vectoriser([args.question], "requete")
    debut = time.perf_counter()
    resultats = chercher(base, vecteur, args.k, filtres)
    duree = (time.perf_counter() - debut) * 1000
    print(f"« {args.question} »  {filtres}")
    print(f"{len(resultats)} chunks sur {args.k} demandés, en {duree:.1f} ms\n")
    for resultat in resultats:
        print(f"  {resultat['score']:.3f}  {resultat['id']:<16} {apercu(resultat['texte'])}…")

    # EXPLAIN ANALYZE exécute la requête et décrit ce que PostgreSQL a fait : parcours de la table ou de l'index
    if args.plan:
        sql, valeurs = requete(vecteur, args.k, filtres)
        lignes = [
            re.sub(r"'\[[^\]]*\]'::(vector|halfvec)", "$1", str(ligne["QUERY PLAN"]))
            for ligne in base.query(f"EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF) {sql}", valeurs)
        ]
        print("\nPlan d'exécution :\n" + "\n".join(f"  {ligne}" for ligne in lignes))
finally:
    connexion.close()
