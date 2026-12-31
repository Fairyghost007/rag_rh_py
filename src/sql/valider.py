# Valider une requête écrite par le LLM avant de l'exécuter. On la lit avec le vrai analyseur de PostgreSQL
# (pglast : libpg-query, celui du serveur), puis on parcourt son arbre : une expression régulière se laisse tromper par
# un commentaire ou une chaîne, l'arbre non. Une requête acceptée a une seule instruction, un SELECT, ne lit que la vue
# soldes_visibles (et ses propres sous-requêtes nommées, WITH) et n'appelle que des fonctions de calcul.
# Tout le reste est refusé avec sa raison : le LLM peut corriger sa requête. Ce n'est qu'une des barrières : le rôle, la
# sécurité par ligne et la transaction en lecture seule (src/sql/acces.py) tiennent même si celle-ci laisse passer
from pglast import ast, parse_sql

from src.sql.acces import VUE

# Agrégats et fonctions de calcul. Ni set_config (changer de salarié), ni current_setting, ni pg_sleep
FONCTIONS = {"count", "sum", "avg", "min", "max", "round", "abs", "lower", "upper", "length", "concat", "string_agg"}
MODIFICATIONS = {"InsertStmt", "UpdateStmt", "DeleteStmt", "MergeStmt"}


def _arbre(valeur):
    """Convertit les nœuds pglast en dictionnaires nommés, pour les parcourir comme en JSON."""
    if isinstance(valeur, ast.Node):
        return {valeur.__class__.__name__: {cle: _arbre(getattr(valeur, cle)) for cle in valeur.__slots__}}
    if isinstance(valeur, (list, tuple)):
        return [_arbre(v) for v in valeur]
    if isinstance(valeur, dict):
        return {cle: _arbre(v) for cle, v in valeur.items()}
    if isinstance(valeur, (str, int, float, bool)) or valeur is None:
        return valeur
    return str(valeur)


def parcourir(valeur, visiter) -> None:
    if isinstance(valeur, list):
        for v in valeur:
            parcourir(v, visiter)
    elif isinstance(valeur, dict):
        for nom, enfant in valeur.items():
            if isinstance(enfant, dict):
                visiter(nom, enfant)
            parcourir(enfant, visiter)


def _noms(liste) -> list[str]:
    if not isinstance(liste, list):
        return []
    return [str(n.get("String", {}).get("sval", "")) for n in liste if isinstance(n, dict)]


def _ctes(with_clause: dict) -> list[dict]:
    """Les sous-requêtes nommées d'une clause WITH, sous la forme {ctename, ctequery}."""
    if "WithClause" in with_clause:
        with_clause = with_clause["WithClause"]
    return [c.get("CommonTableExpr", c) for c in (with_clause.get("ctes") or []) if isinstance(c, dict)]


def tables_lues(valeur, visibles: set[str], tables: list[str]) -> None:
    """Les tables lues hors de la vue, en respectant la portée des sous-requêtes nommées."""
    if isinstance(valeur, list):
        for v in valeur:
            tables_lues(v, visibles, tables)
        return
    if not isinstance(valeur, dict):
        return
    # Un nœud WithClause isolé : on y traite les CTE, puis on s'arrête (il n'y a rien d'autre à scanner)
    if "WithClause" in valeur:
        wc = valeur["WithClause"]
        ctes = _ctes(wc)
        toutes = set(visibles) | {str(c.get("ctename")) for c in ctes}
        precedentes = set(visibles)
        for cte in ctes:
            tables_lues(cte.get("ctequery"), toutes if wc.get("recursive") else precedentes, tables)
            precedentes.add(str(cte.get("ctename")))
        return
    with_clause = valeur.get("withClause")
    reste = {k: v for k, v in valeur.items() if k != "withClause"}
    portee = visibles
    if with_clause:
        ctes = _ctes(with_clause)
        toutes = set(visibles) | {str(c.get("ctename")) for c in ctes}
        precedentes = set(visibles)
        for cte in ctes:
            tables_lues(cte.get("ctequery"), toutes if _est_recursive(with_clause) else precedentes, tables)
            precedentes.add(str(cte.get("ctename")))
        portee = toutes
    for nom, enfant in reste.items():
        if nom == "RangeVar":
            r = enfant
            table = f"{r.get('schemaname')}.{r.get('relname')}" if r.get("schemaname") else str(r.get("relname"))
            if table != VUE and table not in portee:
                tables.append(table)
        else:
            tables_lues(enfant, portee, tables)


def _est_recursive(with_clause: dict) -> bool:
    return bool((with_clause.get("WithClause", with_clause)).get("recursive"))


def valider_sql(sql: str) -> tuple[bool, str] | tuple[bool, None]:
    try:
        stmts = _arbre(parse_sql(sql))
    except Exception as erreur:
        return False, f"erreur de syntaxe : {erreur}"
    if len(stmts) != 1:
        return False, f"une seule instruction est permise (reçu : {len(stmts)})"
    instruction = stmts[0]["RawStmt"]["stmt"]
    (type_) = next(iter(instruction))
    if type_ != "SelectStmt":
        return False, f"seul SELECT est permis (reçu : {type_})"

    fonctions: list[str] = []
    problemes: list[str] = []

    def visiter(nom, noeud):
        if nom == "FuncCall":
            fonctions.append(".".join(_noms(noeud.get("funcname"))))
        elif nom in MODIFICATIONS:
            problemes.append(f"modification interdite ({nom})")
        elif nom == "SelectStmt":
            if noeud.get("intoClause"):
                problemes.append("SELECT INTO interdit")
            if noeud.get("lockingClause"):
                problemes.append("verrou (FOR UPDATE) interdit")

    parcourir(instruction, visiter)
    if problemes:
        return False, " ; ".join(problemes)
    hors_vue: list[str] = []
    tables_lues(instruction, set(), hors_vue)
    if hors_vue:
        return False, f"seule la vue {VUE} peut être lue (reçu : {', '.join(dict.fromkeys(hors_vue))})"
    interdites = [f for f in fonctions if f.lower() not in FONCTIONS]
    if interdites:
        return False, f"fonction non autorisée : {', '.join(dict.fromkeys(interdites))}"
    return True, None
