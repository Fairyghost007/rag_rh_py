# Un premier RAG : Rhéa répond à une question à partir de la FAQ RH de Kalyo.
# Lancement : python premier_rag.py "Votre question"
import sys

from groq import Groq

from src.config import config
from src.corpus.faq import charger_faq
from src.embeddings.fournisseurs import vectoriser
from src.embeddings.similarite import produit_scalaire

question = " ".join(sys.argv[1:]) or "Combien de jours de télétravail ai-je par semaine ?"

# 1. Charger la FAQ et la découper : un morceau par question-réponse
morceaux = [f"{entree.question}\n{entree.reponse}" for entree in charger_faq()]

# 2. Vectoriser les morceaux (documents), puis la question (requête)
vecteurs = vectoriser(morceaux, "document")
(v_question,) = vectoriser([question], "requete")

# 3. Chercher les trois morceaux les plus proches de la question
# Les vecteurs sont normalisés : leur produit scalaire est la similarité cosinus
meilleurs = sorted(
    ({"texte": texte, "score": produit_scalaire(v_question, vecteur)} for texte, vecteur in zip(morceaux, vecteurs)),
    key=lambda m: m["score"],
    reverse=True,
)[:3]
for i, m in enumerate(meilleurs, start=1):
    print(f"[{i}] {m['score']:.3f}  {m['texte'].splitlines()[0]}")

# 4. Construire le prompt augmenté
extraits = "\n\n".join(f"[{i}] {m['texte']}" for i, m in enumerate(meilleurs, start=1))
prompt = f"Extraits de la FAQ RH :\n\n{extraits}\n\nQuestion : {question}"

# 5. Générer la réponse avec Groq
client = Groq(api_key=config.GROQ_API_KEY)
reponse = client.chat.completions.create(
    model=config.LLM_MODEL,
    max_completion_tokens=4096,
    messages=[
        {
            "role": "system",
            "content": (
                "Tu es Rhéa, l'assistant RH de Kalyo. "
                "Réponds uniquement à partir des extraits fournis. "
                "Cite les extraits utilisés avec leur numéro, par exemple [1]. "
                "Si les extraits ne permettent pas de répondre, dis-le. "
                "Réponds en quelques phrases, en texte brut, sans Markdown."
            ),
        },
        {"role": "user", "content": prompt},
    ],
)
print("\n" + (reponse.choices[0].message.content or "Aucune réponse générée."))
