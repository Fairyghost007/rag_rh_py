# Recherche sémantique en mémoire dans la FAQ RH.
# Lancement : python -m src.outils.chercher "votre question" [--k 5] [--min 0.8] [--mesure]
import argparse
import re
import time

from src.config import config
from src.corpus.faq import charger_faq
from src.embeddings.fournisseurs import vectoriser
from src.recherche.memoire import Passage, indexer, top_k

parser = argparse.ArgumentParser(description="Recherche sémantique en mémoire dans la FAQ RH.")
parser.add_argument(
    "question",
    nargs="?",
    default="Je pars en vacances trois semaines cet été, je dois prévenir quand ?",
)
parser.add_argument("--k", type=int, default=3, help="nombre de passages renvoyés")
parser.add_argument("--min", type=float, default=-1, dest="score_min", help="score minimal (par défaut, aucun)")
parser.add_argument("--mesure", action="store_true", help="mesurer le temps sur de grands index")
args = parser.parse_args()
question, k, score_min = args.question, args.k, args.score_min


def duree(debut: float) -> str:
    return f"{(time.perf_counter() - debut) * 1000:.1f} ms"


# 1. Indexer la FAQ : un passage par question-réponse, avec un cache de vecteurs propre au modèle
passages = [Passage(e.id, f"{e.question}\n{e.reponse}") for e in charger_faq()]
modele = "-".join(str(x) for x in (config.EMBEDDING_PROVIDER, config.EMBEDDING_MODEL, config.EMBEDDING_DIMENSIONS) if x)
nom_fichier = re.sub(r"[^\w.-]+", "_", modele, flags=re.ASCII)  # lettres sans accent, chiffres, « . » et « - » seulement
fichier_cache = f".cache/embeddings/{nom_fichier}.json"
debut = time.perf_counter()
index = indexer(passages, vectoriser, fichier_cache)
print(f"{len(index)} passages indexés en {duree(debut)}")

# 2. Chercher : vectoriser la question, puis la comparer à tous les passages
debut = time.perf_counter()
(v_question,) = vectoriser([question], "requete")
print(f"Question vectorisée en {duree(debut)}")
debut = time.perf_counter()
resultats = top_k(v_question, index, k, score_min)
print(f"{len(index)} comparaisons en {duree(debut)}\n\n« {question} »")
for r in resultats:
    print(f"  {r.score:.3f}  {r.id:<10} {r.texte.splitlines()[0]}")
if not resultats:
    print(f"  Aucun passage au-dessus de {score_min:g}")

# 3. Avec --mesure : le temps de la même recherche sur des index bien plus grands.
# L'index factice répète les vrais passages : le calcul est le même que sur un vrai corpus de cette taille.
# Le produit scalaire est ici écrit en Python pur : un million de passages demande une bonne dizaine de secondes.
if args.mesure:
    print("\nRecherche exhaustive selon la taille de l'index :")
    for taille in (1_000, 10_000, 100_000, 1_000_000):
        grand = [index[i % len(index)] for i in range(taille)]
        meilleur = float("inf")  # le meilleur de trois essais, pour lisser les aléas (un seul pour un million)
        for _ in range(3 if taille <= 100_000 else 1):
            debut = time.perf_counter()
            top_k(v_question, grand, k)
            meilleur = min(meilleur, (time.perf_counter() - debut) * 1000)
        print(f"  {taille:>9,} passages : {meilleur:.1f} ms".replace(",", " "))