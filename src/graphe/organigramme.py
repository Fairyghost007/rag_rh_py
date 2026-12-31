# L'organigramme de Kalyo est déjà un graphe : chaque salarié pointe vers son manager (la colonne manager de la table
# salaries). Pas besoin d'une base de graphes pour le parcourir : une requête récursive (WITH RECURSIVE) remonte ou
# descend les liens dans PostgreSQL. Ces informations sont celles de l'annuaire interne (nom, poste, service, site,
# manager) : jamais un solde, un salaire ni une absence
import re
import unicodedata

COLONNES = "matricule, prenom, nom, poste, service, site, manager"


def nom_complet(p: dict) -> str:
    return f"{p['prenom']} {p['nom']}"


def chaine(base, matricule: str) -> list[dict]:
    """La chaîne hiérarchique : la personne (niveau 0), son manager (1), … jusqu'à la direction. CYCLE évite une boucle."""
    return base.query(
        f"""WITH RECURSIVE chaine AS (
       SELECT {COLONNES}, 0 AS niveau FROM salaries WHERE matricule = %s
       UNION ALL
       SELECT s.matricule, s.prenom, s.nom, s.poste, s.service, s.site, s.manager, c.niveau + 1
         FROM salaries s JOIN chaine c ON s.matricule = c.manager
     ) CYCLE matricule SET boucle USING chemin
     SELECT {COLONNES}, niveau FROM chaine WHERE NOT boucle ORDER BY niveau""",
        [matricule],
    )


def equipe(base, matricule: str) -> tuple[list[dict], int]:
    """L'équipe directe d'un manager, et le nombre de personnes sous lui, directement ou non."""
    directs = base.query(f"SELECT {COLONNES} FROM salaries WHERE manager = %s ORDER BY nom, prenom", [matricule])
    total = base.query(
        """WITH RECURSIVE sous AS (
       SELECT matricule FROM salaries WHERE manager = %s
       UNION ALL
       SELECT s.matricule FROM salaries s JOIN sous ON s.manager = sous.matricule
     ) CYCLE matricule SET boucle USING chemin
     SELECT count(DISTINCT matricule)::int AS total FROM sous WHERE NOT boucle""",
        [matricule],
    )
    return directs, int(total[0]["total"])


def _simplifier(texte: str) -> str:
    return " ".join("".join(c for c in unicodedata.normalize("NFD", texte) if unicodedata.category(c) != "Mn").lower().split())


def trouver(base, texte: str) -> list[dict]:
    """Trouver une personne par matricule, nom, ou prénom et nom, sans tenir compte des accents."""
    cherche = _simplifier(texte)
    if re.fullmatch(r"k\d{4}", cherche):
        return base.query(f"SELECT {COLONNES} FROM salaries WHERE matricule = %s", [cherche.upper()])
    lignes = base.query(f"SELECT {COLONNES} FROM salaries ORDER BY nom, prenom")
    exacts = [p for p in lignes if _simplifier(nom_complet(p)) == cherche or _simplifier(f"{p['nom']} {p['prenom']}") == cherche]
    if exacts:
        return exacts
    return [p for p in lignes if _simplifier(p["nom"]) == cherche or f" {_simplifier(nom_complet(p))}" .find(f" {cherche}") >= 0]


def verifier(base) -> dict:
    """Vérifier le graphe : les personnes sans manager (la direction), les managers inconnus, et les boucles."""
    lignes = base.query(f"SELECT {COLONNES} FROM salaries ORDER BY matricule")
    par_matricule = {p["matricule"]: p for p in lignes}
    boucles: list[list[str]] = []
    dans_une_boucle: set[str] = set()
    for depart in lignes:
        vus: list[str] = []
        courant = depart
        while courant and courant["matricule"] not in vus and courant["matricule"] not in dans_une_boucle:
            vus.append(courant["matricule"])
            courant = par_matricule.get(courant["manager"]) if courant["manager"] else None
        if courant and courant["matricule"] in vus:
            boucle = vus[vus.index(courant["matricule"]):]
            boucles.append(boucle)
            dans_une_boucle.update(boucle)
    return {
        "racines": [p for p in lignes if p["manager"] is None],
        "managersInconnus": [p for p in lignes if p["manager"] is not None and p["manager"] not in par_matricule],
        "boucles": boucles,
    }
