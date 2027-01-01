# Qui peut lire quoi. Chaque document porte un niveau d'accès, sa métadonnée acces ; chaque salarié a
# un profil, sa colonne role dans l'annuaire (la table salaries) : salarie, manager ou rh.
# Le tri se fait avant le LLM : une consigne dans le prompt ne garantit jamais qu'un modèle taira ce qu'il a lu.
# Deux barrières : le filtre de la recherche (vectorielle.py) et la sécurité par ligne de PostgreSQL sur chunks.
from psycopg.rows import dict_row

PROFILS = ("salarie", "manager", "rh")
NIVEAUX = {
    "salarie": ["tous"],
    "manager": ["tous", "manager"],
    "rh": ["tous", "manager", "rh"],
}


def profil_du_salarie(base, matricule: str) -> str | None:
    """Le profil d'un salarié, lu dans l'annuaire : jamais une valeur que le client ou le LLM choisit."""
    import re

    if not re.fullmatch(r"K\d{4}", matricule):
        return None
    lignes = base.query("SELECT role FROM salaries WHERE matricule = %s", [matricule])
    return lignes[0]["role"] if lignes else None


def profil_de_session(base, matricule: str | None) -> str:
    """Sans matricule, le profil le plus restreint ; un matricule inconnu arrête tout."""
    if matricule is None:
        return "salarie"
    profil = profil_du_salarie(base, matricule)
    if not profil:
        raise ValueError(f"Aucun salarié n'a le matricule {matricule} : recherche refusée")
    return profil


SCHEMA_DROITS = """
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'rhea_recherche') THEN CREATE ROLE rhea_recherche NOLOGIN; END IF;
END $$;
ALTER TABLE chunks ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS lecture_par_niveau ON chunks;
CREATE POLICY lecture_par_niveau ON chunks FOR SELECT TO rhea_recherche
USING (acces = ANY (string_to_array(current_setting('rhea.niveaux', true), ',')));
GRANT SELECT ON chunks TO rhea_recherche;
DO $$ BEGIN
  IF to_regclass('indexation') IS NOT NULL THEN GRANT SELECT ON indexation TO rhea_recherche; END IF;
END $$;
"""


def proteger_chunks(base) -> None:
    """La seconde barrière, dans la base, reposée à chaque indexation."""
    connexion = getattr(base, "connexion", base)
    with connexion.cursor() as curseur:
        curseur.execute(SCHEMA_DROITS)
    connexion.commit()


class _BaseRestreinte:
    def __init__(self, connexion, niveaux: list[str]):
        self.connexion = connexion
        self.niveaux = niveaux

    def query(self, sql: str, parametres=()) -> list[dict]:
        with self.connexion.cursor(row_factory=dict_row) as curseur:
            try:
                curseur.execute("BEGIN READ ONLY")
                curseur.execute("SELECT set_config('rhea.niveaux', %s, true)", [",".join(self.niveaux)])
                curseur.execute("SET LOCAL ROLE rhea_recherche")
                curseur.execute(sql, parametres)
                return curseur.fetchall() if curseur.description is not None else []
            finally:
                try:
                    curseur.execute("ROLLBACK")
                except Exception:
                    pass


def base_pour(base, profil: str) -> _BaseRestreinte:
    """Une base qui ne montre que ce qu'un profil peut lire, le temps d'une transaction READ ONLY isolée."""
    niveaux = NIVEAUX.get(profil)
    if not niveaux:
        raise ValueError(f"Profil inconnu : {profil}")
    return _BaseRestreinte(getattr(base, "connexion", base), niveaux)


def profil_connecte(profil: str) -> str:
    return (
        f"Profil du salarié connecté : {profil}. Il a le droit de lire tout ce que recherchent ses outils, "
        "y compris les passages marqués « réservé » s'ils figurent parmi les résultats."
    )
