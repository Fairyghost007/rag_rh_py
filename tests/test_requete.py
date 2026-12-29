# Tests de ce que le LLM fait de la question avant la recherche. Lancement : python -m unittest
import unittest

from src.llm import ReponseLlm, Usage
from src.recherche.conversation import condenser
from src.recherche.filtres_extraits import a_des_indices, extraire_filtres
from src.recherche.transformations import transformer


def faux_llm(*reponses):
    reponses = list(reponses)
    recus = []

    def llm(debut, fin):
        recus.append(fin)
        return ReponseLlm(reponses[0] if len(reponses) == 1 else reponses.pop(0), Usage(0, 0, 0))

    return llm, recus


class TestRequete(unittest.TestCase):
    def test_transformer_requetes_du_llm_ou_question_telle_quelle(self):
        llm, _ = faux_llm('{"requetes": ["jours de télétravail par semaine", "nombre de jours en télétravail"]}')
        self.assertEqual(transformer("tt combien ?", "multiplier", llm), ["jours de télétravail par semaine", "nombre de jours en télétravail"])
        hyde, _ = faux_llm('{"requetes": ["Les RTT se posent dans l\'espace RH.", "Le manager les valide."]}')
        self.assertEqual(transformer("rtt ?", "hyde", hyde), ["Les RTT se posent dans l'espace RH. Le manager les valide."])
        illisible, recus = faux_llm("je ne sais pas", "toujours pas")
        self.assertEqual(transformer("tt combien ?", "reecrire", illisible), ["tt combien ?"])
        self.assertEqual(len(recus), 2)

    def test_filtres_extraits_une_date_ou_un_type_sinon_aucun_appel(self):
        sans_indice, recus = faux_llm()
        self.assertEqual(extraire_filtres("Combien de jours de congé pour mon mariage ?", "2026-10-10", sans_indice), {})
        self.assertEqual(recus, [])
        llm, _ = faux_llm('{"date": "2026-01-15", "types": null}')
        self.assertEqual(extraire_filtres("Combien de jours de télétravail en janvier 2026 ?", "2026-10-10", llm), {"enVigueurLe": "2026-01-15"})
        type_llm, _ = faux_llm('{"date": null, "types": ["faq"]}')
        self.assertEqual(extraire_filtres("Que dit la FAQ sur la mutuelle ?", "2026-10-10", type_llm), {"types": ["faq"]})

    def test_filtres_extraits_reponse_hors_schema_ajoute_rien(self):
        llm, _ = faux_llm('{"date": null, "types": ["ticket"]}', '{"date": "janvier 2026", "types": null}')
        self.assertEqual(extraire_filtres("Selon la FAQ, en janvier 2026 ?", "2026-10-10", llm), {})
        vide, _ = faux_llm('{"date": "2025-06-30", "types": []}')
        self.assertEqual(extraire_filtres("En 2025, combien pour un siège ?", "2026-10-10", vide), {"enVigueurLe": "2025-06-30"})

    def test_filtres_extraits_mots_entiers_seulement(self):
        self.assertFalse(a_des_indices("Combien de jours de télétravail ai-je par semaine ?"))
        self.assertFalse(a_des_indices("Mon ancienneté compte-t-elle pour les avantages ?"))
        self.assertTrue(a_des_indices("Qu'avait-on en mai 2025 ?"))
        self.assertTrue(a_des_indices("Combien l'an dernier ?"))
        self.assertTrue(a_des_indices("Que dit la FAQ ?"))

    def test_condenser(self):
        premiere, recus = faux_llm()
        self.assertEqual(condenser("Combien de RTT ai-je par an ?", [], premiere), "Combien de RTT ai-je par an ?")
        self.assertEqual(recus, [])
        historique = [{"question": "Combien de RTT ai-je par an ?", "reponse": "10 jours par an pour un temps plein."}]
        llm, recus = faux_llm('{"question": "Combien de RTT ai-je par an à 80 % ?"}')
        self.assertEqual(condenser("Et à 80 % ?", historique, llm), "Combien de RTT ai-je par an à 80 % ?")
        self.assertIn("Salarié : Combien de RTT ai-je par an ?", recus[0])
        historique5 = [{"question": f"question {i + 1}", "reponse": f"réponse {i + 1}"} for i in range(5)]
        illisible, recus = faux_llm("pas du JSON", "toujours pas")
        self.assertEqual(condenser("Et après ?", historique5, illisible), "Et après ?")
        self.assertNotIn("question 2", recus[0])
        self.assertIn("question 3", recus[0])


if __name__ == "__main__":
    unittest.main()
