# Mesurer ce que valent les index HNSW et IVFFlat : le rappel (la part des vrais plus proches voisins retrouvés)
# face au temps de réponse. Les chunks de Rhéa sont trop peu nombreux pour qu'un index change quoi que ce soit :
# le banc d'essai compte 100 000 vecteurs fabriqués à partir des vrais (le mélange de deux chunks, plus du bruit),
# rangés dans une table à part, supprimée à la fin.
# Lancement : python -m src.outils.mesurer_index (après indexer), ou --lignes 20000 pour un banc plus petit
import argparse
import random
import time

from src.corpus.faq import charger_faq
from src.db import BasePostgres, connecter
from src.embeddings.fournisseurs import vectoriser
from src.embeddings.similarite import normaliser
from src.stockage.chunks import parametres, vecteur_sql

parser = argparse.ArgumentParser(description="Mesurer le rappel et le temps des index HNSW et IVFFlat.")
parser.add_argument("--lignes", type=int, default=100000)
args = parser.parse_args()
LIGNES = args.lignes
K = 10  # on compare les 10 premiers résultats
mediane = lambda nombres: sorted(nombres)[len(nombres) >> 1]  # noqa: E731

connexion = connecter()
base = BasePostgres(connexion)
try:
    # 1. Le banc d'essai, à partir des vecteurs des vrais chunks
    # psycopg rend un objet pgvector.Vector : on le ramène à une simple liste de nombres
    chunks = [{"embedding": l["embedding"].to_list()} for l in base.query("SELECT embedding FROM chunks")]
    if not chunks:
        raise ValueError("La table chunks est vide : lancez d'abord python -m src.outils.indexer")
    dimension = len(chunks[0]["embedding"])
    hasard = random.Random(42)

    def fabriquer() -> list[float]:
        a = chunks[hasard.randrange(len(chunks))]["embedding"]
        b = chunks[hasard.randrange(len(chunks))]["embedding"]
        poids = hasard.random()
        return normaliser([x + poids * y + (hasard.random() - 0.5) * 0.1 for x, y in zip(a, b)])

    debut = time.perf_counter()
    base.query("DROP TABLE IF EXISTS banc")
    base.query(f"CREATE TABLE banc (id integer PRIMARY KEY, embedding vector({dimension}) NOT NULL)")
    for premier in range(0, LIGNES, 1000):
        lot = [[premier + i, vecteur_sql(fabriquer())] for i in range(min(1000, LIGNES - premier))]
        base.query(
            f"INSERT INTO banc (id, embedding) VALUES {parametres(len(lot), 2)}",
            [valeur for ligne in lot for valeur in ligne],
        )
    lignes_fr = f"{LIGNES:,}".replace(",", " ")
    print(
        f"Banc d'essai : {lignes_fr} vecteurs de {dimension} dimensions, créés en "
        f"{time.perf_counter() - debut:.1f} s"
    )

    # 2. Les questions : celles de la FAQ, vectorisées comme une vraie requête
    questions = vectoriser([entree.question for entree in charger_faq()], "requete")

    # Chaque question, avec son temps de réponse et les identifiants des K résultats
    def chercher_tout() -> list[dict]:
        resultats = []
        for question in questions:
            debut_q = time.perf_counter()
            lignes = base.query(
                f"SELECT id FROM banc ORDER BY embedding <=> %s LIMIT {K}", [vecteur_sql(question)]
            )
            resultats.append({"ids": [ligne["id"] for ligne in lignes], "ms": (time.perf_counter() - debut_q) * 1000})
        return resultats

    # 3. La référence : la recherche exacte, sans index, qui compare la question à chaque ligne
    chercher_tout()  # un premier passage met la table en mémoire
    exacts = chercher_tout()
    print(f"\n{len(questions)} questions, {K} résultats par question")
    print(f"Recherche exacte, sans index : {mediane([r['ms'] for r in exacts]):.1f} ms par question (médiane)")

    # Le rappel : en moyenne, la part des K vrais plus proches voisins que l'index a retrouvés
    def mesurer(reglage: str, valeurs: list[int]) -> None:
        for valeur in valeurs:
            base.query(f"SET {reglage} = {valeur}")
            chercher_tout()
            approches = chercher_tout()
            rappel = sum(
                len(set(r["ids"]) & set(exacts[i]["ids"])) / K for i, r in enumerate(approches)
            ) / len(questions)
            print(
                f"  {reglage} = {str(valeur):<4} rappel {rappel:.3f}   "
                f"{mediane([r['ms'] for r in approches]):.1f} ms"
            )

    def construire(nom: str, sql: str) -> None:
        base.query("DROP INDEX IF EXISTS banc_index")
        debut_c = time.perf_counter()
        base.query(sql)
        taille = base.query("SELECT pg_size_pretty(pg_relation_size('banc_index')) AS taille")[0]["taille"]
        print(f"\n{nom} : construit en {time.perf_counter() - debut_c:.1f} s, {taille}")

    # 4. HNSW : un graphe de voisins. m et ef_construction règlent la construction, ef_search la recherche
    # Le graphe tient en mémoire pendant la construction. Si PostgreSQL construit en parallèle, cette mémoire
    # est partagée entre processus : c'est pourquoi docker-compose.yml donne 1 Go de mémoire partagée au conteneur
    base.query("SET maintenance_work_mem = '1GB'")
    construire("HNSW (m = 16, ef_construction = 64)", "CREATE INDEX banc_index ON banc USING hnsw (embedding vector_cosine_ops)")
    mesurer("hnsw.ef_search", [10, 20, 40, 100, 200])

    # 5. IVFFlat : des groupes de vecteurs voisins. lists fixe le nombre de groupes, probes le nombre de groupes parcourus
    construire(
        "IVFFlat (lists = 100)",
        "CREATE INDEX banc_index ON banc USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)",
    )
    mesurer("ivfflat.probes", [1, 5, 10, 20])

    base.query("DROP TABLE banc")
finally:
    connexion.close()
