# Mettre des systèmes jugés côte à côte : questions réussies, durée, tokens et coût, et comparaison McNemar.
# Lancement : python -m src.outils.comparer_systemes eval/traces/maison.json eval/traces/langchain.json
import argparse
import json
from pathlib import Path

from src.eval.agent import bilan_agent, reussie
from src.eval.comparaison import centile, cout, lire_tarifs

parser = argparse.ArgumentParser(description="Compare des traces jugées de plusieurs systèmes.")
parser.add_argument("fichiers", nargs="+")
args = parser.parse_args()
if len(args.fichiers) < 2:
    raise ValueError("Donnez au moins deux fichiers de traces jugées")

tarifs = lire_tarifs()
systemes = []
for f in args.fichiers:
    traces = json.loads(Path(f).read_text(encoding="utf-8"))
    juge = Path(f).with_name(Path(f).stem + "-juge.json")
    verdicts = json.loads(juge.read_text(encoding="utf-8"))["verdicts"]
    llm = traces.get("llm", "?")
    couts = [
        cout(
            __import__("src.llm", fromlist=["Usage"]).Usage(t["usage"]["entree"], t["usage"]["en_cache"], t["usage"]["sortie"]),
            t.get("recherchesFacturees", 0), llm, tarifs,
        )
        for t in traces["traces"]
    ]
    if any(c is None for c in couts) and not llm.startswith("ollama "):
        raise ValueError(f"« {llm} » n'a pas de tarif dans eval/tarifs.json")
    couts = [c for c in couts if c]
    systemes.append({
        "nom": Path(f).stem, "llm": llm, "verdicts": verdicts,
        "reussies": sum(1 for v in verdicts if reussie(v)), "total": len(verdicts),
        "p50": centile([t["secondes"] for t in traces["traces"]], 50),
        "p95": centile([t["secondes"] for t in traces["traces"]], 95),
        "entree": round(sum(t["usage"]["entree"] for t in traces["traces"]) / max(1, len(traces["traces"]))),
        "sortie": round(sum(t["usage"]["sortie"] for t in traces["traces"]) / max(1, len(traces["traces"]))),
        "cout": {"min": 1000 * sum(c["min"] for c in couts) / max(1, len(couts)),
                 "max": 1000 * sum(c["max"] for c in couts) / max(1, len(couts))} if couts else None,
    })

print(f"Tarifs du {tarifs.date} ({tarifs.source})\n")
print(f"{'système':<14} {'réussies':<9} {'médiane':>8} {'95e c.':>7} {'entrée':>7} {'sortie':>7}  coût pour 1 000 questions")
for s in systemes:
    c = "local, sans coût par token" if s["cout"] is None else f"{s['cout']['min']:.2f} $"
    reussites = f"{s['reussies']}/{s['total']}"
    print(f"{s['nom']:<14} {reussites:<9} {s['p50']:>7.1f} s {s['p95']:>7.1f} s {s['entree']:>7} {s['sortie']:>7}  {c}")

premier, *autres = systemes
reference = {v["id"]: reussie(v) for v in premier["verdicts"]}
print(f"\nPar rapport à {premier['nom']} :")
for s in autres:
    c = bilan_agent(s["verdicts"], reference)["comparaison"]
    print(f"  {s['nom']} : {len(c['gagnees'])} gagnées ({', '.join(c['gagnees']) or 'aucune'}), "
          f"{len(c['perdues'])} perdues ({', '.join(c['perdues']) or 'aucune'}), McNemar p = {c['p']:.3f}")
print("\nModèles :")
for s in systemes:
    print(f"  {s['nom']} : {s['llm']}")
