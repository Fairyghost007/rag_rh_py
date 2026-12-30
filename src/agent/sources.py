# Les sources que cite l'agent, entre crochets : [POL-TT-02#3]. Une source citée doit être celle d'un passage qu'un
# outil a rendu pendant la conversation ; sinon, le LLM l'a inventée
import re


def sources_citees(texte: str, vus: list[dict]) -> dict:
    par_id = {p["id"]: p for p in vus}
    ids = list(dict.fromkeys(re.findall(r"\[([^\[\]\s]+#\d+)\]", texte)))
    return {"citees": [par_id[id_] for id_ in ids if id_ in par_id], "inventees": [id_ for id_ in ids if id_ not in par_id]}


# Sur fichiers, l'agent cite un fichier [FAQ-RH.md]. Il doit l'avoir lu ou y avoir trouvé une ligne
def fichiers_cites(texte: str, vus: set[str]) -> dict:
    ids = list(dict.fromkeys(re.findall(r"\[([^\[\]\s]+)\.md\]", texte)))
    return {"cites": [id_ for id_ in ids if id_ in vus], "inventes": [id_ for id_ in ids if id_ not in vus]}
