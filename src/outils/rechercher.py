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
from src.llm import creer_llm
from src.recherche.droits import NIVEAUX, profil_de_session
from src.recherche.filtres_extraits import extraire_filtres
from src.recherche.hybride import chercher_hybride
from src.recherche.plein_texte import chercher_plein_texte, requete_plein_texte
from src.recherche.reglages import MODES, reglages_par_defaut
from src.recherche.vectorielle import Filtres, chercher, requete
from src.recherche.vocabulaire import enrichir
from src.stockage.schema import lire_indexation

parser = argparse.ArgumentParser(description="Recherche vectorielle dans PostgreSQL.")
parser.add_argument("question", nargs="?", default="Combien de jours de télétravail par semaine ?")
parser.add_argument("--k", type=int, default=5)
parser.add_argument("--site", action="append", help="--site lyon --site nantes")
parser.add_argument("--type", dest="types", action="append", help="--type politique --type accord")
parser.add_argument("--langue")
parser.add_argument("--matricule", help="le profil vient de l'annuaire, jamais de la question")
parser.add_argument("--date", default=date.today().isoformat(), help="date AAAA-MM-JJ (par défaut aujourd'hui)")
parser.add_argument("--toutes-versions", action="store_true", help="garder aussi les textes remplacés")
parser.add_argument("--plan", action="store_true", help="afficher le plan d'exécution")
parser.add_argument("--index", action="store_true", help="forcer le passage par l'index HNSW")
parser.add_argument("--sans-iteratif", action="store_true", help="désactiver hnsw.iterative_scan")
parser.add_argument("--mode", choices=MODES, default="vectorielle")
parser.add_argument("--vocabulaire", action="store_true")
parser.add_argument("--filtres-extraits", dest="filtresExtraits", action="store_true")
args = parser.parse_args()

if args.k < 1:
    sys.exit(f"--k attend un nombre entier positif, pas « {args.k} »")
if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date):
    sys.exit(f"--date attend une date au format AAAA-MM-JJ, pas « {args.date} »")
if args.mode == "hybride" and args.plan:
    sys.exit("--plan montre une seule requête SQL : la recherche hybride en lance deux")

connexion = connecter()
base = BasePostgres(connexion)
profil = profil_de_session(base, args.matricule)
filtres = Filtres(acces=NIVEAUX[profil], sites=args.site, types=args.types, langue=args.langue)
if not args.toutes_versions:
    filtres.en_vigueur_le = args.date
if args.filtresExtraits:
    extraits = extraire_filtres(args.question, args.date, creer_llm())
    print(f"Filtres extraits par le LLM : {extraits}")
    if extraits.get("enVigueurLe"):
        filtres.en_vigueur_le = extraits["enVigueurLe"]
    if extraits.get("types"):
        filtres.types = extraits["types"]
mots_cles = enrichir(args.question) if args.vocabulaire and args.mode != "vectorielle" else args.question
if mots_cles != args.question:
    print(f"Mots-clés du plein texte : {mots_cles}")
plein_texte = args.mode == "plein-texte"
apercu = lambda texte: re.sub(r"\n+", " ↵ ", texte)[:70]  # noqa: E731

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
    if not plein_texte and indexation and indexation.modele != nom_du_modele():
        sys.exit(
            f"La base a été indexée avec {indexation.modele}, le projet est réglé sur {nom_du_modele()} : "
            "relancez python -m src.outils.indexer --reconstruire"
        )

    vecteur = [] if plein_texte else vectoriser([args.question], "requete")[0]
    debut = time.perf_counter()
    reglages = reglages_par_defaut()
    resultats = (
        chercher_plein_texte(base, mots_cles, args.k, filtres)
        if plein_texte
        else chercher_hybride(base, mots_cles, vecteur, args.k, filtres, candidats=reglages["candidats"], poids=tuple(reglages["poids"]))
        if args.mode == "hybride"
        else chercher(base, vecteur, args.k, filtres)
    )
    duree = (time.perf_counter() - debut) * 1000
    print(f"« {args.question} »  {args.mode}  profil {profil} {filtres}")
    print(f"{len(resultats)} chunks sur {args.k} demandés, en {duree:.1f} ms\n")
    for resultat in resultats:
        print(f"  {resultat['score']:.3f}  {resultat['id']:<16} {apercu(resultat['texte'])}…")

    # EXPLAIN ANALYZE exécute la requête et décrit ce que PostgreSQL a fait : parcours de la table ou de l'index
    if args.plan:
        sql, valeurs = requete_plein_texte(mots_cles, args.k, filtres) if plein_texte else requete(vecteur, args.k, filtres)
        lignes = [
            re.sub(r"'\[[^\]]*\]'::(vector|halfvec)", "$1", str(ligne["QUERY PLAN"]))
            for ligne in base.query(f"EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF) {sql}", valeurs)
        ]
        print("\nPlan d'exécution :\n" + "\n".join(f"  {ligne}" for ligne in lignes))
finally:
    connexion.close()
