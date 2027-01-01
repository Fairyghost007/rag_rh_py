# Tests des outils de la recherche sans vecteurs, sur deux fichiers écrits dans un dossier temporaire.
import tempfile
import unittest
from pathlib import Path

from src.agent.boucle import AppelOutil, executer
from src.agent.fichiers import outils_fichiers
from src.agent.sources import fichiers_cites

contexte = {"date": "2026-10-13", "profil": "salarie"}


class TestFichiers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dossier = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls.dossier.name)
        (cls.tmp / "FAQ-RH.md").write_text(
            "<!-- FAQ-RH · faq -->\n# FAQ RH de Kalyo\n\n## Jours fériés\n\nLe lundi de Pentecôte est travaillé : journée de solidarité.\n",
            encoding="utf-8",
        )
        (cls.tmp / "INT-SITE-LYON.md").write_text(
            "<!-- INT-SITE-LYON · intranet -->\n# Le site de Lyon\n\nBâtiment ouvert de 7 h 30 à 20 h.\n",
            encoding="utf-8",
        )
        cls.lister, cls.chercher, cls.lire = outils_fichiers(str(cls.tmp))

    @classmethod
    def tearDownClass(cls):
        cls.dossier.cleanup()

    def test_lister_fichiers(self):
        self.assertEqual(
            self.lister.executer({}, contexte).texte,
            "FAQ-RH.md  <!-- FAQ-RH · faq -->\nINT-SITE-LYON.md  <!-- INT-SITE-LYON · intranet -->",
        )

    def test_chercher_texte_sans_accents_ni_majuscules(self):
        texte = self.chercher.executer(self.chercher.valider({"motif": "PENTECOTE"}), contexte).texte
        self.assertEqual(texte, "FAQ-RH.md:6: Le lundi de Pentecôte est travaillé : journée de solidarité.")
        self.assertEqual(self.chercher.executer(self.chercher.valider({"motif": "solidarite lundi"}), contexte).texte, texte)
        self.assertEqual(self.chercher.executer(self.chercher.valider({"motif": "cantine"}), contexte).texte, "Aucune ligne ne contient « cantine ».")

    def test_lire_fichier_rend_les_lignes_numerotees_et_rien_hors_du_dossier(self):
        args = self.lire.valider({"fichier": "INT-SITE-LYON.md", "debut": 2, "fin": 4})
        self.assertEqual(
            self.lire.executer(args, contexte).texte,
            "INT-SITE-LYON.md, lignes 2 à 4 sur 4 :\n2: # Le site de Lyon\n3: \n4: Bâtiment ouvert de 7 h 30 à 20 h.",
        )
        dehors = self.lire.executer(self.lire.valider({"fichier": "../.env", "debut": 1, "fin": 5}), contexte)
        self.assertRegex(dehors.texte, r"^Fichier inconnu : \.\./\.env")

    def test_lire_fichier_refuse_un_debut_invalide_ou_une_fin_avant_le_debut(self):
        a = executer(AppelOutil("l", "lire_fichier", {"fichier": "FAQ-RH.md", "debut": 0, "fin": 3}), [self.lire], contexte)
        b = executer(AppelOutil("l", "lire_fichier", {"fichier": "FAQ-RH.md", "debut": 5, "fin": 2}), [self.lire], contexte)
        self.assertEqual([a.erreur, b.erreur], [True, True])

    def test_fichiers_cites(self):
        texte = "Le lundi de Pentecôte est travaillé [FAQ-RH.md]. Il n'est pas payé en plus [POL-Conges-Absences.md]."
        self.assertEqual(
            fichiers_cites(texte, {"FAQ-RH"}),
            {"cites": ["FAQ-RH"], "inventes": ["POL-Conges-Absences"]},
        )


if __name__ == "__main__":
    unittest.main()
