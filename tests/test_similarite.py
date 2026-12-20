# Tests des mesures de similarité. Lancement : python -m unittest
import unittest

from src.embeddings.similarite import cosinus, distance, normaliser, norme, produit_scalaire


class TestSimilarite(unittest.TestCase):
    # Les calculs à virgule flottante ne tombent pas toujours juste : on compare à 1e-9 près
    def proche(self, obtenu: float, attendu: float) -> None:
        self.assertAlmostEqual(obtenu, attendu, delta=1e-9)

    def test_le_cosinus_vaut_1_0_ou_moins_1_selon_l_angle(self):
        self.proche(cosinus([1, 2], [2, 4]), 1)  # même direction, longueurs différentes
        self.proche(cosinus([1, 0], [0, 3]), 0)  # angle droit
        self.proche(cosinus([1, 1], [-2, -2]), -1)  # directions opposées

    def test_le_produit_scalaire_depend_de_la_longueur_pas_le_cosinus(self):
        self.assertEqual(produit_scalaire([1, 2], [3, 4]), 11)
        self.assertEqual(produit_scalaire([10, 20], [3, 4]), 110)
        self.proche(cosinus([10, 20], [3, 4]), cosinus([1, 2], [3, 4]))

    def test_sur_des_vecteurs_normalises_produit_scalaire_et_cosinus_sont_egaux(self):
        a, b = normaliser([3, 4]), normaliser([4, 3])
        self.proche(norme(a), 1)
        self.proche(produit_scalaire(a, b), cosinus(a, b))
        # et la distance se déduit du cosinus : d² = 2 - 2 cos
        self.proche(distance(a, b) ** 2, 2 - 2 * cosinus(a, b))

    def test_des_vecteurs_de_dimensions_differentes_sont_refuses(self):
        with self.assertRaisesRegex(ValueError, "dimensions différentes"):
            produit_scalaire([1, 2, 3], [1, 2])
        with self.assertRaisesRegex(ValueError, "dimensions différentes"):
            distance([1, 2], [1, 2, 3])

    def test_un_vecteur_nul_n_a_pas_de_direction(self):
        with self.assertRaisesRegex(ValueError, "vecteur nul"):
            normaliser([0, 0])
        with self.assertRaisesRegex(ValueError, "vecteur nul"):
            cosinus([0, 0], [1, 1])


if __name__ == "__main__":
    unittest.main()