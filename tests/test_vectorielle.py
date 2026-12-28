# Tests de la requête de recherche vectorielle, sans base : le SQL produit et ses valeurs. Lancement : python -m unittest
import unittest

from src.recherche.vectorielle import Filtres, requete


class TestVectorielle(unittest.TestCase):
    def test_requete_trie_sur_la_distance_a_la_question_sans_where_sans_filtre(self):
        sql, valeurs = requete([0.6, 0.8], 3)
        self.assertNotIn("WHERE", sql)
        self.assertRegex(sql, r"ORDER BY embedding <=> %s\s+LIMIT 3$")
        self.assertEqual(valeurs, ["[0.6,0.8]", "[0.6,0.8]"])

    def test_requete_ajoute_une_condition_par_filtre(self):
        sql, valeurs = requete(
            [0.6, 0.8], 5, Filtres(sites=["nantes"], types=["faq", "politique"], langue="fr")
        )
        self.assertIn("WHERE sites && %s AND type = ANY(%s) AND langue = %s", sql)
        self.assertEqual(valeurs, ["[0.6,0.8]", ["nantes"], ["faq", "politique"], "fr", "[0.6,0.8]"])

    def test_requete_garde_la_version_en_vigueur_a_la_date_demande(self):
        sql, valeurs = requete([0.6, 0.8], 5, Filtres(en_vigueur_le="2026-01-15"))
        self.assertIn("WHERE date_effet <= %s AND (date_fin IS NULL OR date_fin > %s)", sql)
        self.assertEqual(valeurs, ["[0.6,0.8]", "2026-01-15", "2026-01-15", "[0.6,0.8]"])

    def test_requete_ne_garde_que_les_documents_dont_l_acces_est_permis(self):
        sql, valeurs = requete([0.6, 0.8], 5, Filtres(en_vigueur_le="2026-10-05", acces=["tous"]))
        self.assertIn(
            "WHERE date_effet <= %s AND (date_fin IS NULL OR date_fin > %s) AND acces = ANY(%s)", sql
        )
        self.assertEqual(valeurs, ["[0.6,0.8]", "2026-10-05", "2026-10-05", ["tous"], "[0.6,0.8]"])


if __name__ == "__main__":
    unittest.main()
