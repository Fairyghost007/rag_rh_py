# Tests de l'API en flux : les événements d'une question, le serveur HTTP, et le streaming de Groq.
# Faux LLM et fausse recherche : ni clé, ni base, ni réseau. Lancement : python -m unittest
import json
import re
import unittest

from fastapi.testclient import TestClient

from src.api.rhea import Dependances, repondre_en_flux
from src.api.serveur import creer_serveur, evenement_sse
from src.generation.generateur import MorceauCitation, MorceauFin, MorceauTexte
from src.generation.groq import streamer_avec_groq
from src.generation.prompt import PromptAugmente
from src.generation.systeme import PromptSysteme
from src.generation.citations import Citation
from src.llm import Usage

faq = {
    "id": "FAQ-RH#2",
    "document": "FAQ-RH",
    "titres": ["FAQ RH de Kalyo", "Télétravail"],
    "texte": "Jusqu'à trois jours par semaine.",
    "score": 0.888,
}
usage = Usage(900, 0, 12)
llm = lambda *morceaux: (lambda prompt: iter(morceaux))  # noqa: E731
dependances = lambda generer, score=0.888, budget=1500: Dependances(  # noqa: E731
    chercher=lambda question, date, profil: [{**faq, "score": score}],
    generer=generer,
    systeme=PromptSysteme("1", "Tu es Rhéa.", "abcd1234"),
    budget=budget,
    date=lambda: "2026-10-05",
    profil="salarie",
)
ENTETES_JSON = {"Content-Type": "application/json", "X-Matricule": "K0101"}


class TestApi(unittest.TestCase):
    def test_evenement_sse_ecrit_le_nom_les_donnees_en_json_sur_une_ligne_puis_une_ligne_vide(self):
        self.assertEqual(evenement_sse("texte", {"texte": "Trois"}), 'event: texte\ndata: {"texte": "Trois"}\n\n')

    def test_repondre_en_flux_envoie_le_texte_puis_les_sources_citees_puis_la_fin(self):
        generer = llm(MorceauTexte("Trois jours "), MorceauTexte("[1]."), MorceauFin(usage))
        liste = list(repondre_en_flux("Combien de jours ?", dependances(generer)))
        self.assertEqual([e["nom"] for e in liste], ["texte", "texte", "sources", "fin"])
        self.assertEqual(
            liste[2]["donnees"],
            [{"numero": 1, "source": "FAQ-RH#2", "titre": "FAQ RH de Kalyo > Télétravail", "extraits": []}],
        )
        self.assertEqual(liste[3]["donnees"], {"usage": usage.__dict__, "prompt": "v1 abcd1234"})

    def test_repondre_en_flux_s_abstient_sans_appeler_le_llm_sous_le_seuil_ou_sans_budget(self):
        appels = []

        def generer(prompt):
            appels.append(1)
            return iter([])

        loin = list(repondre_en_flux("Quelle météo ?", dependances(generer, 0.2)))
        self.assertEqual([e["nom"] for e in loin], ["abstention", "fin"])
        sans_passage = list(repondre_en_flux("Combien de jours ?", dependances(generer, 0.888, 5)))
        self.assertEqual([e["nom"] for e in sans_passage], ["abstention", "fin"])
        self.assertEqual(appels, [])

    def test_repondre_en_flux_demande_de_remplacer_une_reponse_sans_source_verifiable(self):
        sans_numero = list(repondre_en_flux("Rachat ?", dependances(llm(MorceauTexte("Je ne sais pas."), MorceauFin(usage)))))
        self.assertEqual([e["nom"] for e in sans_numero], ["texte", "sources", "abstention", "fin"])
        citation_fausse = llm(
            MorceauTexte("Quatre jours."),
            MorceauCitation(Citation(1, "Quatre jours par semaine.")),
            MorceauFin(usage),
        )
        liste = list(repondre_en_flux("Combien ?", dependances(citation_fausse)))
        self.assertEqual([e["nom"] for e in liste], ["texte", "sources", "abstention", "fin"])

    def test_repondre_en_flux_ignore_une_citation_qui_designe_un_passage_absent(self):
        hors_limites = llm(
            MorceauTexte("Trois jours [1]."),
            MorceauCitation(Citation(3, "?")),
            MorceauFin(usage),
        )
        liste = list(repondre_en_flux("Combien ?", dependances(hors_limites)))
        sources = next(e["donnees"] for e in liste if e["nom"] == "sources")
        self.assertEqual([s["numero"] for s in sources], [1])

    def test_le_serveur_repond_en_flux_refuse_une_question_vide_et_sert_la_page_de_chat(self):
        client = TestClient(creer_serveur(dependances(llm(MorceauTexte("Trois jours [1]."), MorceauFin(usage))), profil=lambda m: "salarie"))
        reponse = client.post("/ask", headers=ENTETES_JSON, json={"question": "Combien de jours ?"})
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse.headers["content-type"], "text/event-stream; charset=utf-8")
        self.assertTrue(reponse.text.startswith('event: texte\ndata: {"texte": "Trois jours [1]."}\n\n'))
        self.assertIn("event: sources\n", reponse.text)
        self.assertIn("event: fin\n", reponse.text)
        vide = client.post("/ask", headers=ENTETES_JSON, json={"question": "  "})
        self.assertEqual(vide.status_code, 400)
        self.assertEqual(vide.json(), {"erreur": "la question est vide"})
        self.assertEqual(client.post("/ask", headers=ENTETES_JSON, content="pas du JSON").status_code, 400)
        self.assertIn("<title>Rhéa", client.get("/").text)

    def test_le_serveur_refuse_un_corps_non_json_415_et_un_corps_trop_gros_413(self):
        client = TestClient(creer_serveur(dependances(llm(MorceauFin(usage))), profil=lambda m: "salarie"))
        self.assertEqual(client.post("/ask", headers={"X-Matricule": "K0101"}, content=json.dumps({"question": "Combien ?"})).status_code, 415)
        self.assertEqual(
            client.post("/ask", headers=ENTETES_JSON, content=json.dumps({"question": "a" * 70000})).status_code,
            413,
        )

    def test_le_serveur_garde_le_detail_d_une_erreur_pour_son_terminal_et_envoie_un_message_generique(self):
        def en_panne(prompt):
            raise ValueError("401 Incorrect API key provided: sk-test-1234")

        import io
        import contextlib

        client = TestClient(creer_serveur(dependances(en_panne), profil=lambda m: "salarie"))
        sortie = io.StringIO()
        with contextlib.redirect_stderr(sortie):
            reponse = client.post("/ask", headers=ENTETES_JSON, json={"question": "Combien ?"})
        self.assertIn("event: erreur", reponse.text)
        self.assertIn("Rhéa n'a pas pu terminer sa réponse", reponse.text)
        self.assertNotIn("sk-test", reponse.text)


class FauxClientGroq:
    def __init__(self, morceaux):
        self.morceaux = morceaux
        self.requetes = []
        self.chat = type("Chat", (), {"completions": type("Completions", (), {"create": self.create})()})()

    def create(self, **requete):
        self.requetes.append(requete)
        return self

    def __enter__(self):
        return iter(self.morceaux)

    def __exit__(self, *args):
        return False


class TestStreamingGroq(unittest.TestCase):
    def test_streamer_avec_groq_demande_un_flux_rend_les_morceaux_de_texte_puis_la_fin(self):
        delta = lambda texte: type("Morceau", (), {"choices": [type("Choix", (), {"delta": type("Delta", (), {"content": texte})(), "finish_reason": None})()], "usage": None})()  # noqa: E731
        fin = type("Morceau", (), {"choices": [type("Choix", (), {"delta": None, "finish_reason": "stop"})()], "usage": type("Usage", (), {"prompt_tokens": 900, "completion_tokens": 12, "prompt_tokens_details": None})()})()
        client = FauxClientGroq([delta("Trois"), delta(" jours [1]."), fin])
        prompt = PromptAugmente("Tu es Rhéa.", "…", [faq], [], "Combien ?", "2026-10-05")
        liste = list(streamer_avec_groq(client, "modele-test", prompt))
        self.assertEqual([type(m).__name__ for m in liste], ["MorceauTexte", "MorceauTexte", "MorceauFin"])
        self.assertEqual(liste[0].texte, "Trois")
        self.assertEqual(liste[1].texte, " jours [1].")
        self.assertEqual(liste[2].usage, usage)
        self.assertTrue(client.requetes[0]["stream"])
        self.assertTrue(client.requetes[0]["extra_body"]["stream_options"]["include_usage"])

    def test_streamer_avec_groq_signale_un_flux_coupe_une_limite_et_un_arret_anormal(self):
        prompt = PromptAugmente("Tu es Rhéa.", "…", [faq], [], "Combien ?", "2026-10-05")
        delta = type("Morceau", (), {"choices": [type("Choix", (), {"delta": type("Delta", (), {"content": "Trois"})(), "finish_reason": None})()], "usage": None})()
        arret = lambda raison: type("Morceau", (), {"choices": [type("Choix", (), {"delta": None, "finish_reason": raison})()], "usage": None})()  # noqa: E731
        with self.assertRaisesRegex(ValueError, "Flux interrompu"):
            list(streamer_avec_groq(FauxClientGroq([delta]), "m", prompt))
        with self.assertRaisesRegex(ValueError, "limite de tokens"):
            list(streamer_avec_groq(FauxClientGroq([delta, arret("length")]), "m", prompt))
        with self.assertRaisesRegex(ValueError, "Réponse interrompue : content_filter"):
            list(streamer_avec_groq(FauxClientGroq([arret("content_filter")]), "m", prompt))


if __name__ == "__main__":
    unittest.main()
