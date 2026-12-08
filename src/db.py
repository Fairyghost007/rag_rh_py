# Connexion à PostgreSQL, avec la prise en charge du type vector de pgvector
import psycopg
from pgvector.psycopg import register_vector

from src.config import config


def connecter() -> psycopg.Connection:
    connexion = psycopg.connect(config.DATABASE_URL)
    register_vector(connexion)  # apprend au client à lire et écrire le type vector
    return connexion