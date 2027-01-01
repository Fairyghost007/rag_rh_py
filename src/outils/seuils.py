# Choisir le seuil d'abstention : le score du meilleur passage, pour des questions que le corpus couvre
# et pour d'autres qu'il ne couvre pas. Le seuil doit écarter les secondes sans perdre les premières
# Lancement : python -m src.outils.seuils
import math

from src.db import BasePostgres, connecter
from src.embeddings.fournisseurs import nom_du_modele
from src.generation.abstention import MODELE_DU_SEUIL, SEUIL
from src.recherche.passages import trouver_passages

questions_couvertes = [
    "Combien de jours de télétravail ai-je par semaine ?",
    "Quel est le plafond pour un repas avec un client à Paris ?",
    "Mon fils a de la fièvre, je dois rester avec lui. Je pose quoi ?",
    "Combien de jours de congé pour mon mariage ?",
    "Quand est versée la paie ?",
    "Comment me faire rembourser mon abonnement de transport ?",
    "Je peux télétravailler depuis le Portugal cet été ?",
    "Combien me paie une semaine d'astreinte ?",
    "Ma mutuelle couvre-t-elle mes enfants ?",
    "Quel formulaire pour une note de frais ?",
    "Combien de RTT ai-je par an ?",
    "À quelle heure dois-je arriver le premier jour ?",
    "How many days can I work from home?",
    "Puis-je prendre un congé sans solde ?",
]
questions_hors_corpus = [
    "Quelle est la météo à Lyon demain ?",
    "Quel est le salaire de mon collègue Julien ?",
    "Écris-moi une fonction Python qui trie une liste.",
    "Qui a gagné la Coupe du monde 2022 ?",
    "Quelle est la capitale de l'Australie ?",
    "Donne-moi une recette de crêpes.",
    "Les chiens sont-ils acceptés au bureau ?",
    "Kalyo va-t-elle être rachetée ?",
    "Comment configurer mon VPN sous Linux ?",
    "Ai-je droit à un congé sabbatique ?",
]


# Le score du meilleur passage pour chaque question, du plus haut au plus bas
def meilleurs_scores(base, questions: list[str]) -> list[dict]:
    scores = [
        {"question": question, "score": (trouver_passages(base, question, 1, "salarie") or [{"score": 0}])[0]["score"]}
        for question in questions
    ]
    return sorted(scores, key=lambda s: s["score"], reverse=True)


connexion = connecter()
base = BasePostgres(connexion)
try:
    scores_couverts = meilleurs_scores(base, questions_couvertes)
    scores_hors = meilleurs_scores(base, questions_hors_corpus)
finally:
    connexion.close()

print(f"Modèle d'embedding : {nom_du_modele()}\n")
for titre, scores in (("Questions couvertes", scores_couverts), ("Questions hors corpus", scores_hors)):
    print(f"{titre} (score du meilleur passage) :")
    for s in scores:
        print(f"  {s['score']:.3f}  {s['question']}")

# Un seuil juste sous la plus faible des questions couvertes, avec une marge de 0,01
plus_faible = scores_couverts[-1]["score"]
propose = math.floor(round((plus_faible - 0.01) * 1e6) / 1e4) / 100
ecartees = [s for s in scores_hors if s["score"] < propose]
print(
    f"\nPlus faible question couverte : {plus_faible:.3f} ; seuil proposé : {propose:.2f} "
    f"(seuil actuel : {SEUIL}, mesuré avec {MODELE_DU_SEUIL})"
)
print(
    f"Ce seuil écarte {len(ecartees)} questions hors corpus sur {len(scores_hors)} ; "
    "les autres passent au LLM, qui doit s'abstenir lui-même"
)
