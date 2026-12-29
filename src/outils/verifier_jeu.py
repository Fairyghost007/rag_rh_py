# Vérifier le jeu d'évaluation avant de s'en servir : le format de chaque question, puis chaque passage attendu, qui
# doit exister dans la base, être ouvert à tous et en vigueur à la date de la question.
# Lancement : python -m src.outils.verifier_jeu
from collections import Counter

from src.db import BasePostgres, connecter
from src.eval.jeu import lire_jeu
from src.recherche.passages import aujourdhui

jeu = lire_jeu()  # s'arrête avec la liste des erreurs si le format ne va pas

attendus = sorted({pid for q in jeu if q["categorie"] == "couverte" for pid in q["passages"]})
connexion = connecter()
base = BasePostgres(connexion)
try:
    lignes = base.query(
        "SELECT id, acces, date_effet::text AS debut, date_fin::text AS fin FROM chunks WHERE id = ANY(%s)",
        [attendus],
    )
finally:
    connexion.close()
chunks = {l["id"]: l for l in lignes}


def probleme(id_: str, jour: str) -> str | None:
    c = chunks.get(id_)
    if not c:
        return "absent de la base"
    if c["acces"] != "tous":
        return f"réservé (accès {c['acces']})"
    if c["debut"] > jour or (c["fin"] is not None and c["fin"] <= jour):
        return f"hors vigueur le {jour}"
    return None


erreurs = 0
for q in jeu:
    if q["categorie"] != "couverte":
        continue
    for id_ in q["passages"]:
        p = probleme(id_, q.get("date") or aujourdhui())
        if p:
            print(f"{q['id']} : le passage {id_} est {p}")
            erreurs += 1

compter = lambda cle: ", ".join(f"{nom} {n}" for nom, n in Counter(cle(q) for q in jeu).items())  # noqa: E731
print(f"{len(jeu)} questions : {compter(lambda q: q['categorie'])} ; {compter(lambda q: q['origine'])}")
print(f"{len(attendus)} passages attendus différents, {erreurs} problème(s)")
if erreurs > 0:
    raise SystemExit(1)
