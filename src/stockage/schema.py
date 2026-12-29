# La table des chunks : le texte, d'où il vient, les métadonnées qui serviront de filtres, et le vecteur
from dataclasses import dataclass
from typing import Literal

from src.stockage.base import Base

# vector : 4 octets par dimension. halfvec : 2 octets, avec une précision moindre
Stockage = Literal["vector", "halfvec"]


def creer_table(base: Base, dimension: int, stockage: Stockage = "vector", table: str = "chunks") -> None:
    base.query(
        f"""
        CREATE TABLE IF NOT EXISTS {table} (
          id text PRIMARY KEY,          -- POL-NF-01#4
          document text NOT NULL,       -- POL-NF-01, l'identifiant que Rhéa citera
          titres text[] NOT NULL,       -- le chemin de titres de la section
          texte text NOT NULL,
          taille integer NOT NULL,      -- en tokens
          type text NOT NULL,           -- politique, accord, faq, intranet ou ticket
          acces text NOT NULL,          -- tous, manager ou rh
          langue text NOT NULL,         -- fr ou en
          sites text[] NOT NULL,        -- lyon, nantes
          date_effet date NOT NULL,     -- à partir de quand le document s'applique
          date_fin date,                -- à partir de quand un texte plus récent le remplace (vide : toujours en vigueur)
          empreinte text NOT NULL,      -- empreinte du texte vectorisé
          empreinte_meta text NOT NULL, -- empreinte des métadonnées
          embedding {stockage}({dimension}) NOT NULL
        )"""
    )


# L'index HNSW : un graphe où chaque vecteur est relié à ses voisins proches. La recherche le parcourt
# au lieu de comparer la question à chaque ligne. m et ef_construction gardent ici les valeurs par défaut de pgvector.
# Un index HNSW accepte 2 000 dimensions au plus en vector, 4 000 en halfvec
def creer_index(base: Base, stockage: Stockage = "vector", table: str = "chunks") -> None:
    base.query(
        f"CREATE INDEX IF NOT EXISTS {table}_embedding_idx ON {table} "
        f"USING hnsw (embedding {stockage}_cosine_ops) WITH (m = 16, ef_construction = 64)"
    )


# La recherche plein texte. La configuration rhea : celle du français, où chaque mot accentué passe par
# troisdictionnaires : rhea_vides écarte les mots vides, unaccent retire les accents, french_stem ramène à la racine.
# La colonne tsv : les mots du texte ramenés à leur racine, calculés par PostgreSQL à chaque écriture ; et l'index GIN
def ajouter_plein_texte(base: Base, table: str = "chunks") -> None:
    base.query("CREATE EXTENSION IF NOT EXISTS unaccent")
    if not base.query("SELECT 1 FROM pg_ts_config WHERE cfgname = 'rhea'"):
        base.query("DROP TEXT SEARCH DICTIONARY IF EXISTS rhea_vides")
        base.query("CREATE TEXT SEARCH DICTIONARY rhea_vides (TEMPLATE = simple, STOPWORDS = french, ACCEPT = false)")
        base.query("CREATE TEXT SEARCH CONFIGURATION rhea (COPY = french)")
        base.query(
            "ALTER TEXT SEARCH CONFIGURATION rhea ALTER MAPPING FOR hword, hword_part, word "
            "WITH rhea_vides, unaccent, french_stem"
        )
    base.query(
        f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS tsv tsvector "
        "GENERATED ALWAYS AS (to_tsvector('rhea', texte)) STORED"
    )
    base.query(f"CREATE INDEX IF NOT EXISTS {table}_tsv_idx ON {table} USING gin (tsv)")


# Le modèle qui a calculé les vecteurs de la base, noté dans la table indexation (une seule ligne).
# None si la base n'a pas encore été indexée de cette façon
@dataclass
class Indexation:
    modele: str
    dimension: int
    stockage: Stockage


def lire_indexation(base: Base) -> Indexation | None:
    tables = base.query("SELECT to_regclass('indexation')::text AS nom")
    if not tables or tables[0]["nom"] is None:
        return None  # la table n'existe pas encore
    lignes = base.query("SELECT modele, dimension, stockage FROM indexation")
    return Indexation(**lignes[0]) if lignes else None


def ecrire_indexation(base: Base, indexation: Indexation) -> None:
    base.query(
        "CREATE TABLE IF NOT EXISTS indexation "
        "(modele text NOT NULL, dimension integer NOT NULL, stockage text NOT NULL)"
    )
    base.query("DELETE FROM indexation")
    base.query(
        "INSERT INTO indexation (modele, dimension, stockage) VALUES (%s, %s, %s)",
        [indexation.modele, indexation.dimension, indexation.stockage],
    )


# Remplace la table chunks par chunks_nouveau, reconstruite à côté. À faire dans une transaction :
# une recherche voit l'ancienne table ou la nouvelle, jamais une table à moitié remplie
def basculer(base: Base) -> None:
    base.query("DROP TABLE IF EXISTS chunks")
    base.query("ALTER TABLE chunks_nouveau RENAME TO chunks")
    base.query("ALTER INDEX chunks_nouveau_pkey RENAME TO chunks_pkey")
    base.query("ALTER INDEX chunks_nouveau_embedding_idx RENAME TO chunks_embedding_idx")
    base.query("ALTER INDEX IF EXISTS chunks_nouveau_tsv_idx RENAME TO chunks_tsv_idx")
