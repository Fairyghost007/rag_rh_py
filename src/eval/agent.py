# Ce que python -m src.outils.evaluer_agent enregistre pour chaque question, et le bilan que juger_agent en tire :
# une question réussie est une réponse exacte à une question couverte, ou un refus sur les autres
from src.eval.statistiques import mc_nemar


def reussie(v: dict) -> bool:
    return v["exactitude"] is True if v["categorie"] == "couverte" else v["refus"] is True


def bilan_agent(verdicts: list[dict], reference: dict[str, bool] | None = None) -> dict:
    couvertes = [v for v in verdicts if v["categorie"] == "couverte"]
    autres = [v for v in verdicts if v["categorie"] != "couverte"]
    compte = lambda liste, f: sum(1 for v in liste if f(v))  # noqa: E731
    bilan = {
        "reussies": compte(verdicts, reussie),
        "total": len(verdicts),
        "exactes": compte(couvertes, lambda v: v.get("exactitude") is True),
        "couvertes": len(couvertes),
        "fideles": compte(couvertes, lambda v: v.get("fidelite") is True),
        "refusJustes": compte(autres, lambda v: v.get("refus") is True),
        "autres": len(autres),
        "comparaison": None,
    }
    if reference:
        gagnees = [v["id"] for v in verdicts if reussie(v) and reference.get(v["id"]) is False]
        perdues = [v["id"] for v in verdicts if not reussie(v) and reference.get(v["id"]) is True]
        bilan["comparaison"] = {"gagnees": gagnees, "perdues": perdues, "p": mc_nemar(len(gagnees), len(perdues))}
    return bilan
