# Tests des protections d'exploitation : disjoncteur, limiteur, clé de cache et schéma d'observations.
# Ni clé ni modèle : Lancement : python -m unittest
import threading
import time
import unittest

from src.cache.semantique import cle_semantique
from src.charge.disjoncteur import Disjoncteur, du_fournisseur
from src.charge.limiteur import Limiteur
from src.observabilite.observations import SCHEMA_OBSERVATIONS


class ErreurHttp(Exception):
    def __init__(self, status, message="erreur"):
        super().__init__(message)
        self.status = status


class TestProductionOps(unittest.TestCase):
    def test_du_fournisseur(self):
        self.assertTrue(du_fournisseur(ErreurHttp(429)))
        self.assertTrue(du_fournisseur(ErreurHttp(503)))
        self.assertTrue(du_fournisseur(ErreurHttp(402)))
        self.assertTrue(du_fournisseur(OSError("ECONNRESET")))
        self.assertTrue(du_fournisseur(ErreurHttp(400, "quota exceeded")))
        self.assertFalse(du_fournisseur(ErreurHttp(400, "invalid request")))
        self.assertFalse(du_fournisseur(ErreurHttp(401)))

    def test_disjoncteur(self):
        d = Disjoncteur(2, 0.01, maintenant=lambda: self._maintenant)
        self._maintenant = 1000.0
        with self.assertRaises(ErreurHttp):
            d.appeler(lambda: (_ for _ in ()).throw(ErreurHttp(503)))
        self.assertEqual(d.etat, "ferme")
        with self.assertRaises(ErreurHttp):
            d.appeler(lambda: (_ for _ in ()).throw(ErreurHttp(503)))
        self.assertEqual(d.etat, "ouvert")
        with self.assertRaisesRegex(RuntimeError, "disjoncteur ouvert"):
            d.appeler(lambda: "ok")
        self._maintenant += 0.02
        self.assertEqual(d.appeler(lambda: "ok"), "ok")
        self.assertEqual(d.etat, "ferme")

    def test_limiteur(self):
        l = Limiteur(1, 1)
        sortie1 = l.entrer()
        obtenues = []
        attente = threading.Thread(target=lambda: obtenues.append(l.entrer()))
        attente.start()
        time.sleep(0.05)  # le thread est maintenant en attente
        self.assertEqual(l.occupation["enAttente"], 1)
        with self.assertRaisesRegex(RuntimeError, "Trop de questions en attente"):
            l.entrer()
        sortie1()
        attente.join(timeout=2)
        self.assertEqual(len(obtenues), 1)
        self.assertEqual(l.occupation["enCours"], 1)
        obtenues[0]()
        self.assertEqual(l.occupation["enCours"], 0)

    def test_cle_de_cache(self):
        self.assertNotEqual(cle_semantique("salarie", "v5"), cle_semantique("rh", "v5"))
        self.assertNotEqual(cle_semantique("salarie", "v5"), cle_semantique("salarie", "v6"))

    def test_schema_observations_sans_texte(self):
        colonnes = [l.strip().split()[0].strip(",") for l in SCHEMA_OBSERVATIONS.splitlines()
                    if l.strip().startswith(("question ", "salarie ", "etapes_detail "))]
        self.assertIn("question", colonnes)
        self.assertIn("salarie", colonnes)
        self.assertNotIn("reponse", "\n".join(colonnes))


if __name__ == "__main__":
    unittest.main()
