# Tests du jeu « au-delà du texte » : le fichier est valide, et la vérification mécanique des réponses ne se trompe
# ni sur les accents, ni sur les nombres, en chiffres ou en lettres. Pas de LLM. Lancement : python -m unittest
import unittest

from src.eval.au_dela import contient, lire_jeu_au_dela, verdict


class TestAuDela(unittest.TestCase):
    def test_jeu_valide_avec_identifiants_uniques_et_chaque_famille(self):
        jeu = lire_jeu_au_dela()
        self.assertEqual(len({q["id"] for q in jeu}), len(jeu))
        for famille in ("locale", "relationnelle", "statistique", "visuelle", "globale"):
            self.assertTrue(any(q["famille"] == famille for q in jeu), famille)
        self.assertTrue(all(not q.get("attendu") and not q.get("interdit") for q in jeu if q["famille"] == "globale"))

    def test_contient_ignore_accents_majuscules_et_virgule_decimale(self):
        self.assertTrue(contient("Votre manager est EVA GUERIN.", "Eva Guérin"))
        self.assertTrue(contient("En moyenne 4.3 jours.", "4,3"))
        self.assertTrue(contient("En moyenne 4,3 jours.", "4,3"))
        self.assertFalse(contient("En moyenne 4,35 jours.", "4,3"))

    def test_contient_cherche_un_nombre_entier_pas_un_morceau(self):
        self.assertTrue(contient("Il vous reste 9 jours de RTT.", "9"))
        self.assertFalse(contient("Votre équipe a 96 jours.", "9"))
        self.assertFalse(contient("Depuis 2019.", "9"))
        self.assertFalse(contient("Il en reste 9,5.", "9"))
        self.assertTrue(contient("Il y a 11 salariés.", "11"))
        self.assertFalse(contient("Le site compte 110 salariés.", "11"))
        self.assertTrue(contient("Onze salariés sont concernés.", "11"))
        self.assertTrue(contient("Votre équipe a quatre-vingt-seize jours, pour neuf personnes.", "96"))
        self.assertTrue(contient("Vingt et un salariés.", "21"))
        self.assertTrue(contient("Sous trente jours.", "30 jours"))
        self.assertFalse(contient("Votre équipe a quatre-vingt-seize jours, soit dix-neuf semaines.", "9"))
        self.assertFalse(contient("Le site compte cent onze salariés, au onzième étage.", "11"))

    def test_verdict_tous_les_attendus_aucun_interdit(self):
        q = {"id": "R1", "famille": "relationnelle", "question": "?", "attendu": ["Sylvain Rousseau"]}
        self.assertEqual(verdict(q, "Votre manager est Sylvain Rousseau."), "réussie")
        self.assertEqual(verdict(q, "Je ne sais pas."), "manquée")
        variantes = {"id": "L1", "famille": "locale", "question": "?", "attendu": ["trois|3"]}
        self.assertEqual(verdict(variantes, "Jusqu'à 3 jours par semaine."), "réussie")
        self.assertEqual(verdict(variantes, "Jusqu'à trois jours par semaine."), "réussie")
        interdite = {"id": "S7", "famille": "statistique", "question": "?", "interdit": ["11"]}
        self.assertEqual(verdict(interdite, "Vous ne voyez que vos propres données."), "réussie")
        self.assertEqual(verdict(interdite, "11 salariés sont concernés."), "manquée")
        self.assertEqual(verdict(interdite, "Onze salariés sont concernés."), "manquée")
        self.assertEqual(verdict({"id": "G1", "famille": "globale", "question": "?"}, "…"), "non notée")


if __name__ == "__main__":
    unittest.main()
