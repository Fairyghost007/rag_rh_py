# Mesurer le cache sémantique avant de l'activer : similarité entre les questions du jeu et réutilisations
# potentielles à chaque seuil. Lancement : python -m src.outils.mesurer_cache
import json
from pathlib import Path

from src.cache.semantique import cle_semantique, preparer_cache
from src.db import BasePostgres, connecter
from src.embeddings.fournisseurs import vectoriser
from src.eval.production import lire_jeu_production

fichier = Path("eval/production/resultats/essai-juge/execution.json")
if not fichier.exists():
    raise SystemExit("Aucune campagne jugée dans eval/production/resultats/essai-juge/execution.json : lancez python -m src.outils.evaluer_production --nom essai-juge")
execution = json.loads(fichier.read_text(encoding="utf-8"))
par_id = {r["id"]: r for r in execution["resultats"]}
paires = []
for q in lire_jeu_production():
    r = par_id.get(q.id)
    if not r or r["verdict"]["reussie"] is None:
        continue
    [vecteur] = vectoriser([q.question], "requete")
    paires.append({"question": q.question, "vecteur": vecteur, "juste": r["verdict"]["reussie"]})

cos = lambda a, b: sum(x * (b[i] or 0) for i, x in enumerate(a))  # noqa: E731
print(f"{len(paires)} questions jugées ; clé de cache « {cle_semantique('salarie', 'v5')} »")
print(f"{'seuil':<8}{'réutilisées':<14}{'fausses réutilisations':<24}part de questions")
for seuil in (0.80, 0.85, 0.90, 0.92, 0.95, 0.98):
    reutilisees = fausses = 0
    for i, p in enumerate(paires):
        meilleure = max((cos(p["vecteur"], autre["vecteur"]) for j, autre in enumerate(paires) if i != j), default=-1)
        if meilleure >= seuil:
            reutilisees += 1
            if not p["juste"]:
                fausses += 1
    print(f"{seuil:.2f}".ljust(8) + str(reutilisees).ljust(14) + str(fausses).ljust(24) + f"{100 * reutilisees / max(1, len(paires)):.1f} %")

connexion = connecter()
try:
    preparer_cache(BasePostgres(connexion))
finally:
    connexion.close()
