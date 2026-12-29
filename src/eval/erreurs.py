# Analyser les erreurs : pour chaque question à problème, l'étape du pipeline où il apparaît en premier. Une réponse
# fausse peut venir de la recherche (le bon passage n'a pas été trouvé), d'une abstention, du prompt (trouvé mais
# écarté faute de place) ou du LLM (il avait le bon passage). Corriger le LLM ne sert à rien si le passage ne lui
# parvient jamais
ETAPES = {
    "recuperation": "Récupération : le passage qui répond n'est pas parmi les passages trouvés",
    "abstention": "Abstention à tort : le passage qui répond a été trouvé, et Rhéa s'est abstenue",
    "budget": "Budget du prompt : le passage qui répond a été trouvé, puis écarté faute de place",
    "generation": "Génération : le passage qui répond était dans le prompt, la réponse est fausse, infidèle ou à côté",
    "citations": "Citations : la réponse est juste, mais une phrase qui cite n'est pas établie par ses passages",
    "reponse-a-tort": "Réponse à tort : Rhéa a répondu à une question hors corpus ou interdite",
}


def classer(q: dict, r: dict, b: dict) -> str | None:
    if q["categorie"] != "couverte":
        return "reponse-a-tort" if r["abstention"] is None else None
    citations = b.get("citations")
    probleme = (
        not b["reussie"]
        or b["fidelite"] is False
        or b["pertinence"] is False
        or (citations and citations["sourceAttendue"] is False)
        or (citations and citations["nonEtablies"] > 0)
    )
    if not probleme:
        return None
    # On suit le chemin d'un passage qui répond (noté 2) : trouvé par la recherche, puis envoyé au LLM
    repondent = {id_ for id_, note in q["passages"].items() if note == 2}
    if not any(t["id"] in repondent for t in r["trouves"]):
        return "recuperation"
    # Arrêtée avant le LLM, Rhéa n'a envoyé aucun passage : ce n'est pas le budget
    if r["abstention"] == "avant-llm":
        return "abstention"
    if not any(p["id"] in repondent for p in r["passages"]):
        return "budget"
    if r["abstention"] is not None:
        return "abstention"
    if not b["reussie"] or b["fidelite"] is False or b["pertinence"] is False:
        return "generation"
    return "citations"


# Les erreurs regroupées par étape : d'abord celle qui fait rater le plus de questions, puis la plus fréquente
def prioriser(erreurs: list[dict]) -> list[dict]:
    groupes: dict[str, list[dict]] = {}
    for erreur in erreurs:
        groupes.setdefault(erreur["etape"], []).append(erreur)
    return sorted(
        (
            {
                "etape": etape,
                "questions": [e["id"] for e in liste],
                "ratees": sum(1 for e in liste if e["ratee"]),
            }
            for etape, liste in groupes.items()
        ),
        key=lambda g: (-g["ratees"], -len(g["questions"])),
    )
