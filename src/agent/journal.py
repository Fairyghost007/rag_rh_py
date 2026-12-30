# Le journal de l'agent : une ligne JSON par appel d'outil, dans journal/agent-AAAA-MM-JJ.jsonl. Exclu de Git :
# il contient des données personnelles (matricules, messages des tickets)
import json
from pathlib import Path


def journal_jsonl(dossier: str = "journal"):
    def ecrire(entree):
        dossier_path = Path(dossier)
        dossier_path.mkdir(parents=True, exist_ok=True)
        chemin = dossier_path / f"agent-{entree.horodatage[:10]}.jsonl"
        with chemin.open("a", encoding="utf-8") as fichier:
            fichier.write(json.dumps(entree.__dict__ if hasattr(entree, "__dict__") else entree, ensure_ascii=False) + "\n")

    return ecrire
