# L'observabilité de Rhéa en production : une ligne par question, sans le texte des questions ni des réponses.
# La question et le matricule sont des HMAC calculés avec la clé du journal (donnees/journal.cle).
import hashlib
import hmac
import os
from pathlib import Path

from src.agent.journal import cle_du_journal

SCHEMA_OBSERVATIONS = """
CREATE TABLE IF NOT EXISTS observations (
  id bigserial PRIMARY KEY,
  horodatage timestamptz NOT NULL DEFAULT now(),
  question text NOT NULL,
  salarie text,
  profil text NOT NULL,
  tokens_entree int NOT NULL DEFAULT 0,
  tokens_sortie int NOT NULL DEFAULT 0,
  sources int NOT NULL DEFAULT 0,
  sans_source boolean NOT NULL DEFAULT false,
  abstention boolean NOT NULL DEFAULT false,
  secondes double precision NOT NULL DEFAULT 0,
  etapes int NOT NULL DEFAULT 0,
  etapes_detail jsonb NOT NULL DEFAULT '[]'::jsonb
);
CREATE TABLE IF NOT EXISTS retours (
  id bigserial PRIMARY KEY,
  horodatage timestamptz NOT NULL DEFAULT now(),
  observation_id bigint NOT NULL REFERENCES observations(id),
  note int NOT NULL CHECK (note BETWEEN 1 AND 5),
  commentaire text NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS observations_jour_idx ON observations (horodatage);
"""


def preparer_observations(base) -> None:
    connexion = getattr(base, "connexion", base)
    with connexion.cursor() as curseur:
        curseur.execute(SCHEMA_OBSERVATIONS)
    connexion.commit()


def _hmac(texte: str, cle: bytes) -> str:
    return hmac.new(cle, texte.encode("utf-8"), hashlib.sha256).hexdigest()[:16]


def hmac_question(texte: str, cle: bytes) -> str:
    return _hmac(" ".join(texte.strip().lower().split()), cle)


def enregistrer_observation(base, o: dict, cle: bytes | None = None) -> int:
    import json

    preparer_observations(base)
    secret = cle or cle_du_journal()
    lignes = base.query(
        """INSERT INTO observations
           (question, salarie, profil, tokens_entree, tokens_sortie, sources, sans_source, abstention, secondes, etapes, etapes_detail)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
        [hmac_question(o["question"], secret),
         _hmac(o["salarie"], secret) if o.get("salarie") else None,
         o["profil"], o.get("tokens_entree", 0), o.get("tokens_sortie", 0), o.get("sources", 0),
         o.get("sans_source", False), o.get("abstention", False), o.get("secondes", 0), o.get("etapes", 0),
         json.dumps(o.get("etapes_detail") or [])],
    )
    getattr(base, "connexion", base).commit()
    return int(lignes[0]["id"])


def enregistrer_retour(base, observation_id: int, note: int, commentaire: str = "") -> None:
    if not isinstance(note, int) or not 1 <= note <= 5:
        raise ValueError("note attendue entre 1 et 5")
    preparer_observations(base)
    base.query("INSERT INTO retours (observation_id, note, commentaire) VALUES (%s,%s,%s)", [observation_id, note, commentaire])
    getattr(base, "connexion", base).commit()


def lire_observations(base, jours: int = 30) -> dict:
    preparer_observations(base)
    t = base.query(
        """SELECT count(*) AS questions,
                  count(*) FILTER (WHERE sans_source) AS sans_source,
                  count(*) FILTER (WHERE abstention) AS abstentions,
                  (SELECT count(*) FROM retours) AS retours,
                  (SELECT avg(note) FROM retours) AS note_moyenne
           FROM observations WHERE horodatage >= now() - (%s || ' days')::interval""",
        [str(jours)],
    )[0]
    par_jour = [
        {
            "jour": l["jour"], "questions": int(l["questions"]), "sans_source": int(l["sans_source"]),
            "tokens_entree": int(l["tokens_entree"]), "tokens_sortie": int(l["tokens_sortie"]),
            "secondes_moy": float(l["secondes_moy"]),
        }
        for l in base.query(
            """SELECT to_char(horodatage, 'YYYY-MM-DD') AS jour, count(*) AS questions,
                      count(*) FILTER (WHERE sans_source) AS sans_source,
                      sum(tokens_entree) AS tokens_entree, sum(tokens_sortie) AS tokens_sortie,
                      round(avg(secondes)::numeric, 1) AS secondes_moy
               FROM observations WHERE horodatage >= now() - (%s || ' days')::interval
               GROUP BY 1 ORDER BY 1""",
            [str(jours)],
        )
    ]
    return {
        "questions": int(t["questions"]), "sans_source": int(t["sans_source"]),
        "abstentions": int(t["abstentions"]), "retours": int(t["retours"]),
        "note_moyenne": float(t["note_moyenne"]) if t["note_moyenne"] is not None else None,
        "par_jour": par_jour,
    }


def purger_observations(base, jours: int = 184) -> int:
    preparer_observations(base)
    n = len(base.query("DELETE FROM observations WHERE horodatage < now() - (%s || ' days')::interval RETURNING id", [str(jours)]))
    getattr(base, "connexion", base).commit()
    return n
