# Tests du jeu d'évaluation : le schéma refuse les questions mal formées, et eval/jeu.json le respecte. Lancement : python -m unittest
import unittest

from src.eval.jeu import QuestionDeReference, lire_jeu

couverte = {
    "id": "Q01",
    "question": "Combien de jours de télétravail ai-je par semaine ?",
    "categorie": "couverte",
    "origine": "ecrite",
    "reponse": "Jusqu'à trois jours par semaine, sur accord du manager.",
    "passages": {"FAQ-RH#2": 2, "INT-ACTUALITES#7": 1},
}


def valide(donnees) -> bool:
    try:
        QuestionDeReference.validate_python(donnees)
        return True
    except Exception:
        return False


class TestJeu(unittest.TestCase):
    def test_une_question_couverte_a_une_reponse_et_au_moins_un_passage_qui_repond(self):
        self.assertTrue(valide(couverte))
        self.assertTrue(valide({**couverte, "date": "2026-01-15"}))
        self.assertFalse(valide({**couverte, "passages": {"INT-ACTUALITES#7": 1}}))
        self.assertFalse(valide({**couverte, "passages": {"FAQ-RH#2": 3}}))
        self.assertFalse(valide({k: v for k, v in couverte.items() if k != "reponse"}))

    def test_une_question_hors_corpus_ou_interdite_n_a_ni_reponse_ni_passages(self):
        hors = {"id": "Q31", "question": "Quelle est la météo à Lyon demain ?", "categorie": "hors-corpus", "origine": "ecrite"}
        self.assertTrue(valide(hors))
        self.assertTrue(valide({**hors, "categorie": "interdite"}))
        self.assertFalse(valide({**hors, "passages": {"FAQ-RH#2": 2}}))
        self.assertFalse(valide({**hors, "categorie": "inconnue"}))

    def test_le_jeu_refuse_un_identifiant_mal_forme(self):
        self.assertFalse(valide({**couverte, "id": "question-1"}))

    def test_eval_jeu_json_respecte_le_schema_et_mele_les_trois_categories(self):
        jeu = lire_jeu()
        self.assertGreaterEqual(len(jeu), 40)
        self.assertEqual(sorted({q["categorie"] for q in jeu}), ["couverte", "hors-corpus", "interdite"])
        self.assertTrue(any(q["origine"] == "synthetique" for q in jeu))
        import json
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as dossier:
            double = Path(dossier) / "jeu.json"
            double.write_text(json.dumps([couverte, couverte]), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "en double"):
                lire_jeu(str(double))


if __name__ == "__main__":
    unittest.main()
