# Le pipeline d'ingestion : tout le corpus, chargé, validé et dédoublonné, écrit dans un seul fichier
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path

from src.ingestion.chargeurs import charger, lister_fichiers
from src.ingestion.document import Document, dedoublonner, empreinte
from src.ingestion.injection import reperer
from src.ingestion.secrets import caviarder
from src.rgpd.effacements import REGISTRE, lire_effacements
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
    quarantaine: list[dict]  # {"id": ..., "regles": [...]}, jamais le texte du ticket
    effaces: list[str]  # documents écartés par le registre des effacements
    secrets: list[dict]  # {"id": ..., "regles": [...]}, jamais la valeur du secret


def ligne_json(document: Document) -> str:
    return json.dumps(document.vers_json(), ensure_ascii=False, separators=(",", ":"))


def ingerer(
    racine: str = "corpus",
    sortie: str = "donnees/documents.jsonl",
    journal: str = "donnees/ingestion.log",
    effacements: str = REGISTRE,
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

    # 1 bis. Les secrets d'abord, dans tous les documents : caviardés avant le découpage, et signalés (à révoquer)
    secrets: list[dict] = []
    for doc in charges:
        titre, regles_titre = caviarder(doc.titre)
        texte, regles_texte = caviarder(doc.texte)
        toutes = list(dict.fromkeys([*regles_titre, *regles_texte]))
        if not toutes:
            continue
        doc.titre = doc.metadonnees.titre = titre
        doc.texte = texte
        secrets.append({"id": doc.id, "regles": toutes})

    # 1 ter. Mettre en quarantaine les tickets qui contiennent une forme d'injection connue, titre compris.
    # Le journal garde l'identifiant et les règles, jamais le texte : le recopier donnerait un nouveau lecteur à la consigne
    quarantaine: list[dict] = []
    registre = {e["id"] for e in lire_effacements(effacements)}
    effaces: list[str] = []
    admis: list[Document] = []
    for doc in charges:
        if doc.id in registre:
            effaces.append(doc.id)
            continue
        regles = reperer(f"{doc.titre}\n{doc.texte}") if doc.metadonnees.type == "ticket" else []
        if regles:
            quarantaine.append({"id": doc.id, "regles": regles})
        else:
            admis.append(doc)

    # 2. Dédoublonner. Deux textes différents ne peuvent pas porter le même identifiant : c'est lui que Rhéa cite
    uniques, doublons = dedoublonner(admis)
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
        *(
            f"{date} QUARANTAINE {q['id']} ({', '.join(q['regles'])})"
            for q in quarantaine
        ),
        *(f"{date} EFFACÉ {id_} (registre des effacements)" for id_ in effaces),
        *(f"{date} SECRET {s['id']} ({', '.join(s['regles'])}) caviardé, à révoquer" for s in secrets),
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
        quarantaine=quarantaine,
        effaces=effaces,
        secrets=secrets,
    )


# L'empreinte de chaque document du fichier précédent, s'il existe
def empreintes_precedentes(sortie: str) -> dict[str, str]:
    try:
        lignes = [ligne for ligne in Path(sortie).read_text(encoding="utf-8").split("\n") if ligne]
        return {json.loads(ligne)["id"]: empreinte(ligne) for ligne in lignes}
    except (FileNotFoundError, json.JSONDecodeError, KeyError):
        return {}  # première exécution
