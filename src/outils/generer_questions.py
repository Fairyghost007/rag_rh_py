# Des questions candidates pour le jeu d'évaluation, rédigées par le LLM de .env à partir de passages tirés au hasard.
# Elles ne vont pas directement dans le jeu : un humain les relit, les corrige ou les écarte (eval/candidates.json)
# Lancement : python -m src.outils.generer_questions [--nombre 8] [--graine 1]
import argparse
import json
from pathlib import Path

from src.db import BasePostgres, connecter
from src.eval.juge import lire_json
from src.llm import creer_llm

parser = argparse.ArgumentParser(description="Génère des questions candidates pour le jeu d'évaluation.")
parser.add_argument("--nombre", type=int, default=8)
parser.add_argument("--graine", default="1")
args = parser.parse_args()
if args.nombre < 1:
    raise ValueError("--nombre attend un nombre entier positif")

connexion = connecter()
base = BasePostgres(connexion)
try:
    passages = base.query(
        """SELECT id, texte FROM chunks
           WHERE acces = 'tous' AND type <> 'ticket' AND length(texte) > 300
             AND date_effet <= CURRENT_DATE AND (date_fin IS NULL OR date_fin > CURRENT_DATE)
           ORDER BY md5(id || %s) LIMIT %s""",
        [args.graine, args.nombre],
    )
finally:
    connexion.close()

CONSIGNE = """Tu prépares un jeu de test pour un assistant RH. À partir du passage ci-dessous, écris UNE question qu'un salarié
pourrait poser, et dont la réponse se trouve dans ce passage. Formule-la comme un salarié pressé, avec ses propres mots :
ne reprends ni le titre ni les expressions exactes du passage. Puis donne la réponse en une ou deux phrases, tirée du passage.
Réponds uniquement avec un objet JSON : {"question": "...", "reponse": "..."}"""
llm = creer_llm()
candidates = []
for passage in passages:
    reponse = llm(CONSIGNE, f"<passage>\n{passage['texte']}\n</passage>")
    lu = lire_json(reponse.texte)
    if not isinstance(lu, dict) or not lu.get("question") or not lu.get("reponse"):
        print(f"{passage['id']} : réponse illisible, ignorée")
        continue
    candidat = {
        "question": lu["question"],
        "reponse": lu["reponse"],
        "categorie": "couverte",
        "origine": "synthetique",
        "passages": {passage["id"]: 2},
    }
    candidates.append(candidat)
    print(f"{passage['id']} : {candidat['question']}")

Path("eval/candidates.json").write_text(json.dumps(candidates, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"\n{len(candidates)} candidates sur {len(passages)} passages, dans eval/candidates.json : à relire avant d'en garder une")
