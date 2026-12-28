# Les passages qui serviront à répondre : la question vectorisée par le modèle qui a indexé la base, puis les k chunks
# les plus proches parmi les textes en vigueur ce jour-là et ouverts à tous les salariés
from datetime import date

from src.embeddings.fournisseurs import nom_du_modele, vectoriser
from src.recherche.vectorielle import Filtres, chercher
from src.stockage.base import Base
from src.stockage.schema import lire_indexation


def aujourdhui() -> str:
    return date.today().isoformat()


def trouver_passages(base: Base, question: str, k: int, jour: str | None = None) -> list[dict]:
    jour = jour or aujourdhui()
    indexation = lire_indexation(base)
    if indexation and indexation.modele != nom_du_modele():
        raise ValueError(
            f"La base a été indexée avec {indexation.modele}, le projet est réglé sur {nom_du_modele()} : "
            "relancez python -m src.outils.indexer --reconstruire"
        )
    (vecteur,) = vectoriser([question], "requete")
    # acces : Rhéa ne sait pas qui pose la question. Elle ne lit donc ni les documents réservés aux managers,
    # ni les tickets, réservés au service RH
    return chercher(base, vecteur, k, Filtres(en_vigueur_le=jour, acces=["tous"]))
