# Contextualiser les chunks d'un document avec Groq, et mesurer ce que ça coûte en tokens
# Lancement : python -m src.outils.contextualiser [POL-NF-01]
import argparse
import sys
import time

from src.config import config
from src.decoupage.contexte import contextualiser, texte_a_vectoriser
from src.decoupage.corpus import lire_documents
from src.decoupage.mesure import mesure_du_modele
from src.decoupage.structure import decouper_document
from src.llm import creer_llm

TAILLE = 300  # tokens par chunk, comme pour decouper

parser = argparse.ArgumentParser(description="Contextualiser les chunks d'un document avec Groq.")
parser.add_argument("document", nargs="?", default="POL-NF-01")
args = parser.parse_args()

mesure = mesure_du_modele(config).mesure
documents = lire_documents()
document = next((d for d in documents if d.id == args.document), None)
if document is None:
    raise ValueError(f"Document inconnu : {args.document}")

# 1. Les chunks du document, chacun avec le contexte rédigé par le LLM
debut = time.perf_counter()
resultat = contextualiser(document, decouper_document(document, TAILLE, mesure), creer_llm())
duree = time.perf_counter() - debut
print(f"{document.id} : {len(resultat.chunks)} chunks contextualisés par {config.LLM_PROVIDER} en {duree:.0f} s\n")
for chunk in resultat.chunks:
    print(f"{chunk.id}  {chunk.contexte}")

# 2. Un exemple complet de ce qui sera vectorisé : le chemin de titres, le contexte, puis le chunk
exemple = next((c for c in resultat.chunks if "| ---" in c.texte), resultat.chunks[0])
print(f"\nTexte à vectoriser pour {exemple.id} :\n{texte_a_vectoriser(exemple)}")

# 3. Ce qu'a coûté ce document, et ce que coûterait tout le corpus : chaque appel renvoie le document entier au LLM
usage = resultat.usage
print(
    f"\nTokens envoyés au LLM : {usage.entree} en entrée, dont {usage.en_cache} relus dans le cache ; "
    f"{usage.sortie} en sortie"
)
appels = 0
entree = 0
un_par_document = 0
for d in documents:
    n = len(decouper_document(d, TAILLE, mesure))
    appels += n
    entree += n * mesure(d.texte)
    un_par_document += mesure(d.texte)
print(f"Tout le corpus : {appels} appels, environ {entree} tokens de documents en entrée.")
print(
    f"Avec le cache, chaque document n'est écrit qu'une fois ({un_par_document} tokens) ; "
    f"les {entree - un_par_document} autres sont relus, à prix réduit, "
    "si le document dépasse la taille minimale de cache du modèle."
)
