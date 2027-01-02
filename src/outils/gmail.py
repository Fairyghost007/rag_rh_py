# Préparer les brouillons RH dans les fils étiquetés RH, et recueillir les corrections comme cas d'évaluation.
# Lancement : python -m src.outils.gmail preparer|etat
import argparse
from datetime import date
import json
from pathlib import Path

from src.agent.boucle import agir
from src.agent.rhea import PROMPT_AGENT, assembler_rhea, outils_de_rhea
from src.db import BasePostgres, connecter
from src.generation.systeme import lire_prompt_systeme
from src.sources.gmail.api import ClientGmail

parser = argparse.ArgumentParser(description="Prépare les réponses RH dans la boîte Gmail.")
parser.add_argument("commande", choices=["preparer", "etat"])
args = parser.parse_args()

client = ClientGmail()
fichier_retours = Path("donnees/retours-gmail.json")
connexion = connecter()
base = BasePostgres(connexion)
try:
    fils = client.fils()
    if args.commande == "etat":
        print(f"Boîte RH : {len(fils)} fil(s) étiquetés RH")
        for f in fils:
            print(f"  {f['id']} {f['sujet']} — " + ("brouillon prêt" if f["brouillon"] else "sans brouillon") + (" (corrigé)" if f["corrige"] else ""))
    else:
        systeme = lire_prompt_systeme(PROMPT_AGENT)
        outils = outils_de_rhea(base)
        for f in fils:
            if f["brouillon"]:
                continue
            agent = assembler_rhea(outils, {"systeme": systeme.texte})
            reponse = ""
            for etape in agir(f"{f['sujet']}\n\n{f['message']}", agent, {"date": date.today().isoformat(), "profil": "salarie"}):
                if etape.type == "reponse":
                    reponse = etape.texte
            client.brouillon(f["id"], reponse)
            print(f"{f['id']} : brouillon préparé ({len(reponse)} caractères)")
        retour = json.loads(fichier_retours.read_text(encoding="utf-8")) if fichier_retours.exists() else []
        connus = {r["id"] for r in retour}
        for f in fils:
            if not f["corrige"] or not f["envoye"] or f"GM-{f['id']}" in connus:
                continue
            retour.append({"id": f"GM-{f['id']}", "question": f["sujet"], "brouillon": f["brouillon"] or "",
                           "corrige": f["envoye"], "date": date.today().isoformat()})
            print(f"{f['id']} : corrigé avant envoi → proposé comme cas d'évaluation (python -m src.outils.retours)")
        fichier_retours.parent.mkdir(parents=True, exist_ok=True)
        fichier_retours.write_text(json.dumps(retour, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
finally:
    connexion.close()
