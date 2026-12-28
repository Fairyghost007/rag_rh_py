# Découper le corpus en chunks, ou un seul document pour voir où tombent les coupures
# Lancement : python -m src.outils.decouper (tout le corpus, écrit donnees/chunks.jsonl)
#             python -m src.outils.decouper POL-NF-01 (un document ; --strategie fixe ou semantique,
#             --taille, --chevauchement, --unite caracteres)
import argparse
import json
import math
from pathlib import Path
import re
import time

from src.decoupage.chunk import Chunk
from src.decoupage.corpus import lire_documents
from src.decoupage.fixe import decouper_fixe
from src.decoupage.mesure import ModeleMesure, en_caracteres, mesure_du_modele
from src.decoupage.structure import decouper_document

parser = argparse.ArgumentParser(description="Découper le corpus ou un document en chunks.")
parser.add_argument("document", nargs="?", help="identifiant d'un document, par exemple POL-NF-01")
parser.add_argument("--strategie", choices=["structure", "fixe", "semantique"], default="structure")
parser.add_argument("--taille", type=int, default=300)
parser.add_argument("--chevauchement", type=int, default=0)
parser.add_argument("--unite", choices=["tokens", "caracteres"], default="tokens")
args = parser.parse_args()

# La mesure : les caractères, ou les tokens estimés
modele = (
    ModeleMesure(en_caracteres, math.inf, False)
    if args.unite == "caracteres"
    else mesure_du_modele()
)
unite = "caractères" if args.unite == "caracteres" else "tokens (estimés)"
apercu = lambda texte: re.sub(r"\n+", " ↵ ", texte)  # noqa: E731
secondes = lambda debut: f"{time.perf_counter() - debut:.1f}"  # noqa: E731

# Un chunk qui contient un titre ailleurs qu'au début mélange deux sections
def melange_des_sections(texte: str) -> bool:
    return re.search(r"\n#{1,6} ", texte) is not None


documents = lire_documents()

if args.document:
    # Un document : chaque chunk, avec son début et sa fin
    document = next((d for d in documents if d.id == args.document), None)
    if document is None:
        raise ValueError(f"Document inconnu : {args.document}")
    taille_document = modele.mesure(document.texte)
    print(f"{document.id} « {document.titre} » : {taille_document} {unite}")
    if taille_document > modele.limite:
        print(f"Le modèle d'embedding lit au plus {modele.limite:g} tokens : le reste du document serait ignoré.")

    if args.strategie == "fixe":
        chunks = decouper_fixe(document.texte, args.taille, args.chevauchement, modele.mesure)
        print(f"\nTaille fixe : {args.taille} {unite}, chevauchement {args.chevauchement}")
        for i, chunk in enumerate(chunks, start=1):
            print(
                f"#{i}  {modele.mesure(chunk)} {unite}  « {apercu(chunk[:45])}… »"
                f"  …  « …{apercu(chunk[-45:])} »"
            )
        total = sum(modele.mesure(chunk) for chunk in chunks)
        surcout = math.floor((100 * (total - taille_document)) / taille_document + 0.5)
        signe = "+" if surcout >= 0 else ""
        print(
            f"\n{len(chunks)} chunks, {total} {unite} au total pour un document de "
            f"{taille_document} ({signe}{surcout} %)"
        )
    elif args.strategie == "semantique":
        from src.decoupage.semantique import decouper_semantique
        from src.embeddings.fournisseurs import vectoriser

        debut = time.perf_counter()
        resultat = decouper_semantique(
            document.texte, vectoriser, taille=args.taille, mesure=modele.mesure
        )
        print(
            f"\nDécoupage sémantique : {resultat.phrases} phrases vectorisées en "
            f"{secondes(debut)} s, coupure aux 10 % d'écarts les plus grands"
        )
        for i, morceau in enumerate(resultat.morceaux, start=1):
            print(
                f"#{i}  {modele.mesure(morceau)} {unite}  « {apercu(morceau[:45])}… »"
                f"  …  « …{apercu(morceau[-45:])} »"
            )
        melanges = sum(1 for m in resultat.morceaux if melange_des_sections(m))
        print(f"\n{len(resultat.morceaux)} chunks, dont {melanges} qui mélangent deux sections")
    else:
        chunks = decouper_document(document, args.taille, modele.mesure)
        print(f"\nDécoupage structurel : {args.taille} {unite} au plus")
        for chunk in chunks:
            print(f"{chunk.id}  {chunk.taille} {unite}  [{' > '.join(chunk.titres[1:])}]")
            print(f"   « {apercu(chunk.texte[:60])}… »  …  « …{apercu(chunk.texte[-40:])} »")
        print(f"\n{len(chunks)} chunks")
elif args.strategie == "semantique":
    # Tout le corpus en découpage sémantique : ce que ça coûte (rien n'est écrit)
    from src.decoupage.semantique import decouper_semantique
    from src.embeddings.fournisseurs import vectoriser

    debut = time.perf_counter()
    total_phrases = 0
    morceaux: list[str] = []
    for document in documents:
        resultat = decouper_semantique(
            document.texte, vectoriser, taille=args.taille, mesure=modele.mesure
        )
        total_phrases += resultat.phrases
        morceaux.extend(resultat.morceaux)
    melanges = sum(1 for m in morceaux if melange_des_sections(m))
    print(
        f"{len(documents)} documents, {len(morceaux)} chunks sémantiques en {secondes(debut)} s, "
        f"après {total_phrases} phrases vectorisées"
    )
    print(f"Chunks qui mélangent deux sections : {melanges}")
else:
    # Tout le corpus : les chunks de chaque document, écrits dans donnees/chunks.jsonl
    debut = time.perf_counter()
    chunks: list[Chunk] = [
        chunk
        for document in documents
        for chunk in decouper_document(document, args.taille, modele.mesure)
    ]
    Path("donnees").mkdir(exist_ok=True)
    Path("donnees/chunks.jsonl").write_text(
        "".join(json.dumps(chunk.vers_json(), ensure_ascii=False, separators=(",", ":")) + "\n" for chunk in chunks),
        encoding="utf-8",
    )
    tailles = sorted(chunk.taille for chunk in chunks)
    print(
        f"{len(documents)} documents, {len(chunks)} chunks écrits dans donnees/chunks.jsonl "
        f"en {secondes(debut)} s"
    )
    print(
        f"Taille des chunks ({unite}) : {tailles[0]} au plus petit, "
        f"{tailles[len(tailles) >> 1]} en médiane, {tailles[-1]} au plus grand"
    )
    trop_grands = [chunk for chunk in chunks if chunk.taille > args.taille]
    print(
        f"Au-dessus de {args.taille} : {len(trop_grands)}"
        + "".join(f" {chunk.id}" for chunk in trop_grands)
    )
    print(f"Chunks qui mélangent deux sections : {sum(1 for c in chunks if melange_des_sections(c.texte))}")
