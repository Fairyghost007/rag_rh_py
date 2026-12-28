# Extraction du texte d'une page HTML : on retire ce qui n'est pas le contenu, puis on convertit en Markdown
from bs4 import BeautifulSoup
from markdownify import MarkdownConverter

# Ce qui entoure le contenu sur les pages de l'intranet (navigation, bandeau de cookies, scripts) et n'apporte rien à une réponse
BRUIT = ["script", "style", "header", "nav", "footer", "form", "aside", ".bandeau-cookies"]


class _Convertisseur(MarkdownConverter):
    # Un lien vers une autre page : on garde son texte, pas son adresse
    def convert_a(self, el, text, parent_tags):
        return text


def html_vers_markdown(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for element in soup.select(", ".join(BRUIT)):
        element.decompose()
    # Le contenu de la page est dans <main> ; à défaut, on garde tout le <body>
    contenu = soup.find("main") or soup.find("body")
    interieur = contenu.decode_contents() if contenu else ""
    convertisseur = _Convertisseur(heading_style="atx", bullets="-")
    return convertisseur.convert(interieur).strip()
