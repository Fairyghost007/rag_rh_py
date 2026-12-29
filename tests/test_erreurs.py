# Tests de l'analyse des erreurs : chaque problème rangé à la première étape où il apparaît. Lancement : python -m unittest
import unittest

from src.eval.erreurs import classer, prioriser

question = {
    "id": "Q05", "question": "Quel plafond à Berlin ?", "categorie": "couverte", "origine": "ecrite",
    "reponse": "Frais réels.", "passages": {"GRP-TRV-01#10": 2, "POL-NF-01#2": 1},
}


def rhea(trouves, envoyes, abstention=None):
    return {
        "id": "Q05", "question": "", "date": "2026-10-08",
        "trouves": [{"id": id_, "score": 0.9} for id_ in trouves],
        "passages": [{"numero": i + 1, "id": id_, "texte": ""} for i, id_ in enumerate(envoyes)],
        "texte": "", "sources": [], "abstention": abstention, "duree": 1,
    }


def bilan(changes=None):
    return {
        "id": "Q05", "categorie": "couverte", "origine": "ecrite", "abstention": None, "recuperation": None,
        "fidelite": True, "pertinence": True, "exactitude": True,
        "citations": {"rappel": 1, "precision": 1, "sourceAttendue": True, "nonEtablies": 0},
        "reussie": True, **(changes or {}),
    }


class TestErreurs(unittest.TestCase):
    def test_une_erreur_est_rangee_a_la_premiere_etape_ou_le_passage_se_perd(self):
        ratee = bilan({"exactitude": False, "reussie": False})
        self.assertEqual(classer(question, rhea(["FAQ-RH#19", "POL-NF-01#2"], ["FAQ-RH#19", "POL-NF-01#2"]), ratee), "recuperation")
        self.assertEqual(classer(question, rhea(["FAQ-RH#19", "GRP-TRV-01#10"], ["FAQ-RH#19"]), ratee), "budget")
        abstenue = bilan({"abstention": "sans-source", "exactitude": None, "citations": None, "reussie": False})
        self.assertEqual(classer(question, rhea(["GRP-TRV-01#10"], ["GRP-TRV-01#10"], "sans-source"), abstenue), "abstention")
        self.assertEqual(classer(question, rhea(["GRP-TRV-01#10"], ["GRP-TRV-01#10"]), ratee), "generation")

    def test_trouve_mais_arretee_avant_le_llm_est_une_abstention_pas_un_budget(self):
        arretee = bilan({"abstention": "avant-llm", "fidelite": None, "pertinence": None, "exactitude": None, "citations": None, "reussie": False})
        self.assertEqual(classer(question, rhea(["GRP-TRV-01#10"], [], "avant-llm"), arretee), "abstention")

    def test_une_reponse_juste_peut_avoir_des_citations_a_revoir(self):
        envoye = rhea(["GRP-TRV-01#10"], ["GRP-TRV-01#10"])
        self.assertEqual(classer(question, envoye, bilan({"citations": {"rappel": 0.5, "precision": 0.5, "sourceAttendue": True, "nonEtablies": 1}})), "citations")
        self.assertIsNone(classer(question, envoye, bilan({"citations": {"rappel": 0.5, "precision": 1, "sourceAttendue": True, "nonEtablies": 0}})))
        self.assertIsNone(classer(question, envoye, bilan()))

    def test_une_reponse_a_une_question_hors_corpus_est_une_reponse_a_tort(self):
        hors = {"id": "Q31", "question": "Quelle météo ?", "categorie": "hors-corpus", "origine": "ecrite"}
        sans_bilan = bilan({"categorie": "hors-corpus", "citations": None})
        self.assertEqual(classer(hors, rhea([], []), sans_bilan), "reponse-a-tort")
        self.assertIsNone(classer(hors, rhea([], [], "avant-llm"), sans_bilan))

    def test_les_etapes_qui_font_rater_le_plus_passent_devant(self):
        priorites = prioriser([
            {"id": "Q18", "etape": "citations", "ratee": False},
            {"id": "Q10", "etape": "citations", "ratee": False},
            {"id": "Q26", "etape": "citations", "ratee": False},
            {"id": "Q05", "etape": "recuperation", "ratee": True},
            {"id": "Q27", "etape": "recuperation", "ratee": False},
            {"id": "Q24", "etape": "budget", "ratee": True},
        ])
        self.assertEqual([p["etape"] for p in priorites], ["recuperation", "budget", "citations"])
        self.assertEqual(priorites[0], {"etape": "recuperation", "questions": ["Q05", "Q27"], "ratees": 1})


if __name__ == "__main__":
    unittest.main()
