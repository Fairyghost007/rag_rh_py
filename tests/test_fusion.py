# Tests de la fusion par les rangs (RRF), sur des exemples calculés à la main. Lancement : python -m unittest
import unittest

from src.recherche.fusion import K_RRF, fusionner


class TestFusion(unittest.TestCase):
    def test_rrf_un_passage_bien_classe_dans_les_deux_listes_passe_devant(self):
        self.assertEqual(fusionner([["A", "B", "C"], ["C", "A", "D"]]), ["A", "C", "B", "D"])
        self.assertEqual(K_RRF, 60)

    def test_rrf_seuls_les_rangs_comptent_et_le_poids_change_l_equilibre(self):
        self.assertEqual(fusionner([["A", "B"], ["X", "B"]]), ["B", "A", "X"])
        self.assertEqual(fusionner([["A", "B"], ["X", "A"]]), ["A", "X", "B"])
        self.assertEqual(fusionner([["A", "B"], ["X", "A"]], [1, 0.5]), ["A", "B", "X"])
        self.assertEqual(fusionner([["A"], ["X"]], [1, 0.5]), ["A", "X"])
        self.assertEqual(fusionner([["A"], ["X"]], [0.5, 1]), ["X", "A"])

    def test_rrf_une_liste_vide_ne_change_rien(self):
        self.assertEqual(fusionner([["A", "B"], []]), ["A", "B"])
        self.assertEqual(fusionner([[], []]), [])


if __name__ == "__main__":
    unittest.main()
