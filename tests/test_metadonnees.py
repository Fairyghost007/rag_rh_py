# Tests des métadonnées. Lancement : python -m unittest
import unittest

from src.ingestion.chargeurs import charger, lister_fichiers
from src.ingestion.metadonnees import detecter_langue, lier_versions, lire_balises_meta, valider


class TestMetadonnees(unittest.TestCase):
    def test_les_balises_meta_d_une_page_deviennent_des_metadonnees_valides(self):
        html = """<html><head><title>Venir à vélo | Intranet Kalyo</title>
    <meta name="kalyo:id" content="INT-VELO"><meta name="kalyo:type" content="intranet">
    <meta name="kalyo:date_effet" content="2026-01-01"><meta name="kalyo:acces" content="tous">
    <meta name="kalyo:langue" content="fr"><meta name="kalyo:site" content="lyon,nantes"></head></html>"""
        self.assertEqual(
            valider(lire_balises_meta(html), "velo.html").model_dump(exclude_none=True),
            {
                "id": "INT-VELO",
                "titre": "Venir à vélo",
                "type": "intranet",
                "date_effet": "2026-01-01",
                "acces": "tous",
                "langue": "fr",
                "site": ["lyon", "nantes"],
            },
        )

    def test_des_metadonnees_incompletes_sont_refusees_avec_la_raison(self):
        with self.assertRaisesRegex(
            ValueError,
            r"x\.pdf : métadonnées invalides[\s\S]*date_effet",
        ):
            valider(
                {"id": "POL-XX-01", "titre": "Sans date", "type": "politique", "acces": "tous", "langue": "fr", "site": ["lyon"]},
                "x.pdf",
            )
        with self.assertRaisesRegex(ValueError, "acces"):
            valider({"id": "POL-XX-01", "acces": "public"}, "x.pdf")

    def test_la_langue_d_un_ticket_est_detectee(self):
        self.assertEqual(detecter_langue("Do I book the flight myself and is it ok for the hotel?"), "en")
        self.assertEqual(detecter_langue("je vais chez un client a Nantes, c'est pris en charge ?"), "fr")

    def test_tout_le_corpus_a_des_metadonnees_valides_et_l_accord_de_2023_sait_qu_il_est_remplace(self):
        documents = [document for fichier in lister_fichiers() if not fichier.startswith("corpus/drive/") for document in charger(fichier)]
        lier_versions(documents)
        par_id = {document.id: document for document in documents}
        self.assertEqual(len(par_id), len(documents))  # aucun identifiant en double
        self.assertEqual(par_id["POL-TT-01"].metadonnees.remplace_par, "POL-TT-02")
        self.assertEqual(par_id["INT-QUI-CONTACTER"].titre, "Qui contacter ?")
        self.assertEqual(par_id["FAQ-RH"].metadonnees.type, "faq")
        self.assertEqual(
            [d.id for d in documents if d.metadonnees.langue == "en"],
            ["GRP-TRV-01", "TK-2026-0063", "TK-2026-0090"],
        )
        self.assertEqual(
            [d.id for d in documents if d.metadonnees.acces == "manager"],
            ["MGR-EA-01", "MGR-PR-01", "MGR-RE-01"],
        )


if __name__ == "__main__":
    unittest.main()
