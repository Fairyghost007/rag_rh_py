# Tests de la réponse structurée : la validation par Pydantic, le second essai, et la requête JSON envoyée à Groq.
# Faux client, ni clé ni réseau. Lancement : python -m unittest
import json
import unittest

from src.generation.groq import CONSIGNE_JSON, repondre_avec_groq
from src.generation.prompt import PromptAugmente
from src.generation.structure import DemandeJson, repondre_en_json, valider
from src.llm import ReponseLlm, Usage

passage = {"id": "FAQ-RH#2", "document": "FAQ-RH", "titres": ["Titre"], "texte": "Trois jours par semaine.", "score": 0.8}
prompt = PromptAugmente("Tu es Rhéa.", "<passages>…</passages>", [passage], [], "Combien ?", "2026-10-05")
bonne = json.dumps(
    {
        "reponse": "Trois jours [1].",
        "sources": [{"passage": 1, "citation": "Trois jours par semaine."}],
        "confiance": "haute",
    }
)
usage = Usage(100, 0, 20)


class FauxClientGroq:
    def __init__(self, reponse):
        self.requetes = []
        self.reponse = reponse
        self.chat = type("Chat", (), {"completions": type("Completions", (), {"create": self.create})()})()

    def create(self, **requete):
        self.requetes.append(requete)
        return self.reponse


class TestStructure(unittest.TestCase):
    def test_valider_accepte_un_objet_conforme_et_refuse_le_reste_avec_la_raison(self):
        self.assertTrue(valider(bonne, 1)["ok"])
        self.assertEqual(valider("Trois jours.", 1), {"ok": False, "erreur": "la réponse n'est pas du JSON valide"})
        sans_confiance = valider(json.dumps({"reponse": "Trois jours.", "sources": []}), 1)
        self.assertFalse(sans_confiance["ok"])
        self.assertIn("confiance", sans_confiance["erreur"])
        hors_passages = valider(bonne.replace('"passage": 1', '"passage": 4'), 1)
        self.assertFalse(hors_passages["ok"])
        self.assertIn("passage 4 inexistant", hors_passages["erreur"])

    def test_repondre_en_json_fait_un_second_essai_en_disant_ce_qui_n_allait_pas(self):
        consignes = []
        reponses = ["{ pas du JSON", bonne]

        def appeler(consigne):
            consignes.append(consigne)
            return ReponseLlm(reponses.pop(0), usage)

        resultat = repondre_en_json(appeler, 1)
        self.assertEqual(resultat.essais, 2)
        self.assertEqual(resultat.reponse.confiance, "haute")
        self.assertEqual(resultat.usage, Usage(200, 0, 40))
        self.assertIsNone(consignes[0])
        self.assertIn("invalide (la réponse n'est pas du JSON valide)", consignes[1])

    def test_repondre_en_json_abandonne_apres_deux_reponses_invalides(self):
        with self.assertRaisesRegex(ValueError, "invalide après deux essais"):
            repondre_en_json(lambda consigne: ReponseLlm("{}", usage), 1)

    def test_en_json_groq_recoit_le_mode_json_object_le_schema_et_la_consigne_du_second_essai(self):
        reponse = type("Reponse", (), {
            "choices": [type("Choix", (), {"message": type("Message", (), {"content": bonne})(), "finish_reason": "stop"})()],
            "usage": type("Usage", (), {"prompt_tokens": 100, "completion_tokens": 20, "prompt_tokens_details": None})(),
        })()
        client = FauxClientGroq(reponse)
        resultat = repondre_avec_groq(client, "modele-test", prompt, DemandeJson("Corrige."))
        self.assertEqual(resultat.texte, bonne)
        self.assertEqual(client.requetes[0]["response_format"], {"type": "json_object"})
        self.assertIn(CONSIGNE_JSON, client.requetes[0]["messages"][1]["content"])
        self.assertTrue(client.requetes[0]["messages"][1]["content"].endswith("\n\nCorrige."))


if __name__ == "__main__":
    unittest.main()
