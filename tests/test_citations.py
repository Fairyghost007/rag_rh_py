# Tests de la vérification des citations : une citation doit figurer dans le passage dont elle donne le numéro.
# Lancement : python -m unittest
import unicodedata
import unittest

from src.generation.citations import Citation, figure_dans, normaliser, numeros_des_sources, verifier_citations

faq = (
    "Le repas avec un client est remboursé dans la limite de **45 €** par personne à Paris et de 35 € "
    "par personne dans les autres villes, boissons comprises. Sur la note, indiquez le nom et la société de chaque invité."
)
tableau = "| Repas avec un client (par personne, boissons comprises) | 45 € | 35 € |"
passages = [
    {"id": f"P#{i + 1}", "document": "P", "titres": [], "texte": texte, "score": 0.8}
    for i, texte in enumerate((faq, tableau))
]


class TestCitations(unittest.TestCase):
    def test_normaliser_ne_garde_que_des_mots_en_minuscules_lettres_chiffres_pourcent_euro(self):
        self.assertEqual(normaliser("  L’avenant   n° 2 **entre** en vigueur "), "l avenant n 2 entre en vigueur")
        self.assertEqual(normaliser("le mot «pause», la ﬁn"), normaliser("Le mot « pause », la fin"))
        self.assertEqual(normaliser(unicodedata.normalize("NFD", "Réglé")), normaliser("Réglé"))
        self.assertEqual(normaliser("45€, 2,50 €"), "45 € 2 50 €")

    def test_figure_dans_retrouve_une_citation_exacte_ou_qui_ne_differe_que_par_la_forme(self):
        self.assertTrue(figure_dans("dans la limite de 45 € par personne à Paris", faq))
        self.assertTrue(figure_dans("Repas avec un client (par personne, boissons comprises)   45 €", tableau))

    def test_figure_dans_retrouve_une_citation_de_deux_paragraphes_recollés_sans_separateur(self):
        deux_paragraphes = "Combien de jours de télétravail ai-je par semaine ?\n\nDepuis le 1er mars, trois jours par semaine."
        self.assertTrue(
            figure_dans("Combien de jours de télétravail ai-je par semaine ?Depuis le 1er mars, trois jours par semaine.", deux_paragraphes)
        )
        titre_et_texte = "## Le télétravail\n\nMis à jour le 1er mars 2026."
        self.assertTrue(figure_dans("## Le télétravailMis à jour le 1er mars 2026.", titre_et_texte))

    def test_figure_dans_accepte_une_citation_abregee_si_ses_morceaux_sont_dans_l_ordre(self):
        self.assertTrue(figure_dans("Le repas avec un client est remboursé [...] boissons comprises.", faq))
        self.assertFalse(figure_dans("boissons comprises [...] Le repas avec un client", faq))

    def test_figure_dans_refuse_une_citation_abregee_en_morceaux_trop_courts(self):
        regle = "Vous ne pouvez pas télétravailler plus de trois jours par semaine."
        self.assertFalse(figure_dans("Vous […] pouvez […] télétravailler plus de trois jours", regle))
        self.assertFalse(figure_dans("[...] pas [...]", regle))

    def test_figure_dans_refuse_une_citation_inventee_modifiee_vide_ou_trop_courte(self):
        self.assertFalse(figure_dans("dans la limite de 50 € par personne à Paris", faq))
        self.assertFalse(figure_dans("", faq))
        self.assertFalse(figure_dans("[2]", faq))

    def test_figure_dans_compare_des_nombres_entiers(self):
        self.assertFalse(figure_dans("5 € par personne dans les autres villes", faq))
        self.assertFalse(figure_dans("250 € par jour de télétravail", "Kalyo verse 2,50 € par jour de télétravail."))
        self.assertFalse(figure_dans("Selon l'avenant n° 2", "Selon l'avenant n° 21, le télétravail passe à trois jours."))

    def test_verifier_citations_verifie_chaque_citation_dans_le_passage_de_son_numero(self):
        resultat = verifier_citations(
            [
                Citation(1, "indiquez le nom et la société de chaque invité"),
                Citation(2, "indiquez le nom et la société de chaque invité"),
                Citation(5, "45 €"),
            ],
            passages,
        )
        self.assertEqual([c.trouvee for c in resultat], [True, False, False])

    def test_numeros_des_sources_reunit_les_numeros_du_texte_et_des_citations(self):
        citations = [Citation(2, "45 €"), Citation(3, "?")]
        self.assertEqual(numeros_des_sources("Oui [1, 2], sauf à Paris [7].", citations, passages), [1, 2])


if __name__ == "__main__":
    unittest.main()
