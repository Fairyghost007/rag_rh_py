# Les citations d'une réponse : Rhéa cite chaque information avec le numéro de son passage entre crochets, [2]
from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata



@dataclass
class Citation:
    numero: int
    texte_cite: str


@dataclass
class CitationVerifiee(Citation):
    trouvee: bool


# Les numéros cités dans le texte, [2] ou [1, 3], chacun une fois, dans l'ordre croissant ; un numéro sans passage est ignoré
def numeros_cites(texte: str, passages: list[dict]) -> list[int]:
    numeros = [
        int(n)
        for match in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", texte)
        for n in match.split(",")
    ]
    return sorted({n for n in numeros if 1 <= n <= len(passages)})


# Les numéros cités, dans le texte ou par les citations, chacun une fois, et seulement s'ils désignent un passage fourni
def numeros_des_sources(texte: str, citations: list[Citation], passages: list[dict]) -> list[int]:
    numeros = set(numeros_cites(texte, passages)) | {c.numero for c in citations}
    return sorted(n for n in numeros if 1 <= n <= len(passages))


# Une source à afficher : le numéro, l'identifiant du chunk et le chemin de titres (document, puis article)
def ligne_de_source(numero: int, passage: dict) -> str:
    return f"[{numero}] {passage['id']}  {' > '.join(passage['titres'])}"


# 1. On compare des suites de mots : en minuscules, après NFKC, tout ce qui n'est ni lettre, ni chiffre, ni % ni €
# devient une espace. La casse, la ponctuation, les apostrophes, les guillemets, les tirets et la mise en forme Markdown
# ne comptent plus ; NFKC ramène aussi « ﬁ » à « fi » et un « é » décomposé à « é ». Un nombre garde ses limites :
# « 2,50 » devient « 2 50 », qui ne se confond pas avec « 250 »
def normaliser(texte: str) -> str:
    texte = unicodedata.normalize("NFKC", texte).lower()
    texte = re.sub(r"[%€]", r" \g<0> ", texte)
    return re.sub(r"[^\w%€]+", " ", texte.replace("_", " ")).strip()


_ABREVIATION = re.compile(r"\[\s*(?:\.\.\.|…)\s*\]|\.\.\.|…")  # « … », « ... » ou « [...] »
_MORCEAU_MIN = 15  # en lettres et chiffres : une citation ou un morceau plus court (« [2] », « pas ») se trouve partout


# Les morceaux sont-ils dans ce texte, dans l'ordre, en mots entiers ? (une espace autour du texte et de chaque morceau)
def _dans_l_ordre(morceaux: list[str], texte: str) -> bool:
    mots = f" {normaliser(texte)} "
    depart = 0
    for morceau in morceaux:
        position = mots.find(f" {morceau} ", depart)
        if position == -1:
            return False
        depart = position + len(morceau) + 1  # l'espace qui suit ce morceau peut ouvrir le suivant
    return True


# 2. La citation figure-t-elle dans le passage qu'elle cite ? On cherche des mots entiers : « 5 € » ne se trouve pas
# dans « 35 € ». Une citation abrégée est acceptée si chacun de ses morceaux figure dans le passage, dans l'ordre ;
# une citation trop courte, ou abrégée en miettes, ne prouve rien. Cela prouve que les mots cités sont dans le passage,
# pas que l'abréviation garde le sens, ni que le passage appuie la réponse
def figure_dans(citation: str, passage: str) -> bool:
    morceaux = [normaliser(m) for m in _ABREVIATION.split(citation)]
    morceaux = [m for m in morceaux if m]
    if not morceaux:
        return False  # une citation vide ne prouve rien
    if any(len(m.replace(" ", "")) < _MORCEAU_MIN for m in morceaux):
        return False  # trop courte, ou en miettes
    if _dans_l_ordre(morceaux, passage):
        return True
    # Certains modèles recolhent deux paragraphes qui se suivent sans séparateur : « …télétravail » puis « Mis à jour… »
    # deviennent « télétravailMis ». On essaie donc aussi chaque suite de paragraphes recollés ainsi
    paragraphes = [p.strip() for p in re.split(r"\n\s*\n", passage)]
    for debut in range(len(paragraphes)):
        for fin in range(debut + 2, len(paragraphes) + 1):
            if _dans_l_ordre(morceaux, "".join(paragraphes[debut:fin])):
                return True
    return False


# 3. Chaque citation, vérifiée dans le passage dont elle donne le numéro
def verifier_citations(citations: list[Citation], passages: list[dict]) -> list[CitationVerifiee]:
    return [
        CitationVerifiee(
            c.numero,
            c.texte_cite,
            figure_dans(
                c.texte_cite,
                passages[c.numero - 1]["texte"] if 1 <= c.numero <= len(passages) else "",
            ),
        )
        for c in citations
    ]
