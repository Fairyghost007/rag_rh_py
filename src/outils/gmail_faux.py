# Faux Gmail local pour l'atelier : fils étiquetés RH, brouillons préparés par Rhéa, correction humaine avant envoi.
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import threading
from urllib.parse import urlparse

PORT = 4556
fils = {
    "f-1": {"id": "f-1", "sujet": "Combien de jours de télétravail par semaine ?", "expediteur": "morgane.moreau@kalyo.example",
            "message": "Bonjour, j'aimerais confirmer le nombre de jours de télétravail autorisés depuis mars 2026. Merci.",
            "label": "RH", "brouillon": None, "envoye": None, "corrige": False},
    "f-2": {"id": "f-2", "sujet": "Délai pour envoyer une note de frais", "expediteur": "yanis.boucher@kalyo.example",
            "message": "Bonjour, dans quel délai dois-je transmettre ma note de frais après un déplacement ? Merci.",
            "label": "RH", "brouillon": None, "envoye": None, "corrige": False},
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def envoyer_json(self, o, statut=200):
        corps = json.dumps(o, ensure_ascii=False).encode()
        self.send_response(statut)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):
        if urlparse(self.path).path == "/threads":
            return self.envoyer_json({"fils": [f for f in fils.values() if f["label"] == "RH"]})
        self.envoyer_json({"erreur": "inconnu"}, 404)

    def do_POST(self):
        m = re.fullmatch(r"/threads/([^/]+)/(draft|send)", urlparse(self.path).path)
        if not m or m[1] not in fils:
            return self.envoyer_json({"erreur": "inconnu"}, 404)
        f = fils[m[1]]
        corps = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
        if m[2] == "draft":
            f["brouillon"] = corps.get("texte", "")
            return self.envoyer_json({"fil": f})
        texte = corps.get("texte") or f["brouillon"] or ""
        f["envoye"] = texte
        f["corrige"] = f["brouillon"] is not None and texte.strip() != f["brouillon"].strip()
        self.envoyer_json({"fil": f})


serveur = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
print(f"Faux Gmail sur http://127.0.0.1:{PORT} — boîte RH, {len(fils)} fils", flush=True)
threading.Thread(target=serveur.serve_forever, daemon=True).start()
import sys
if sys.stdin.isatty():
  try:
    while True:
        ligne = input("gmail> ").strip()
        cmd, *args = ligne.split()
        if cmd == "liste":
            for f in fils.values():
                print(f"  {f['id']} [{f['label']}] {f['sujet']}" + (" (brouillon prêt)" if f["brouillon"] else "") + (" (corrigé)" if f["corrige"] else ""))
        elif cmd == "corriger" and args and args[0] in fils:
            f = fils[args[0]]
            f["envoye"] = " ".join(args[1:])
            f["corrige"] = f["brouillon"] is not None and f["envoye"].strip() != f["brouillon"].strip()
            print(f"{f['id']} : {'envoyé, corrigé' if f['corrige'] else 'envoyé tel quel'}")
        elif cmd == "quitter":
            break
        else:
            print("Commandes : liste | corriger <f-1> <texte> | quitter")
  except (EOFError, KeyboardInterrupt):
      pass
else:
    threading.Event().wait()
serveur.shutdown()
