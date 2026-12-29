# Calibrer le juge : ses verdicts (eval/jugements.json) comparés aux étiquettes de référence
# (eval/etiquettes.json), critère par critère, avec la liste des désaccords à relire. Aucun appel au LLM
# Lancement : python -m src.outils.calibrer_juge [--jugements eval/jugements.json] [--etiquettes eval/etiquettes.json]
import argparse

from src.eval.calibration import comparer, lire_etiquettes
from src.eval.juge import CRITERES_JUGES, lire_jugements
from src.eval.statistiques import wilson

parser = argparse.ArgumentParser(description="Calibre le juge contre les étiquettes de référence.")
parser.add_argument("--jugements", default="eval/jugements.json")
parser.add_argument("--etiquettes", default="eval/etiquettes.json")
args = parser.parse_args()

etiquettes = {e["id"]: e for e in lire_etiquettes(args.etiquettes)}
fichier = lire_jugements(args.jugements)
pourcent = lambda x: f"{round(100 * x)} %"  # noqa: E731
print(f"Juge : {fichier['juge']}, consignes {fichier['consignes']}\n")

perimees = 0
for critere in CRITERES_JUGES:
    paires = []
    desaccords = []
    for j in fichier["jugements"]:
        if j["critere"] != critere or j["verdict"] is None:
            continue
        e = etiquettes.get(j["id"])
        reference = e.get(critere) if e else None
        if reference is None:
            continue
        if e["empreinte"] != j["empreinte"]:
            perimees += 1
            continue
        paires.append({"reference": reference, "juge": j["verdict"]})
        if reference != j["verdict"]:
            desaccords.append(
                f"  {j['id']} référence {'oui' if reference else 'non'}, juge {'oui' if j['verdict'] else 'non'} : {j['raison']}"
                + (f"\n        note de l'étiquette : {e['note']}" if e.get("note") else "")
            )
    if not paires:
        continue
    c = comparer(paires)
    kappa = "impossible à calculer (toujours le même verdict)" if c["kappa"] is None else f"{c['kappa']:.2f}"
    intervalle = wilson(c["vraiOui"] + c["vraiNon"], c["n"])
    print(
        f"{critere} : {c['n']} réponses, accord {pourcent(c['accord'])} "
        f"(entre {pourcent(intervalle['bas'])} et {pourcent(intervalle['haut'])}), kappa {kappa}"
    )
    print(f"  la référence et le juge disent oui : {c['vraiOui']} ; disent non : {c['vraiNon']}")
    print(f"  le juge dit oui, la référence non : {c['fauxOui']} ; le juge dit non, la référence oui : {c['fauxNon']}")
    defauts = c["vraiNon"] + c["fauxOui"]
    print(
        "  aucun défaut étiqueté : impossible de savoir si le juge en voit"
        if defauts == 0
        else f"  défauts vus par le juge : {c['vraiNon']} sur {defauts}"
    )
    if desaccords:
        print("  Désaccords :\n" + "\n".join(desaccords))
    print()

if perimees:
    print(f"{perimees} verdict(s) ignoré(s) : la réponse a changé depuis l'étiquetage")
