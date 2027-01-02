# Recherche plein texte dans PostgreSQL : les passages qui contiennent les mots de la question, classés par un score de
# type BM25. Elle ne compare pas des sens mais des mots : un code (EMA), un numéro d'article (12.3) ou un nom propre
# écrit dans la question trouve les passages qui le contiennent, mais un synonyme ne trouve rien
from src.recherche.vectorielle import Filtres, conditions
from src.trace.trace import Description, en_bref, etape, pluriel
from src.stockage.base import Base

# Les deux réglages de BM25, à leurs valeurs habituelles. k1 : saturation d'un mot répété ; b : correction de longueur
K1 = 1.2
B = 0.75


# La requête SQL et ses valeurs. La question est le premier paramètre, les filtres suivent
def requete_plein_texte(question: str, k: int, filtres: Filtres) -> tuple[str, list]:
    valeurs: list = [question]
    where = " AND ".join(["c.tsv @@ r.mots", *conditions(filtres, valeurs)])
    sql = f"""
    WITH requete AS (
      -- 1. Les mots de la question ramenés à leur racine, reliés par OU (|)
      SELECT replace(plainto_tsquery('rhea', %s)::text, ' & ', ' | ')::tsquery AS mots
    ),
    frequences AS (
      -- 2. Pour chacun, le nombre de passages qui le contiennent (ndoc)
      SELECT word AS lexeme, ndoc FROM ts_stat('SELECT tsv FROM chunks')
      WHERE word IN (SELECT lexeme FROM unnest(to_tsvector('rhea', %s)))
    ),
    collection AS (SELECT count(*) AS n, avg(taille) AS taille_moyenne FROM chunks)
    -- 3. Le score BM25 : rareté du mot, fréquence dans le passage, correction de longueur
    SELECT c.id, c.document, c.titres, c.texte,
      sum(
        ln(1 + (col.n - f.ndoc + 0.5) / (f.ndoc + 0.5))
        * cardinality(u.positions) * {K1 + 1}
        / (cardinality(u.positions) + {K1} * (1 - {B} + {B} * c.taille / col.taille_moyenne))
      )::float8 AS score
    FROM chunks c
    CROSS JOIN requete r
    CROSS JOIN collection col
    CROSS JOIN LATERAL unnest(c.tsv) AS u
    JOIN frequences f ON f.lexeme = u.lexeme
    WHERE {where}
    GROUP BY c.id
    ORDER BY score DESC, c.id
    LIMIT {int(k)}"""
    return sql, [question, question, *valeurs[1:]]


def chercher_plein_texte(base: Base, question: str, k: int, filtres: Filtres) -> list[dict]:
    sql, valeurs = requete_plein_texte(question, k, filtres)
    return etape("recherche-plein-texte", "Recherche plein texte", lambda: base.query(sql, valeurs),
                 lambda rows: Description(pluriel(len(rows), "candidat"), {"mots": question, "k": k, "filtres": filtres.__dict__, "candidats": [en_bref(r) for r in rows]}))
