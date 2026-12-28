# Comparer trois façons de chercher dans les politiques et les accords : les chunks du découpage structurel,
# les petits enfants qui rendent leur section, les phrases qui rendent leur fenêtre
# Lancement : python -m src.outils.comparer ["Quel est le plafond pour un repas avec un client à Lyon ?"]
import re
import sys
import time

from src.config import config
from src.decoupage.contexte import texte_a_vectoriser
from src.decoupage.corpus import lire_documents
from src.decoupage.mesure import mesure_du_modele
from src.decoupage.parents import Recherchable, parents_et_enfants, phrases_et_fenetres
from src.decoupage.structure import decouper_document
from src.embeddings.fournisseurs import vectoriser
from src.recherche.memoire import Passage, indexer, top_k

question = " ".join(sys.argv[1:]) or "Quel est le plafond pour un repas avec un client à Lyon ?"
K = 3  # morceaux retrouvés ; deux enfants d'une même section ne rendent qu'un passage
mesure = mesure_du_modele(config).mesure
documents = [d for d in lire_documents() if d.metadonnees.type in ("politique", "accord")]

strategies: list[tuple[str, list[Recherchable]]] = [
    (
        "Chunks de 300 tokens",
        [
            Recherchable(c.id, c.document, c.titres, c.texte, c.taille, c.texte, c.contexte)
            for d in documents
            for c in decouper_document(d, 300, mesure)
        ],
    ),
    ("Enfants de 100 tokens, qui rendent leur section", [m for d in documents for m in parents_et_enfants(d, 100, mesure)]),
    ("Phrases, qui rendent 2 phrases de chaque côté", [m for d in documents for m in phrases_et_fenetres(d, 2, mesure)]),
]

# Le même cache de vecteurs que src.outils.chercher : un fichier par modèle
modele = "-".join((config.EMBEDDING_PROVIDER, config.EMBEDDING_MODEL))
fichier_cache = f".cache/embeddings/{re.sub(r'[^\\w.-]+', '_', modele, flags=re.ASCII)}.json"
(v_question,) = vectoriser([question], "requete")
apercu = lambda texte: re.sub(r"\n+", " ↵ ", texte)[:70]  # noqa: E731

print(f"« {question} »  ({len(documents)} politiques et accords)")
for nom, morceaux in strategies:
    debut = time.perf_counter()
    index = indexer([Passage(m.id, texte_a_vectoriser(m)) for m in morceaux], vectoriser, fichier_cache)
    duree = f"{time.perf_counter() - debut:.1f}"
    par_id = {m.id: m for m in morceaux}
    trouves = [(par_id[r.id], r.score) for r in top_k(v_question, index, K)]
    # Deux enfants de la même section rendent le même parent : on ne l'envoie qu'une fois
    rendus = list(dict.fromkeys(m.rendu for m, _ in trouves))
    print(f"\n{nom} : {len(morceaux)} morceaux vectorisés ({duree} s)")
    for m, score in trouves:
        print(f"  {score:.3f}  {m.id:<15} {m.taille} tokens  « {apercu(m.texte)}… »")
    print(f"  Rendu au LLM : {len(rendus)} passages, {sum(mesure(r) for r in rendus)} tokens")
    print(f"  Le premier : « {apercu(trouves[0][0].rendu)}… »")
