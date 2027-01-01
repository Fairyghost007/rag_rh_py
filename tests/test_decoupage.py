# Tests du découpage. Lancement : python -m unittest
import re
import unittest

from src.decoupage.chunk import Chunk
from src.decoupage.contexte import contextualiser, texte_a_vectoriser
from src.decoupage.corpus import lire_documents
from src.decoupage.fixe import decouper_fixe
from src.decoupage.mesure import en_caracteres, mesure_du_modele
from src.decoupage.parents import parents_et_enfants, phrases_et_fenetres
from src.decoupage.semantique import decouper_semantique
from src.decoupage.structure import blocs, coller_introductions, decouper_document, redecouper, sections
from src.ingestion.document import Document
from src.ingestion.metadonnees import Metadonnees
from src.llm import ReponseLlm, Usage

phrase = "Un repas avec un client est remboursé dans la limite de 45 euros à Paris."


def doc(id_: str, texte: str) -> Document:
    metadonnees = Metadonnees(
        id=id_, titre="Politique de test", type="politique", date_effet="2026-01-01",
        acces="tous", langue="fr", site=["lyon"],
    )
    return Document(id_, f"{id_}.pdf", "Politique de test", texte, metadonnees)


class TestDecoupage(unittest.TestCase):
    def test_a_taille_fixe_chaque_chunk_tient_dans_la_taille_et_aucun_mot_n_est_coupe(self):
        self.assertEqual(
            decouper_fixe(phrase, 20),
            ["Un repas avec un", "client est", "remboursé dans la", "limite de 45 euros", "à Paris."],
        )

    def test_avec_un_chevauchement_chaque_chunk_reprend_la_fin_du_precedent(self):
        self.assertEqual(
            decouper_fixe(phrase, 30, 10),
            ["Un repas avec un client est", "est remboursé dans la limite", "la limite de 45 euros à", "euros à Paris."],
        )

    def test_la_taille_se_mesure_aussi_en_tokens_il_suffit_de_changer_de_mesure(self):
        mots = lambda texte: len(texte.strip().split())  # noqa: E731 : une mesure jouet, un token par mot
        self.assertEqual(
            decouper_fixe(phrase, 5, 0, mots),
            ["Un repas avec un client", "est remboursé dans la limite", "de 45 euros à Paris."],
        )

    guide = "\n".join([
        "# Guide du développeur",
        "## Installer",
        "Lancez la commande suivante.",
        "",
        "```bash",
        "# installe les dépendances",
        "npm install",
        "",
        "npm test",
        "```",
        "## Configurer",
        "### Le fichier .env",
        "Copiez .env.example en .env.",
    ])

    def test_les_sections_suivent_les_titres_pas_les_commentaires_d_un_bloc_de_code(self):
        self.assertEqual(
            [s.titres for s in sections(self.guide)],
            [
                ["Guide du développeur", "Installer"],
                ["Guide du développeur", "Configurer", "Le fichier .env"],
            ],
        )

    def test_un_bloc_de_code_reste_entier_meme_avec_une_ligne_vide(self):
        self.assertEqual(
            blocs(sections(self.guide)[0].corps),
            ["Lancez la commande suivante.", "```bash\n# installe les dépendances\nnpm install\n\nnpm test\n```"],
        )

    def test_un_paragraphe_trop_grand_est_redecoupe_aux_fins_de_phrase(self):
        paragraphe = "Le train se prend en 2de classe. La 1re classe est remboursée si elle coûte moins cher. Réservez tôt."
        self.assertEqual(
            [m.strip() for m in redecouper(paragraphe, 70, en_caracteres)],
            ["Le train se prend en 2de classe.", "La 1re classe est remboursée si elle coûte moins cher. Réservez tôt."],
        )

    def test_un_chunk_ne_melange_jamais_deux_sections_et_tient_dans_la_taille(self):
        texte = "# Politique de test\n## Article 1. Objet\nPremier paragraphe.\n\nDeuxième paragraphe.\n## Article 2. Repas\nVingt euros."
        chunks = decouper_document(doc("POL-XX-01", texte), 100, en_caracteres)
        self.assertEqual(
            [(c.id, c.titres[-1], c.texte) for c in chunks],
            [
                ("POL-XX-01#1", "Article 1. Objet", "## Article 1. Objet\n\nPremier paragraphe.\n\nDeuxième paragraphe."),
                ("POL-XX-01#2", "Article 2. Repas", "## Article 2. Repas\n\nVingt euros."),
            ],
        )
        self.assertTrue(all(c.taille <= 100 for c in chunks))
        ticket = decouper_document(doc("TK-1", "Question : où poser un CP ?"), 100, en_caracteres)
        self.assertEqual([c.titres for c in ticket], [["Politique de test"]])

    def test_un_tableau_trop_grand_est_coupe_entre_deux_rangees_et_chaque_morceau_garde_les_titres(self):
        tableau = "| Dépense | Paris | Autres villes |\n| --- | --- | --- |\n| Repas avec un client | 45 € | 35 € |\n| Repas seul | 20 € | 20 € |\n| Nuit d'hôtel | 130 € | 95 € |"
        self.assertEqual(
            redecouper(tableau, 110, en_caracteres),
            [
                "| Dépense | Paris | Autres villes |\n| --- | --- | --- |\n| Repas avec un client | 45 € | 35 € |",
                "| Dépense | Paris | Autres villes |\n| --- | --- | --- |\n| Repas seul | 20 € | 20 € |",
                "| Dépense | Paris | Autres villes |\n| --- | --- | --- |\n| Nuit d'hôtel | 130 € | 95 € |",
            ],
        )

    def test_un_tableau_annonce_par_une_phrase_garde_la_phrase_et_les_titres_dans_chaque_morceau(self):
        bloc = "Les plafonds sont les suivants :\n| Dépense | Paris |\n| --- | --- |\n| Repas avec un client | 45 € |\n| Nuit d'hôtel | 130 € |"
        self.assertEqual(
            redecouper(bloc, 100, en_caracteres),
            [
                "Les plafonds sont les suivants :\n| Dépense | Paris |\n| --- | --- |\n| Repas avec un client | 45 € |",
                "Les plafonds sont les suivants :\n| Dépense | Paris |\n| --- | --- |\n| Nuit d'hôtel | 130 € |",
            ],
        )

    def test_une_liste_reste_avec_la_phrase_qui_l_annonce_meme_coupee_en_deux(self):
        liste = coller_introductions(["À la fin de votre contrat, vous recevez :", "- le certificat de travail ;\n- le solde de tout compte ;\n- l'attestation employeur."])
        self.assertEqual(len(liste), 1)
        self.assertEqual(
            redecouper(liste[0], 100, en_caracteres),
            [
                "À la fin de votre contrat, vous recevez :\n- le certificat de travail ;\n- le solde de tout compte ;",
                "À la fin de votre contrat, vous recevez :\n- l'attestation employeur.",
            ],
        )
        etapes = coller_introductions(["Pour poser un congé :", "1. ouvrez l'outil RH ;\n2. choisissez les dates ;\n3. envoyez la demande."])
        morceaux = redecouper(etapes[0], 60, en_caracteres)
        self.assertTrue(len(morceaux) > 1 and all(re.match(r"^Pour poser un congé :\n\d\. ", m) for m in morceaux))

    def test_on_vectorise_le_chemin_de_titres_le_contexte_puis_le_chunk(self):
        chunk = Chunk(
            "POL-NF-01#6", "POL-NF-01", ["Politique notes de frais", "Article 5. Plafonds"],
            "## Article 5. Plafonds\n\n| … |", 10,
        )
        self.assertEqual(
            texte_a_vectoriser(chunk), "Politique notes de frais > Article 5. Plafonds\n\n## Article 5. Plafonds\n\n| … |"
        )
        chunk.contexte = "Les plafonds de repas."
        self.assertEqual(
            texte_a_vectoriser(chunk),
            "Politique notes de frais > Article 5. Plafonds\n\nLes plafonds de repas.\n\n## Article 5. Plafonds\n\n| … |",
        )

    def test_chaque_chunk_recoit_son_contexte_et_le_document_ouvre_chaque_prompt(self):
        debuts = []

        def llm(debut: str, fin: str) -> ReponseLlm:
            debuts.append(debut)
            chunk = re.search(r"<chunk>\n([^\n]*)", fin).group(1)  # comme /<chunk>\n(.*)\n/ en JS, sans point sur newline
            return ReponseLlm(
                f" Contexte de {chunk} ",
                Usage(100, 80 if len(debuts) > 1 else 0, 5),
            )

        document = doc("POL-XX-01", "# Politique de test\n## Article 1\nPremier.\n## Article 2\nSecond.")
        resultat = contextualiser(document, decouper_document(document, 100, en_caracteres), llm)
        self.assertEqual(
            [c.contexte for c in resultat.chunks], ["Contexte de ## Article 1", "Contexte de ## Article 2"]
        )
        self.assertTrue(all(debut == f"<document>\n{document.texte}\n</document>" for debut in debuts))
        self.assertEqual(resultat.usage, Usage(200, 80, 10))

    def test_parent_enfant_chaque_petit_enfant_rend_sa_section_entiere(self):
        texte = "# Politique de test\n## Article 6. Repas\nUn repas seul : 20 €.\n\nUn repas avec un client : 45 € à Paris.\n## Article 7. Hôtel\nUne nuit : 95 €."
        enfants = parents_et_enfants(doc("POL-XX-01", texte), 40, en_caracteres)
        self.assertEqual(
            [(e.id, e.texte, e.rendu) for e in enfants],
            [
                ("POL-XX-01#1.1", "Un repas seul : 20 €.", "## Article 6. Repas\n\nUn repas seul : 20 €.\n\nUn repas avec un client : 45 € à Paris."),
                ("POL-XX-01#1.2", "Un repas avec un client : 45 € à Paris.", "## Article 6. Repas\n\nUn repas seul : 20 €.\n\nUn repas avec un client : 45 € à Paris."),
                ("POL-XX-01#2.1", "Une nuit : 95 €.", "## Article 7. Hôtel\n\nUne nuit : 95 €."),
            ],
        )

    def test_fenetre_de_phrases_chaque_phrase_rend_ses_voisines_sans_deborder_sur_la_section_suivante(self):
        texte = "## Article 8. Train\nLe train se prend en 2de classe. La 1re classe est possible si elle coûte moins cher. Réservez tôt.\n## Article 9. Voiture\nLe barème fiscal s'applique."
        morceaux = phrases_et_fenetres(doc("POL-XX-01", texte), 1, en_caracteres)
        self.assertEqual(
            [(m.texte, m.rendu) for m in morceaux],
            [
                ("Le train se prend en 2de classe.", "Le train se prend en 2de classe. La 1re classe est possible si elle coûte moins cher."),
                ("La 1re classe est possible si elle coûte moins cher.", "Le train se prend en 2de classe. La 1re classe est possible si elle coûte moins cher. Réservez tôt."),
                ("Réservez tôt.", "La 1re classe est possible si elle coûte moins cher. Réservez tôt."),
                ("Le barème fiscal s'applique.", "Le barème fiscal s'applique."),
            ],
        )

    def test_le_decoupage_semantique_coupe_la_ou_le_sens_change_d_une_phrase_a_la_suivante(self):
        # Un faux modèle : les phrases sur les repas pointent dans une direction, les autres dans une autre
        def vectoriser(textes, usage):
            return [[1.0, 0.0] if "repas" in t else [0.0, 1.0] for t in textes]

        texte = "Un repas seul : 20 €. Un repas avec un client : 45 €. Le train se prend en 2de classe. Le taxi est l'exception."
        resultat = decouper_semantique(texte, vectoriser, taille=200, mesure=en_caracteres)
        self.assertEqual(resultat.phrases, 4)  # un vecteur par phrase
        self.assertEqual(
            resultat.morceaux,
            ["Un repas seul : 20 €. Un repas avec un client : 45 €.", "Le train se prend en 2de classe. Le taxi est l'exception."],
        )

    def test_une_reponse_de_la_faq_garde_sa_question(self):
        faq = "# FAQ RH\n## Quel est le plafond pour un repas avec un client ?\n45 € par personne à Paris et 35 € dans les autres villes."
        self.assertEqual(
            decouper_document(doc("FAQ-RH", faq), 200, en_caracteres)[0].texte.split("\n")[0],
            "## Quel est le plafond pour un repas avec un client ?",
        )

    def test_les_chunks_du_vrai_corpus_repondent_a_ceux_du_projet_typescript(self):
        documents = lire_documents()
        mesure = mesure_du_modele().mesure
        chunks = [c for d in documents for c in decouper_document(d, 300, mesure)]
        self.assertEqual(len(documents), 127)  # TK-2026-0060 en quarantaine
        self.assertEqual(len(chunks), 449)
        self.assertTrue(all(c.taille <= 300 for c in chunks))


if __name__ == "__main__":
    unittest.main()
