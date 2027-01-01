# Le registre des effacements : l'identifiant, la date et le motif, rien du contenu. L'ingestion l'applique :
# un document encore à la source mais inscrit au registre ne revient pas dans l'index.
import json
from pathlib import Path
import re

REGISTRE = "effacements.json"


def lire_effacements(chemin: str = REGISTRE) -> list[dict]:
    try:
        texte = Path(chemin).read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    try:
        brut = json.loads(texte)
    except json.JSONDecodeError as erreur:
        raise SyntaxError(f"{chemin} illisible : {erreur}") from None
    if not isinstance(brut, list) or any(
        not isinstance(e, dict)
        or not isinstance(e.get("id"), str) or not re.fullmatch(r"[A-Z0-9-]+", e["id"])
        or not isinstance(e.get("date"), str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", e["date"])
        or not isinstance(e.get("motif"), str) or len(e["motif"]) < 5
        or set(e) != {"id", "date", "motif"}
        for e in brut
    ):
        raise SyntaxError(f"{chemin} illisible : attendu une liste d'objets {{id, date, motif}}")
    return brut


def inscrire(effacement: dict, chemin: str = REGISTRE) -> bool:
    registre = lire_effacements(chemin)
    if any(e["id"] == effacement["id"] for e in registre):
        return False
    Path(chemin).write_text(json.dumps([*registre, effacement], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return True


def retirer_du_jsonl(chemin: str, document: str) -> int:
    try:
        lignes = [l for l in Path(chemin).read_text(encoding="utf-8").split("\n") if l]
    except FileNotFoundError:
        return 0
    garder = [l for l in lignes if (json.loads(l).get("document") or json.loads(l).get("id")) != document]
    if len(garder) < len(lignes):
        Path(chemin).write_text("".join(l + "\n" for l in garder), encoding="utf-8")
    return len(lignes) - len(garder)


def effacer_de_la_base(base, document: str) -> list[str]:
    """Les chunks du document, supprimés de la table ; VACUUM FULL réécrit ensuite le fichier de la table."""
    lignes = base.query("DELETE FROM chunks WHERE document = %s RETURNING id", [document])
    return sorted(l["id"] for l in lignes)
