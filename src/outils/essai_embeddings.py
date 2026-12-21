# Essai du fournisseur d'embeddings choisi dans .env : un lot de textes, la dimension, requête et document.
# Lancement : python -m src.outils.essai_embeddings ["question"]
import sys
import time
from pathlib import Path

from src.config import config
from src.embeddings.fournisseurs import vectoriser
from src.embeddings.similarite import norme, produit_scalaire

print(f"Fournisseur {config.EMBEDDING_PROVIDER}, modèle {config.EMBEDDING_MODEL}")

# 1. Toute la FAQ d'un coup : vectoriser découpe en lots de 32 textes
faq = Path("corpus/faq/faq-rh.md").read_text(encoding="utf-8")
entrees = [bloc.strip() for bloc in faq.split("\n## ")[1:]]
debut = time.perf_counter()
vecteurs = vectoriser(entrees, "document")
print(f"{len(vecteurs)} entrées vectorisées en {round((time.perf_counter() - debut) * 1000)} ms")
print(f"{len(vecteurs[0])} dimensions, norme {norme(vecteurs[0]):.3f}")
print("Début du premier vecteur : " + "  ".join(f"{x:.3f}" for x in vecteurs[0][:5]) + " …")

# 2. La même question, encodée comme une requête, puis comme un document
question = " ".join(sys.argv[1:]) or "Je pars en vacances trois semaines cet été, je dois prévenir quand ?"
for usage in ("requete", "document"):
    (v,) = vectoriser([question], usage)
    classement = sorted(
        ((produit_scalaire(v, vecteurs[i]), texte.split("\n")[0]) for i, texte in enumerate(entrees)),
        reverse=True,
    )[:3]
    print(f"\nQuestion encodée comme {usage} :")
    for score, titre in classement:
        print(f"  {score:.3f}  {titre}")