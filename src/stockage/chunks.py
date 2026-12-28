# Ranger les chunks dans PostgreSQL : une ligne par chunk, avec les métadonnées de son document et son vecteur
import json
from typing import Sequence

from src.decoupage.chunk import Chunk
from src.decoupage.contexte import texte_a_vectoriser
from src.ingestion.document import Document, empreinte
from src.stockage.base import Base

# Les colonnes qui viennent des métadonnées du document : elles peuvent changer sans que le texte change
METADONNEES = ["type", "acces", "langue", "sites", "date_effet", "date_fin"]
COLONNES = ["id", "document", "titres", "texte", "taille", *METADONNEES, "empreinte", "empreinte_meta", "embedding"]


# La fin de validité d'un document : la date d'effet du texte qui le remplace (remplace_par, relié au chapitre 4).
# None si aucun texte ne le remplace : il est toujours en vigueur
def date_de_fin(document: Document, documents: dict[str, Document]) -> str | None:
    remplacant = document.metadonnees.remplace_par
    if not remplacant:
        return None
    return documents.get(remplacant).metadonnees.date_effet if remplacant in documents else None


# Les valeurs des colonnes de métadonnées, dans l'ordre de METADONNEES
def metadonnees(document: Document, date_fin: str | None) -> list:
    m = document.metadonnees
    return [m.type, m.acces, m.langue, m.site, m.date_effet, date_fin]


# Deux empreintes (chapitre 4) : celle du texte qu'on vectorise, et celle des métadonnées.
# Si la première change, il faut un nouveau vecteur. Si seule la seconde change, une mise à jour suffit
def empreintes(chunk: Chunk, document: Document, date_fin: str | None) -> dict[str, str]:
    return {
        "empreinte": empreinte(texte_a_vectoriser(chunk)),
        "empreinte_meta": empreinte(json.dumps(metadonnees(document, date_fin), ensure_ascii=False)),
    }


# Le vecteur sous la forme que pgvector attend : « [0.01,-0.02,…] »
def vecteur_sql(vecteur: Sequence[float]) -> str:
    return "[" + ",".join(str(float(x)) for x in vecteur) + "]"


# Les valeurs d'une ligne, dans l'ordre des colonnes. Le vecteur s'écrit comme pgvector l'attend : « [0.01,-0.02,…] »
def ligne(chunk: Chunk, document: Document, vecteur: list[float], date_fin: str | None) -> list:
    e = empreintes(chunk, document, date_fin)
    debut = [chunk.id, chunk.document, chunk.titres, chunk.texte, chunk.taille]
    return [*debut, *metadonnees(document, date_fin), e["empreinte"], e["empreinte_meta"], vecteur_sql(vecteur)]


# Les paramètres d'un lot de lignes : (%s, %s, %s), (%s, %s, %s)…
def parametres(lignes: int, colonnes: int) -> str:
    une_ligne = "(" + ", ".join(["%s"] * colonnes) + ")"
    return ", ".join([une_ligne] * lignes)


# Une requête par lot, au lieu d'une par ligne : moins d'allers-retours avec la base. Un chunk déjà présent
# (même id) est remplacé : c'est un « upsert ». Rend le nombre de requêtes envoyées
# PostgreSQL accepte au plus 65 535 paramètres par requête : à 100 lignes par lot, on en reste loin
def inserer_par_lots(base: Base, lignes: list[list], taille: int = 100, table: str = "chunks") -> int:
    remplacer = ", ".join(f"{colonne} = EXCLUDED.{colonne}" for colonne in COLONNES[1:])
    requetes = 0
    for debut in range(0, len(lignes), taille):
        lot = lignes[debut : debut + taille]
        base.query(
            f"INSERT INTO {table} ({', '.join(COLONNES)}) VALUES {parametres(len(lot), len(COLONNES))} "
            f"ON CONFLICT (id) DO UPDATE SET {remplacer}",
            [valeur for ligne_valeurs in lot for valeur in ligne_valeurs],
        )
        requetes += 1
    return requetes
