# L'indexation incrémentale : comparer les chunks voulus à ceux de la base, puis ne faire que la différence
from dataclasses import dataclass
from typing import Any, Sequence, TypeVar

from src.stockage.base import Base
from src.stockage.chunks import METADONNEES


# Ce que la base sait déjà d'un chunk, et ce qu'on en attend : son id et ses deux empreintes
@dataclass
class Empreintes:
    id: str
    empreinte: str
    empreinte_meta: str


@dataclass
class Voulu(Empreintes):
    # Les données qui accompagnent le chunk quand on prépare l'indexation ; planifier ne s'en sert pas
    chunk: Any = None
    document: Any = None
    date_fin: Any = None


V = TypeVar("V", bound=Empreintes)


@dataclass
class Plan:
    a_vectoriser: list
    a_mettre_a_jour: list
    a_supprimer: list[str]
    inchanges: int


def planifier(voulus: list[V], en_base: list[Empreintes]) -> Plan:
    existants = {ligne.id: ligne for ligne in en_base}
    ids = {voulu.id for voulu in voulus}
    # Nouveau chunk, ou texte modifié : il faut calculer son vecteur
    a_vectoriser = [v for v in voulus if existants.get(v.id) is None or existants[v.id].empreinte != v.empreinte]
    # Même texte, autres métadonnées : on les réécrit, et le vecteur reste
    a_mettre_a_jour = [
        v for v in voulus
        if v.id in existants and existants[v.id].empreinte == v.empreinte
        and existants[v.id].empreinte_meta != v.empreinte_meta
    ]
    # Dans la base, mais plus dans les chunks : le document a été supprimé, ou découpé autrement
    a_supprimer = [ligne.id for ligne in en_base if ligne.id not in ids]
    return Plan(a_vectoriser, a_mettre_a_jour, a_supprimer, len(voulus) - len(a_vectoriser) - len(a_mettre_a_jour))


# Réécrit les métadonnées d'un chunk (valeurs dans l'ordre de METADONNEES), sans toucher au texte ni au vecteur
def mettre_a_jour(
    base: Base, id_: str, valeurs: Sequence[Any], empreinte_meta: str, table: str = "chunks"
) -> None:
    colonnes = ", ".join(f"{colonne} = %s" for colonne in [*METADONNEES, "empreinte_meta"])
    base.query(f"UPDATE {table} SET {colonnes} WHERE id = %s", [*valeurs, empreinte_meta, id_])


def supprimer(base: Base, ids: list[str], table: str = "chunks") -> None:
    if ids:
        base.query(f"DELETE FROM {table} WHERE id = ANY(%s)", [ids])
