# Tests du juge et de sa calibration, avec un faux LLM : ni clé ni réseau. Lancement : python -m unittest
import unittest

from src.eval.calibration import comparer
from src.eval.juge import CRITERES, juger
from src.eval.reponses import empreinte
from src.eval.statistiques import wilson
from src.llm import ReponseLlm, Usage

usage = Usage(100, 0, 20)


def faux_llm(textes):
    recus = []

    def llm(debut, fin):
        recus.append(fin)
        return ReponseLlm(textes[len(recus) - 1], usage)

    return llm, recus


a_juger = {
    "question": "Combien de jours de télétravail ai-je par semaine ?",
    "reponse": "Jusqu'à trois jours par semaine, sur accord de votre manager [1].",
    "passages": [{"numero": 1, "texte": "Depuis le 1er mars 2026, vous pouvez télétravailler jusqu'à trois jours par semaine."}],
    "reference": "Jusqu'à trois jours par semaine depuis le 1er mars 2026, sur accord du manager.",
}


class TestJuge(unittest.TestCase):
    def test_le_juge_lit_le_verdict_et_sa_raison_meme_entoures_de_texte(self):
        llm, _ = faux_llm(['Voici mon analyse :\n```json\n{"raison": "Le passage 1 donne trois jours.", "verdict": "oui"}\n```'])
        j = juger(llm, "fidelite", a_juger)
        self.assertEqual(j.verdict, True)
        self.assertEqual(j.raison, "Le passage 1 donne trois jours.")
        self.assertEqual(j.essais, 1)

    def test_un_verdict_illisible_est_redemande_une_fois_puis_compte_comme_non_juge(self):
        llm, recus = faux_llm(["Oui, c'est fidèle.", '{"raison": "Trois jours, comme le passage.", "verdict": "non"}'])
        j = juger(llm, "exactitude", a_juger)
        self.assertEqual(j.verdict, False)
        self.assertEqual(j.essais, 2)
        self.assertIn("Attention", recus[1])
        self.assertEqual(j.usage.entree, 200)
        jamais, _ = faux_llm(["Oui.", '{"verdict": "peut-être"}'])
        self.assertIsNone(juger(jamais, "pertinence", a_juger).verdict)

    def test_chaque_critere_montre_au_juge_ce_dont_il_a_besoin(self):
        fidelite = CRITERES["fidelite"]["donnees"](a_juger)
        self.assertIn('<passage numero="1">', fidelite)
        self.assertNotIn("<reference>", fidelite)
        self.assertNotIn("<passages>", CRITERES["pertinence"]["donnees"](a_juger))
        self.assertIn("<reference>\nJusqu'à trois jours", CRITERES["exactitude"]["donnees"](a_juger))

    def test_comparer_accord_matrice_et_kappa_de_cohen(self):
        reference = [True] * 6 + [False] * 4
        juge = [True] * 5 + [False, True] + [False] * 3
        c = comparer([{"reference": r, "juge": j} for r, j in zip(reference, juge)])
        self.assertEqual([c["vraiOui"], c["fauxNon"], c["fauxOui"], c["vraiNon"]], [5, 1, 1, 3])
        self.assertEqual(c["accord"], 0.8)
        self.assertLess(abs(c["kappa"] - 0.583), 1e-3)

    def test_un_juge_qui_dit_toujours_oui_peut_avoir_90_pourcent_d_accord_et_kappa_nul(self):
        paires = [{"reference": i < 9, "juge": True} for i in range(10)]
        c = comparer(paires)
        self.assertEqual(c["accord"], 0.9)
        self.assertEqual(c["kappa"], 0)
        self.assertIsNone(comparer([{"reference": True, "juge": True}])["kappa"])

    def test_lempreinte_d_une_reponse_change_des_qu_un_caractere_change(self):
        self.assertEqual(empreinte("abc"), "ba7816bf8f01")
        self.assertNotEqual(empreinte("Trois jours [1]."), empreinte("Trois jours [2]."))

    def test_l_intervalle_de_wilson_s_elargit_quand_on_a_peu_de_cas(self):
        sur40 = wilson(32, 40)
        self.assertLess(abs(sur40["bas"] - 0.652), 1e-3)
        self.assertLess(abs(sur40["haut"] - 0.895), 1e-3)
        sur30 = wilson(27, 30)
        self.assertEqual(round(100 * sur30["bas"]), 74)
        self.assertEqual(round(100 * sur30["haut"]), 97)
        sur300 = wilson(270, 300)
        self.assertLess(sur300["haut"] - sur300["bas"], sur30["haut"] - sur30["bas"])
        self.assertEqual(wilson(0, 0), {"bas": 0, "haut": 1})


if __name__ == "__main__":
    unittest.main()
