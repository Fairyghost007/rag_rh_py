# Tests de la comparaison des systèmes : centiles et coût d'une question. Lancement : python -m unittest
import unittest

from src.eval.comparaison import Tarifs, centile, cout
from src.llm import Usage

tarifs = Tarifs.model_validate({
    "date": "2026-12-30", "source": "https://example.com/prix",
    "modeles": {"groq modele-test": {"entree": 0.1, "enCache": 0.01, "ecritureCache": 0.125, "sortie": 0.5}},
    "fileSearchPour1000": 2.5,
})


class TestComparaison(unittest.TestCase):
    def test_centile_sans_interpoler(self):
        durees = [4.1, 2.0, 3.5, 9.8, 3.0, 2.5, 3.2, 2.8, 3.9, 30.2]
        self.assertEqual(centile(durees, 50), 3.2)
        self.assertEqual(centile(durees, 95), 30.2)
        self.assertEqual(centile([7], 95), 7)
        self.assertEqual(centile([], 50), 0)

    def test_cout_compte_le_cache_et_les_appels_de_recherche(self):
        c = cout(Usage(10_000, 4_000, 200, 1_000), 1, "groq modele-test", tarifs)
        attendu = (6_000 * 0.1 + 4_000 * 0.01 + 200 * 0.5 + 1_000 * (0.125 - 0.1)) / 1_000_000 + 2.5 / 1000
        self.assertLess(abs(c["min"] - attendu), 1e-12)
        self.assertEqual(c["max"], c["min"])

    def test_cout_fourchette_quand_lecriture_est_inconnue(self):
        c = cout(Usage(10_000, 4_000, 200), 0, "groq modele-test", tarifs)
        sans_ecriture = (6_000 * 0.1 + 4_000 * 0.01 + 200 * 0.5) / 1_000_000
        self.assertLess(abs(c["min"] - sans_ecriture), 1e-12)
        self.assertLess(abs(c["max"] - (sans_ecriture + 6_000 * (0.125 - 0.1) / 1_000_000)), 1e-12)

    def test_cout_null_sans_tarif(self):
        self.assertIsNone(cout(Usage(2_000, 0, 100), 0, "ollama modele-local", tarifs))


if __name__ == "__main__":
    unittest.main()
