# Connexion à PostgreSQL, avec la prise en charge du type vector de pgvector
import psycopg
from psycopg.rows import dict_row
from pgvector.psycopg import register_vector

from src.config import config


def connecter() -> psycopg.Connection:
    connexion = psycopg.connect(config.DATABASE_URL)
    register_vector(connexion)  # apprend au client à lire et écrire le type vector
    # Une recherche filtrée qui passe par l'index HNSW continue de le parcourir tant qu'il lui manque des résultats,
    # dans l'ordre exact des distances, jusqu'à 20 000 lignes lues (pgvector 1.0 et plus).
    connexion.execute("SET hnsw.iterative_scan = strict_order")
    return connexion


class BasePostgres:
    # Adaptateur qui donne à une connexion psycopg la forme attendue par src.stockage :
    # query(sql, parametres) -> liste de lignes sous forme de dictionnaires
    def __init__(self, connexion: psycopg.Connection):
        self.connexion = connexion

    def query(self, sql: str, parametres=()) -> list[dict]:
        with self.connexion.cursor(row_factory=dict_row) as curseur:
            curseur.execute(sql, parametres)
            return curseur.fetchall() if curseur.description is not None else []
