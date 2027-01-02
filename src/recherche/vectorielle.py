# Recherche vectorielle dans PostgreSQL : les k chunks les plus proches de la question, filtrés par leurs métadonnées
from dataclasses import dataclass

from src.stockage.base import Base
from src.stockage.chunks import vecteur_sql
from src.trace.trace import Description, en_bref, etape, pluriel


@dataclass
class Filtres:
    acces: list[str]  # tous, manager ou rh : obligatoire, qui a le droit de lire le document
    sites: list[str] | None = None  # au moins un de ces sites
    types: list[str] | None = None  # politique, accord, faq, intranet ou ticket
    langue: str | None = None  # fr ou en
    en_vigueur_le: str | None = None  # une date, AAAA-MM-JJ : seulement les documents qui s'appliquaient ce jour-là


# Les conditions SQL des filtres, à mettre dans le WHERE. Chaque valeur s'ajoute à valeurs ; la recherche plein texte
# partage ces filtres avec la recherche vectorielle
def conditions(filtres: Filtres, valeurs: list) -> list[str]:
    if not isinstance(filtres.acces, list) or not filtres.acces:
        raise ValueError("Un niveau d'accès est obligatoire dans les filtres")
    liste: list[str] = []
    valeurs.append(filtres.acces)
    liste.append("acces = ANY(%s)")
    if filtres.sites:
        valeurs.append(filtres.sites)
        liste.append("sites && %s")
    if filtres.types:
        valeurs.append(filtres.types)
        liste.append("type = ANY(%s)")
    if filtres.langue:
        valeurs.append(filtres.langue)
        liste.append("langue = %s")
    if filtres.en_vigueur_le:
        valeurs.extend([filtres.en_vigueur_le, filtres.en_vigueur_le])
        liste.append("date_effet <= %s AND (date_fin IS NULL OR date_fin > %s)")
    return liste


def requete(vecteur: list[float], k: int, filtres: Filtres) -> tuple[str, list]:
    texte_vecteur = vecteur_sql(vecteur)
    filtres_valeurs: list = []
    liste = conditions(filtres, filtres_valeurs)
    where = f"WHERE {' AND '.join(liste)}" if liste else ""
    # <=> est la distance cosinus : trier sur elle, en ordre croissant, permet à PostgreSQL d'utiliser l'index HNSW
    sql = (
        "SELECT id, document, titres, texte, 1 - (embedding <=> %s) AS score "
        f"FROM chunks {where} ORDER BY embedding <=> %s LIMIT {int(k)}"
    )
    return sql, [texte_vecteur, *filtres_valeurs, texte_vecteur]


def chercher(base: Base, vecteur: list[float], k: int, filtres: Filtres) -> list[dict]:
    sql, valeurs = requete(vecteur, k, filtres)
    return etape("recherche-vectorielle", "Recherche vectorielle", lambda: base.query(sql, valeurs),
                 lambda rows: Description(pluriel(len(rows), "candidat"), {"k": k, "filtres": filtres.__dict__, "candidats": [en_bref(r) for r in rows]}))


# La similarité cosinus de passages donnés par leur identifiant : pour ceux qu'une autre recherche a trouvés
def similarites(base: Base, vecteur: list[float], ids: list[str]) -> list[dict]:
    if not ids:
        return []
    return base.query(
        "SELECT id, document, titres, texte, 1 - (embedding <=> %s) AS score FROM chunks WHERE id = ANY(%s)",
        [vecteur_sql(vecteur), ids],
    )


# Les vecteurs de passages donnés par leur identifiant : pour comparer les passages entre eux
def vecteurs(base: Base, ids: list[str]) -> dict[str, list[float]]:
    if not ids:
        return {}
    lignes = base.query("SELECT id, embedding FROM chunks WHERE id = ANY(%s)", [ids])
    return {
        l["id"]: l["embedding"].to_list() if hasattr(l["embedding"], "to_list") else l["embedding"]
        for l in lignes
    }
