# Vérifier l'intégrité d'un jeu de production et figer (ou contrôler) l'empreinte du jeu caché.
# Lancement : python -m src.outils.verifier_production [--jeu travail|cache] [--figer] [--empreinte]
import argparse
from collections import Counter
from pathlib import Path

from src.eval.production import EMPREINTE_DU_CACHE, JEU_CACHE, JEU_DE_TRAVAIL, empreinte_fichier, lire_jeu_production

parser = argparse.ArgumentParser(description="Vérifie un jeu d'évaluation de production.")
parser.add_argument("--jeu", choices=["travail", "cache"], default="travail")
parser.add_argument("--figer", action="store_true")
parser.add_argument("--empreinte", action="store_true")
args = parser.parse_args()

fichier = JEU_CACHE if args.jeu == "cache" else JEU_DE_TRAVAIL
jeu = lire_jeu_production(fichier)
contenu = Path(fichier).read_bytes()
print(f"{fichier} : {len(jeu)} questions, empreinte {empreinte_fichier(contenu)}")
for cat, n in sorted(Counter(q.categorie for q in jeu).items()):
    print(f"  {cat:<14} {n}")
if args.figer and args.jeu == "cache":
    e = empreinte_fichier(contenu)
    Path(EMPREINTE_DU_CACHE).write_text(e + "\n", encoding="utf-8")
    print(f"Empreinte figée dans {EMPREINTE_DU_CACHE} : {e}")
if args.empreinte:
    attendue = Path(EMPREINTE_DU_CACHE).read_text(encoding="utf-8").strip()
    actuelle = empreinte_fichier(Path(JEU_CACHE).read_bytes())
    if actuelle != attendue:
        raise SystemExit(f"Le jeu caché a changé : {actuelle} au lieu de {attendue}. Une campagne n'est plus comparable.")
    print(f"Jeu caché inchangé ({actuelle})")
