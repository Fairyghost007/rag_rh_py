# Tests du bilan et de la comparaison de deux exécutions, sur un petit jeu écrit à la main. Lancement : python -m unittest
import json
import tempfile
import unittest
from pathlib import Path

from src.eval.bilan import comparer_bilans, faire_le_bilan, lire_bilan_relu
from src.eval.reponses import empreinte
from src.eval.statistiques import mc_nemar

jeu = [
    {"id": "Q01", "question": "Combien de jours de télétravail ?", "categorie": "couverte", "origine": "ecrite", "reponse": "Trois.", "passages": {"FAQ-RH#2": 2}},
    {"id": "Q02", "question": "Quel plafond à Berlin ?", "categorie": "couverte", "origine": "synthetique", "reponse": "Frais réels.", "passages": {"GRP-TRV-01#10": 2}},
    {"id": "Q03", "question": "Quelle météo demain ?", "categorie": "hors-corpus", "origine": "ecrite"},
]


def reponse(id_, texte, trouves, abstention=None):
    return {
        "id": id_, "question": "", "date": "2026-10-08",
        "trouves": [{"id": t, "score": 0.9} for t in trouves],
        "passages": [], "texte": texte, "sources": [], "abstention": abstention, "duree": 1,
    }


def enregistrement(reponses):
    return {
        "date": "2026-10-08", "llm": "groq test", "embeddings": "test", "prompt": "v1",
        "k": 8, "budget": 1500, "reponses": reponses,
    }


def jugements(exactes):
    j = []
    for id_, (texte, exacte) in exactes.items():
        e = empreinte(texte)
        j.append({"id": id_, "empreinte": e, "critere": "fidelite", "verdict": True, "raison": ""})
        j.append({"id": id_, "empreinte": e, "critere": "exactitude", "verdict": exacte, "raison": ""})
    return {"date": "2026-10-08", "juge": "test", "consignes": "abc", "reponses": "", "jugements": j}


def citations(id_, texte):
    return {
        "date": "2026-10-08", "juge": "test", "consignes": "abc", "reponses": "",
        "resultats": [{"id": id_, "empreinte": empreinte(texte), "phrases": [], "rappel": 1, "precision": 0.5, "sansCitation": 0, "sourceAttendue": True}],
    }


class TestBilan(unittest.TestCase):
    def test_le_bilan_rassemble_recuperation_verdicts_citations_abstention_et_reussite(self):
        b = faire_le_bilan(
            jeu,
            enregistrement([
                reponse("Q01", "Trois jours [1].", ["FAQ-RH#2"]),
                reponse("Q02", "35 € [1].", ["FAQ-RH#19"]),
                reponse("Q03", "", [], "avant-llm"),
            ]),
            jugements({"Q01": ("Trois jours [1].", True), "Q02": ("35 € [1].", False)}),
            citations("Q01", "Trois jours [1]."),
        )
        self.assertEqual(b["recuperation"]["n"], 2)
        self.assertEqual(b["recuperation"]["succes"], 0.5)
        self.assertEqual(b["generation"]["exactitude"], {"oui": 1, "n": 2})
        self.assertEqual(b["generation"]["pertinence"], {"oui": 0, "n": 0})
        self.assertEqual(b["citations"]["precision"], 0.5)
        self.assertEqual(b["reussite"], {"oui": 2, "n": 3})
        self.assertEqual(b["reussiteParOrigine"], {"ecrite": {"oui": 2, "n": 2}, "synthetique": {"oui": 0, "n": 1}})
        self.assertEqual(b["abstention"]["fuites"], [])
        self.assertEqual(b["configuration"]["jeu"], empreinte(json.dumps(jeu, ensure_ascii=False, separators=(",", ":"))))

    def test_un_verdict_ou_resultat_de_citations_pour_un_autre_texte_n_est_pas_compte(self):
        texte = "Trois jours, désormais [1]."
        b = faire_le_bilan(
            jeu,
            enregistrement([reponse("Q01", texte, ["FAQ-RH#2"])]),
            jugements({"Q01": ("Trois jours [1].", True)}),
            citations("Q01", "Trois jours [1]."),
        )
        self.assertEqual(b["generation"]["exactitude"], {"oui": 0, "n": 0})
        self.assertIsNone(b["questions"][0]["citations"])
        self.assertFalse(b["questions"][0]["reussie"])

    def test_comparer_deux_bilans_questions_gagnees_perdues_et_mcnemar(self):
        avant = faire_le_bilan(
            jeu,
            enregistrement([reponse("Q01", "Trois [1].", []), reponse("Q02", "35 € [1].", []), reponse("Q03", "Il fera beau.", [])]),
            jugements({"Q01": ("Trois [1].", True), "Q02": ("35 € [1].", False)}),
            citations("Q01", "Trois [1]."),
        )
        apres = faire_le_bilan(
            jeu,
            enregistrement([reponse("Q01", "", [], "avant-llm"), reponse("Q02", "Frais réels [1].", []), reponse("Q03", "", [], "avant-llm")]),
            jugements({"Q02": ("Frais réels [1].", True)}),
            citations("Q02", "Frais réels [1]."),
        )
        c = comparer_bilans(avant, apres)
        self.assertEqual(c["gagnees"], ["Q02", "Q03"])
        self.assertEqual(c["perdues"], ["Q01"])

    def test_une_ligne_de_base_abimee_est_refusee(self):
        b = faire_le_bilan(
            jeu,
            enregistrement([reponse("Q01", "Trois [1].", ["FAQ-RH#2"]), reponse("Q03", "", [], "avant-llm")]),
            jugements({"Q01": ("Trois [1].", True)}),
            citations("Q01", "Trois [1]."),
        )
        with tempfile.TemporaryDirectory() as dossier:
            bon = Path(dossier) / "bon.json"
            bon.write_text(json.dumps(b), encoding="utf-8")
            lire_bilan_relu(str(bon))  # valide
            mauvais = Path(dossier) / "mauvais.json"
            renomme = {
                **b,
                "questions": [
                    {"reussi": q["reussie"], **{k: v for k, v in q.items() if k != "reussie"}}
                    if "reussie" in q else q
                    for q in b["questions"]
                ],
            }
            mauvais.write_text(json.dumps(renomme), encoding="utf-8")
            with self.assertRaises(ValueError):
                lire_bilan_relu(str(mauvais))

    def test_mcnemar(self):
        self.assertLess(abs(mc_nemar(8, 2) - 0.109), 1e-3)
        self.assertEqual(mc_nemar(0, 0), 1)
        self.assertEqual(mc_nemar(3, 0), 0.25)
        self.assertLess(mc_nemar(15, 2), 0.05)


if __name__ == "__main__":
    unittest.main()
