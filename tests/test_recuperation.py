# Tests des métriques de récupération, sur un exemple calculé à la main. Lancement : python -m unittest
import unittest

from src.eval.recuperation import (
    Minimums, mesurer_recuperation, moyennes, ndcg, precision, rang_reciproque, rappel, sous_le_minimum, succes,
)

notes = {"A": 2, "B": 1, "C": 2}
trouves = ["X", "A", "B", "Y", "C"]


class TestRecuperation(unittest.TestCase):
    def proche(self, obtenu, attendu):
        self.assertLess(abs(obtenu - attendu), 1e-3, f"{obtenu} au lieu de {attendu}")

    def test_succes_k(self):
        self.assertEqual(succes(trouves, notes, 1), 0)
        self.assertEqual(succes(trouves, notes, 2), 1)
        self.assertEqual(succes(["X", "B"], notes, 5), 0)

    def test_rappel_k(self):
        self.assertEqual(rappel(trouves, notes, 5), 1)
        self.proche(rappel(trouves, notes, 3), 2 / 3)
        self.proche(rappel(trouves, notes, 2), 1 / 3)
        self.assertEqual(rappel(trouves, notes, 1), 0)

    def test_precision_k(self):
        self.assertEqual(precision(trouves, notes, 5), 0.6)
        self.assertEqual(precision(trouves, notes, 2), 0.5)
        self.assertEqual(precision(trouves, notes, 8), 0.375)

    def test_rang_reciproque(self):
        self.assertEqual(rang_reciproque(trouves, notes, 5), 0.5)
        self.assertEqual(rang_reciproque(["A", "X"], notes, 5), 1)
        self.assertEqual(rang_reciproque(trouves, notes, 1), 0)

    def test_ndcg_k(self):
        self.proche(ndcg(trouves, notes, 5), 0.674)
        self.assertEqual(ndcg(["A", "C", "B"], notes, 5), 1)
        self.assertEqual(ndcg(["X", "Y"], notes, 5), 0)
        self.assertLess(ndcg(["B", "A", "C"], notes, 5), 1)

    def test_un_identifiant_qui_ressemble_a_une_propriete_n_est_pas_pertinent(self):
        self.assertEqual(precision(["toString", "constructor"], notes, 2), 0)
        self.assertEqual(ndcg(["toString"], notes, 1), 0)

    def test_les_moyennes_donnent_notamment_le_mrr(self):
        m = moyennes([
            mesurer_recuperation(["A"], notes, 1),
            mesurer_recuperation(["X", "C"], notes, 2),
            mesurer_recuperation(["X"], notes, 1),
        ])
        self.assertEqual(m["rangReciproque"], 0.5)
        self.proche(m["rappel"], (1 / 3 + 1 / 3 + 0) / 3)

    def test_les_minimums(self):
        moy = {"succes": 0.93, "rappel": 0.8, "precision": 0.3, "rangReciproque": 0.84, "ndcg": 0.81}
        self.assertEqual(
            sous_le_minimum(moy, Minimums(succes=0.9, rappel=0.85)),
            [{"cle": "rappel", "valeur": 0.8, "minimum": 0.85}],
        )
        self.assertEqual(sous_le_minimum(moy, Minimums()), [])
        self.assertEqual(
            [e["cle"] for e in sous_le_minimum({**moy, "rappel": float("nan")}, Minimums(rappel=0.85))], ["rappel"]
        )
        with self.assertRaises(Exception):
            Minimums.model_validate({"mrr": 0.8})
        with self.assertRaises(Exception):
            Minimums.model_validate({"rappel": 85})


if __name__ == "__main__":
    unittest.main()
