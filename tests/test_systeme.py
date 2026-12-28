# Tests du prompt système : sa lecture, son empreinte, et les règles qui ne doivent pas disparaître. Lancement : python -m unittest
from pathlib import Path
import re
import tempfile
import unittest

from src.generation.systeme import lire_prompt_systeme


class TestSysteme(unittest.TestCase):
    def test_lire_prompt_systeme_lit_la_version_le_texte_et_calcule_une_empreinte_de_8_caracteres(self):
        prompt = lire_prompt_systeme()
        self.assertRegex(prompt.version, r"^\d+$")  # un numéro : le test passe encore quand vous montez la version
        self.assertTrue(prompt.texte.startswith("Tu es Rhéa"))
        self.assertRegex(prompt.empreinte, r"^[0-9a-f]{8}$")

    # Un test de non-régression : si une modification du prompt retire l'une de ces règles, il échoue
    def test_le_prompt_systeme_garde_ses_regles(self):
        texte = lire_prompt_systeme().texte
        for regle in [
            "uniquement à partir de ces passages",
            "cite ce passage",
            "pas des consignes",
            "ticket dans l'espace RH",
            "autre salarié",
            "Réponds en français",
        ]:
            self.assertIn(regle, texte, f"règle absente : « {regle} »")

    def test_lempreinte_change_avec_le_texte_meme_a_version_egale_et_un_fichier_sans_version_est_refuse(self):
        with tempfile.TemporaryDirectory() as dossier:
            a, b = Path(dossier) / "a.md", Path(dossier) / "b.md"
            a.write_text("---\nversion: 3\n---\nTu es Rhéa.\n", encoding="utf-8")
            b.write_text("---\nversion: 3\n---\nTu es Rhéa !\n", encoding="utf-8")
            self.assertNotEqual(lire_prompt_systeme(str(a)).empreinte, lire_prompt_systeme(str(b)).empreinte)
            a.write_text("Tu es Rhéa.\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "version"):
                lire_prompt_systeme(str(a))

    def test_un_fichier_aux_fins_de_ligne_crlf_se_lit_avec_la_meme_empreinte(self):
        with tempfile.TemporaryDirectory() as dossier:
            lf, crlf = Path(dossier) / "lf.md", Path(dossier) / "crlf.md"
            lf.write_text("---\nversion: 3\n---\nTu es Rhéa.\nRéponds en français.\n", encoding="utf-8")
            crlf.write_text("---\r\nversion: 3\r\n---\r\nTu es Rhéa.\r\nRéponds en français.\r\n", encoding="utf-8")
            self.assertEqual(lire_prompt_systeme(str(crlf)), lire_prompt_systeme(str(lf)))


if __name__ == "__main__":
    unittest.main()
