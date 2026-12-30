# Base PostgreSQL de test isolée dans un schéma temporaire, avec la recherche plein texte (rhea) et des vecteurs 2D
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import uuid

from src.db import BasePostgres, connecter
from src.stockage.chunks import ligne
from src.stockage.schema import ajouter_plein_texte, creer_table
import psycopg


@dataclass
class DocEssai:
    id: str
    acces: str = "tous"
    date_effet: str = "2026-01-01"


@dataclass
class MetaEssai:
    type: str
    acces: str
    langue: str
    site: list[str]
    date_effet: str
    remplace_par: str | None = None


@dataclass
class DocumentEssai:
    id: str
    source: str
    titre: str
    texte: str
    metadonnees: MetaEssai


@dataclass
class ChunkEssai:
    id: str
    document: str
    titres: list[str]
    texte: str
    taille: int
    contexte: str | None = None


def ligne_essai(id_: str, texte: str, vecteur: list[float], acces: str = "tous", date_effet: str = "2026-01-01") -> list:
    doc_id = id_.split("#")[0]
    document = DocumentEssai(
        doc_id, f"{doc_id}.md", doc_id, "",
        MetaEssai("politique", acces, "fr", ["lyon", "nantes"], date_effet),
    )
    chunk = ChunkEssai(id_, doc_id, [id_], texte, len(texte.split()))
    return ligne(chunk, document, vecteur, None)


@contextmanager
def base_soldes():
    """Base PostgreSQL isolée chargée avec corpus/soldes/soldes.sql (salariés et soldes fictifs)."""
    connexion = connecter()
    schema = "essai_" + uuid.uuid4().hex[:10]
    base = BasePostgres(connexion)
    try:
        base.query(f"CREATE SCHEMA {schema}")
        base.query(f"SET search_path TO {schema}, public")
        sql = Path("corpus/soldes/soldes.sql").read_text(encoding="utf-8")
        with connexion.cursor() as curseur:
            curseur.execute(sql)
        connexion.commit()
        from src.rh.donnees import SCHEMA_DEMANDES

        base.query(SCHEMA_DEMANDES)
        yield base
    finally:
        try:
            base.query("SET search_path TO public")
            base.query(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        finally:
            connexion.close()


@contextmanager
def base_plein_texte(lignes: list[list]):
    connexion = connecter()
    schema = "essai_" + uuid.uuid4().hex[:10]
    base = BasePostgres(connexion)
    try:
        base.query(f"CREATE SCHEMA {schema}")
        base.query(f"SET search_path TO {schema}, public")
        creer_table(base, 2)
        from src.stockage.chunks import inserer_par_lots

        inserer_par_lots(base, lignes)
        ajouter_plein_texte(base)
        yield base
    except psycopg.OperationalError:
        raise
    finally:
        try:
            base.query("SET search_path TO public")
            base.query(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        finally:
            connexion.close()
