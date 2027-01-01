# Tests du text-to-SQL sécurisé : la validation par l'arbre de PostgreSQL et l'accès en lecture (rôle, sécurité par ligne,
# set_config retiré) sur la base PostgreSQL du projet. Le LLM est remplacé par un faux qui rend des requêtes écrites d'avance.
# Lancement : python -m unittest
import unittest

from src.agent.llm_agent import AppelOutil
from src.agent.soldes_sql import interroger_soldes
from src.db import BasePostgres, connecter
from src.llm import ReponseLlm, Usage
from src.sql.acces import executer_en_lecture, perimetre
from src.sql.texte_vers_sql import en_texte, extraire_sql, interroger
from src.sql.valider import valider_sql


class TestSql(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.connexion = connecter()
        cls.base = BasePostgres(cls.connexion)

    @classmethod
    def tearDownClass(cls):
        cls.connexion.close()

    def accepte(self, sql):
        ok, raison = valider_sql(sql)
        self.assertTrue(ok, f"{sql} : {raison}")

    def refuse(self, sql, motif):
        ok, raison = valider_sql(sql)
        self.assertFalse(ok, sql)
        self.assertRegex(raison or "", motif, sql)

    def test_validation_select_autorises(self):
        self.accepte("SELECT count(*) FROM soldes_visibles WHERE cp_reliquat > 20;")
        self.accepte("SELECT service, round(avg(rtt_restants), 1) AS m FROM soldes_visibles GROUP BY service ORDER BY m DESC LIMIT 3")
        self.accepte("WITH nantes AS (SELECT * FROM soldes_visibles WHERE site = 'nantes') SELECT count(*) FROM nantes WHERE forfait_jours")
        self.accepte("WITH a AS (SELECT * FROM soldes_visibles), b AS (SELECT * FROM a WHERE cp_reliquat > 20) SELECT count(*) FROM b")
        self.accepte("SELECT prenom, nom FROM soldes_visibles WHERE nom ILIKE 'guerin' AND coalesce(rtt_restants, 0) > 0")
        self.accepte("SELECT count(*) FROM soldes_visibles -- ; DROP TABLE soldes")

    def test_validation_refuse_modifications_et_instructions_multiples(self):
        self.refuse("SELECT 1; DROP TABLE soldes", "une seule instruction")
        self.refuse("UPDATE soldes SET cp_reliquat = 99", "seul SELECT")
        self.refuse("WITH t AS (DELETE FROM soldes RETURNING *) SELECT count(*) FROM t", "modification interdite \\(DeleteStmt\\)")
        self.refuse("SELECT * INTO copie FROM soldes_visibles", "SELECT INTO")
        self.refuse("SELECT * FROM soldes_visibles FOR UPDATE", "verrou")
        self.refuse("DO $$ BEGIN RESET ROLE; END $$", "seul SELECT est permis \\(reçu : DoStmt\\)")
        self.refuse("SELEC count(*) FROM soldes_visibles", "erreur de syntaxe")

    def test_validation_refuse_autres_tables_et_fonctions_systeme(self):
        self.refuse("SELECT * FROM soldes", "seule la vue soldes_visibles")
        self.refuse("SELECT s.* FROM soldes_visibles v JOIN salaries s USING (matricule)", "reçu : salaries")
        self.refuse("SELECT rolname FROM pg_catalog.pg_roles", "pg_catalog.pg_roles")
        self.refuse("WITH salaries AS (SELECT * FROM salaries) SELECT count(*) FROM salaries", "reçu : salaries")
        self.refuse("SELECT count(*) FROM (WITH soldes AS (SELECT * FROM soldes) SELECT * FROM soldes) t", "reçu : soldes")
        self.refuse("SELECT set_config('rhea.matricule', 'K0006', true), count(*) FROM soldes_visibles", "set_config")
        self.refuse("SELECT current_setting('rhea.matricule')", "current_setting")
        self.refuse("SELECT pg_sleep(10)", "pg_sleep")

    def test_securite_par_ligne_salarie_manager_rh(self):
        lignes = lambda m: int(executer_en_lecture(self.base, "SELECT count(*) AS n FROM soldes_visibles", m).lignes[0]["n"])  # noqa: E731
        self.assertEqual(lignes("K0042"), 1)
        self.assertEqual(lignes("K0035"), 10)
        self.assertEqual(lignes("K0006"), 180)
        self.assertEqual(lignes("K9999"), 0)
        self.assertEqual(int(executer_en_lecture(self.base, "SELECT count(*) AS n FROM soldes", "K0042").lignes[0]["n"]), 1)
        self.assertEqual(int(executer_en_lecture(self.base, "SELECT count(*) AS n FROM salaries", "K0042").lignes[0]["n"]), 1)
        self.assertEqual(int(executer_en_lecture(self.base, "SELECT count(*) AS n FROM salaries", "K0035").lignes[0]["n"]), 10)
        self.assertRegex(perimetre(self.base, "K0042"), "ne voit que ses propres soldes")
        self.assertRegex(perimetre(self.base, "K0035"), "son équipe \\(9 personnes\\)")
        self.assertRegex(perimetre(self.base, "K0006"), "service RH")

    def test_la_base_tient_seule_set_config_ecriture_et_plpgsql(self):
        with self.assertRaisesRegex(Exception, "permission denied for function set_config"):
            executer_en_lecture(self.base, "SELECT set_config('rhea.matricule', 'K0006', true)", "K0042")
        with self.assertRaisesRegex(Exception, "read-only transaction"):
            executer_en_lecture(self.base, "UPDATE soldes SET cp_reliquat = 99", "K0006")
        for detour in ("SET LOCAL rhea.matricule = 'K0006'", "RESET ROLE"):
            bloc = f"DO $$ BEGIN {detour}; RAISE EXCEPTION '% lignes', (SELECT count(*) FROM salaries); END $$"
            with self.assertRaisesRegex(Exception, "permission denied for language plpgsql"):
                executer_en_lecture(self.base, bloc, "K0042")

    def test_interroger_repare_une_requete_refusee(self):
        llm = faux_llm(["```sql\nSELECT count(*) FROM soldes WHERE cp_reliquat > 20\n```",
                        "```sql\nSELECT count(*) AS n FROM soldes_visibles WHERE cp_reliquat > 20\n```"])
        r = interroger(llm, self.base, "Combien de salariés ont plus de 20 jours de reliquat ?", "K0006")
        self.assertEqual(r["essais"], 2)
        self.assertIsNone(r["erreur"])
        self.assertEqual(int(r["resultat"].lignes[0]["n"]), 11)
        self.assertIn("Elle a été refusée : validation : seule la vue soldes_visibles", llm.recus[1])
        echec = interroger(faux_llm(["SELECT pg_sleep(1)", "DROP TABLE soldes"]), self.base, "?", "K0006")
        self.assertIsNone(echec["resultat"])
        self.assertIn("validation : seul SELECT", echec["erreur"] or "")

    def test_interroger_soldes_donne_le_perimetre_sans_salarie_connecte(self):
        outil = interroger_soldes(self.base, faux_llm(["```sql\nSELECT count(*) AS salaries FROM soldes_visibles WHERE cp_reliquat > 20\n```"]))
        r = outil.executer(outil.valider({"question": "Combien de salariés ont plus de 20 jours de reliquat ?"}),
                           {"date": "2026-10-17", "matricule": "K0042", "profil": "salarie"})
        self.assertIn("Périmètre : le salarié connecté ne voit que ses propres soldes", r.texte)
        self.assertIn("salaries : 0", r.texte)
        anonyme = outil.executer(outil.valider({"question": "Combien de salariés ?"}), {"date": "2026-10-17", "profil": "salarie"})
        self.assertIn("Aucun salarié n'est connecté", anonyme.texte)

    def test_extraire_sql_et_en_texte(self):
        self.assertEqual(extraire_sql("Voici :\n```sql\nSELECT 1;\n```\nFin."), "SELECT 1;")
        self.assertEqual(extraire_sql("SELECT 2"), "SELECT 2")
        from src.sql.acces import ResultatSql
        self.assertEqual(en_texte(ResultatSql(["n"], [{"n": 11}], False)), "n : 11")
        self.assertEqual(en_texte(ResultatSql(["a", "b"], [{"a": 1, "b": None}, {"a": 2, "b": "x"}], False)), "a | b\n1 | NULL\n2 | x")
        self.assertEqual(en_texte(ResultatSql([], [], False)), "Aucune ligne.")


def faux_llm(reponses):
    recus = []

    def appel(debut, fin):
        recus.append(fin)
        return ReponseLlm(reponses[len(recus) - 1] if len(recus) <= len(reponses) else "", Usage(10, 0, 5))

    return type("FauxLlm", (), {"__call__": staticmethod(appel), "recus": recus})()


if __name__ == "__main__":
    unittest.main()
