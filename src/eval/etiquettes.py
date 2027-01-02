# Les étiquettes de référence : la décision humaine sur une réponse précise (id + empreinte du texte).
import json
from pathlib import Path
import re
from datetime import date

from src.eval.production import empreinte_reponse

ETIQUETTES = "eval/production/etiquettes.json"


def lire_etiquettes(fichier: str = ETIQUETTES) -> list[dict]:
    try:
        donnees = json.loads(Path(fichier).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    for e in donnees:
        if not isinstance(e, dict) or not isinstance(e.get("id"), str) or not re.fullmatch(r"[0-9a-f]{12}", e.get("reponse", "")) \
                or not isinstance(e.get("reussie"), bool) or not isinstance(e.get("raison"), str) or not e["raison"] \
                or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", e.get("date", "")):
            raise ValueError(f"{fichier} : étiquette invalide {e}")
    return donnees


def etiqueter(etiquette: dict, fichier: str = ETIQUETTES) -> list[dict]:
    if not re.fullmatch(r"[0-9a-f]{12}", etiquette.get("reponse", "")):
        raise ValueError("empreinte de réponse attendue (12 caractères hexadécimaux)")
    liste = [e for e in lire_etiquettes(fichier) if not (e["id"] == etiquette["id"] and e["reponse"] == etiquette["reponse"])]
    liste.append(etiquette)
    liste.sort(key=lambda e: e["id"])
    Path(fichier).write_text(json.dumps(liste, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return liste


def taux_du_juge(etiquettes: list[dict], verdicts: list[dict]) -> dict:
    par_cle = {f"{v['id']}:{v['empreinte']}": v["reussie"] for v in verdicts}
    justes = fausses = non_jugees = 0
    for e in etiquettes:
        v = par_cle.get(f"{e['id']}:{e['reponse']}")
        if v is None:
            non_jugees += 1
        elif v == e["reussie"]:
            justes += 1
        else:
            fausses += 1
    total = justes + fausses
    return {"justes": justes, "fausses": fausses, "nonJugees": non_jugees, "accord": justes / total if total else 0}
