# Confier la documentation de Kalyo au RAG géré de Gemini File Search.
# Lancement : python -m src.outils.store_creer (nécessite GEMINI_API_KEY, palier gratuit Google AI Studio)
import time
from pathlib import Path

from src.agent.fichiers import DOSSIER_TEXTES
from src.decoupage.corpus import lire_documents
from src.gere.client import client_gemini, gemini_fetch
from src.gere.store import attributs_de, ecrire_store, FICHIER_STORE, metadonnees_gemini
from src.recherche.passages import aujourdhui
from src.stockage.chunks import date_de_fin

cle, base = client_gemini()
documents = lire_documents()
par_id = {d.id: d for d in documents}
ouverts = [d for d in documents if d.metadonnees.acces == "tous"]

cree = gemini_fetch(base, cle, "fileSearchStores", method="POST", headers={"Content-Type": "application/json"},
                    json={"displayName": "rhea-kalyo"}).json()
print(f"Store Gemini {cree['name']} créé")
store = {"id": cree["name"], "nom": cree.get("displayName", "rhea-kalyo"), "date": aujourdhui(), "fichiers": {}}
ecrire_store(store)


def attendre_operation(operation: str) -> None:
    for _ in range(60):
        op = gemini_fetch(base, cle, operation).json()
        if op.get("done"):
            if op.get("error"):
                raise RuntimeError(op["error"].get("message", "échec de l'indexation Gemini"))
            return
        time.sleep(1)
    raise TimeoutError(f"Indexation Gemini trop lente : {operation}")


echecs = 0
for d in ouverts:
    attributs = attributs_de(d, date_de_fin(d, par_id))
    contenu = (Path(DOSSIER_TEXTES) / f"{d.id}.md").read_text(encoding="utf-8")
    limite = "----rhea-gemini"
    partie = (
        f"--{limite}\nContent-Type: application/json; charset=UTF-8\n\n"
        + __import__("json").dumps({"file": {"displayName": f"{d.id}.md"}}, ensure_ascii=False)
        + f"\n--{limite}\nContent-Type: text/markdown; charset=UTF-8\n\n{contenu}\n--{limite}--\n"
    )
    fichier = gemini_fetch(
        base, cle, "upload/v1beta/files?uploadType=multipart", method="POST",
        headers={"Content-Type": f"multipart/related; boundary={limite}"}, content=partie.encode("utf-8"),
    ).json()
    nom_fichier = (fichier.get("file") or {}).get("name")
    if not nom_fichier:
        echecs += 1
        print(f"{d.id:<20} ÉCHEC du téléversement")
        continue
    store["fichiers"][d.id] = nom_fichier
    ecrire_store(store)
    importation = gemini_fetch(
        base, cle, f"{cree['name']}:importFile", method="POST", headers={"Content-Type": "application/json"},
        json={"fileName": nom_fichier, "customMetadata": metadonnees_gemini(attributs)},
    ).json()
    if importation.get("name"):
        attendre_operation(importation["name"])
    print(f"{d.id:<20} indexé ({attributs['debut']} → {attributs['fin']})")
print(f"\n{len(ouverts) - echecs} fichiers indexés sur {len(ouverts)} ; identifiants dans {FICHIER_STORE}")
