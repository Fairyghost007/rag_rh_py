# Tests de l'abstention : le seuil avant le LLM, et la règle « pas de source, pas de réponse » après. Lancement : python -m unittest
import unittest

from src.generation.abstention import SEUIL, appuyee, hors_corpus
from src.generation.citations import CitationVerifiee


def resultat(score: float) -> dict:
    return {"id": "FAQ-RH#2", "document": "FAQ-RH", "titres": [], "texte": "…", "score": score}


class TestAbstention(unittest.TestCase):
    def test_hors_corpus_regarde_le_meilleur_passage_et_juge_hors_corpus_une_recherche_sans_resultat(self):
        self.assertFalse(hors_corpus([resultat(0.888), resultat(0.7)], 0.81))  # seuil en argument : le test ne dépend pas de SEUIL
        self.assertTrue(hors_corpus([resultat(0.799)], 0.81))
        self.assertTrue(hors_corpus([]))
        self.assertFalse(hors_corpus([resultat(0.799)], 0.75))
        self.assertTrue(0 < SEUIL < 1)

    def test_appuyee_demande_une_citation_retrouvee_quand_il_y_a_des_extraits_un_numero_cite_sinon(self):
        self.assertTrue(appuyee([1], [CitationVerifiee(1, "Trois jours.", True)]))
        self.assertFalse(appuyee([1], [CitationVerifiee(1, "Quatre jours.", False)]))
        self.assertTrue(appuyee([2], []))
        self.assertFalse(appuyee([], []))


if __name__ == "__main__":
    unittest.main()
