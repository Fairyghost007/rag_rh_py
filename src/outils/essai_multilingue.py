# Essai multilingue : des questions en français, dont la réponse n'existe qu'en anglais
# (la politique voyages du groupe Ostrane). Chaque modèle retrouve-t-il le bon passage ?
# Lancement : python -m src.outils.essai_multilingue [fournisseur:modèle ...]
# Sans argument, seul le modèle de .env est testé.
# Exemple : python -m src.outils.essai_multilingue jina:jina-embeddings-v3
import sys

from src.config import config
from src.embeddings.fournisseurs import creer_embedder
from src.embeddings.similarite import produit_scalaire

# Des passages en anglais (politique du groupe) et des passages en français (FAQ de Kalyo) sur des sujets voisins
passages = [
    {"id": "GRP 5.2", "texte": "Air travel. The class of service depends on the scheduled flight time: economy under 6 hours, premium economy from 6 to 9 hours. Over 9 hours, premium economy, or business class with director approval."},
    {"id": "GRP 7", "texte": "Per diems abroad. Employees receive a daily allowance covering meals and small expenses: 60 EUR in Europe, 85 EUR in North America (United States, Canada), 70 EUR in Asia."},
    {"id": "GRP 9", "texte": "Passports and visas. Check that your passport remains valid for at least 6 months after the planned return date. Visa fees are reimbursed."},
    {"id": "GRP 12", "texte": "Loyalty programmes. Employees may keep the loyalty points earned on business trips for personal use."},
    {"id": "FAQ hôtel", "texte": "Le plafond d'une nuit d'hôtel est de 130 € à Paris et de 95 € dans les autres villes, petit déjeuner compris."},
    {"id": "FAQ repas", "texte": "Le plafond d'un repas avec un client est de 45 € par personne à Paris et de 35 € dans les autres villes."},
    {"id": "FAQ voiture", "texte": "Les trajets en voiture personnelle sont remboursés selon le barème kilométrique publié chaque année."},
    {"id": "FAQ étranger", "texte": "Le télétravail depuis l'étranger n'est pas autorisé."},
]
questions = [
    {"texte": "Puis-je voyager en classe affaires sur un vol de huit heures ?", "attendu": "GRP 5.2"},
    {"texte": "Combien touche-t-on par jour pour une mission au Canada ?", "attendu": "GRP 7"},
    {"texte": "Mon passeport doit être valable combien de temps ?", "attendu": "GRP 9"},
]

# Les modèles à comparer : celui de .env, puis ceux passés en argument sous la forme fournisseur:modèle
FOURNISSEURS = ["sentence_transformers", "jina", "voyage"]
noms = [f"{config.EMBEDDING_PROVIDER}:{config.EMBEDDING_MODEL}", *sys.argv[1:]]
modeles = []
for nom in noms:
    separateur = nom.find(":")  # le nom d'un modèle peut lui-même contenir « : »
    fournisseur, modele = nom[:separateur], nom[separateur + 1 :]
    if separateur < 0 or fournisseur not in FOURNISSEURS or not modele:
        print(
            f"{nom} : attendu fournisseur:modèle, avec un fournisseur parmi {', '.join(FOURNISSEURS)}",
            file=sys.stderr,
        )
        sys.exit(1)
    modeles.append((nom, fournisseur, modele))

for nom, fournisseur, modele in modeles:
    # On part de config, qui garde les clés d'API, et on ne remplace que le fournisseur et le modèle.
    # EMBEDDING_DIMENSIONS=None : chaque modèle rend ses vecteurs complets.
    vectoriser = creer_embedder(
        config.model_copy(
            update={"EMBEDDING_PROVIDER": fournisseur, "EMBEDDING_MODEL": modele, "EMBEDDING_DIMENSIONS": None}
        )
    )

    vecteurs = vectoriser([p["texte"] for p in passages], "document")
    v_questions = vectoriser([q["texte"] for q in questions], "requete")
    print(f"\n{nom}")
    trouves = 0
    for q, v_question in zip(questions, v_questions):
        classement = sorted(
            ((produit_scalaire(v_question, v), p["id"]) for p, v in zip(passages, vecteurs)),
            reverse=True,
        )
        rang = [id_ for _, id_ in classement].index(q["attendu"]) + 1
        score_tete, id_tete = classement[0]
        if rang == 1:
            trouves += 1
            fin = f" ({score_tete:.3f})"
        else:
            fin = f", en tête : {id_tete} ({score_tete:.3f})"
        print(f"  {'✔' if rang == 1 else '✘'} {q['texte']:<62} bon passage au rang {rang}{fin}")
    print(f"  {trouves} sur {len(questions)} en tête")