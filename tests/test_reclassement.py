# Tests du reclassement, avec des passages écrits à la main et un faux LLM. Lancement : python -m unittest
import unittest

from src.llm import ReponseLlm, Usage
from src.recherche.rerank import par_le_llm, reclasser


def passage(id_, score=0.5):
    return {"id": id_, "document": id_.split("#")[0], "titres": [id_], "texte": f"texte de {id_}", "score": score}


ids = lambda resultats: [r["id"] for r in resultats]  # noqa: E731


def faux_llm(reponses):
    recus = []

    def llm(debut, fin):
        recus.append(fin)
        return ReponseLlm(reponses.pop(0), Usage(0, 0, 0))

    return llm, recus


class TestReclassement(unittest.TestCase):
    def test_reclasser_trie_par_note_sans_toucher_au_score(self):
        notes = lambda q, passages: [{"A#1": 0.1, "B#1": 0.9, "C#1": 0.5}[p["id"]] for p in passages]  # noqa: E731
        resultats = reclasser("question", [passage("A#1", 0.8), passage("B#1", 0.6), passage("C#1", 0.7)], notes, 2)
        self.assertEqual(ids(resultats), ["B#1", "C#1"])
        self.assertEqual(resultats[0]["score"], 0.6)
        self.assertEqual(reclasser("question", [], notes, 2), [])

    def test_le_llm_classe_par_liste_les_numeros_inconnus_ou_repetes_sont_ignores(self):
        llm, _ = faux_llm(['{"ordre": [3, 9, 1, 3]}'])
        resultats = reclasser("question", [passage("A#1"), passage("B#1"), passage("C#1")], par_le_llm(llm), 3)
        self.assertEqual(ids(resultats), ["C#1", "A#1", "B#1"])
        boucle, _ = faux_llm(['{"ordre": [9, 9, 9, 9, 2]}'])
        self.assertEqual(ids(reclasser("question", [passage("A#1"), passage("B#1"), passage("C#1")], par_le_llm(boucle), 3)), ["B#1", "A#1", "C#1"])

    def test_le_llm_ne_lit_que_les_premiers_candidats(self):
        llm, recus = faux_llm(['{"ordre": [2, 1]}'])
        resultats = reclasser("question", [passage("A#1"), passage("B#1"), passage("C#1")], par_le_llm(llm, 2), 3)
        self.assertEqual(ids(resultats), ["B#1", "A#1", "C#1"])
        self.assertNotIn("C#1", recus[0])


if __name__ == "__main__":
    unittest.main()
