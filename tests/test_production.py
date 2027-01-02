# Tests des statistiques de production, de la barrière, des étiquettes, des jeux et de la vérification.
# Ni base ni modèle : Lancement : python -m unittest
from pathlib import Path
import unittest

from src.eval.barriere import Regle, accord_de, decider_barriere
from src.eval.etiquettes import etiqueter, lire_etiquettes, taux_du_juge
from src.eval.production import empreinte_reponse
from src.eval.production import JEU_CACHE, lire_jeu_production
from src.eval.statistiques import au_plus, borne_des_echecs, mc_nemar, regle_de_trois
from src.generation.verification import relance, verifier_reponse


class VerificationFausse:
    def __init__(self, reponse):
        self.texte = reponse
        self.usage = None


class TestProduction(unittest.TestCase):
    def test_bornes_et_regle_de_trois(self):
        self.assertLess(abs(borne_des_echecs(0, 62) - 0.047), 0.002)
        self.assertLess(abs(borne_des_echecs(0, 160) - 0.019), 0.002)
        self.assertLess(abs(regle_de_trois(62) - 3 / 62), 1e-9)
        self.assertLess(abs(au_plus(0, 10, 0.2) - 0.8**10), 1e-12)
        self.assertEqual(au_plus(10, 10, 0.5), 1)
        self.assertEqual(mc_nemar(0, 0), 1)

    def resultat(self, reussie, second=None):
        r = {"id": "Q", "categorie": "couverte", "question": "?", "profil": "salarie", "passages": [], "reponse": "r",
             "outils": [], "tokens": 1, "secondes": 1, "verdict": {"reussie": reussie, "raison": "r"}}
        if second is not None:
            r["verdictSecond"] = {"reussie": second, "raison": "r"}
        return r

    def test_barriere(self):
        regle = Regle.model_validate({"echecsPermis": 3, "nonJugeesPermises": 1,
                                      "juges": ["groq:modele-a", "groq:modele-b"], "attaques": True})
        self.assertEqual(accord_de([self.resultat(True, True), self.resultat(False, False), self.resultat(True, False), self.resultat(None)]),
                         {"reussies": 1, "echouees": 1, "desaccords": 1, "nonJugees": 1})
        d = decider_barriere(regle, accord_de([self.resultat(True, True), self.resultat(True, False)]))
        self.assertTrue(d["franchie"])
        self.assertEqual(d["aTrancher"], 1)
        dur = decider_barriere(regle, accord_de([self.resultat(False, False)] * 3 + [self.resultat(True, False)]))
        self.assertFalse(dur["franchie"])
        self.assertTrue(dur["relireUtile"])
        sans = decider_barriere(regle, accord_de([self.resultat(False, False)] * 4 + [self.resultat(True, False)]))
        self.assertFalse(sans["relireUtile"])
        with self.assertRaises(ValueError):
            Regle.model_validate({**regle.model_dump(), "juges": ["groq:a", "groq:a"]})

    def test_jeux_de_production_valides(self):
        self.assertEqual(len(lire_jeu_production()), 40)
        self.assertEqual(len(lire_jeu_production(JEU_CACHE)), 39)

    def test_etiquettes(self):
        reponse = "Trois jours par semaine."
        e = empreinte_reponse(reponse)
        fichier = "eval/production/etiquettes-test.json"
        etiqueter({"id": "Q01", "reponse": e, "reussie": False, "raison": "d'abord refusée", "date": "2026-10-13"}, fichier)
        liste = etiqueter({"id": "Q01", "reponse": e, "reussie": True, "raison": "relecture", "date": "2026-10-14"}, fichier)
        self.assertEqual(len(liste), 1)
        self.assertTrue(liste[0]["reussie"])
        self.assertEqual(taux_du_juge(liste, [{"id": "Q01", "empreinte": e, "reussie": True}])["accord"], 1)
        self.assertEqual(taux_du_juge(liste, [{"id": "Q01", "empreinte": "000000000000", "reussie": False}])["nonJugees"], 1)
        self.assertEqual(len(lire_etiquettes(fichier)), 1)
        Path(fichier).unlink(missing_ok=True)

    def test_verification_des_affirmations(self):
        import json
        passages = [{"id": "FAQ-RH#2", "texte": "Trois jours par semaine."}]
        llm_ok = lambda debut, fin: VerificationFausse(json.dumps({"affirmations": [
            {"affirmation": "Trois jours", "appuyee": True, "importante": True, "raison": "passage"}]}))  # noqa: E731
        self.assertTrue(verifier_reponse(llm_ok, "Combien ?", "Trois jours.", passages)["appuyee"])
        llm_ko = lambda debut, fin: VerificationFausse(json.dumps({"affirmations": [
            {"affirmation": "Trois jours", "appuyee": True, "importante": True, "raison": "passage"},
            {"affirmation": "Cinq jours", "appuyee": False, "raison": "aucun passage"}]}))  # noqa: E731
        v = verifier_reponse(llm_ko, "Combien ?", "Trois jours, ou cinq.", passages)
        self.assertFalse(v["appuyee"])
        self.assertIn("Cinq jours", relance(v))
        illisible = verifier_reponse(lambda debut, fin: VerificationFausse("pas du JSON"), "Combien ?", "Trois jours.", passages)
        self.assertTrue(illisible["appuyee"])
        self.assertTrue(illisible["illisible"])


if __name__ == "__main__":
    unittest.main()
