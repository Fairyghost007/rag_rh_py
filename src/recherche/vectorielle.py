# Recherche vectorielle dans PostgreSQL : les k chunks les plus proches de la question, filtrés par leurs métadonnées
from dataclasses import dataclass
from typing import Any

from src.stockage.base import Base
from src.stockage.chunks import vecteur_sql


@dataclass
class Filtres:
    sites: list[str] | None = None  # au moins un de ces sites
    types: list[str] | None = None  # politique, accord, faq, intranet ou ticket
    langue: str | None = None  # fr ou en
    en_vigueur_le: str | None = None  # une date, AAAA-MM-JJ : seulement les documents qui s'appliquaient ce jour-là
    acces: list[str] | None = None  # tous, manager ou rh : qui a le droit de lire le document


# La requête SQL et ses valeurs. Le vecteur de la question sert deux fois : pour le score et pour le tri
def requete(vecteur: list[float], k: int, filtres: Filtres | None = None) -> tuple[str, list[Any]]:
    filtres = filtres or Filtres()
    texte_vecteur = vecteur_sql(vecteur)  # la forme que pgvector attend : « [0.6,0.8] »
    filtres_valeurs: list[Any] = []
    conditions: list[str] = []
    if filtres.sites:
        filtres_valeurs.append(filtres.sites)
        conditions.append("sites && %s")  # && : au moins un site en commun
    if filtres.types:
        filtres_valeurs.append(filtres.types)
        conditions.append("type = ANY(%s)")
    if filtres.langue:
        filtres_valeurs.append(filtres.langue)
        conditions.append("langue = %s")
    # En vigueur à cette date : le document s'applique déjà, et aucun texte plus récent ne l'a encore remplacé
    if filtres.en_vigueur_le:
        filtres_valeurs.extend([filtres.en_vigueur_le, filtres.en_vigueur_le])
        conditions.append("date_effet <= %s AND (date_fin IS NULL OR date_fin > %s)")
    if filtres.acces:
        filtres_valeurs.append(filtres.acces)
        conditions.append("acces = ANY(%s)")
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    # <=> est la distance cosinus : trier sur elle, en ordre croissant, permet à PostgreSQL d'utiliser l'index HNSW
    sql = (
        "SELECT id, document, titres, texte, 1 - (embedding <=> %s) AS score "
        f"FROM chunks {where} ORDER BY embedding <=> %s LIMIT {int(k)}"
    )
    return sql, [texte_vecteur, *filtres_valeurs, texte_vecteur]


def chercher(base: Base, vecteur: list[float], k: int = 5, filtres: Filtres | None = None) -> list[dict]:
    sql, valeurs = requete(vecteur, k, filtres)
    return base.query(sql, valeurs)
