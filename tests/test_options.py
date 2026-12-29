# Tests des options de recherche des outils d'évaluation. Lancement : python -m unittest
import argparse
import unittest

from src.recherche.options import decrire, lire_reglages, options_recherche
from src.recherche.reglages import reglages_par_defaut


def args(**kw):
    parser = options_recherche(argparse.ArgumentParser())
    return parser.parse_args(
        [
            item
            for cle, valeur in kw.items()
            for option in [cle.replace("_", "-")]
            for item in (
                [f"--{option}", str(valeur)] if not isinstance(valeur, bool)
                else ([f"--{option}"] if valeur else [f"--no-{option}"])
            )
        ]
    )


class TestOptions(unittest.TestCase):
    def test_sans_option_les_reglages_de_rhea_et_une_option_les_change(self):
        self.assertEqual(lire_reglages(args()), reglages_par_defaut())
        r = lire_reglages(args(mode="vectorielle", poids="1,0.25", candidats=20))
        self.assertEqual([r["mode"], r["poids"], r["candidats"]], ["vectorielle", [1.0, 0.25], 20])
        r = lire_reglages(args(vocabulaire=True, filtres_extraits=False, condensation=False))
        self.assertEqual(decrire(r), "hybride 1/0.5, vocabulaire")

    def test_une_valeur_invalide_est_refusee(self):
        with self.assertRaisesRegex(ValueError, "poids"):
            lire_reglages(args(poids="1,"))
        with self.assertRaisesRegex(ValueError, "poids"):
            lire_reglages(args(poids="0,0"))
        with self.assertRaisesRegex(ValueError, "candidats 20"):
            lire_reglages(args(reclassement=True))
        with self.assertRaisesRegex(ValueError, "ne se combinent pas"):
            lire_reglages(args(reclassement=True, diversite="0.7"))


if __name__ == "__main__":
    unittest.main()
