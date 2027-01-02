# Client HTTP pour la boîte Gmail du service RH (faux Gmail local, ou API Gmail avec GMAIL_ACCESS_TOKEN OAuth).
import os

import httpx2


class ClientGmail:
    def __init__(self, adresse: str | None = None):
        self.adresse = (adresse or os.environ.get("GMAIL_ADRESSE", "http://127.0.0.1:4556")).rstrip("/")

    def _entetes(self) -> dict:
        return {"Authorization": f"Bearer {os.environ['GMAIL_ACCESS_TOKEN']}"} if os.environ.get("GMAIL_ACCESS_TOKEN") else {}

    def fils(self, label: str = "RH") -> list[dict]:
        reponse = httpx2.get(f"{self.adresse}/threads", params={"label": label}, headers=self._entetes(), timeout=60)
        if reponse.is_error:
            raise RuntimeError(f"Gmail : HTTP {reponse.status_code} {reponse.text}")
        return reponse.json()["fils"]

    def brouillon(self, id_: str, texte: str) -> None:
        reponse = httpx2.post(f"{self.adresse}/threads/{id_}/draft", json={"texte": texte}, headers=self._entetes(), timeout=60)
        if reponse.is_error:
            raise RuntimeError(f"Gmail : HTTP {reponse.status_code} {reponse.text}")

    def envoyer(self, id_: str, texte: str | None = None) -> dict:
        reponse = httpx2.post(f"{self.adresse}/threads/{id_}/send", json={"texte": texte} if texte else {}, headers=self._entetes(), timeout=60)
        if reponse.is_error:
            raise RuntimeError(f"Gmail : HTTP {reponse.status_code} {reponse.text}")
        return reponse.json()["fil"]
