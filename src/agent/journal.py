# Le journal de l'agent : une ligne JSON par appel d'outil, dans journal/agent-AAAA-MM-JJ.jsonl. Un journal est
# souvent moins bien protégé que la base : il ne garde donc que des références, jamais de copies.
# - le salarié par un pseudonyme (HMAC du matricule), pas son matricule ; la clé est rangée ailleurs
# - le nom des arguments déclarés par l'outil, pas leur valeur
# - les identifiants des passages rendus, pas leur texte
# Durée de conservation : 184 jours (six mois au moins, recommandation CNIL). Le dossier reste exclu de Git.
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
from datetime import date, timedelta

RETENTION_JOURS = 184
CLE_DU_JOURNAL = "donnees/journal.cle"


def cle_du_journal(chemin: str = CLE_DU_JOURNAL) -> bytes:
    """32 octets aléatoires créés au premier usage, lisibles par son seul propriétaire."""
    p = Path(chemin)
    try:
        texte = p.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        cle = os.urandom(32)
        p.parent.mkdir(parents=True, exist_ok=True)
        try:
            with p.open("x", encoding="utf-8") as fichier:
                fichier.write(cle.hex() + "\n")
            os.chmod(p, 0o600)
        except FileExistsError:
            pass
        return cle_du_journal(chemin)
    if not re.fullmatch(r"[0-9a-fA-F]{64}", texte):
        raise ValueError(f"{chemin} : 64 caractères hexadécimaux attendus pour la clé")
    return bytes.fromhex(texte)


def pseudonyme(matricule: str, cle: bytes) -> str:
    return hmac.new(cle, matricule.encode("utf-8"), hashlib.sha256).hexdigest()[:16]


def purger_journal(dossier: str, aujourdhui: str, jours: int = RETENTION_JOURS) -> list[str]:
    limite = (date.fromisoformat(aujourdhui[:10]) - timedelta(days=jours)).isoformat()
    effaces = sorted(
        p.name for p in Path(dossier).glob("agent-*.jsonl")
        if re.fullmatch(r"agent-\d{4}-\d{2}-\d{2}\.jsonl", p.name) and p.name[6:16] < limite
    )
    for nom in effaces:
        (Path(dossier) / nom).unlink()
    return effaces


def journal_jsonl(dossier: str = "journal", cle: str = CLE_DU_JOURNAL, jours: int = RETENTION_JOURS):
    secret: bytes | None = None

    def ecrire(entree) -> None:
        nonlocal secret
        donnees = dict(entree) if isinstance(entree, dict) else dict(entree.__dict__)
        if secret is None:
            purger_journal(dossier, donnees["horodatage"][:10], jours)
            secret = cle_du_journal(cle)
        horodatage, matricule = donnees.pop("horodatage"), donnees.pop("matricule", None)
        sans_matricule = lambda t: re.sub(r"\bK\d{4}\b", lambda m: pseudonyme(m.group(0), secret), t)  # noqa: E731
        ligne = {
            "horodatage": horodatage,
            "salarie": pseudonyme(matricule, secret) if matricule else None,
            **donnees,
            "passages": [sans_matricule(p) for p in donnees.get("passages", [])],
        }
        dossier_path = Path(dossier)
        dossier_path.mkdir(parents=True, exist_ok=True)
        with (dossier_path / f"agent-{horodatage[:10]}.jsonl").open("a", encoding="utf-8") as fichier:
            fichier.write(json.dumps(ligne, ensure_ascii=False) + "\n")

    return ecrire
