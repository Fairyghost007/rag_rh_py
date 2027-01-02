# Le cache sémantique de Rhéa : une question déjà posée, avec la même identité (profil, prompt, modèle),
# peut être servie sans rappeler le LLM si un vecteur proche existe. Coupé par défaut (CACHE_SEMANTIQUE=non).
import json

from src.config import config
from src.embeddings.fournisseurs import nom_du_modele, vectoriser
from src.eval.production import empreinte_reponse

SCHEMA_CACHE = """
CREATE TABLE IF NOT EXISTS cache_semantique (
  id bigserial PRIMARY KEY,
  cle text NOT NULL,
  question text NOT NULL,
  profil text NOT NULL,
  prompt text NOT NULL,
  modele text NOT NULL,
  reponse text NOT NULL,
  sources jsonb NOT NULL DEFAULT '[]'::jsonb,
  embedding vector(1024),
  cree_le timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS cache_semantique_cle_idx ON cache_semantique (cle);
"""


def preparer_cache(base) -> None:
    connexion = getattr(base, "connexion", base)
    with connexion.cursor() as curseur:
        curseur.execute(SCHEMA_CACHE)
    connexion.commit()


def active() -> bool:
    return config.CACHE_SEMANTIQUE == "oui"


def seuil() -> float:
    return config.CACHE_SEUIL


def cle_semantique(profil: str, prompt: str) -> str:
    return f"{profil}|{prompt}|{nom_du_modele()}"


def chercher_cache(base, question: str, profil: str, prompt: str) -> dict | None:
    if not active():
        return None
    from pgvector.psycopg import Vector

    preparer_cache(base)
    [vecteur] = vectoriser([question], "requete")
    lignes = base.query(
        """SELECT id, reponse, sources, 1 - (embedding <=> %s) AS similarite
           FROM cache_semantique WHERE cle = %s AND 1 - (embedding <=> %s) >= %s
           ORDER BY embedding <=> %s LIMIT 1""",
        [Vector(vecteur), cle_semantique(profil, prompt), Vector(vecteur), seuil(), Vector(vecteur)],
    )
    if not lignes:
        return None
    l = lignes[0]
    return {"id": l["id"], "reponse": l["reponse"], "sources": l["sources"], "similarite": float(l["similarite"])}


def mettre_en_cache(base, question: str, reponse: str, sources: list[str], profil: str, prompt: str) -> None:
    if not active():
        return
    from pgvector.psycopg import Vector

    preparer_cache(base)
    [vecteur] = vectoriser([question], "requete")
    base.query(
        """INSERT INTO cache_semantique (cle, question, profil, prompt, modele, reponse, sources, embedding)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
        [cle_semantique(profil, prompt), empreinte_reponse(question), profil, prompt, nom_du_modele(),
         reponse, json.dumps(sources, ensure_ascii=False), Vector(vecteur)],
    )


def purger_cache(base, jours: int = 30) -> int:
    preparer_cache(base)
    return len(base.query("DELETE FROM cache_semantique WHERE cree_le < now() - (%s || ' days')::interval RETURNING id", [str(jours)]))
