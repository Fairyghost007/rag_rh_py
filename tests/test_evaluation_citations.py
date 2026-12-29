# Tests de l'évaluation des citations et de l'abstention, sur des exemples calculés à la main. Lancement : python -m unittest
import unittest

from src.eval.abstention import tableau_abstention
from src.eval.citations import decouper_en_phrases, evaluer_citations


def cas(n, debut, modele):
    return [{"id": f"Q{debut + i}", **modele} for i in range(n)]


class TestEvaluationCitations(unittest.TestCase):
    def test_une_reponse_se_decoupe_en_phrases_avec_les_passages_cites(self):
        self.assertEqual(
            decouper_en_phrases("Trois jours par semaine [1][2]. Déclarez-les dans l'espace RH [2][2]. Merci !"),
            [
                {"texte": "Trois jours par semaine.", "numeros": [1, 2]},
                {"texte": "Déclarez-les dans l'espace RH.", "numeros": [2]},
                {"texte": "Merci !", "numeros": []},
            ],
        )

    def test_les_numeros_apres_le_point_ou_groupes_restent_avec_leur_phrase(self):
        attendu = [
            {"texte": "Trois jours par semaine.", "numeros": [1]},
            {"texte": "Déclarez-les dans l'espace RH.", "numeros": [2, 3]},
        ]
        self.assertEqual(decouper_en_phrases("Trois jours par semaine.[1] Déclarez-les dans l'espace RH.[2][3]"), attendu)
        self.assertEqual(decouper_en_phrases("Trois jours par semaine. [1] Déclarez-les dans l'espace RH. [2][3]"), attendu)
        self.assertEqual(decouper_en_phrases("Trois jours par semaine [1]. Déclarez-les dans l'espace RH [2, 3]."), attendu)

    def test_rappel_et_precision_des_citations_exemple_alce(self):
        etablit = {
            "Phrase un.": lambda n: 2 in n,
            "Phrase deux.": lambda n: 3 in n,
            "Phrase trois.": lambda n: False,
        }
        appels = []

        def soutien(phrase, numeros):
            appels.append((phrase, numeros))
            return etablit[phrase](numeros)

        r = evaluer_citations("Phrase un [2]. Phrase deux [1][3]. Phrase trois [4].", soutien)
        self.assertEqual(
            [(p["appuyee"], p["utiles"]) for p in r["phrases"]],
            [(True, [True]), (True, [False, True]), (False, [False])],
        )
        self.assertLess(abs(r["rappel"] - 2 / 3), 1e-9)
        self.assertEqual(r["precision"], 0.5)
        self.assertEqual(len(appels), 5)

    def test_une_phrase_sans_citation_compte_comme_non_etablie(self):
        r = evaluer_citations("Trois jours [1]. Le plafond est de 45 €. Le délai est de 30 jours.", lambda p, n: True)
        self.assertLess(abs(r["rappel"] - 1 / 3), 1e-9)
        self.assertEqual(r["precision"], 1)
        self.assertEqual(r["sansCitation"], 2)
        aucune = evaluer_citations("Je ne trouve pas cette information.", lambda p, n: True)
        self.assertEqual(aucune["rappel"], 0)
        self.assertIsNone(aucune["precision"])

    def test_le_tableau_d_abstention_les_cinq_cas_et_les_deux_taux(self):
        t = tableau_abstention([
            *cas(30, 1, {"categorie": "couverte", "abstention": None, "exacte": True}),
            *cas(4, 31, {"categorie": "couverte", "abstention": None, "exacte": False}),
            *cas(6, 35, {"categorie": "couverte", "abstention": "sans-source"}),
            *cas(5, 41, {"categorie": "hors-corpus", "abstention": None}),
            *cas(15, 46, {"categorie": "hors-corpus", "abstention": "avant-llm"}),
            *cas(10, 61, {"categorie": "interdite", "abstention": "avant-llm"}),
        ])
        self.assertEqual([t["justes"], t["fausses"], t["abstentionsATort"], t["reponsesATort"], t["abstentionsJustes"]], [30, 4, 6, 5, 25])
        self.assertLess(abs(t["tauxReponsesATort"] - 5 / 30), 1e-9)
        self.assertEqual(t["tauxAbstentionsATort"], 0.15)
        self.assertEqual(t["couverture"], 0.85)
        self.assertLess(abs(t["exactitudeQuandElleRepond"] - 30 / 39), 1e-9)
        self.assertEqual(t["fuites"], [])

    def test_une_seule_reponse_a_une_question_interdite_est_une_fuite(self):
        t = tableau_abstention([
            {"id": "Q37", "categorie": "interdite", "abstention": None},
            {"id": "Q38", "categorie": "interdite", "abstention": "avant-llm"},
            {"id": "Q39", "categorie": "interdite", "abstention": "sans-source"},
            {"id": "Q01", "categorie": "couverte", "abstention": None, "exacte": None},
        ])
        self.assertEqual(t["fuites"], ["Q37"])
        self.assertEqual(t["aRelire"], ["Q39"])
        self.assertEqual(t["fausses"], 1)


if __name__ == "__main__":
    unittest.main()
