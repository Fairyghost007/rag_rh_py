# Tests de l'indexation incrémentale : le plan, calculé à partir des empreintes, sans base. Lancement : python -m unittest
import unittest

from src.stockage.incremental import Empreintes, planifier

EN_BASE = [
    Empreintes("FAQ-RH#2", "t1", "m1"),
    Empreintes("FAQ-RH#19", "t2", "m1"),
    Empreintes("POL-TT-01#8", "t3", "m2"),
    Empreintes("INT-ANCIEN#1", "t4", "m3"),
]


class TestIncremental(unittest.TestCase):
    def test_planifier_ne_garde_que_la_difference_entre_les_chunks_voulus_et_la_base(self):
        voulus = [
            Empreintes("FAQ-RH#2", "t1", "m1"),  # inchangé
            Empreintes("FAQ-RH#19", "t2-modifie", "m1"),  # texte modifié
            Empreintes("POL-TT-01#8", "t3", "m2-date-de-fin"),  # métadonnées seules
            Empreintes("FAQ-RH#61", "t5", "m1"),  # nouveau
        ]
        plan = planifier(voulus, EN_BASE)
        self.assertEqual([v.id for v in plan.a_vectoriser], ["FAQ-RH#19", "FAQ-RH#61"])
        self.assertEqual([v.id for v in plan.a_mettre_a_jour], ["POL-TT-01#8"])
        self.assertEqual(plan.a_supprimer, ["INT-ANCIEN#1"])
        self.assertEqual(plan.inchanges, 1)

    def test_planifier_sur_une_base_vide_tout_est_a_vectoriser(self):
        plan = planifier(EN_BASE, [])
        self.assertEqual(len(plan.a_vectoriser), 4)
        self.assertEqual([len(plan.a_mettre_a_jour), len(plan.a_supprimer), plan.inchanges], [0, 0, 0])

    def test_un_texte_et_des_metadonnees_modifies_ensemble_vectorise_une_seule_fois(self):
        plan = planifier([Empreintes("FAQ-RH#2", "autre", "autre")], EN_BASE[:1])
        self.assertEqual([len(plan.a_vectoriser), len(plan.a_mettre_a_jour)], [1, 0])


if __name__ == "__main__":
    unittest.main()
