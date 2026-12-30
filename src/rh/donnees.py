# Les données RH que Rhéa peut lire ou écrire par ses outils, dans la même base que les passages : les salariés fictifs
# de Kalyo et leurs soldes (corpus/soldes/soldes.sql), et les demandes ouvertes dans l'espace RH.
# Toujours des requêtes paramétrées (%s) : une valeur venue du LLM ne devient jamais du SQL
from datetime import date, timedelta
import calendar

from src.stockage.base import Base

CATEGORIES = (
    "Paie", "Congés et absences", "Notes de frais", "Télétravail", "Mutuelle et prévoyance",
    "Formation", "Mobilité", "Transport", "Astreintes", "Autre",
)

SCHEMA_DEMANDES = """
CREATE TABLE IF NOT EXISTS demandes_rh (
  id         serial PRIMARY KEY,
  matricule  text NOT NULL REFERENCES salaries (matricule),
  categorie  text NOT NULL,
  objet      text NOT NULL,
  message    text NOT NULL,
  statut     text NOT NULL DEFAULT 'ouverte',
  ouverte_le timestamptz NOT NULL DEFAULT now()
)"""


def lire_solde(base: Base, matricule: str) -> dict | None:
    lignes = base.query(
        """SELECT s.matricule, a.forfait_jours, s.cp_reliquat, s.cp_en_cours, s.rtt_acquis, s.rtt_pris,
                  to_char(s.maj_le, 'YYYY-MM-DD') AS maj_le
             FROM soldes s JOIN salaries a USING (matricule) WHERE s.matricule = %s""",
        [matricule],
    )
    if not lignes:
        return None
    l = lignes[0]
    return {
        "matricule": str(l["matricule"]),
        "forfait_jours": bool(l["forfait_jours"]),
        "cp_reliquat": float(l["cp_reliquat"]),
        "cp_en_cours": float(l["cp_en_cours"]),
        "rtt_acquis": float(l["rtt_acquis"]),
        "rtt_pris": float(l["rtt_pris"]),
        "maj_le": str(l["maj_le"]),
    }


def lire_profil(base: Base, matricule: str) -> dict | None:
    lignes = base.query(
        """SELECT a.matricule, a.site, a.service, a.poste, m.prenom || ' ' || m.nom AS manager,
                  to_char(a.date_entree, 'YYYY-MM-DD') AS date_entree, a.temps_travail, a.forfait_jours
             FROM salaries a LEFT JOIN salaries m ON m.matricule = a.manager WHERE a.matricule = %s""",
        [matricule],
    )
    return lignes[0] if lignes else None


# L'ancienneté en mois révolus à une date : un mois compte quand son jour anniversaire est atteint, ou le dernier
# jour d'un mois trop court (entré un 31 : le 30 avril)
def mois_revolus(debut: str, jour: str) -> int:
    a1, m1, j1 = map(int, debut.split("-"))
    a2, m2, j2 = map(int, jour.split("-"))
    anniversaire = min(j1, calendar.monthrange(a2, m2)[1])
    return max(0, (a2 - a1) * 12 + (m2 - m1) - (1 if j2 < anniversaire else 0))


def ouvrir_demande(base: Base, demande: dict) -> int:
    lignes = base.query(
        "INSERT INTO demandes_rh (matricule, categorie, objet, message) VALUES (%s, %s, %s, %s) RETURNING id",
        [demande["matricule"], demande["categorie"], demande["objet"], demande["message"]],
    )
    return int(lignes[0]["id"])
