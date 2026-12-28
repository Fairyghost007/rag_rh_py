# Enregistrer les exemples des tests de recherche : quelques chunks et quelques questions, avec leurs vecteurs,
# calculés une fois par le modèle du projet. Les tests relisent ce fichier : ni Docker, ni modèle à charger.
# Lancement : python -m src.outils.enregistrer_exemples (à relancer si le modèle ou le découpage change)
import json
from pathlib import Path

from src.decoupage.contexte import texte_a_vectoriser
from src.decoupage.corpus import lire_chunks, lire_documents
from src.embeddings.fournisseurs import nom_du_modele, vectoriser
from src.stockage.chunks import date_de_fin

# Le télétravail (l'accord, son avenant, la FAQ), les repas et l'hôtel (FAQ, politique, tickets de Lyon et de Nantes),
# deux passages en anglais
IDS = [
    "FAQ-RH#2", "POL-TTG-01#3", "POL-TT-02#10", "POL-TT-01#8", "INT-ACTUALITES#5",
    "FAQ-RH#19", "FAQ-RH#20", "FAQ-RH#21", "POL-NF-01#8", "TK-2026-0048#1", "TK-2026-0071#1", "TK-2026-0007#1", "TK-2026-0027#1",
    "GRP-TRV-01#16", "GRP-TRV-01#2",
]
QUESTIONS = [
    "Combien de jours de télétravail par semaine ?",
    "Quel est le plafond pour un repas avec un client à Lyon ?",
]
arrondir = lambda vecteur: [round(x * 1e6) / 1e6 for x in vecteur]  # noqa: E731 : 6 décimales suffisent

documents = {document.id: document for document in lire_documents()}
chunks = [chunk for chunk in lire_chunks() if chunk.id in IDS]
par_id = {chunk.id: chunk for chunk in chunks}
absents = [id_ for id_ in IDS if id_ not in par_id]
if absents:
    raise ValueError(f"Chunks introuvables dans donnees/chunks.jsonl : {', '.join(absents)}")

vecteurs = vectoriser([texte_a_vectoriser(chunk) for chunk in chunks], "document")
questions = vectoriser(QUESTIONS, "requete")
exemples = {
    "modele": nom_du_modele(),
    "questions": dict(zip(QUESTIONS, (arrondir(v) for v in questions))),
    "chunks": [
        {
            "chunk": chunk.vers_json(),
            "document": {**documents[chunk.document].vers_json(), "texte": ""},
            "dateFin": date_de_fin(documents[chunk.document], documents),
            "vecteur": arrondir(vecteurs[i]),
        }
        for i, chunk in enumerate(chunks)
    ],
}
Path("test/exemples").mkdir(parents=True, exist_ok=True)
Path("test/exemples/recherche.json").write_text(json.dumps(exemples, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"test/exemples/recherche.json : {len(chunks)} chunks et {len(QUESTIONS)} questions vectorisés avec {exemples['modele']}")
