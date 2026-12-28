# Paires de phrases : ce que l'embedding rapproche, et ce qu'il distingue mal.
# Lancement : python -m src.outils.paires
# Adaptation : le cours utilise le modèle local (sentence-transformers). Ici, les vecteurs viennent de l'API de .env
# (Jina) : les deux phrases d'une paire sont encodées avec le même usage « document » pour rester comparables.
from src.embeddings.fournisseurs import vectoriser
from src.embeddings.similarite import produit_scalaire

# Chaque paire : ce qui change d'une phrase à l'autre, puis les deux phrases
PAIRES: list[tuple[str, str, str]] = [
    ("un nombre", "Vous pouvez télétravailler deux jours par semaine.", "Vous pouvez télétravailler trois jours par semaine."),
    ("une négation", "J'ai droit au télétravail.", "Je n'ai pas droit au télétravail."),
    ("un code", "Remplissez le formulaire NDF-03.", "Remplissez le formulaire NDF-07."),
    ("une négation", "Le télétravail depuis l'étranger est autorisé.", "Le télétravail depuis l'étranger n'est pas autorisé."),
    ("autres mots", "Puis-je travailler de chez moi ?", "Combien de jours de télétravail ai-je par semaine ?"),
    ("autres mots", "Je pars en vacances trois semaines cet été.", "Avec quel délai dois-je demander mes congés ?"),
]

# Comparer deux phrases est une tâche symétrique : même usage des deux côtés
phrases = [phrase for _, a, b in PAIRES for phrase in (a, b)]
vecteurs = vectoriser(phrases, "document")

# Des vecteurs de longueur 1 : leur produit scalaire est leur similarité cosinus
lignes = [
    {
        "change": change,
        "a": a,
        "b": b,
        "score": produit_scalaire(vecteurs[2 * i], vecteurs[2 * i + 1]),
    }
    for i, (change, a, b) in enumerate(PAIRES)
]
for ligne in sorted(lignes, key=lambda ligne: ligne["score"], reverse=True):
    print(f"{ligne['score']:.3f}  {ligne['change']:<14}{ligne['a']}\n{' ' * 21}{ligne['b']}")
