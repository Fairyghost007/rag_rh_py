# L'interface web du cours : cinq vues construites dans web/, servies depuis web/dist/, et les routes
# d'inspection (/api/sources, /api/brouillons, /retours) protégées par X-Matricule.
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api.inspection import lecteur_des_sources
from src.api.serveur_rhea import creer_serveur_rhea
from src.sources.drive.synchroniser import ecrire_etat


class BaseFausse:
    def __init__(self):
        self.notes = []

    def query(self, sql, parametres=None):
        parametres = parametres or []
        if "to_regclass('taches')" in sql:
            return [{"existe": None}]
        if "FROM salaries" in sql:
            return [{"role": "salarie" if parametres[0] == "K0101" else "rh"}]
        if "INSERT INTO observations" in sql:
            self.notes.append(list(parametres))
            return [{"id": 7}]
        if "INSERT INTO retours" in sql:
            self.notes.append(["retour", *parametres])
            return []
        return []


class TestInterface(unittest.TestCase):
    def setUp(self):
        self.base = BaseFausse()
        self.client = TestClient(creer_serveur_rhea(self.base))

    def test_les_cinq_vues_de_l_interface_construite(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        for vue in ("conversation", "trace", "observations", "sources", "brouillons"):
            self.assertIn(f'id="vue-{vue}"', page.text)
        self.assertIn("Alt+4", page.text)
        self.assertIn("Alt+5", page.text)
        js = self.client.get("/app.js")
        self.assertEqual(js.status_code, 200)
        self.assertIn("/api/sources", js.text)
        self.assertIn("/api/brouillons", js.text)
        self.assertIn("/retours", js.text)
        self.assertEqual(self.client.get("/styles.css").status_code, 200)
        config = self.client.get("/api/configuration")
        self.assertEqual(config.status_code, 200)
        self.assertIn("modele", config.json())

    def test_api_sources_montre_a_chaque_profil_ce_qu_il_peut_lire_et_la_fraicheur(self):
        with tempfile.TemporaryDirectory() as dossier:
            fichier = str(Path(dossier) / "drive.json")
            ecrire_etat({
                "dossier": "kalyo-rh", "jeton": "1",
                "fichiers": {
                    "drv-001": {"id": "drv-001", "name": "Guide d'accueil", "acces": "tous", "version": "1",
                                "modifiedTime": "2026-10-01T09:00:00Z", "dossier": "kalyo-rh",
                                "mimeType": "application/vnd.google-apps.document",
                                "modifie": "2026-10-01T09:00:00Z", "lu": "2026-10-02T10:00:00Z"},
                    "drv-002": {"id": "drv-002", "name": "Enveloppe des primes (brouillon)", "acces": "rh", "version": "1",
                                "modifiedTime": "2026-10-01T09:00:00Z", "dossier": "kalyo-rh"},
                },
                "ecartes": {"drv-003": "expéditeur inconnu de l'annuaire"},
                "dernier": {"type": "synchroniser", "date": "2026-10-02T10:00:00Z",
                            "ajoutes": 2, "modifies": 0, "retires": 0, "ecartes": 1},
            }, fichier)
            lecteur = lecteur_des_sources(self.base, {"drive": fichier})
            salarie = lecteur["sources"]("salarie")
            self.assertEqual(len(salarie["drive"]["fichiers"]), 1)
            f = salarie["drive"]["fichiers"][0]
            self.assertEqual(f["document"], "DRV-DRV-001")
            self.assertEqual(f["modifie"], "2026-10-01T09:00:00Z")
            self.assertEqual(f["lu"], "2026-10-02T10:00:00Z")
            self.assertEqual(f["lien"], "https://docs.google.com/document/d/drv-001/edit")
            self.assertEqual(salarie["drive"]["ecartes"], 1)
            self.assertEqual(salarie["drive"]["refuses"], [])

            rh = lecteur["sources"]("rh")
            self.assertEqual(len(rh["drive"]["fichiers"]), 2)
            self.assertEqual(rh["drive"]["refuses"], [{"document": "DRV-DRV-003", "refus": "expéditeur inconnu de l'annuaire"}])

    def test_api_sources_sans_etat_drive_ne_echoue_pas(self):
        with tempfile.TemporaryDirectory() as dossier:
            lecteur = lecteur_des_sources(self.base, {"drive": str(Path(dossier) / "absent.json")})
            self.assertIsNone(lecteur["sources"]("salarie")["drive"])
        reponse = self.client.get("/api/sources", headers={"X-Matricule": "K0101"})
        self.assertEqual(reponse.status_code, 200)
        self.assertIn("drive", reponse.json())

    def test_la_boite_rh_est_protegee_et_les_avis_enregistres(self):
        fils = [{"id": "f-1", "sujet": "Télétravail", "expediteur": "m@kalyo.example",
                 "message": "Bonjour", "label": "RH", "brouillon": "Trois jours", "envoye": None, "corrige": False}]
        with patch("src.sources.gmail.api.ClientGmail.fils", return_value=fils):
            self.assertEqual(self.client.get("/api/brouillons").status_code, 401)
            self.assertEqual(self.client.get("/api/brouillons", headers={"X-Matricule": "K0101"}).status_code, 403)
            rh = self.client.get("/api/brouillons", headers={"X-Matricule": "K0001"})
            self.assertEqual(rh.status_code, 200)
            self.assertEqual(rh.json()[0]["brouillon"], "Trois jours")
            sources = self.client.get("/api/sources", headers={"X-Matricule": "K0101"})
            self.assertEqual(sources.status_code, 200)
            self.assertEqual(sources.json()["brouillons"], 1)
        with patch("src.api.serveur_rhea.enregistrer_retour",
                   side_effect=lambda b, oid, note, com: self.base.notes.append(["retour", oid, note, com])):
            retour = self.client.post("/retours", headers={"X-Matricule": "K0101"},
                                      json={"observation_id": 7, "note": 4, "commentaire": "claire"})
        self.assertEqual(retour.status_code, 200)
        self.assertEqual(self.base.notes[-1], ["retour", 7, 4, "claire"])


if __name__ == "__main__":
    unittest.main()
