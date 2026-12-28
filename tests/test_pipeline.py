# Tests du pipeline d'ingestion, sur un petit corpus copié dans un dossier temporaire. Lancement : python -m unittest
import shutil
import tempfile
import unittest
from pathlib import Path

from src.ingestion.pipeline import ingerer


# Un petit corpus : une politique en PDF, une page de l'intranet, la FAQ ; les autres dossiers sont vides.
# Le dossier temporaire est supprimé à la fin du test, même si le test échoue
def petit_corpus(test: unittest.TestCase) -> dict[str, str]:
    temporaire = tempfile.TemporaryDirectory()
    test.addCleanup(temporaire.cleanup)
    racine = Path(temporaire.name)
    for dossier in ["politiques", "accords", "managers", "groupe", "intranet", "faq", "tickets"]:
        (racine / dossier).mkdir()
    for fichier in ["politiques/POL-NF-01.pdf", "politiques/POL-NF-01.yaml", "intranet/venir-a-velo.html", "faq/faq-rh.md"]:
        shutil.copyfile(Path("corpus") / fichier, racine / fichier)
    return {
        "racine": str(racine),
        "sortie": str(racine / "sortie" / "documents.jsonl"),
        "journal": str(racine / "sortie" / "ingestion.log"),
    }


class TestPipeline(unittest.TestCase):
    def test_relancer_l_ingestion_ne_cree_aucun_doublon_et_repere_ce_qui_a_change(self):
        options = petit_corpus(self)

        premier = ingerer(**options)
        self.assertEqual(premier.nouveaux, ["FAQ-RH", "INT-VELO", "POL-NF-01"])

        second = ingerer(**options)  # rien n'a changé
        self.assertEqual([second.nouveaux, second.modifies, second.supprimes], [[], [], []])
        self.assertEqual(len(Path(options["sortie"]).read_text(encoding="utf-8").strip().split("\n")), 3)

        with open(Path(options["racine"]) / "faq/faq-rh.md", "a", encoding="utf-8") as fichier:
            fichier.write("\n## Une nouvelle question ?\nSa réponse.\n")
        (Path(options["racine"]) / "intranet/venir-a-velo.html").unlink()
        troisieme = ingerer(**options)
        self.assertEqual([troisieme.modifies, troisieme.supprimes], [["FAQ-RH"], ["INT-VELO"]])

    def test_un_fichier_en_erreur_est_journalise_sans_arreter_les_autres(self):
        options = petit_corpus(self)
        racine = Path(options["racine"])
        (racine / "politiques/POL-XX-01.pdf").write_text("ceci n'est pas un PDF", encoding="utf-8")
        shutil.copyfile(racine / "politiques/POL-NF-01.pdf", racine / "politiques/POL-NF-01 (1).pdf")

        bilan = ingerer(**options)
        self.assertEqual(len(bilan.documents), 3)
        self.assertEqual([Path(e.fichier).name for e in bilan.erreurs], ["POL-NF-01 (1).pdf", "POL-XX-01.pdf"])
        self.assertRegex(bilan.erreurs[0].message, r"métadonnées manquantes")
        journal = Path(options["journal"]).read_text(encoding="utf-8")
        self.assertRegex(
            journal,
            r"documents 3, nouveaux 3, .*erreurs 2\n.*ERREUR .*POL-NF-01 \(1\)\.pdf.*\n.*ERREUR .*POL-XX-01\.pdf",
        )

    def test_deux_textes_differents_ne_peuvent_pas_porter_le_meme_identifiant(self):
        options = petit_corpus(self)
        racine = Path(options["racine"])
        # Le texte de POL-CA-01, avec les métadonnées de POL-NF-01 : un autre document, mais le même identifiant
        shutil.copyfile(Path("corpus/politiques/POL-CA-01.pdf"), racine / "politiques/POL-NF-01-bis.pdf")
        shutil.copyfile(racine / "politiques/POL-NF-01.yaml", racine / "politiques/POL-NF-01-bis.yaml")

        bilan = ingerer(**options)
        self.assertEqual(len(bilan.documents), 3)
        self.assertEqual(len(bilan.erreurs), 1)
        self.assertRegex(
            bilan.erreurs[0].message,
            r"POL-NF-01\.pdf : identifiant POL-NF-01 déjà pris par .*POL-NF-01-bis\.pdf",
        )


if __name__ == "__main__":
    unittest.main()
