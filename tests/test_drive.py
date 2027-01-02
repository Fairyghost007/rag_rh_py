# Tests des sources de l'entreprise : propagation des droits Drive et synchronisation incrémentale
# depuis un faux Drive local, sans compte Google. Lancement : python -m unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest

from src.sources.drive.api import ClientDrive
from src.sources.drive.droits import niveau_des_droits, profils_du
from src.sources.drive.synchroniser import lire_etat, suivre_changements, synchroniser_tout

annuaire = {
    "domaine": "kalyo.example",
    "groupes": {"salarie": "salaries@kalyo.example", "manager": "managers@kalyo.example", "rh": "rh@kalyo.example"},
}


def perm(type_, email=None, **extra):
    return {"id": "p", "type": type_, "role": "reader", "emailAddress": email, **extra}


class TestDrive(unittest.TestCase):
    def test_profils_du(self):
        self.assertEqual(profils_du(perm("anyone"), annuaire), ["salarie", "manager", "rh"])
        self.assertEqual(profils_du(perm("domain", domain="kalyo.example"), annuaire), ["salarie", "manager", "rh"])
        self.assertEqual(profils_du(perm("domain", domain="autre.example"), annuaire), [])
        self.assertEqual(profils_du(perm("group", "managers@kalyo.example"), annuaire), ["manager"])
        self.assertEqual(profils_du(perm("group", "salaries@kalyo.example"), annuaire), ["salarie", "manager", "rh"])
        self.assertEqual(profils_du(perm("user", "une.personne@kalyo.example"), annuaire), [])
        self.assertEqual(profils_du(perm("anyone", deleted=True), annuaire), [])

    def test_niveau_des_droits_strict(self):
        self.assertEqual(niveau_des_droits([perm("group", "salaries@kalyo.example")], annuaire)["niveau"], "tous")
        self.assertEqual(niveau_des_droits([perm("anyone")], annuaire)["niveau"], "tous")
        self.assertEqual(niveau_des_droits([perm("group", "managers@kalyo.example"), perm("group", "rh@kalyo.example")], annuaire)["niveau"], "manager")
        self.assertEqual(niveau_des_droits([perm("group", "rh@kalyo.example")], annuaire)["niveau"], "rh")
        self.assertIn("manager seulement", niveau_des_droits([perm("group", "managers@kalyo.example")], annuaire)["refus"])
        self.assertIn("aucun groupe", niveau_des_droits([perm("user", "une.personne@kalyo.example")], annuaire)["refus"])

    def test_synchronisation_et_suivi(self):
        etat = {"version": "1", "jeton": 1, "journaux": []}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def envoyer(self, o):
                corps = json.dumps(o).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(corps)

            def do_GET(self):
                from urllib.parse import urlparse, parse_qs
                u, q = urlparse(self.path), parse_qs(urlparse(self.path).query)
                if u.path == "/files" and "kalyo-rh" in (q.get("q") or [""])[0]:
                    return self.envoyer({"files": [{"id": "d1", "name": "Guide", "mimeType": "text/markdown",
                                                    "modifiedTime": "2026-10-01T00:00:00Z", "version": etat["version"]}]})
                if u.path == "/changes/startPageToken":
                    return self.envoyer({"startPageToken": str(etat["jeton"])})
                if u.path == "/changes":
                    return self.envoyer({"changes": etat["journaux"], "newStartPageToken": str(etat["jeton"] + 1)})
                if u.path == "/files/d1/permissions":
                    return self.envoyer({"permissions": [perm("group", "salaries@kalyo.example")]})
                if u.path == "/files/d1/export":
                    corps = f"# Guide\n\nVersion {etat['version']}.".encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/markdown")
                    self.end_headers()
                    return self.wfile.write(corps)
                self.send_response(404)
                self.end_headers()

        serveur = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        port = serveur.server_address[1]
        threading.Thread(target=serveur.serve_forever, daemon=True).start()
        client = ClientDrive(f"http://127.0.0.1:{port}")
        cwd = Path.cwd()
        with tempfile.TemporaryDirectory(prefix="drive-py-") as dossier:
            try:
                __import__("os").chdir(dossier)
                b1 = synchroniser_tout(client, annuaire, "kalyo-rh")
                self.assertEqual(b1["ajoutes"], ["Guide"])
                self.assertEqual(b1["jeton"], "1")
                self.assertEqual(lire_etat()["fichiers"]["d1"]["acces"], "tous")
                self.assertIn("acces: tous", (Path("corpus/drive/DRV-d1.md")).read_text(encoding="utf-8"))
                self.assertEqual(synchroniser_tout(client, annuaire, "kalyo-rh")["ajoutes"], [])
                etat["version"] = "2"
                etat["journaux"].append({"fileId": "d1", "time": "2026-10-05T00:00:00Z",
                                          "file": {"id": "d1", "name": "Guide", "mimeType": "text/markdown",
                                                   "modifiedTime": "2026-10-05T00:00:00Z", "version": "2"}})
                etat["jeton"] = 2
                b2 = suivre_changements(client, annuaire, "kalyo-rh")
                self.assertEqual(b2["modifies"], ["Guide"])
                self.assertIn("Version 2.", Path("corpus/drive/DRV-d1.md").read_text(encoding="utf-8"))
            finally:
                __import__("os").chdir(cwd)
                serveur.shutdown()


if __name__ == "__main__":
    unittest.main()
