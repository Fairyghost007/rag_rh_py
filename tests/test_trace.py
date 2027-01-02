# Tests de la trace d'une question : étapes imbriquées, durées, décisions et erreurs caviardées. Lancement : python -m unittest
import unittest

from src.trace.trace import Description, Trace, apercu, avec_trace, etape, nombre, noter, pluriel


class TestTrace(unittest.TestCase):
    def test_helpers(self):
        self.assertEqual(nombre(0.61234), "0,612")
        self.assertEqual(pluriel(1, "candidat"), "1 candidat")
        self.assertEqual(pluriel(3, "candidat"), "3 candidats")
        self.assertEqual(apercu("abc", 10), "abc")
        self.assertEqual(apercu("abcdefghijkl", 5), "abcd…")

    def test_etapes_imbriquees_et_ecouteur(self):
        evenements = []
        trace = Trace(lambda e: evenements.append(e["type"]))
        def faire():
            etape("parent", "Parent", lambda: etape("enfant", "Enfant", lambda: 42, lambda n: Description(f"valeur {n}")), lambda r: Description(f"fait : {r}"))
            noter("decision", "Décision", Description("seuil dépassé"))
        avec_trace(trace, faire)
        self.assertEqual([(e.nom, e.parent, e.statut) for e in trace.etapes], [
            ("enfant", 1, "ok"), ("parent", None, "ok"), ("decision", None, "ok"),
        ])
        self.assertEqual(trace.etapes[0].resume, "valeur 42")
        self.assertEqual(trace.etapes[2].duree_ms, 0)
        self.assertGreaterEqual(len(evenements), 6)

    def test_erreur_caviardee_et_description_ratee(self):
        trace = Trace()
        with self.assertRaisesRegex(RuntimeError, "Incorrect API key"):
            avec_trace(trace, lambda: etape("outil", "Outil",
                                            lambda: (_ for _ in ()).throw(RuntimeError("401 Incorrect API key provided: sk-proj-Ab3Ab3Ab3Ab3Ab3Ab3Ab3Ab3Ab3Ab3Ab3Ab3Ab3Ab3Ab3Ab3Ab3Ab3Ab3Ab3")),
                                            lambda r: Description("jamais")))
        self.assertEqual(trace.etapes[0].statut, "erreur")
        self.assertIn("[secret retiré]", trace.etapes[0].resume)
        self.assertNotIn("Ab3Ab3", trace.etapes[0].resume)
        self.assertEqual(etape("hors-trace", "Hors trace", lambda: 7, lambda r: (_ for _ in ()).throw(RuntimeError("description cassée"))), 7)

    def test_sans_trace_rien_n_est_enregistre(self):
        self.assertEqual(etape("x", "X", lambda: 3, lambda n: Description(str(n))), 3)
        noter("y", "Y", Description("rien"))


if __name__ == "__main__":
    unittest.main()
