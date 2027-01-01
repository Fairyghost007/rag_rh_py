# Tests de la requête de recherche vectorielle, sans base : le SQL produit et ses valeurs. Lancement : python -m unittest
import unittest

from src.recherche.vectorielle import Filtres, conditions, requete


class TestVectorielle(unittest.TestCase):
    def test_requete_trie_sur_la_distance_a_la_question_avec_acces_obligatoire(self):
        sql, valeurs = requete([0.6, 0.8], 3, Filtres(acces=["tous"]))
        self.assertIn("WHERE acces = ANY(%s)", sql)
        self.assertRegex(sql, r"ORDER BY embedding <=> %s\s+LIMIT 3$")
        self.assertEqual(valeurs, ["[0.6,0.8]", ["tous"], "[0.6,0.8]"])

    def test_conditions_refuse_une_liste_d_acces_absente_ou_vide(self):
        with self.assertRaisesRegex(ValueError, "obligatoire"):
            conditions(Filtres(acces=[]), [])
        with self.assertRaises(TypeError):
            Filtres()  # acces est obligatoire

    def test_requete_ajoute_une_condition_par_filtre(self):
        sql, valeurs = requete(
            [0.6, 0.8], 5, Filtres(acces=["tous"], sites=["nantes"], types=["faq", "politique"], langue="fr")
        )
        self.assertIn("WHERE acces = ANY(%s) AND sites && %s AND type = ANY(%s) AND langue = %s", sql)
        self.assertEqual(valeurs, ["[0.6,0.8]", ["tous"], ["nantes"], ["faq", "politique"], "fr", "[0.6,0.8]"])

    def test_requete_garde_la_version_en_vigueur_a_la_date_demande(self):
        sql, valeurs = requete([0.6, 0.8], 5, Filtres(acces=["tous"], en_vigueur_le="2026-01-15"))
        self.assertIn("WHERE acces = ANY(%s) AND date_effet <= %s AND (date_fin IS NULL OR date_fin > %s)", sql)
        self.assertEqual(valeurs, ["[0.6,0.8]", ["tous"], "2026-01-15", "2026-01-15", "[0.6,0.8]"])

    def test_requete_ne_garde_que_les_documents_dont_l_acces_est_permis(self):
        sql, valeurs = requete([0.6, 0.8], 5, Filtres(acces=["tous", "manager"], en_vigueur_le="2026-10-05"))
        self.assertIn("WHERE acces = ANY(%s) AND date_effet <= %s AND (date_fin IS NULL OR date_fin > %s)", sql)
        self.assertEqual(valeurs, ["[0.6,0.8]", ["tous", "manager"], "2026-10-05", "2026-10-05", "[0.6,0.8]"])


if __name__ == "__main__":
    unittest.main()
