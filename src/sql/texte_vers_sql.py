# Traduire une question en SQL (text-to-SQL) : le LLM reçoit la description de la vue soldes_visibles (colonnes, sens,
# unités), quelques exemples et la question ; il rend une requête. On la valide (valider.py), puis on l'exécute avec les
# droits du salarié (acces.py). Si la validation ou la base la refuse, le LLM a une seconde chance avec la raison du
# refus : c'est la réparation, bornée à deux essais en tout
import re

from src.llm import Usage
from src.sql.acces import VUE, executer_en_lecture
from src.sql.valider import valider_sql

CONSIGNES_SQL = f"""Tu écris une requête PostgreSQL qui répond à une question sur les soldes de congés des salariés de Kalyo.

Vue {VUE}, une ligne par salarié :
- matricule (texte, par exemple K0042), prenom, nom
- site : 'lyon' ou 'nantes', en minuscules ; service (par exemple 'Développement', 'Projets clients') ; poste
- manager : le matricule du manager direct (NULL pour la direction)
- temps_travail : pourcentage d'un temps plein ; forfait_jours : booléen (seuls les salariés au forfait jours ont des RTT)
- cp_reliquat : congés payés acquis du 1er juin 2025 au 31 mai 2026, en jours ; cp_en_cours : en cours d'acquisition depuis le 1er juin 2026
- rtt_acquis, rtt_pris, rtt_restants : RTT de l'année civile, en jours
- maj_le : la date de mise à jour des soldes

Règles :
- Une seule requête SELECT, sur la seule vue {VUE} : aucune autre table, aucune modification.
- N'ajoute aucun filtre pour limiter aux lignes du salarié connecté : la base ne montre déjà que celles qu'il a le droit de voir.
- « moi », « mon solde » : matricule = le matricule du salarié connecté. « mon équipe » : manager = son matricule.
- Compare les noms et les services sans tenir compte de la casse (ILIKE). Arrondis une moyenne avec round(…, 1).
- Réponds uniquement par la requête, dans un bloc ```sql.

Exemples :
Question : Combien de salariés de Lyon sont à temps partiel ?
```sql
SELECT count(*) AS salaries FROM {VUE} WHERE site = 'lyon' AND temps_travail < 100;
```
Question : Quel service a le plus de RTT restants en moyenne ?
```sql
SELECT service, round(avg(rtt_restants), 1) AS moyenne FROM {VUE} WHERE forfait_jours GROUP BY service ORDER BY moyenne DESC LIMIT 1;
```"""


def extraire_sql(texte: str) -> str:
    bloc = re.search(r"```(?:sql)?\s*([\s\S]*?)```", texte, re.IGNORECASE)
    return (bloc.group(1) if bloc else texte).strip()


def interroger(llm, base, question: str, matricule: str, essais_max: int = 2) -> dict:
    usage = Usage(0, 0, 0)
    sql = ""
    erreur = None
    for essai in range(1, essais_max + 1):
        reparation = f"\n\nTa requête précédente :\n{sql}\nElle a été refusée : {erreur}\nCorrige-la." if erreur else ""
        reponse = llm(CONSIGNES_SQL, f"Salarié connecté : {matricule}\nQuestion : {question}{reparation}")
        usage.entree += reponse.usage.entree
        usage.en_cache += reponse.usage.en_cache
        usage.sortie += reponse.usage.sortie
        sql = extraire_sql(reponse.texte)
        ok, raison = valider_sql(sql)
        if not ok:
            erreur = f"validation : {raison}"
            continue
        try:
            return {"sql": sql, "resultat": executer_en_lecture(base, sql, matricule), "erreur": None, "essais": essai, "usage": usage}
        except Exception as erreur_base:
            erreur = f"PostgreSQL : {erreur_base}"
    return {"sql": sql, "resultat": None, "erreur": erreur, "essais": essais_max, "usage": usage}


def en_texte(resultat) -> str:
    """Les lignes en texte, pour le LLM et pour le terminal : « colonne : valeur » si une seule ligne, un tableau sinon."""
    if not resultat.lignes:
        return "Aucune ligne."
    valeur = lambda v: "NULL" if v is None else v.isoformat()[:10] if hasattr(v, "isoformat") else str(v)  # noqa: E731
    if len(resultat.lignes) == 1:
        return "\n".join(f"{c} : {valeur(resultat.lignes[0][c])}" for c in resultat.colonnes)
    texte = "\n".join(
        [" | ".join(resultat.colonnes)]
        + [" | ".join(valeur(l[c]) for c in resultat.colonnes) for l in resultat.lignes]
    )
    return f"{texte}\n(résultat tronqué : seules les premières lignes sont montrées)" if resultat.tronque else texte
