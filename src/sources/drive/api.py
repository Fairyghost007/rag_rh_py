# Client HTTP pour l'API Google Drive v3 (ou le faux Drive local de l'atelier), sans SDK.
# Avec un vrai compte : DRIVE_ADRESSE=https://www.googleapis.com/drive/v3,
# GOOGLE_APPLICATION_CREDENTIALS=secrets/drive.json (jwt RS256, portée drive.readonly).
import base64
import json
import os
import time
from pathlib import Path

import httpx2


class ErreurDrive(Exception):
    def __init__(self, message: str, status: int):
        super().__init__(message)
        self.status = status


def _b64(donnees: bytes | str) -> str:
    return base64.urlsafe_b64encode(donnees.encode() if isinstance(donnees, str) else donnees).decode().rstrip("=")


def _jeton_compte_service(chemin: str) -> str:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding

    cle = json.loads(Path(chemin).read_text(encoding="utf-8"))
    maintenant = int(time.time())
    entete = _b64(json.dumps({"alg": "RS256", "typ": "JWT"}))
    corps = _b64(json.dumps({
        "iss": cle["client_email"], "scope": "https://www.googleapis.com/auth/drive.readonly",
        "aud": cle.get("token_uri", "https://oauth2.googleapis.com/token"),
        "iat": maintenant, "exp": maintenant + 3600,
    }))
    privee = __import__("cryptography.hazmat.primitives.serialization", fromlist=["load_pem_private_key"]).load_pem_private_key(
        cle["private_key"].encode(), password=None
    )
    signature = privee.sign(f"{entete}.{corps}".encode(), padding.PKCS1v15(), hashes.SHA256())
    reponse = httpx2.post(cle.get("token_uri", "https://oauth2.googleapis.com/token"),
                          data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                                "assertion": f"{entete}.{corps}.{_b64(signature)}"})
    if reponse.is_error:
        raise ErreurDrive(f"OAuth : HTTP {reponse.status_code} {reponse.text}", reponse.status_code)
    return reponse.json()["access_token"]


class ClientDrive:
    def __init__(self, adresse: str | None = None):
        self.adresse = (adresse or os.environ.get("DRIVE_ADRESSE", "http://127.0.0.1:4555")).rstrip("/")
        self._jeton: str | None = None

    def _entetes(self) -> dict:
        if not self._jeton and os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
            self._jeton = _jeton_compte_service(os.environ["GOOGLE_APPLICATION_CREDENTIALS"])
        return {"Authorization": f"Bearer {self._jeton}"} if self._jeton else {}

    def _requete(self, chemin: str, params: dict | None = None) -> dict:
        reponse = httpx2.get(f"{self.adresse}/{chemin.lstrip('/')}", params=params, headers=self._entetes(), timeout=60)
        if reponse.is_error:
            raise ErreurDrive(f"Drive : HTTP {reponse.status_code} {reponse.text}", reponse.status_code)
        return reponse.json()

    def lister(self, dossier: str) -> list[dict]:
        liste, page = [], None
        while True:
            lu = self._requete("files", {
                "q": f"'{dossier}' in parents and trashed = false",
                "fields": "nextPageToken,files(id,name,mimeType,modifiedTime,parents,version)",
                "pageSize": "100", **({"pageToken": page} if page else {}),
            })
            liste.extend(lu.get("files", []))
            page = lu.get("nextPageToken")
            if not page:
                return liste

    def droits(self, id_: str) -> list[dict]:
        liste, page = [], None
        while True:
            lu = self._requete(f"files/{id_}/permissions", {
                "fields": "nextPageToken,permissions(id,type,role,emailAddress,domain,deleted)",
                "pageSize": "100", **({"pageToken": page} if page else {}),
            })
            liste.extend(lu.get("permissions", []))
            page = lu.get("nextPageToken")
            if not page:
                return liste

    def contenu(self, id_: str) -> str:
        reponse = httpx2.get(f"{self.adresse}/files/{id_}/export", params={"mimeType": "text/markdown"}, headers=self._entetes(), timeout=60)
        if reponse.is_error:
            raise ErreurDrive(f"Drive export : HTTP {reponse.status_code}", reponse.status_code)
        return reponse.text

    def jeton_de_depart(self) -> str:
        return self._requete("changes/startPageToken")["startPageToken"]

    def changements(self, jeton: str) -> tuple[list[dict], str]:
        page, tous, suivant = jeton, [], jeton
        while page:
            lu = self._requete("changes", {
                "pageToken": page,
                "fields": "nextPageToken,newStartPageToken,changes(fileId,removed,time,file(id,name,mimeType,modifiedTime,parents,version))",
                "pageSize": "1000", "includeRemoved": "true",
            })
            tous.extend(lu.get("changes", []))
            page = lu.get("nextPageToken")
            if lu.get("newStartPageToken"):
                suivant = lu["newStartPageToken"]
        return tous, suivant
