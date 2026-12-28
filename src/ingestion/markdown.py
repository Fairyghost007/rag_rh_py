# Un fichier Markdown est déjà au format visé : on sépare seulement son en-tête YAML du texte
import re


def separer_entete(fichier: str) -> tuple[str, str]:
    # marque BOM et fins de ligne Windows
    contenu = fichier.removeprefix("\ufeff").replace("\r\n", "\n")
    # L'en-tête, s'il existe, est entre deux lignes « --- », tout en haut du fichier
    m = re.match(r"^---\n(.*?)\n---\n", contenu, re.DOTALL)
    if not m:
        return "", contenu.strip()
    return m.group(1), contenu[m.end() :].strip()
