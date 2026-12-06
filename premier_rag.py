import os
# It tells the text-splitting tool (the tokenizer) 
# to do its work one step at a time instead of several at once.
os.environ["TOKENIZERS_PARALLELISM"] = "false"
import sys

from pathlib import Path
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer
from groq import Groq


# Charger les variables d'environnement
load_dotenv()
# Question posée à Rhéa
question = " ".join(sys.argv[1:])

if not question:
    question = "Combien de jours de télétravail ai-je par semaine ?"
    


# 1. Charger la FAQ et la découper
faq_path = Path("corpus/faq/faq-rh.md")
faq = faq_path.read_text(encoding="utf-8")

morceaux = faq.split("\n##")[1:]
morceaux_propres = []

for morceau in morceaux:
    morceau = morceau.strip()
    if morceau:
        morceaux_propres.append(morceau)

# 2. Calculer les embeddings localement
model_name = os.getenv(
    "EMBEDDING_MODEL",
    "intfloat/multilingual-e5-small"
)

print("Chargement du modèle d'embedding...")

model = SentenceTransformer(model_name)

def vectoriser(textes):
    vecteurs = model.encode(
        textes,
        normalize_embeddings=True,
        convert_to_numpy=True
    )

    return vecteurs

# Le modèle E5 attend des préfixes spécifiques
textes_passages = []

for morceau in morceaux_propres:
    textes_passages.append("passage: " + morceau)

vecteurs = vectoriser(textes_passages)

# 3. Chercher les trois morceaux les plus proches
texte_question = "query: " + question
vecteur_question = vectoriser([texte_question])[0]

scores = []

for i in range(len(morceaux_propres)):
    score = float(vecteur_question @ vecteurs[i])
    scores.append({
        "texte": morceaux_propres[i],
        "score": score
    })

# Trier les résultats par similarité décroissante
scores = sorted(
    scores,
    key=lambda resultat: resultat["score"],
    reverse=True
)

meilleurs = scores[:3]

# Afficher les passages sélectionnés
print("\nPassages les plus pertinents :\n")

for i in range(len(meilleurs)):
    titre = meilleurs[i]["texte"].split("\n")[0]
    score = meilleurs[i]["score"]
    print(f"[{i + 1}] {score:.3f} {titre}")


# 4. Construire le prompt augmenté
extraits = ""

for i in range(len(meilleurs)):
    extraits += f"[{i + 1}] {meilleurs[i]['texte']}\n\n"

prompt = f"""Extraits de la FAQ RH :

{extraits}

Question : {question}
"""

# 5. Générer la réponse avec Groq
client = Groq(
    api_key=os.getenv("GROQ_API_KEY")
)

reponse = client.chat.completions.create(
    model=os.getenv("LLM_MODEL"),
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
            )
        },
        {
            "role": "user",
            "content": prompt
        }
    ]
)


# Afficher la réponse
print("\n" + (reponse.choices[0].message.content or "Aucune réponse générée."))
