# Tests du diagnostic de la récupération, sur des exemples écrits à la main. Lancement : python -m unittest
import unittest

from src.eval.diagnostic import comparer_diagnostics, diagnostiquer, diagnostiquer_traces

notes = {"A": 2, "B": 1}


def question(id_, passages):
    return {"id": id_, "question": f"question {id_}", "categorie": "couverte", "origine": "ecrite", "reponse": "réponse", "passages": passages}


def fichier(candidats):
    return {
        "date": "2026-10-10", "embeddings": "test", "recherche": "test", "profondeur": 50,
        "traces": [
            {"id": id_, "question": f"question {id_}", "candidats": [{"id": c, "score": 0} for c in liste]}
            for id_, liste in candidats.items()
        ],
    }


class TestDiagnostic(unittest.TestCase):
    def test_trouve(self):
        self.assertEqual(diagnostiquer(["A", "X"], notes, 8), {"diagnostic": "trouve", "rang": 1, "devant": 0})
        self.assertEqual(diagnostiquer(["X", "B", "Y", "A"], notes, 8), {"diagnostic": "trouve", "rang": 4, "devant": 2})

    def test_noye(self):
        self.assertEqual(diagnostiquer(["X", "Y", "Z", "A"], notes, 8), {"diagnostic": "noye", "rang": 4, "devant": 3})

    def test_mal_classe_et_absent(self):
        self.assertEqual(diagnostiquer(["X", "Y", "A"], notes, 2), {"diagnostic": "mal-classe", "rang": 3, "devant": 2})
        self.assertEqual(diagnostiquer(["B", "X"], notes, 8), {"diagnostic": "absent", "rang": None, "devant": 0})
        self.assertEqual(diagnostiquer([], notes, 8)["diagnostic"], "absent")
        self.assertEqual(diagnostiquer(["toString"], notes, 8)["diagnostic"], "absent")

    def test_le_diagnostic_des_traces_ne_garde_que_les_questions_couvertes(self):
        jeu = [question("Q01", {"A": 2}), {"id": "Q31", "question": "météo", "categorie": "hors-corpus", "origine": "ecrite"}]
        lignes = diagnostiquer_traces(fichier({"Q01": ["A"], "Q31": ["X"]}), jeu, 8)
        self.assertEqual([l["id"] for l in lignes], ["Q01"])
        self.assertEqual(lignes[0]["mesures"]["succes"], 1)

    def test_comparer_deux_recherches(self):
        jeu = [question("Q01", {"A": 2}), question("Q02", {"C": 2}), question("Q03", {"D": 2})]
        avant = diagnostiquer_traces(fichier({"Q01": ["A"], "Q02": ["X", "C"], "Q03": ["D"]}), jeu, 1)
        apres = diagnostiquer_traces(fichier({"Q01": ["X", "A"], "Q02": ["C"], "Q03": ["D"]}), jeu, 1)
        c = comparer_diagnostics(avant, apres)
        self.assertEqual(c["gagnees"], ["Q02"])
        self.assertEqual(c["perdues"], ["Q01"])
        self.assertEqual([p["apres"]["id"] for p in c["changees"]], ["Q01", "Q02"])
        self.assertEqual(c["p"], 1)


if __name__ == "__main__":
    unittest.main()
