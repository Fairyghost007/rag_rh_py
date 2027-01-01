# Indexer les chunks du chapitre 5 dans PostgreSQL, sans refaire ce qui est déjà fait : seuls les chunks nouveaux
# ou modifiés sont vectorisés, et ceux qui ont disparu sont supprimés.
# Lancement : python -m src.outils.indexer (la base doit tourner : docker compose up -d --wait)
#             python -m src.outils.indexer --reconstruire (tout revectoriser, par exemple après un changement de modèle)
#             options : --halfvec (vecteurs en demi-précision), --lot 1 (une requête par ligne)
import argparse
import sys
import time

from src.db import BasePostgres, connecter
from src.decoupage.contexte import texte_a_vectoriser
from src.decoupage.corpus import lire_chunks, lire_documents
from src.embeddings.fournisseurs import nom_du_modele, vectoriser
from src.recherche.droits import proteger_chunks
from src.stockage.chunks import date_de_fin, empreintes, inserer_par_lots, ligne, metadonnees
from src.stockage.incremental import Empreintes, Voulu, mettre_a_jour, planifier, supprimer
from src.stockage.schema import Indexation, ajouter_plein_texte, basculer, creer_index, creer_table, ecrire_indexation, lire_indexation

parser = argparse.ArgumentParser(description="Indexer les chunks dans PostgreSQL.")
parser.add_argument("--lot", type=int, default=100, help="lignes par requête INSERT")
parser.add_argument("--halfvec", action="store_true", help="vecteurs en demi-précision")
parser.add_argument("--reconstruire", action="store_true", help="tout revectoriser dans une nouvelle table")
args = parser.parse_args()


def arreter(*messages: str):
    print(*messages, sep="\n", file=sys.stderr)
    sys.exit(1)


if args.lot < 1:
    arreter(f"--lot attend un nombre entier positif, pas « {args.lot} »")

documents = {document.id: document for document in lire_documents()}
chunks = lire_chunks()
if not chunks:
    arreter("donnees/chunks.jsonl ne contient aucun chunk : relancez python -m src.outils.decouper")


def document_de(id_: str):
    document = documents.get(id_)
    if document is None:
        raise ValueError(f"Document {id_} absent de documents.jsonl : relancez python -m src.outils.decouper")
    return document


connexion = connecter()
base = BasePostgres(connexion)
try:
    # 1. Le modèle : des vecteurs calculés par deux modèles différents ne se comparent pas
    modele = nom_du_modele()
    stockage = "halfvec" if args.halfvec else "vector"
    indexation = lire_indexation(base)
    if indexation and not args.reconstruire:
        if indexation.modele != modele:
            arreter(
                f"La base a été indexée avec {indexation.modele}, le projet est réglé sur {modele}.",
                "Les vecteurs de deux modèles ne se comparent pas : relancez avec --reconstruire pour tout revectoriser.",
            )
        if indexation.stockage != stockage:
            arreter(
                f"La base range ses vecteurs en {indexation.stockage}, cette exécution en {stockage} : "
                "relancez avec les mêmes options, ou ajoutez --reconstruire pour changer de stockage."
            )
    # Première indexation, table chunks effacée, ou reconstruction demandée : tout va dans une nouvelle table,
    # qui remplacera l'ancienne à la fin
    tables = base.query("SELECT to_regclass('chunks')::text AS nom")
    reconstruire = indexation is None or not tables or tables[0]["nom"] is None or args.reconstruire
    table = "chunks_nouveau" if reconstruire else "chunks"

    # 2. Ce que la base doit contenir, et ce qu'elle contient déjà
    voulus = []
    for chunk in chunks:
        document = document_de(chunk.document)
        date_fin = date_de_fin(document, documents)
        e = empreintes(chunk, document, date_fin)
        voulus.append(
            Voulu(chunk.id, e["empreinte"], e["empreinte_meta"], chunk=chunk, document=document, date_fin=date_fin)
        )
    en_base = (
        []
        if reconstruire
        else [Empreintes(**ligne) for ligne in base.query("SELECT id, empreinte, empreinte_meta FROM chunks")]
    )
    plan = planifier(voulus, en_base)
    print(
        f"{len(voulus)} chunks : {len(plan.a_vectoriser)} à vectoriser, {len(plan.a_mettre_a_jour)} à mettre à jour, "
        f"{len(plan.a_supprimer)} à supprimer, {plan.inchanges} inchangés"
    )
    connexion.commit()  # fin de la transaction de lecture, avant les appels au modèle

    # 3. Vectoriser seulement ce qui doit l'être (en reconstruction, tout : le premier vecteur donne la dimension)
    debut = time.perf_counter()
    vecteurs = vectoriser([texte_a_vectoriser(voulu.chunk) for voulu in plan.a_vectoriser], "document")
    if vecteurs:
        print(f"Vectorisation : {len(vecteurs)} chunks en {time.perf_counter() - debut:.1f} s")
    dimension = len(vecteurs[0]) if vecteurs else indexation.dimension

    # 4. Tout écrire dans une transaction : si une étape échoue, rien n'est changé (ROLLBACK)
    debut = time.perf_counter()
    with connexion.transaction():
        if reconstruire:
            creer_table(base, dimension, stockage, table)
        inserer_par_lots(
            base,
            [ligne(voulu.chunk, voulu.document, vecteurs[i], voulu.date_fin) for i, voulu in enumerate(plan.a_vectoriser)],
            args.lot,
            table,
        )
        for voulu in plan.a_mettre_a_jour:
            mettre_a_jour(base, voulu.id, metadonnees(voulu.document, voulu.date_fin), voulu.empreinte_meta, table)
        supprimer(base, plan.a_supprimer, table)
        if reconstruire:
            creer_index(base, stockage, table)  # l'index, une fois la table remplie
            ajouter_plein_texte(base, table)  # la colonne tsv et son index GIN pour la recherche plein texte
            basculer(base)
            ecrire_indexation(base, Indexation(modele, dimension, stockage))
    proteger_chunks(base)  # la sécurité par ligne, reposée sur la table après la transaction
    duree = f"{time.perf_counter() - debut:.1f}".replace(".", ",")
    print(
        f"Base à jour en {duree} s"
        + (f" : table chunks reconstruite avec {modele}, {stockage}({dimension})" if reconstruire else "")
    )
finally:
    connexion.close()
