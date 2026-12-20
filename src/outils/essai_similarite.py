# Essai des trois mesures sur de vrais embeddings : produit scalaire, cosinus et distance.
# Lancement : python -m src.outils.essai_similarite
import sys

import httpx2

from src.config import config
from src.embeddings.similarite import cosinus, distance, normaliser, norme, produit_scalaire

# Voyage ne renvoie que des vecteurs déjà normalisés : impossible d'en obtenir de bruts
if config.EMBEDDING_PROVIDER == "voyage":
    sys.exit("Cet essai demande des vecteurs bruts : passez EMBEDDING_PROVIDER à sentence_transformers ou jina.")

question = "Combien de jours de télétravail ai-je par semaine ?"
passages = [
    "Depuis le 1er mars 2026, vous pouvez télétravailler jusqu'à trois jours par semaine, sur accord de votre manager.",
    "Chaque équipe fixe avec son manager au moins un jour de présence commun par semaine.",
    "Un salarié à temps plein acquiert 25 jours ouvrés de congés payés par an.",
    "Le plafond d'un repas avec un client est de 45 € par personne à Paris.",
]


# Vecteurs bruts : on demande au modèle de NE PAS normaliser, pour voir leur longueur
def vectoriser_bruts(question: str, passages: list[str]) -> tuple[list[float], list[list[float]]]:
    if config.EMBEDDING_PROVIDER == "jina":
        def appeler(textes: list[str], task: str) -> list[list[float]]:
            reponse = httpx2.post(
                "https://api.jina.ai/v1/embeddings",
                headers={"Authorization": f"Bearer {config.JINA_API_KEY}"},
                json={"model": config.EMBEDDING_MODEL, "task": task, "normalized": False, "input": textes},
                timeout=30,
            )
            if reponse.is_error:
                raise RuntimeError(f"Jina {reponse.status_code} : {reponse.text}")
            return [d["embedding"] for d in reponse.json()["data"]]

        return appeler([question], "retrieval.query")[0], appeler(passages, "retrieval.passage")

    from sentence_transformers import SentenceTransformer

    complet = SentenceTransformer(config.EMBEDDING_MODEL)
    # Les modèles e5 se terminent par une couche de normalisation : on ne garde que les deux
    # premières couches (le modèle et le pooling) pour obtenir les vecteurs bruts.
    brut = SentenceTransformer(modules=[complet[0], complet[1]])
    # Les préfixes « query: » et « passage: » sont ceux qu'attend un modèle e5
    vecteurs = brut.encode(
        ["query: " + question, *("passage: " + p for p in passages)],
        normalize_embeddings=False,
        convert_to_numpy=True,
    ).tolist()
    return vecteurs[0], vecteurs[1:]


def afficher(titre: str, requete: list[float], candidats: list[list[float]]) -> None:
    print(f"\n{titre} (norme de la question : {norme(requete):.3f})")
    print("  produit   cosinus   distance   norme   passage")
    for v, passage in zip(candidats, passages):
        colonnes = [produit_scalaire(requete, v), cosinus(requete, v), distance(requete, v), norme(v)]
        print("  " + "   ".join(f"{x:7.3f}" for x in colonnes) + "   " + passage[:45] + "…")


q, vecteurs = vectoriser_bruts(question, passages)
afficher("Vecteurs bruts", q, vecteurs)
afficher("Vecteurs normalisés", normaliser(q), [normaliser(v) for v in vecteurs])