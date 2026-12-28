# Le prompt système de Rhéa : un fichier Markdown versionné avec le code, prompts/rhea.md.
# Sa version et son empreinte accompagnent chaque réponse : on sait quel prompt l'a produite
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re

import yaml


@dataclass
class PromptSysteme:
    version: str
    texte: str
    empreinte: str


def lire_prompt_systeme(fichier: str = "prompts/rhea.md") -> PromptSysteme:
    # Un dépôt cloné sous Windows peut avoir des fins de ligne CRLF : on les ramène à LF, pour que le fichier se lise
    # et que l'empreinte soit la même partout. lstrip retire aussi un éventuel BOM laissé par un éditeur
    contenu = Path(fichier).read_text(encoding="utf-8").replace("\r\n", "\n").lstrip("\ufeff")
    # Le fichier commence par un bloc de métadonnées en YAML, entre deux lignes ---, puis vient le prompt
    morceaux = re.match(r"^---\n(.*?)\n---\n(.*)$", contenu, re.DOTALL)
    metadonnees = yaml.safe_load(morceaux.group(1)) if morceaux else None
    if not morceaux or not isinstance(metadonnees, dict) or metadonnees.get("version") is None or not morceaux.group(2).strip():
        raise ValueError(f"{fichier} : il manque le bloc --- version: … --- au début du fichier, ou le texte du prompt")
    texte = morceaux.group(2).strip()
    # L'empreinte change dès qu'un caractère du prompt change, même si l'on oublie de changer la version
    empreinte = hashlib.sha256(texte.encode("utf-8")).hexdigest()[:8]
    return PromptSysteme(str(metadonnees["version"]), texte, empreinte)
