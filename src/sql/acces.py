# Le text-to-SQL de Rhéa : le LLM écrit une requête, PostgreSQL la limite. Trois barrières qui
# ne dépendent pas du LLM : un rôle qui ne peut que lire (rhea_lecture), une seule vue autorisée (soldes_visibles), et la
# sécurité par ligne (row-level security) : un salarié ne voit que sa ligne, un manager celles de son équipe, le
# service RH toutes. La requête la plus habile ne lit rien de plus que ce que la base laisse voir
from dataclasses import dataclass

from psycopg.rows import dict_row

VUE = "soldes_visibles"

# Idempotent : se relance sans erreur. peut_voir dit si le salarié de la session (rhea.matricule, posé par notre code,
# jamais par le LLM) peut voir la ligne d'un autre : la sienne, celles de toute son équipe (directe ou non : la requête
# récursive de l'organigramme), ou toutes s'il est au service RH. SECURITY DEFINER : elle lit salaries avec les droits de
# son propriétaire, quel que soit l'appelant
SCHEMA_ACCES = """
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'rhea_lecture') THEN CREATE ROLE rhea_lecture NOLOGIN; END IF;
END $$;

CREATE OR REPLACE FUNCTION peut_voir(cible text) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  WITH RECURSIVE moi AS (
    SELECT matricule, role FROM salaries WHERE matricule = current_setting('rhea.matricule', true)
  ), sous AS (
    SELECT s.matricule FROM salaries s JOIN moi ON s.manager = moi.matricule
    UNION ALL
    SELECT s.matricule FROM salaries s JOIN sous ON s.manager = sous.matricule
  ) CYCLE matricule SET boucle USING chemin
  SELECT EXISTS (SELECT 1 FROM moi WHERE moi.role = 'rh' OR moi.matricule = cible)
      OR EXISTS (SELECT 1 FROM sous WHERE sous.matricule = cible AND NOT boucle)
$$;
REVOKE ALL ON FUNCTION peut_voir(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION peut_voir(text) TO rhea_lecture;

-- Sans ces deux instructions, SELECT set_config('rhea.matricule', 'K0006', true) dans la requête du LLM changerait de
-- salarié, et la sécurité par ligne suivrait. set_config est exécutable par tous (PUBLIC) : on le retire, et on le rend au seul
-- rôle de connexion, qui pose le salarié avant de passer en rhea_lecture
REVOKE EXECUTE ON FUNCTION pg_catalog.set_config(text, text, boolean) FROM PUBLIC;
DO $$ BEGIN
  EXECUTE 'GRANT EXECUTE ON FUNCTION pg_catalog.set_config(text, text, boolean) TO ' || quote_ident(current_user);
END $$;
-- Un bloc DO est une seule instruction, qui en exécute plusieurs : SET LOCAL rhea.matricule, par exemple, puis une lecture.
-- PL/pgSQL, le langage de ces blocs, est ouvert à tous par défaut : on le retire. Les fonctions déjà créées restent appelables
REVOKE USAGE ON LANGUAGE plpgsql FROM PUBLIC;

ALTER TABLE soldes ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS lecture_soldes ON soldes;
CREATE POLICY lecture_soldes ON soldes FOR SELECT TO rhea_lecture USING (peut_voir(matricule));
ALTER TABLE salaries ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS lecture_salaries ON salaries;
CREATE POLICY lecture_salaries ON salaries FOR SELECT TO rhea_lecture USING (peut_voir(matricule));

CREATE OR REPLACE VIEW {VUE} WITH (security_invoker = true) AS
  SELECT s.matricule, a.prenom, a.nom, a.site, a.service, a.poste, a.manager, a.temps_travail, a.forfait_jours,
         s.cp_reliquat, s.cp_en_cours, s.rtt_acquis, s.rtt_pris, s.rtt_acquis - s.rtt_pris AS rtt_restants, s.maj_le
    FROM soldes s JOIN salaries a USING (matricule);
GRANT SELECT ON soldes, salaries, {VUE} TO rhea_lecture;
""".format(VUE=VUE)


def preparer_acces(base) -> None:
    """Plusieurs instructions SQL : le protocole simple de psycopg les exécute toutes (base.query n'en prend qu'une)."""
    connexion = getattr(base, "connexion", base)
    with connexion.cursor() as curseur:
        curseur.execute(SCHEMA_ACCES)
    connexion.commit()


def perimetre(base, matricule: str) -> str:
    """Ce que voit le salarié de la session, en une phrase (lu en dehors du rôle rhea_lecture)."""
    lignes = base.query(
        """WITH RECURSIVE sous AS (
       SELECT matricule FROM salaries WHERE manager = %s
       UNION ALL
       SELECT s.matricule FROM salaries s JOIN sous ON s.manager = sous.matricule
     ) CYCLE matricule SET boucle USING chemin
     SELECT (SELECT role FROM salaries WHERE matricule = %s) AS role, (SELECT count(*)::int FROM sous WHERE NOT boucle) AS equipe""",
        [matricule, matricule],
    )
    role, equipe = (lignes[0]["role"], lignes[0]["equipe"]) if lignes else (None, 0)
    if role == "rh":
        return "le salarié connecté est au service RH : il voit les soldes de tous les salariés"
    if equipe > 0:
        return f"le salarié connecté voit ses propres soldes et ceux de son équipe ({equipe} personnes), et rien d'autre"
    return "le salarié connecté ne voit que ses propres soldes, aucun autre"


@dataclass
class ResultatSql:
    colonnes: list[str]
    lignes: list[dict]
    tronque: bool


def executer_en_lecture(base, sql: str, matricule: str, lignes_max: int = 50, delai_ms: int = 3000) -> ResultatSql:
    """Exécuter une requête déjà validée dans une transaction en lecture seule, sous rhea_lecture, avec le salarié de la session."""
    connexion = getattr(base, "connexion", base)
    with connexion.cursor(row_factory=dict_row) as curseur:
        try:
            curseur.execute("BEGIN READ ONLY")
            curseur.execute("SELECT set_config('rhea.matricule', %s, true)", [matricule])
            curseur.execute("SET LOCAL ROLE rhea_lecture")
            curseur.execute(f"SET LOCAL statement_timeout = {int(delai_ms)}")
            curseur.execute(sql)
            lignes = curseur.fetchall() if curseur.description is not None else []
            colonnes = list(lignes[0].keys()) if lignes else []
            return ResultatSql(colonnes, lignes[:lignes_max], len(lignes) > lignes_max)
        finally:
            try:
                curseur.execute("ROLLBACK")
            except Exception:
                pass
