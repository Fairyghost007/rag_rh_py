# Premier essai de pgvector : trois passages, une question, les plus proches d'abord.
# Lancement : python -m src.outils.essai_pgvector (la base doit tourner)
try:
    from pgvector import Vector
except ImportError:  # pgvector 0.3.x (requis par langchain-postgres)
    from pgvector.psycopg import Vector

from src.db import connecter

# Des vecteurs fictifs à trois dimensions, pour voir le principe
passages = [
    ("Jours de télétravail par semaine", [0.8, 0.6, 0]),
    ("Congés payés par an", [0, 0.6, 0.8]),
    ("Plafond d'un repas avec un client", [-0.8, 0.6, 0]),
]
question = [0.6, 0.8, 0]  # « Combien de jours puis-je travailler de chez moi ? »

with connecter() as connexion:
    # Une table temporaire : elle disparaît quand la connexion se ferme
    connexion.execute(
        "CREATE TEMP TABLE passages (id serial PRIMARY KEY, texte text, embedding vector(3))"
    )
    for texte, embedding in passages:
        connexion.execute(
            "INSERT INTO passages (texte, embedding) VALUES (%s, %s)",
            (texte, Vector(embedding)),
        )

    # <=> calcule la distance cosinus, c'est-à-dire 1 moins la similarité cosinus
    lignes = connexion.execute(
        "SELECT texte, embedding <=> %(q)s AS distance FROM passages "
        "ORDER BY embedding <=> %(q)s LIMIT 3",
        {"q": Vector(question)},
    ).fetchall()

for texte, distance in lignes:
    print(f"similarité {1 - distance:.2f}  {texte}")