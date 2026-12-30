# Tests du RAG géré de Gemini : attributs, filtres, requête file_search et citations. Ni clé, ni réseau.
import unittest

from src.gere.file_search import avec_citations, corps_gemini, lire_reponse_gemini
from src.gere.store import attributs_de, filtre_en_vigueur, format_date, SANS_FIN
from src.ingestion.document import Document
from src.ingestion.metadonnees import Metadonnees
from src.stockage.chunks import date_de_fin


def doc(id_, type_, date_effet, **liens):
    return Document(
        id_, f"{id_}.md", id_, "…",
        Metadonnees(id=id_, titre=id_, type=type_, date_effet=date_effet, acces="tous",
                    langue="fr", site=["lyon", "nantes"], **liens),
    )


ancien = doc("POL-TT-01", "accord", "2024-01-01", remplace_par="POL-TT-02")
nouveau = doc("POL-TT-02", "accord", "2026-03-01", remplace="POL-TT-01")
notes = doc("POL-NF-01", "politique", "2026-01-01")
par_id = {d.id: d for d in (ancien, nouveau, notes)}
attributs = [attributs_de(d, date_de_fin(d, par_id)) for d in (ancien, nouveau, notes)]


def passe(a: dict[str, str], filtre: str) -> bool:
    import re

    for partie in filtre.split(" AND "):
        m = re.fullmatch(r"\(debut <= (\d+)\)", partie)
        if m:
            if int(a["debut"]) > int(m.group(1)):
                return False
            continue
        m = re.fullmatch(r"\(fin > (\d+)\)", partie)
        if m:
            if int(a["fin"]) <= int(m.group(1)):
                return False
            continue
        m = re.fullmatch(r"\(type = (.+)\)", partie)
        if m and a["type"] not in m.group(1).split(" OR type = "):
            return False
    return True


retenus = lambda f: [a["document"] for a in attributs if passe(a, f)]  # noqa: E731


class TestStore(unittest.TestCase):
    def test_attributs_et_dates(self):
        self.assertEqual(attributs[0], {"document": "POL-TT-01", "type": "accord", "debut": "20240101", "fin": "20260301"})
        self.assertEqual(attributs[1]["fin"], str(SANS_FIN))
        self.assertEqual(format_date("2026-03-01"), 20260301)

    def test_filtre_en_vigueur(self):
        self.assertEqual(retenus(filtre_en_vigueur("2026-01-15")), ["POL-TT-01", "POL-NF-01"])
        self.assertEqual(retenus(filtre_en_vigueur("2026-10-16")), ["POL-TT-02", "POL-NF-01"])
        self.assertEqual(retenus(filtre_en_vigueur("2026-03-01")), ["POL-TT-02", "POL-NF-01"])
        self.assertEqual(retenus(filtre_en_vigueur("2023-06-01")), [])
        self.assertEqual(retenus(filtre_en_vigueur("2026-10-16", ["politique"])), ["POL-NF-01"])
        with self.assertRaisesRegex(ValueError, "AAAA-MM-JJ"):
            filtre_en_vigueur("15/01/2026")

    def test_corps_gemini(self):
        corps = corps_gemini(
            {"systeme": "Tu es Rhéa.", "question": "Combien de jours ?", "date": "2026-10-16",
             "historique": [{"question": "Je suis à Lyon.", "reponse": "Très bien."}],
             "store": "fileSearchStores/test", "filtres": filtre_en_vigueur("2026-10-16")},
            {"k": 8},
        )
        self.assertEqual(corps["systemInstruction"]["parts"][0]["text"], "Tu es Rhéa.")
        self.assertEqual(corps["tools"][0]["fileSearch"]["fileSearchStores"], ["fileSearchStores/test"])
        self.assertEqual(corps["tools"][0]["fileSearch"]["topK"], 8)
        self.assertEqual([c["role"] for c in corps["contents"]], ["user", "model", "user"])
        self.assertEqual(corps["contents"][-1]["parts"][0]["text"], "Date du jour : 2026-10-16\n\nQuestion : Combien de jours ?")

    def test_lire_reponse_gemini_et_citations(self):
        r = lire_reponse_gemini({
            "candidates": [{
                "content": {"parts": [{"text": "Trois jours par semaine. Demandez-le à votre manager."}]},
                "groundingMetadata": {
                    "groundingChunks": [
                        {"retrievedContext": {"title": "POL-TT-02.md", "text": "Trois jours par semaine."}},
                        {"retrievedContext": {"title": "FAQ-RH.md", "text": "Demandez-le à votre manager."}},
                    ],
                    "groundingSupports": [
                        {"segment": {"text": "Trois jours par semaine.", "startIndex": 24}, "groundingChunkIndices": [0]},
                        {"segment": {"text": "Demandez-le à votre manager.", "startIndex": 53}, "groundingChunkIndices": [1, 1]},
                    ],
                },
            }],
            "usageMetadata": {"promptTokenCount": 5200, "candidatesTokenCount": 60},
        })
        self.assertEqual([p["document"] for p in r["passages"]], ["POL-TT-02", "FAQ-RH"])
        self.assertEqual(r["citations"], [{"document": "POL-TT-02", "index": 24}, {"document": "FAQ-RH", "index": 53}])
        self.assertEqual((r["usage"].entree, r["usage"].sortie), (5200, 60))
        self.assertEqual(
            avec_citations(r["texte"], r["citations"]),
            "Trois jours par semaine.[POL-TT-02] Demandez-le à votre manager.[FAQ-RH]",
        )


if __name__ == "__main__":
    unittest.main()
