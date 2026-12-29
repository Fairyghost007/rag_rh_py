# Diagnostiquer la récupération à partir des traces : pour chaque question couverte, où est tombé le premier passage
# qui répond (noté 2) ? Chaque cas appelle un remède différent : chercher autrement, réordonner ou trier
from src.eval.recuperation import mesurer_recuperation, moyennes
from src.eval.statistiques import mc_nemar

DIAGNOSTICS = {
    "trouve": "trouvé",  # dans les k premiers, avec peu de passages non pertinents devant lui
    "noye": "noyé",  # dans les k premiers, mais derrière plusieurs passages non pertinents
    "mal-classe": "mal classé",  # parmi les candidats, mais après le rang k
    "absent": "absent",  # dans aucun des candidats
}
BRUIT = 3  # nombre de passages non pertinents devant le premier passage qui répond à partir duquel on le dit noyé


def diagnostiquer(candidats: list[str], notes: dict, k: int, bruit: int = BRUIT) -> dict:
    i = next((j for j, id_ in enumerate(candidats) if notes.get(id_) == 2), -1)
    if i == -1:
        return {"diagnostic": "absent", "rang": None, "devant": 0}
    devant = sum(1 for id_ in candidats[:i] if id_ not in notes)
    if i >= k:
        return {"diagnostic": "mal-classe", "rang": i + 1, "devant": devant}
    return {"diagnostic": "noye" if devant >= bruit else "trouve", "rang": i + 1, "devant": devant}


def diagnostiquer_traces(fichier: dict, jeu: list[dict], k: int) -> list[dict]:
    traces = {t["id"]: t for t in fichier["traces"]}
    return [
        {
            "id": q["id"],
            "question": q["question"],
            "verdict": diagnostiquer([c["id"] for c in traces[q["id"]]["candidats"]], q["passages"], k),
            "mesures": mesurer_recuperation([c["id"] for c in traces[q["id"]]["candidats"]], q["passages"], k),
        }
        for q in jeu
        if q["categorie"] == "couverte" and q["id"] in traces
    ]


def comparer_diagnostics(avant: list[dict], apres: list[dict]) -> dict:
    par_id = {l["id"]: l for l in avant}
    paires = [{"avant": par_id[l["id"]], "apres": l} for l in apres if l["id"] in par_id]
    changees = [
        p for p in paires
        if p["avant"]["verdict"]["rang"] != p["apres"]["verdict"]["rang"]
        or p["avant"]["verdict"]["diagnostic"] != p["apres"]["verdict"]["diagnostic"]
    ]
    gagnees = [p["apres"]["id"] for p in paires if p["avant"]["mesures"]["succes"] == 0 and p["apres"]["mesures"]["succes"] == 1]
    perdues = [p["apres"]["id"] for p in paires if p["avant"]["mesures"]["succes"] == 1 and p["apres"]["mesures"]["succes"] == 0]
    return {
        "changees": changees,
        "moyennesAvant": moyennes([p["avant"]["mesures"] for p in paires]),
        "moyennesApres": moyennes([p["apres"]["mesures"] for p in paires]),
        "gagnees": gagnees,
        "perdues": perdues,
        "p": mc_nemar(len(gagnees), len(perdues)),
    }
