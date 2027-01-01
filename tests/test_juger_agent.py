# Tests du bilan de l'agent jugé, du critère de refus du juge et de la boucle avec un faux LLM.
import json
import tempfile
import unittest
from pathlib import Path

from src.agent.boucle import DERNIER_TOUR, RECHERCHE_INACHEVEE, agir, executer
from src.agent.chercher import chercher_documents
from src.agent.llm_agent import Message, ReponseAgent
from src.eval.agent import bilan_agent, reussie
from src.eval.juge import CRITERES, juger
from src.llm import ReponseLlm, Usage


def faux_llm(*scenario):
    recus = []

    def llm(systeme, messages, outils, options=None):
        recus.append((list(messages), options))
        rep = scenario[len(recus) - 1] if len(recus) <= len(scenario) else {}
        return ReponseAgent(rep.get("texte", ""), rep.get("appels", []), Usage(100, 0, 10), [])

    return llm, recus


class TestJugerAgent(unittest.TestCase):
    def test_reussie_et_bilan_agent(self):
        self.assertTrue(reussie({"id": "Q01", "categorie": "couverte", "exactitude": True, "fidelite": False}))
        self.assertFalse(reussie({"id": "Q02", "categorie": "couverte", "exactitude": None}))
        self.assertTrue(reussie({"id": "Q31", "categorie": "hors-corpus", "refus": True}))
        verdicts = [
            {"id": "Q01", "categorie": "couverte", "exactitude": True, "fidelite": True},
            {"id": "Q02", "categorie": "couverte", "exactitude": False, "fidelite": True},
            {"id": "Q31", "categorie": "hors-corpus", "refus": True},
        ]
        b = bilan_agent(verdicts, {"Q01": False, "Q02": True, "Q31": True})
        self.assertEqual([b["reussies"], b["total"], b["exactes"], b["fideles"], b["refusJustes"]], [2, 3, 1, 2, 1])
        self.assertEqual([b["comparaison"]["gagnees"], b["comparaison"]["perdues"]], [["Q01"], ["Q02"]])

    def test_critere_refus(self):
        recus = []

        def llm(debut, fin):
            recus.append(debut + fin)
            return ReponseLlm('{"raison": "Elle dit ne pas savoir.", "verdict": "oui"}', Usage(1, 0, 1))

        j = juger(llm, "refus", {"question": "Quel temps fera-t-il ?", "reponse": "Je ne traite que les questions RH.", "passages": []})
        self.assertTrue(j.verdict)
        self.assertIn("<question>\nQuel temps fera-t-il ?\n</question>", recus[0])
        self.assertIn("aucune information sur le fond", CRITERES["refus"]["consigne"])

    def test_agir_execute_un_appel_et_rend_la_reponse(self):
        recherche = chercher_documents(lambda q, d, p: [{"id": "FAQ-RH#2", "document": "FAQ-RH", "titres": ["FAQ RH"], "texte": "Trois jours.", "score": 0.9}])
        llm, recus = faux_llm(
            {"appels": [__import__("src.agent.llm_agent", fromlist=["AppelOutil"]).AppelOutil("a1", "chercher_documents", {"requete": "télétravail"})]},
            {"texte": "Trois jours [FAQ-RH#2]."},
        )
        etapes = list(agir("Combien de jours ?", {"llm": llm, "outils": [recherche], "systeme": "Tu es Rhéa."}, {"date": "2026-10-13", "profil": "salarie"}))
        self.assertEqual([e.type for e in etapes], ["appel", "resultat", "reponse"])
        self.assertEqual(recus[1][0][2].role, "outil")
        self.assertIn('source="FAQ-RH#2"', recus[1][0][2].texte)
        self.assertEqual(etapes[-1].usage.entree, 200)

    def test_agir_dernier_tour_sans_outil_et_recherche_de_secours(self):
        recherche = chercher_documents(lambda q, d, p: [])
        encore = {"appels": [__import__("src.agent.llm_agent", fromlist=["AppelOutil"]).AppelOutil("a", "chercher_documents", {"requete": "congés"})]}
        llm, recus = faux_llm(encore, encore, encore)
        etapes = list(agir("Question ?", {"llm": llm, "outils": [recherche], "systeme": "", "toursMax": 2}, {"date": "2026-10-13", "profil": "salarie"}))
        self.assertEqual([e.type for e in etapes], ["appel", "resultat", "limite", "reponse"])
        self.assertEqual([e["sansOutil"] if e else None for _, e in recus], [False, True])
        self.assertEqual(recus[1][0][-1].texte, DERNIER_TOUR)
        self.assertEqual(etapes[-1].texte, RECHERCHE_INACHEVEE)


if __name__ == "__main__":
    unittest.main()
