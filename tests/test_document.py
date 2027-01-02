# Tests du modèle de document commun et du dédoublonnage. Lancement : python -m unittest
import unittest

from src.ingestion.chargeurs import charger, lister_fichiers
from src.ingestion.document import Document, dedoublonner, empreinte, normaliser
from src.ingestion.html import html_vers_markdown
from src.ingestion.metadonnees import Metadonnees


def doc(id_: str, texte: str) -> Document:
    # model_construct : ici l'identifiant est volontairement libre, pour tester le dédoublonnage seul
    metadonnees = Metadonnees.model_construct(
        id=id_, titre=id_, type="accord", date_effet="2026-03-01", acces="tous", langue="fr", site=["lyon"]
    )
    return Document(id_, f"{id_}.pdf", id_, texte, metadonnees)


class TestDocument(unittest.TestCase):
    def test_un_meme_texte_s_ecrit_toujours_avec_les_memes_caracteres(self):
        self.assertEqual(
            normaliser("Plafond\u00a0:  45\u202f€\r\n\r\n\r\n\r\nParis "),
            "Plafond : 45 €\n\nParis",
        )
        self.assertEqual(normaliser("Conge\u0301s"), "Congés")  # « e » suivi d'un accent devient « é »
        self.assertEqual(empreinte(normaliser("Congés  payés\r\n")), empreinte(normaliser("Congés payés")))

    def test_un_doublon_est_ecarte_deux_versions_d_un_accord_sont_gardees(self):
        uniques, doublons = dedoublonner(
            [
                doc("POL-TT-01", "Deux jours de télétravail par semaine."),
                doc("POL-TT-02", "Trois jours de télétravail par semaine."),
                doc("POL-TT-02 (1)", "Trois jours de télétravail par semaine."),
            ]
        )
        self.assertEqual([d.id for d in uniques], ["POL-TT-01", "POL-TT-02"])
        self.assertEqual([(d.doublon.id, d.original.id) for d in doublons], [("POL-TT-02 (1)", "POL-TT-02")])

    def test_une_page_enregistree_deux_fois_avec_un_autre_menu_a_la_meme_empreinte_une_fois_nettoyee(self):
        page = lambda menu: f"<header><nav>{menu}</nav></header><main><h1>Venir à vélo</h1><p>300 € par an.</p></main>"  # noqa: E731
        a, b = [
            empreinte(normaliser(html_vers_markdown(page(menu))))
            for menu in ("Accueil", "Accueil · Actualités · Lyon")
        ]
        self.assertEqual(a, b)

    def test_tout_le_corpus_se_charge_sans_doublon(self):
        documents = [document for fichier in lister_fichiers() if not fichier.startswith("corpus/drive/") for document in charger(fichier)]
        self.assertEqual(len(documents), 16 + 15 + 1 + 95 + 1)
        self.assertEqual(len(dedoublonner(documents)[1]), 0)
        frais = next(d for d in documents if d.id == "POL-NF-01")
        self.assertEqual(frais.titre, "Politique notes de frais et déplacements")
        self.assertEqual(frais.source, "corpus/politiques/POL-NF-01.pdf")


if __name__ == "__main__":
    unittest.main()
