# Le pipeline d'ingestion : tout le corpus, chargé, validé et dédoublonné, écrit dans un seul fichier
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path

from src.ingestion.chargeurs import charger, lister_fichiers
from src.ingestion.document import Document, dedoublonner, empreinte
from src.ingestion.metadonnees import lier_versions


@dataclass
class Erreur:
    fichier: str
    message: str


@dataclass
class Bilan:
    documents: list[Document]
    erreurs: list[Erreur]
    doublons: list[str]
    nouveaux: list[str]
    modifies: list[str]
    supprimes: list[str]


def ligne_json(document: Document) -> str:
    return json.dumps(document.vers_json(), ensure_ascii=False, separators=(",", ":"))


def ingerer(
    racine: str = "corpus",
    sortie: str = "donnees/documents.jsonl",
    journal: str = "donnees/ingestion.log",
) -> Bilan:
    # 1. Charger chaque fichier. Une erreur est notée, et on passe au fichier suivant
    charges: list[Document] = []
    erreurs: list[Erreur] = []
    for fichier in lister_fichiers(racine):
        try:
            charges.extend(charger(fichier))
        except Exception as erreur:
            message = str(erreur)  # le message d'une bibliothèque ne nomme pas toujours le fichier
            if not message.startswith(fichier):
                message = f"{fichier} : {message}"
            erreurs.append(Erreur(fichier, message))

    # 2. Dédoublonner. Deux textes différents ne peuvent pas porter le même identifiant : c'est lui que Rhéa cite
    uniques, doublons = dedoublonner(charges)
    documents: list[Document] = []
    for doc in uniques:
        autre = next((d for d in documents if d.id == doc.id), None)
        if autre:
            erreurs.append(
                Erreur(doc.source, f"{doc.source} : identifiant {doc.id} déjà pris par {autre.source}")
            )
        else:
            documents.append(doc)
    # Lier les versions, trier : la sortie ne dépend pas de l'ordre de lecture
    lier_versions(documents)
    documents.sort(key=lambda d: d.id)  # par codes de caractères : le même ordre sur toutes les machines

    # 3. Comparer avec l'exécution précédente : l'empreinte de chaque document, texte et métadonnées
    avant = empreintes_precedentes(sortie)
    apres = {d.id: empreinte(ligne_json(d)) for d in documents}
    nouveaux = [id_ for id_ in apres if id_ not in avant]
    modifies = [id_ for id_ in apres if id_ in avant and avant[id_] != apres[id_]]
    supprimes = [id_ for id_ in avant if id_ not in apres]

    # 4. Écrire tout le fichier, un document par ligne. On écrit d'abord un fichier temporaire, puis on le renomme :
    # si le programme s'arrête en route, l'ancien fichier reste intact
    Path(sortie).parent.mkdir(parents=True, exist_ok=True)
    chemin_tmp = f"{sortie}.tmp"
    Path(chemin_tmp).write_text("".join(ligne_json(d) + "\n" for d in documents), encoding="utf-8")
    os.replace(chemin_tmp, sortie)

    # 5. Journaliser l'exécution et ses erreurs
    date = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    comptes = f"nouveaux {len(nouveaux)}, modifiés {len(modifies)}, supprimés {len(supprimes)}"
    lignes = [
        f"{date} documents {len(documents)}, {comptes}, doublons {len(doublons)}, erreurs {len(erreurs)}",
        *(
            f"{date} ERREUR {erreur.message.replace(chr(10), ' ')}"
            for erreur in erreurs
        ),
    ]
    Path(journal).parent.mkdir(parents=True, exist_ok=True)
    with open(journal, "a", encoding="utf-8") as fichier_journal:
        fichier_journal.write("\n".join(lignes) + "\n")

    return Bilan(
        documents=documents,
        erreurs=erreurs,
        doublons=[doublon.doublon.source for doublon in doublons],
        nouveaux=nouveaux,
        modifies=modifies,
        supprimes=supprimes,
    )


# L'empreinte de chaque document du fichier précédent, s'il existe
def empreintes_precedentes(sortie: str) -> dict[str, str]:
    try:
        lignes = [ligne for ligne in Path(sortie).read_text(encoding="utf-8").split("\n") if ligne]
        return {json.loads(ligne)["id"]: empreinte(ligne) for ligne in lignes}
    except (FileNotFoundError, json.JSONDecodeError, KeyError):
        return {}  # première exécution
