# Tests de la recherche en mémoire et du cache de vecteurs. Lancement : python -m unittest
import math
import tempfile
import unittest
from pathlib import Path

from src.corpus.faq import charger_faq
from src.recherche.memoire import Passage, PassageVectorise, indexer, top_k

# Un petit index en deux dimensions, avec des vecteurs de longueur 1
INDEX = [
    PassageVectorise("a", "télétravail", [1, 0]),
    PassageVectorise("b", "congés", [0, 1]),
    PassageVectorise("c", "télétravail et congés", [math.sqrt(0.5), math.sqrt(0.5)]),
]


class TestMemoire(unittest.TestCase):
    def test_top_k_classe_du_plus_proche_au_moins_proche_et_garde_k_passages(self):
        resultats = top_k([1, 0], INDEX, 2)
        self.assertEqual([r.id for r in resultats], ["a", "c"])
        self.assertEqual(resultats[0].score, 1)

    def test_top_k_ecarte_les_passages_sous_le_score_minimal(self):
        self.assertEqual([r.id for r in top_k([1, 0], INDEX, 3, 0.5)], ["a", "c"])
        self.assertEqual(top_k([-1, 0], INDEX, 3, 0.5), [])

    def test_indexer_ne_recalcule_que_les_textes_nouveaux_ou_modifies(self):
        with tempfile.TemporaryDirectory() as dossier:
            fichier_cache = str(Path(dossier) / "cache.json")
            envoyes = []

            def faux_embedder(textes, usage):
                envoyes.extend(textes)
                return [[len(t), 1] for t in textes]

            indexer([Passage("1", "un"), Passage("2", "deux")], faux_embedder, fichier_cache)
            self.assertEqual(envoyes, ["un", "deux"])

            envoyes.clear()
            resultat = indexer([Passage("1", "un"), Passage("2", "deux !")], faux_embedder, fichier_cache)
            self.assertEqual(envoyes, ["deux !"])  # « un » vient du cache
            self.assertEqual([p.vecteur for p in resultat], [[2, 1], [6, 1]])

    def test_la_faq_se_lit_en_entrees_question_et_reponse(self):
        faq = charger_faq()
        self.assertGreaterEqual(len(faq), 30)
        self.assertEqual(faq[0].id, "FAQ-RH#1")
        self.assertRegex(faq[0].question, "télétravail")
        self.assertTrue(all(e.question.endswith("?") and e.reponse for e in faq))


if __name__ == "__main__":
    unittest.main()