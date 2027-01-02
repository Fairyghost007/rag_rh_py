# Faux Drive local pour l'atelier (API Drive v3 simplifiée), sans compte Google.
# Commandes sur l'entrée standard : modifier <id> | partager <id> <groupe|aucun> | quitter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from urllib.parse import urlparse, parse_qs

PORT = 4555
DOSSIER = "kalyo-rh"
G_SALARIES, G_MANAGERS, G_RH = "salaries@kalyo.example", "managers@kalyo.example", "rh@kalyo.example"

fichiers = {
    "drv-001": {"id": "drv-001", "name": "Guide d'accueil des nouveaux arrivants", "mimeType": "application/vnd.google-apps.document",
                "modifiedTime": "2026-10-01T09:00:00Z", "version": "1", "groupes": [G_SALARIES],
                "texte": "# Guide d'accueil des nouveaux arrivants\n\nBienvenue chez Kalyo ! Le premier jour, retrouvez votre badge à l'accueil et votre ordinateur auprès de l'équipe informatique."},
    "drv-002": {"id": "drv-002", "name": "Politique de parrainage des nouveaux arrivants", "mimeType": "application/vnd.google-apps.document",
                "modifiedTime": "2026-10-02T10:00:00Z", "version": "1", "groupes": [G_SALARIES],
                "texte": "# Politique de parrainage\n\nChaque nouveau salarié se voit attribuer un parrain ou une marraine pour trois mois."},
    "drv-003": {"id": "drv-003", "name": "Barème des primes de cooptation (managers)", "mimeType": "application/vnd.google-apps.document",
                "modifiedTime": "2026-10-03T11:00:00Z", "version": "1", "groupes": [G_MANAGERS, G_RH],
                "texte": "# Barème des primes de cooptation\n\nRéservé aux managers et au service RH : la prime est de 800 € par candidat embauché."},
    "drv-004": {"id": "drv-004", "name": "Note interne confidentielle (RH seul)", "mimeType": "application/vnd.google-apps.document",
                "modifiedTime": "2026-10-04T12:00:00Z", "version": "1", "groupes": [G_RH],
                "texte": "# Note interne confidentielle\n\nRéservée au service RH : préparation des entretiens annuels 2027."},
}
jeton = 1
journaux = []


def fiche(f):
    return {k: f[k] for k in ("id", "name", "mimeType", "modifiedTime", "version")} | {"parents": [DOSSIER]}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def envoyer(self, donnees, statut=200, type_="application/json"):
        corps = json.dumps(donnees).encode() if type_ == "application/json" else donnees.encode()
        self.send_response(statut)
        self.send_header("Content-Type", type_)
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):
        global jeton
        u = urlparse(self.path)
        p, q = u.path, parse_qs(u.query)
        if p == "/files" and DOSSIER in (q.get("q") or [""])[0]:
            return self.envoyer({"files": [fiche(f) for f in fichiers.values()]})
        if p == "/changes/startPageToken":
            return self.envoyer({"startPageToken": str(jeton)})
        if p == "/changes":
            depuis = int((q.get("pageToken") or ["1"])[0])
            return self.envoyer({"changes": journaux[depuis - 1:], "newStartPageToken": str(jeton + 1)})
        m = __import__("re").fullmatch(r"/files/([^/]+)(/permissions|/export)?", p)
        if m:
            f = fichiers.get(m[1])
            if not f:
                return self.envoyer({"erreur": "introuvable"}, 404)
            if m[2] == "/permissions":
                return self.envoyer({"permissions": [
                    {"id": f"p{i}", "type": "group", "role": "reader", "emailAddress": e} for i, e in enumerate(f["groupes"])
                ] + [{"id": "owner", "type": "user", "role": "owner", "emailAddress": "rhea-drive@kalyo.iam.gserviceaccount.com"}]})
            if m[2] == "/export":
                return self.envoyer(f["texte"], 200, "text/markdown")
            return self.envoyer(fiche(f))
        self.envoyer({"erreur": "inconnu"}, 404)


serveur = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
print(f"Faux Drive sur http://127.0.0.1:{PORT} — dossier « {DOSSIER} »", flush=True)
import threading
threading.Thread(target=serveur.serve_forever, daemon=True).start()

import sys
if sys.stdin.isatty():
  try:
    while True:
        ligne = input("drive> ").strip()
        cmd, *args = ligne.split()
        f = fichiers.get(args[0]) if args else None
        if cmd == "modifier" and f:
            f["version"] = str(int(f["version"]) + 1)
            from datetime import datetime, timezone
            f["modifiedTime"] = datetime.now(timezone.utc).isoformat()
            f["texte"] += "\n\nMise à jour du " + f["modifiedTime"][:10] + "."
            journaux.append({"fileId": f["id"], "time": f["modifiedTime"], "file": fiche(f)})
            jeton += 1
            print(f"{f['name']} modifié (version {f['version']})")
        elif cmd == "partager" and f:
            f["groupes"] = [] if (len(args) < 2 or args[1] == "aucun") else [args[1]]
            f["version"] = str(int(f["version"]) + 1)
            from datetime import datetime, timezone
            f["modifiedTime"] = datetime.now(timezone.utc).isoformat()
            journaux.append({"fileId": f["id"], "time": f["modifiedTime"], "file": fiche(f)})
            jeton += 1
            print(f"{f['name']} partagé avec {f['groupes'] or 'personne'}")
        elif cmd == "quitter":
            break
        else:
            print("Commandes : modifier <drv-001> | partager <drv-001> <groupe|aucun> | quitter")
  except (EOFError, KeyboardInterrupt):
      pass
else:
    threading.Event().wait()
serveur.shutdown()
