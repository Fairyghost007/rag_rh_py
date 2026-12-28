# Essai des trois mesures sur de vrais embeddings : produit scalaire, cosinus et distance.
# Lancement : python -m src.outils.essai_similarite
import sys

import httpx2

from src.config import config
from src.embeddings.similarite import cosinus, distance, normaliser, norme, produit_scalaire

# Voyage ne renvoie que des vecteurs déjà normalisés : seul Jina permet de demander les vecteurs bruts
if config.EMBEDDING_PROVIDER != "jina":
    sys.exit("Cet essai demande des vecteurs bruts, que seul Jina permet : passez EMBEDDING_PROVIDER à jina.")

question = "Combien de jours de télétravail ai-je par semaine ?"
passages = [
    "Depuis le 1er mars 2026, vous pouvez télétravailler jusqu'à trois jours par semaine, sur accord de votre manager.",
    "Chaque équipe fixe avec son manager au moins un jour de présence commun par semaine.",
    "Un salarié à temps plein acquiert 25 jours ouvrés de congés payés par an.",
    "Le plafond d'un repas avec un client est de 45 € par personne à Paris.",
]


# Vecteurs bruts : normalized=False demande à Jina de NE PAS normaliser, pour voir leur longueur
def vectoriser_bruts(textes: list[str], task: str) -> list[list[float]]:
    reponse = httpx2.post(
        "https://api.jina.ai/v1/embeddings",
        headers={"Authorization": f"Bearer {config.JINA_API_KEY}"},
        json={"model": config.EMBEDDING_MODEL, "task": task, "normalized": False, "input": textes},
        timeout=30,
    )
    if reponse.is_error:
        raise RuntimeError(f"Jina {reponse.status_code} : {reponse.text}")
    return [d["embedding"] for d in reponse.json()["data"]]


def afficher(titre: str, requete: list[float], candidats: list[list[float]]) -> None:
    print(f"\n{titre} (norme de la question : {norme(requete):.3f})")
    print("  produit   cosinus   distance   norme   passage")
    for v, passage in zip(candidats, passages):
        colonnes = [produit_scalaire(requete, v), cosinus(requete, v), distance(requete, v), norme(v)]
        print("  " + "   ".join(f"{x:7.3f}" for x in colonnes) + "   " + passage[:45] + "…")


q, = vectoriser_bruts([question], "retrieval.query")
vecteurs = vectoriser_bruts(passages, "retrieval.passage")
afficher("Vecteurs bruts", q, vecteurs)
afficher("Vecteurs normalisés", normaliser(q), [normaliser(v) for v in vecteurs])
