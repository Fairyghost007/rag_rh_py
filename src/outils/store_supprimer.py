# Supprimer le store Gemini et les fichiers téléversés. Une ressource déjà supprimée (404) ne bloque pas le nettoyage.
# Lancement : python -m src.outils.store_supprimer
from pathlib import Path

from src.gere.client import client_gemini, gemini_fetch
from src.gere.store import FICHIER_STORE, lire_store

cle, base = client_gemini()
store = lire_store()


def supprimer(chemin: str) -> bool:
    try:
        gemini_fetch(base, cle, chemin, method="DELETE")
        return True
    except RuntimeError as erreur:
        if "HTTP 404" in str(erreur):
            return False
        raise


print(f"Store {store['id']} {'supprimé' if supprimer(f\"{store['id']}?force=true\") else 'déjà supprimé'}")
n = sum(1 for fichier in store["fichiers"].values() if supprimer(fichier))
Path(FICHIER_STORE).unlink(missing_ok=True)
print(f"{n} fichiers supprimés ; {FICHIER_STORE} effacé")
