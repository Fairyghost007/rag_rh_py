# Tests de la recherche hybride sur une base PostgreSQL isolée, avec des vecteurs à deux dimensions écrits à la main.
# Lancement : python -m unittest (la base du projet doit tourner)
import unittest

from src.recherche.hybride import chercher_hybride
from src.recherche.vectorielle import Filtres
from tests.base_essai import base_plein_texte, ligne_essai

LIGNES = [
    ligne_essai("CA#1", "Les congés payés se posent dans l'espace RH.", [1, 0]),
    ligne_essai("TT#1", "Le télétravail : trois jours par semaine.", [0.8, 0.6]),
    ligne_essai("EM#1", "Le code EMA : un enfant malade, trois jours par an.", [0, 1]),
]


class TestHybride(unittest.TestCase):
    def test_un_passage_trouve_par_le_seul_plein_texte_entre_dans_la_fusion_avec_sa_cosinus(self):
        with base_plein_texte(LIGNES) as base:
            resultats = chercher_hybride(base, "code EMA", [1, 0], 3, Filtres(acces=["tous"]), candidats=2, poids=(1, 1))
            self.assertEqual([r["id"] for r in resultats], ["CA#1", "EM#1", "TT#1"])
            self.assertEqual([round(r["score"], 3) for r in resultats], [1, 0, 0.8])

    def test_le_poids_change_l_ordre_pas_les_scores(self):
        with base_plein_texte(LIGNES) as base:
            resultats = chercher_hybride(base, "code EMA", [1, 0], 3, Filtres(acces=["tous"]), candidats=2, poids=(1, 0.5))
            self.assertEqual([r["id"] for r in resultats], ["CA#1", "TT#1", "EM#1"])


if __name__ == "__main__":
    unittest.main()
