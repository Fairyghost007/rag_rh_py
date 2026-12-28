# Ce que le stockage attend d'une base : exécuter une requête SQL avec ses paramètres, et rendre les lignes.
# BasePostgres (src/db.py) enveloppe une connexion psycopg ; un faux objet de test suffit aussi.
from typing import Any, Protocol, Sequence


class Base(Protocol):
    def query(self, sql: str, parametres: Sequence[Any] = ()) -> list[dict[str, Any]]: ...
