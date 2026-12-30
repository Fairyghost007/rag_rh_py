# Le RAG géré : ce qu'on confie à Gemini File Search et la manière de filtrer les versions en vigueur.
import json
from pathlib import Path
import re

from src.ingestion.document import Document

FICHIER_STORE = "donnees/store-gemini.json"


def lire_store() -> dict:
    chemin = Path(FICHIER_STORE)
    try:
        return json.loads(chemin.read_text(encoding="utf-8"))
    except OSError:
        raise ValueError(f"{FICHIER_STORE} introuvable : créez d'abord le store avec python -m src.outils.store_creer") from None


def ecrire_store(store: dict) -> None:
    Path(FICHIER_STORE).parent.mkdir(parents=True, exist_ok=True)
    Path(FICHIER_STORE).write_text(json.dumps(store, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def format_date(date: str) -> int:
    return int(date.replace("-", "")) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) else 0


SANS_FIN = 99991231


def attributs_de(document: Document, date_fin: str | None) -> dict[str, str]:
    return {
        "document": document.id,
        "type": document.metadonnees.type,
        "debut": str(format_date(document.metadonnees.date_effet)),
        "fin": str(format_date(date_fin) if date_fin else SANS_FIN),
    }


def metadonnees_gemini(attributs: dict[str, str]) -> list[dict]:
    """Gemini attend une liste de paires {key, stringValue|numericValue}, pas un objet plat."""
    return [
        {"key": cle, "numericValue": int(valeur)} if cle in ("debut", "fin") else {"key": cle, "stringValue": valeur}
        for cle, valeur in attributs.items()
    ]


def filtre_en_vigueur(date: str, types: list[str] | None = None) -> str:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise ValueError(f"Date attendue au format AAAA-MM-JJ, reçu : {date}")
    jour = str(format_date(date))
    parties = [f"(debut <= {jour})", f"(fin > {jour})"]
    if types:
        parties.append("(" + " OR ".join(f'type = "{t}"' for t in types) + ")")
    return " AND ".join(parties)
