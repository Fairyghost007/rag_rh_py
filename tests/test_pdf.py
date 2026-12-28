# Tests de l'extraction PDF. Lancement : python -m unittest
import unittest

from src.ingestion.pdf import (
    Ligne,
    Morceau,
    est_scanne,
    lire_pdf,
    lire_tableau,
    pdf_vers_markdown,
    retirer_repetitions,
    texte_de,
    vers_markdown,
)


def ligne(y: float, taille: float, x: float, texte: str) -> Ligne:
    return Ligne(y, taille, [Morceau(x, x + 400, texte)])


# Une ligne de tableau : plusieurs groupes de mots, chacun à l'abscisse de sa colonne
def rangee(y: float, *cellules: tuple[float, str]) -> Ligne:
    return Ligne(y, 9, [Morceau(x, x + 100, texte) for x, texte in cellules])


class TestPdf(unittest.TestCase):
    def test_titres_paragraphes_et_listes_sont_reconstruits_a_partir_des_positions(self):
        page = [
            ligne(700, 20, 60, "Guide du télétravail"),
            ligne(650, 13, 60, "Article 1. Les jours"),
            ligne(620, 10, 60, "Vous pouvez télétravailler trois jours par"),  # 15 points plus bas : même paragraphe
            ligne(605, 10, 60, "semaine, voir l'accord POL-TT-"),
            ligne(590, 10, 60, "02."),
            ligne(565, 10, 76, "un jour de présence commun ;"),  # en retrait : un élément de liste
            ligne(547, 10, 76, "pas de télétravail à l'étranger."),
        ]
        self.assertEqual(
            vers_markdown([page]),
            "# Guide du télétravail\n\n## Article 1. Les jours\n\n"
            "Vous pouvez télétravailler trois jours par semaine, voir l'accord POL-TT-02.\n"
            "- un jour de présence commun ;\n- pas de télétravail à l'étranger.",
        )

    def test_un_vrai_pdf_garde_ses_articles_et_ses_references(self):
        markdown = pdf_vers_markdown("corpus/politiques/POL-NF-01.pdf")
        self.assertRegex(markdown, r"(?m)^# Politique notes de frais et déplacements$")
        self.assertRegex(markdown, r"(?m)^## Article 5\. Plafonds de repas et d'hébergement$")
        self.assertRegex(markdown, r"(?m)^### 12\.3 Perte d'un justificatif$")
        self.assertRegex(
            markdown,
            r"relèvent de la politique transport, mobilités durables et titres-restaurant \(POL-TP-01\)\.",
        )

    def test_les_en_tetes_et_pieds_de_page_repetes_disparaissent(self):
        def page(n: int, texte: str) -> list[Ligne]:
            return [
                ligne(800, 8, 60, "Kalyo · Guide du télétravail"),
                ligne(700, 10, 60, texte),
                ligne(30, 8, 60, f"Page {n} / 3"),  # même signature sur chaque page : « Page # / # »
            ]

        pages = retirer_repetitions(
            [page(1, "Premier article."), page(2, "Deuxième article."), page(3, "Troisième article.")]
        )
        self.assertEqual(
            [[texte_de(l) for l in page] for page in pages],
            [["Premier article."], ["Deuxième article."], ["Troisième article."]],
        )

    def test_un_tableau_est_recollé_rangee_par_rangee_meme_quand_une_cellule_tient_sur_deux_lignes(self):
        lignes = [
            rangee(700, (70, "Événement"), (220, "Durée")),
            rangee(678, (70, "Mariage ou PACS"), (220, "5 jours ouvrés")),
            rangee(656, (70, "Décès du conjoint ou du"), (220, "3 jours ouvrés")),
            rangee(643, (70, "concubin")),  # 13 points plus bas : la suite de la rangée précédente
        ]
        self.assertEqual(
            lire_tableau(lignes, 0),
            (
                "| Événement | Durée |\n| --- | --- |\n"
                "| Mariage ou PACS | 5 jours ouvrés |\n"
                "| Décès du conjoint ou du concubin | 3 jours ouvrés |",
                4,
            ),
        )
        self.assertIsNone(lire_tableau(lignes, 3))  # une seule colonne : pas un tableau

    def test_un_paragraphe_coupe_par_un_saut_de_page_est_recollé(self):
        pages = [
            [ligne(90, 10, 60, "La demande se fait deux mois avant la date de")],
            [ligne(760, 10, 60, "début du congé.")],
        ]
        self.assertEqual(
            vers_markdown(pages), "La demande se fait deux mois avant la date de début du congé."
        )

    def test_un_vrai_pdf_perd_ses_en_tetes_et_garde_ses_tableaux(self):
        frais = pdf_vers_markdown("corpus/politiques/POL-NF-01.pdf")
        self.assertRegex(
            frais,
            r"(?m)^\| Repas avec un client \(par personne, boissons comprises\) \| 45 € \| 35 € \|$",
        )
        self.assertNotRegex(frais, r"Page \d / 5|Document interne")
        conges = pdf_vers_markdown("corpus/politiques/POL-CA-01.pdf")
        self.assertEqual(len(re_code := __import__("re").findall(r"(?m)^\| Événement \| Durée \| Justificatif \|$", conges)), 1, re_code)  # en-tête répété après le saut de page
        self.assertRegex(
            conges,
            r"(?m)^\| Naissance ou adoption \| 3 jours ouvrés \(congé de naissance\), puis congé de paternité et d'accueil de l'enfant de 25 jours calendaires \| Acte de naissance ou jugement d'adoption \|$",
        )

    def test_un_pdf_scanne_est_repere_et_refuse(self):
        self.assertFalse(est_scanne(lire_pdf("corpus/politiques/POL-NF-01.pdf")))
        self.assertTrue(est_scanne(lire_pdf("test/exemples/scan-pol-nf-01.pdf")))
        with self.assertRaisesRegex(ValueError, "PDF scanné"):
            pdf_vers_markdown("test/exemples/scan-pol-nf-01.pdf")


if __name__ == "__main__":
    unittest.main()
