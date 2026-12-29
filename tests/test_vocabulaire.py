# Tests du vocabulaire : les sigles et synonymes ajoutés à la requête du plein texte. Lancement : python -m unittest
import unittest

from src.recherche.vocabulaire import enrichir


class TestVocabulaire(unittest.TestCase):
    def test_un_sigle_ajoute_sa_forme_longue_et_inversement(self):
        self.assertEqual(enrichir("tt c'est combien par semaine ?"), "tt c'est combien par semaine ? (télétravail)")
        self.assertEqual(
            enrichir("Combien de jours de réduction du temps de travail ?"),
            "Combien de jours de réduction du temps de travail ? (rtt)",
        )
        self.assertEqual(
            enrichir("je pose des CP ou des RTT ?"),
            "je pose des CP ou des RTT ? (congés payés, réduction du temps de travail)",
        )

    def test_mots_entiers_seulement_sans_tenir_compte_des_accents_ni_des_majuscules(self):
        self.assertEqual(enrichir("Puis-je utiliser mon CPF ?"), "Puis-je utiliser mon CPF ? (compte personnel de formation)")
        self.assertEqual(enrichir("le teletravail depuis Lisbonne"), "le teletravail depuis Lisbonne (tt)")
        self.assertEqual(enrichir("Quel est le plafond pour un hôtel à Paris ?"), "Quel est le plafond pour un hôtel à Paris ?")
        self.assertEqual(enrichir("dej client perdu", [["repas", "déjeuner", "dej"]]), "dej client perdu (repas, déjeuner)")


if __name__ == "__main__":
    unittest.main()
