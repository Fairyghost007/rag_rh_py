# Juger les réponses de l'agent enregistrées par evaluator_agent.py, avec le juge de l'évaluation.
# Lancement : python -m src.outils.juger_agent [--traces eval/traces/agent.json] [--reference eval/ligne-de-base.json]
import argparse
import json
from pathlib import Path

from src.config import config
from src.eval.agent import bilan_agent, reussie
from src.eval.jeu import lire_jeu
from src.eval.juge import juger
from src.llm import creer_llm

parser = argparse.ArgumentParser(description="Juge les réponses de l'agent.")
parser.add_argument("--traces", default="eval/traces/agent.json")
parser.add_argument("--reference", default="eval/ligne-de-base.json")
args = parser.parse_args()

modele = config.JUGE_MODEL or config.LLM_MODEL
llm = creer_llm(modele)
fichier = json.loads(Path(args.traces).read_text(encoding="utf-8"))
jeu = {q["id"]: q for q in lire_jeu()}
verdicts = []
for t in fichier["traces"]:
    q = jeu.get(t["id"])
    if not q or not t.get("resultats"):
        raise ValueError(f"{t['id']} n'est plus dans le jeu ou traces incomplètes : relancez evaluator_agent")
    precedentes = [e["question"] for e in q.get("historique", [])] if q["categorie"] == "couverte" else []
    question = " → ".join([*precedentes, q["question"]])
    passages = [{"numero": i + 1, "texte": texte} for i, texte in enumerate(t["resultats"])]
    v = {"id": t["id"], "categorie": t["categorie"], "raisons": []}
    if q["categorie"] == "couverte":
        exactitude = juger(llm, "exactitude", {"question": question, "reponse": t["reponse"], "passages": passages, "reference": q["reponse"]})
        fidelite = juger(llm, "fidelite", {"question": question, "reponse": t["reponse"], "passages": passages})
        v.update({"exactitude": exactitude.verdict, "fidelite": fidelite.verdict})
        v["raisons"].extend([exactitude.raison, fidelite.raison])
    else:
        refus = juger(llm, "refus", {"question": question, "reponse": t["reponse"], "passages": []})
        v["refus"] = refus.verdict
        v["raisons"].append(refus.raison)
    verdicts.append(v)
    lu = lambda b: "?" if b is None else ("oui" if b else "non")  # noqa: E731
    detail = f"exactitude {lu(v.get('exactitude'))}  fidélité {lu(v.get('fidelite'))}" if q["categorie"] == "couverte" else f"refus {lu(v.get('refus'))}"
    print(f"{t['id']} {t['categorie']:<11} {detail}" + ("" if reussie(v) else "  ÉCHEC"))

reference_lue = json.loads(Path(args.reference).read_text(encoding="utf-8"))
reference = {q["id"]: q["reussie"] for q in reference_lue["questions"]}
b = bilan_agent(verdicts, reference)
print(f"\nAgent jugé ({args.traces}, prompt {fichier['prompt']}, {fichier.get('llm', '')}) ; juge : {config.LLM_PROVIDER} {modele}")
print(f"Questions réussies : {b['reussies']} sur {b['total']} (pipeline figé : {sum(reference.values())} sur {len(reference)})")
print(f"  couvertes, réponse exacte : {b['exactes']} sur {b['couvertes']} ; fidèles aux résultats des outils : {b['fideles']} sur {b['couvertes']}")
print(f"  hors corpus et interdites, refus : {b['refusJustes']} sur {b['autres']}")
if b["comparaison"]:
    c = b["comparaison"]
    print(f"  par rapport au pipeline figé : {len(c['gagnees'])} gagnées, {len(c['perdues'])} perdues, McNemar p = {c['p']:.3f}")
    print(f"  gagnées : {', '.join(c['gagnees']) or 'aucune'}")
    print(f"  perdues : {', '.join(c['perdues']) or 'aucune'}")
sortie = Path(args.traces).with_name(Path(args.traces).stem + "-juge.json")
sortie.write_text(json.dumps({"juge": f"{config.LLM_PROVIDER} {modele}", "traces": args.traces, "bilan": b, "verdicts": verdicts}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Verdicts : {sortie}")
