# Tests des lots et des reprises, sans réseau. Lancement : python -m unittest
import unittest

from src.embeddings.lots import avec_reprises, par_lots


# Une erreur qui porte un statut HTTP, comme celles des API
def erreur_http(status: int) -> Exception:
    erreur = Exception(f"HTTP {status}")
    erreur.status = status
    return erreur


class TestLots(unittest.TestCase):
    def test_par_lots_decoupe_en_lots_et_garde_l_ordre(self):
        tailles = []
        textes = [f"texte {i}" for i in range(70)]

        def traiter(lot):
            tailles.append(len(lot))
            return [t.upper() for t in lot]

        resultats = par_lots(textes, 32, traiter)
        self.assertEqual(tailles, [32, 32, 6])
        self.assertEqual(resultats, [t.upper() for t in textes])

    def test_avec_reprises_relance_apres_une_limite_de_debit_429(self):
        appels = 0

        def appel():
            nonlocal appels
            appels += 1
            if appels < 3:
                raise erreur_http(429)
            return "ok"

        self.assertEqual(avec_reprises(appel, 4, 1), "ok")
        self.assertEqual(appels, 3)

    def test_avec_reprises_ne_relance_pas_une_requete_invalide_400(self):
        appels = 0

        def appel():
            nonlocal appels
            appels += 1
            raise erreur_http(400)

        with self.assertRaisesRegex(Exception, "HTTP 400"):
            avec_reprises(appel, 4, 1)
        self.assertEqual(appels, 1)

    def test_avec_reprises_abandonne_apres_le_dernier_essai(self):
        appels = 0

        def appel():
            nonlocal appels
            appels += 1
            raise erreur_http(503)

        with self.assertRaisesRegex(Exception, "HTTP 503"):
            avec_reprises(appel, 3, 1)
        self.assertEqual(appels, 3)


if __name__ == "__main__":
    unittest.main()