# La file de tâches dans PostgreSQL : le serveur n'attend jamais une ingestion. Il inscrit une tâche, le travailleur
# la prend plus tard. FOR UPDATE SKIP LOCKED permet plusieurs travailleurs sans double prise.
SCHEMA_TACHES = """
CREATE TABLE IF NOT EXISTS taches (
  id bigserial PRIMARY KEY,
  nom text NOT NULL CHECK (nom IN ('reindexer', 'effacer', 'drive', 'gmail')),
  arguments jsonb NOT NULL DEFAULT '{}'::jsonb,
  statut text NOT NULL DEFAULT 'en_attente' CHECK (statut IN ('en_attente', 'en_cours', 'terminee', 'echec')),
  cree_le timestamptz NOT NULL DEFAULT now(),
  pris_le timestamptz,
  fini_le timestamptz,
  erreur text
);
CREATE INDEX IF NOT EXISTS taches_en_attente_idx ON taches (id) WHERE statut = 'en_attente';
"""


def preparer_file(base) -> None:
    from psycopg.rows import dict_row

    connexion = getattr(base, "connexion", base)
    with connexion.cursor(row_factory=dict_row) as curseur:
        curseur.execute(SCHEMA_TACHES)
    connexion.commit()


def inscrire(base, nom: str, args: dict | None = None) -> int:
    import json

    preparer_file(base)
    lignes = base.query("INSERT INTO taches (nom, arguments) VALUES (%s, %s) RETURNING id", [nom, json.dumps(args or {})])
    return int(lignes[0]["id"])


def prendre(base) -> dict | None:
    from psycopg.rows import dict_row

    preparer_file(base)
    connexion = getattr(base, "connexion", base)
    with connexion.cursor(row_factory=dict_row) as curseur:
        curseur.execute("""
            UPDATE taches SET statut = 'en_cours', pris_le = now()
            WHERE id = (SELECT id FROM taches WHERE statut = 'en_attente' ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 1)
            RETURNING *""")
        lignes = curseur.fetchall()
    connexion.commit()
    return lignes[0] if lignes else None


def terminer(base, id_: int) -> None:
    base.query("UPDATE taches SET statut = 'terminee', fini_le = now() WHERE id = %s", [id_])


def echec(base, id_: int, message: str) -> None:
    base.query("UPDATE taches SET statut = 'echec', fini_le = now(), erreur = %s WHERE id = %s", [message, id_])


def etat(base) -> dict:
    preparer_file(base)
    comptes = {l["statut"]: int(l["n"]) for l in base.query("SELECT statut, count(*) AS n FROM taches GROUP BY statut")}
    recentes = base.query("SELECT * FROM taches ORDER BY id DESC LIMIT 10")
    return {
        "en_attente": comptes.get("en_attente", 0), "en_cours": comptes.get("en_cours", 0),
        "terminee": comptes.get("terminee", 0), "echec": comptes.get("echec", 0), "recentes": recentes,
    }
