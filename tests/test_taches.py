# Tests de la file de tâches PostgreSQL du projet (base 5436) : inscription, prise, fin, échec, état.
# Lancement : python -m unittest
import unittest

from src.db import BasePostgres, connecter
from src.taches.file import echec, etat, inscrire, prendre, terminer


class TestTaches(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.connexion = connecter()
        cls.base = BasePostgres(cls.connexion)

    @classmethod
    def tearDownClass(cls):
        cls.base.query("DELETE FROM taches")
        cls.connexion.close()

    def test_cycle_de_vie_d_une_tache(self):
        id_ = inscrire(self.base, "reindexer")
        t = prendre(self.base)
        self.assertEqual(t["id"], id_)
        self.assertEqual(t["statut"], "en_cours")
        self.assertIsNone(prendre(self.base))
        terminer(self.base, id_)
        self.assertEqual(etat(self.base)["recentes"][0]["statut"], "terminee")

    def test_echec_garde_le_message(self):
        id_ = inscrire(self.base, "effacer", {"document": "TK-2026-0066", "motif": "demande d'effacement"})
        t = prendre(self.base)
        self.assertEqual(t["id"], id_)
        echec(self.base, id_, "commande en échec")
        self.assertEqual(etat(self.base)["recentes"][0]["erreur"], "commande en échec")


if __name__ == "__main__":
    unittest.main()
