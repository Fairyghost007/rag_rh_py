# Tests du RGPD : masquage avant l'indexation, registre des effacements appliqué par l'ingestion, et destinations
# des données brique par brique. Lancement : python -m unittest
import json
from pathlib import Path
import tempfile
import unittest

from src.config import config
from src.ingestion.pipeline import ingerer
from src.rgpd.effacements import inscrire, lire_effacements
from src.rgpd.localisation import destinations
from src.rgpd.minimisation import masquer


class TestRgpd(unittest.TestCase):
    def test_masquer_retire_coordonnees_iban_secu_et_noms_complets(self):
        texte, masques = masquer(
            "Rappelez-moi au 06 39 98 21 47 ou au +33 6 39 98 60 35, ou par claire.martin@exemple.fr. "
            "IBAN FR76 3000 6000 0112 3456 7890 189. N° de sécurité sociale 2 85 07 69 123 456 78. "
            "Mon collègue Victor Laine est en arrêt.",
            ["Victor Laine", "Claire Martin"],
        )
        self.assertEqual(
            texte,
            "Rappelez-moi au [téléphone] ou au [téléphone], ou par [adresse électronique]. "
            "IBAN [IBAN]. N° de sécurité sociale [n° de sécurité sociale]. Mon collègue [nom] est en arrêt.",
        )
        self.assertEqual(masques, {"IBAN": 1, "sécurité sociale": 1, "adresse électronique": 1, "téléphone": 2, "nom": 1})
        self.assertEqual(masquer("Le 12/03/2026, 25 jours ouvrés, article 12.3, plafond 45,00 €."),
                         ("Le 12/03/2026, 25 jours ouvrés, article 12.3, plafond 45,00 €.", {}))
        self.assertEqual(masquer("Vol AF12 vers Lyon demain, à rembourser en note de frais."),
                         ("Vol AF12 vers Lyon demain, à rembourser en note de frais.", {}))

    def test_ingestion_masque_telephone_et_ecarte_un_document_du_registre(self):
        with tempfile.TemporaryDirectory(prefix="rgpd-") as racine:
            for dossier in ["politiques", "accords", "managers", "groupe", "intranet", "faq", "tickets"]:
                (Path(racine) / dossier).mkdir(parents=True, exist_ok=True)
            base = {"date": "2026-10-01", "site": "lyon", "demandeur": {"matricule": "K0101", "prenom": "Yanis", "nom": "Boucher"},
                    "categorie": "Paie", "traite_par": "K0008", "statut": "clos", "reponse": "Réponse RH"}
            (Path(racine) / "tickets" / "tickets.json").write_text(json.dumps([
                {**base, "id": "TK-2026-9101", "sujet": "Rappel au 06 39 98 21 47", "message": "Rappelez-moi au 06 39 98 21 47."},
                {**base, "id": "TK-2026-9102", "sujet": "Autre question", "message": "Quelle est la règle sur les congés ?"},
            ]), encoding="utf-8")
            sortie = str(Path(racine) / "documents.jsonl")
            journal = str(Path(racine) / "ingestion.log")
            effacements = str(Path(racine) / "effacements.json")
            options = {"racine": racine, "sortie": sortie, "journal": journal, "effacements": effacements}
            self.assertEqual(len(ingerer(**options).documents), 2)
            self.assertTrue(inscrire({"id": "TK-2026-9102", "date": "2026-10-19", "motif": "demande d'effacement"}, effacements))
            self.assertFalse(inscrire({"id": "TK-2026-9102", "date": "2026-10-20", "motif": "demande d'effacement"}, effacements))
            self.assertEqual([e["id"] for e in lire_effacements(effacements)], ["TK-2026-9102"])
            bilan = ingerer(**options)
            self.assertEqual([d.id for d in bilan.documents], ["TK-2026-9101"])
            self.assertEqual(bilan.effaces, ["TK-2026-9102"])
            self.assertIn("Rappelez-moi au [téléphone]", bilan.documents[0].texte)
            self.assertEqual(bilan.documents[0].titre, "Rappel au [téléphone]")
            self.assertIn("EFFACÉ TK-2026-9102", Path(journal).read_text(encoding="utf-8"))

    def test_destinations(self):
        local = type("C", (), {**config.__dict__, "GEMINI_API_KEY": None})()
        liste = destinations(local)
        self.assertEqual([d["brique"] for d in liste], ["génération", "juge d'évaluation", "embeddings", "reclassement", "OCR (Tesseract)", "base de données"])
        self.assertEqual([d["brique"] for d in liste if d["locale"]], ["OCR (Tesseract)", "base de données"])
        self.assertIn("les serveurs de Groq", liste[0]["ou"])
        avec_gemini = destinations(type("C", (), {**config.__dict__, "GEMINI_API_KEY": "présente"})())
        self.assertTrue(any(d["brique"].startswith("file_search") and not d["locale"] for d in avec_gemini))


if __name__ == "__main__":
    unittest.main()
