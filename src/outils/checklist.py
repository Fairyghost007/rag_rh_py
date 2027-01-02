# La checklist de mise en production : chaque ligne renvoie à une preuve vérifiable. Une ligne en échec
# fait échouer la commande (code 1). Ce qu'aucun programme ne vérifie reste à valider par un humain.
# Lancement : python -m src.outils.checklist
import json
from pathlib import Path
import re

from src.agent.journal import cle_du_journal
from src.config import config
from src.db import BasePostgres, connecter
from src.eval.barriere import Regle, REGLE
from src.eval.production import EMPREINTE_DU_CACHE, JEU_CACHE, empreinte_fichier
from src.observabilite.observations import preparer_observations
from src.stockage.schema import lire_indexation
from src.taches.file import etat as etat_file

connexion = connecter()
base = BasePostgres(connexion)
points = []
verifier = lambda theme, nom, ok, preuve: points.append((theme, nom, ok, preuve))  # noqa: E731
try:
    preparer_observations(base)
    cle_du_journal()
    roles = {l["rolname"] for l in base.query("SELECT rolname FROM pg_roles WHERE rolname IN ('rhea_recherche', 'rhea_lecture')")}
    verifier("sécurité", "rôles de lecture", roles == {"rhea_recherche", "rhea_lecture"}, ", ".join(sorted(roles)))
    tables = [l["table_name"] for l in base.query(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' AND table_name = ANY(%s)",
        [["chunks", "soldes_visibles", "taches", "observations", "retours", "indexation"]],
    )]
    verifier("données", "tables de production", len(tables) == 6, f"{len(tables)}/6 tables")
    pol = {f"{l['tablename']}:{l['policyname']}" for l in base.query("SELECT tablename, policyname FROM pg_policies WHERE schemaname = 'public'")}
    verifier("sécurité", "sécurité par ligne", "chunks:lecture_par_niveau" in pol and "soldes:lecture_soldes" in pol,
             ", ".join(sorted(p for p in pol if p.startswith(("chunks:", "soldes:")))))
    indexation = lire_indexation(base)
    verifier("données", "index du modèle configuré", bool(indexation), indexation.modele if indexation else "absent")
    cache, figee = empreinte_fichier(Path(JEU_CACHE).read_bytes()), Path(EMPREINTE_DU_CACHE).read_text().strip() if Path(EMPREINTE_DU_CACHE).exists() else ""
    verifier("qualité", "jeu caché figé", cache == figee, f"{cache} vs {figee}")
    try:
        regle = Regle.model_validate_json(Path(REGLE).read_text(encoding="utf-8"))
        verifier("qualité", "règle de barrière", True, f"au plus {regle.echecsPermis} échecs")
    except Exception:
        verifier("qualité", "règle de barrière", False, "règle invalide")
    compose = Path("compose.production.yaml").read_text(encoding="utf-8") if Path("compose.production.yaml").exists() else ""
    verifier("déploiement", "compose présent et sans secret",
             bool(compose) and not re.search(r"sk-[A-Za-z0-9]{20,}|POSTGRES_PASSWORD\s*:\s*\S+|GROQ_API_KEY\s*:\s*\S+", compose),
             f"{len(compose.splitlines())} lignes" if compose else "absent")
    verifier("déploiement", "aucun port publié", bool(compose) and not re.search(r"^\s*ports\s*:", compose, re.M), "ports non publiés")
    file = etat_file(base)
    verifier("fiabilité", "file de tâches saine", file["echec"] == 0, f"{file['en_attente']} en attente, {file['echec']} en échec")
    verifier("observabilité", "clé du journal présente", Path("donnees/journal.cle").exists(), "donnees/journal.cle")
    verifier("configuration", "fournisseur unique Groq", config.LLM_PROVIDER == "groq", config.LLM_MODEL)
finally:
    connexion.close()

themes = {}
for theme, nom, ok, preuve in points:
    themes.setdefault(theme, []).append((nom, ok, preuve))
for theme, liste in themes.items():
    print(f"\n{theme} :")
    for nom, ok, preuve in liste:
        print(f"  {'OK   ' if ok else 'ÉCHEC'} {nom:<28} {preuve}")
echecs = sum(1 for _, _, ok, _ in points if not ok)
print(f"\n{len(points) - echecs} OK sur {len(points)} points")
print("À vérifier par un humain : information des salariés, analyse d'impact RGPD, validation du DPO, relecture des tickets et des désaccords de juges.")
if echecs:
    raise SystemExit(1)
