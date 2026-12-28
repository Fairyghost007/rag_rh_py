# Extraction du texte d'un PDF. Son texte est fait de morceaux posés à une position, avec une taille de police ;
# sa structure (titres, paragraphes, tableaux) n'y est pas toujours décrite. On la reconstruit à partir des positions.
# Adaptation : pdfplumber remplace unpdf (JS) ; les coordonnées sont ramenées à une origine en bas à gauche,
# comme dans le cours, pour garder les mêmes règles de reconstruction.
from dataclasses import dataclass
import math
import re

import pdfplumber


@dataclass
class Morceau:
    x: float  # abscisse du début, en points
    fin: float  # abscisse de la fin, en points
    texte: str


@dataclass
class Ligne:
    y: float
    taille: float
    morceaux: list[Morceau]


Page = list[Ligne]

# Deux morceaux d'une même ligne séparés par moins de 8 points forment un seul groupe de mots
ECART_MAX = 8


def _arrondi_dixieme(valeur: float) -> float:
    return math.floor(valeur * 10 + 0.5) / 10


def lire_pdf(chemin: str) -> list[Page]:
    pages: list[Page] = []
    with pdfplumber.open(chemin) as pdf:
        for page in pdf.pages:
            mots = page.extract_words(extra_attrs=["size"])
            lignes: list[Ligne] = []
            # Du haut vers le bas de la page : l'ordonnée y part du bas, donc on trie par y décroissant
            tries = [m for m in mots if m["text"].strip()]
            tries.sort(key=lambda m: page.height - m["bottom"], reverse=True)
            for m in tries:
                x, fin = float(m["x0"]), float(m["x1"])
                y = page.height - float(m["bottom"])
                morceau = Morceau(x, fin, m["text"])
                taille = _arrondi_dixieme(float(m["size"]))
                derniere = lignes[-1] if lignes else None
                if derniere and abs(derniere.y - y) < 2:
                    derniere.morceaux.append(morceau)  # même ligne, à 2 points près
                    derniere.taille = max(derniere.taille, taille)
                else:
                    lignes.append(Ligne(y, taille, [morceau]))
            pages.append([Ligne(l.y, l.taille, regrouper(l.morceaux)) for l in lignes])
    return pages


# Les morceaux d'une ligne, de gauche à droite ; ceux qui se touchent presque sont recollés
def regrouper(morceaux: list[Morceau]) -> list[Morceau]:
    groupes: list[Morceau] = []
    for m in sorted(morceaux, key=lambda m: m.x):
        precedent = groupes[-1] if groupes else None
        ecart = m.x - precedent.fin if precedent else math.inf
        if precedent and ecart < ECART_MAX:
            precedent.texte += (" " if ecart > 1 else "") + m.texte
            precedent.fin = m.fin
        else:
            groupes.append(Morceau(m.x, m.fin, m.texte))
    return groupes


# Un PDF scanné ne contient que des images : presque aucun texte à extraire
def est_scanne(pages: list[Page]) -> bool:
    caracteres = sum(len(m.texte) for page in pages for ligne in page for m in ligne.morceaux)
    return caracteres < 100 * len(pages)


def texte_de(ligne: Ligne) -> str:
    return " ".join(m.texte for m in ligne.morceaux)


# Recolle deux lignes. Un trait d'union en fin de ligne se recolle sans espace : « POL-TP- » puis « 01 »
def recoller(debut: str, suite: str) -> str:
    return debut + suite if debut.endswith("-") else f"{debut} {suite}"


# En-têtes et pieds de page : le texte répété sur chaque page

# Les nombres sont remplacés : « Page 2 / 5 » et « Page 3 / 5 » ont la même signature
def _signature(ligne: Ligne) -> str:
    return re.sub(r"[0-9]+", "#", texte_de(ligne))


# Seules les deux premières et les deux dernières lignes d'une page peuvent être un en-tête ou un pied de page
def _bords(page: Page) -> list[Ligne]:
    return [*page[:2], *page[-2:]]


# Retire les lignes de bord qui reviennent sur au moins la moitié des pages (et au moins deux)
def retirer_repetitions(pages: list[Page]) -> list[Page]:
    frequences: dict[str, int] = {}
    for page in pages:
        for signature in {_signature(ligne) for ligne in _bords(page)}:
            frequences[signature] = frequences.get(signature, 0) + 1
    seuil = max(2, len(pages) / 2)
    repetees = {signature for signature, nombre in frequences.items() if nombre >= seuil}
    resultat: list[Page] = []
    for page in pages:
        bords = {id(ligne) for ligne in _bords(page)}
        resultat.append(
            [ligne for ligne in page if not (id(ligne) in bords and _signature(ligne) in repetees)]
        )
    return resultat


# Tableaux : des lignes dont les groupes de mots commencent aux mêmes abscisses, celles des colonnes

# Une cellule commence à l'abscisse de sa colonne, à 3 points près
def _colonne_de(x: float, colonnes: list[float]) -> int:
    return next((i for i, c in enumerate(colonnes) if abs(c - x) < 3), -1)


# Si un tableau commence à la ligne « debut » : son Markdown, et l'indice de la ligne qui le suit.
# L'en-tête donne les colonnes ; les lignes suivantes en font partie tant que leurs groupes de mots
# commencent tous sur une colonne, avec la même taille de police
def lire_tableau(lignes: list[Ligne], debut: int) -> tuple[str, int] | None:
    entete = lignes[debut]
    colonnes = [m.x for m in entete.morceaux]
    if len(colonnes) < 2:
        return None

    def aligne(ligne: Ligne) -> bool:
        return ligne.taille == entete.taille and all(_colonne_de(m.x, colonnes) >= 0 for m in ligne.morceaux)

    rangees: list[list[str]] = []
    fin = debut
    while fin < len(lignes) and aligne(lignes[fin]):
        ligne = lignes[fin]
        # Un écart vertical plus grand qu'entre deux lignes d'un paragraphe : nouvelle rangée.
        # Sinon, la ligne continue les cellules de la rangée précédente (texte sur plusieurs lignes)
        if fin == debut or lignes[fin - 1].y - ligne.y >= 1.6 * ligne.taille:
            rangees.append([""] * len(colonnes))
        rangee = rangees[-1]
        for m in ligne.morceaux:
            c = _colonne_de(m.x, colonnes)
            rangee[c] = recoller(rangee[c], m.texte) if rangee[c] else m.texte
        fin += 1
    # Un vrai tableau a, sous son en-tête, une rangée d'au moins deux cellules remplies
    if len(rangees) < 2 or sum(1 for cellule in rangees[1] if cellule) < 2:
        return None
    en_markdown = lambda cellules: "| " + " | ".join(cellules) + " |"  # noqa: E731
    titres, *corps = rangees
    markdown = "\n".join([en_markdown(titres), en_markdown(["---"] * len(titres)), *map(en_markdown, corps)])
    return markdown, fin


# La taille du texte courant : celle qui porte le plus de caractères
def _taille_du_corps(lignes: list[Ligne]) -> float:
    caracteres: dict[float, int] = {}
    for ligne in lignes:
        caracteres[ligne.taille] = caracteres.get(ligne.taille, 0) + len(texte_de(ligne))
    return max(caracteres.items(), key=lambda element: element[1])[0]


# Deux lignes font partie du même bloc si elles ont la même taille et se suivent de près :
# moins de 1,6 fois la taille de la police entre elles (entre deux paragraphes, l'écart est plus grand).
# D'une page à l'autre, l'écart ne veut plus rien dire : le bloc continue si sa phrase n'est pas finie
def _suite(precedente: Ligne | None, ligne: Ligne, nouvelle_page: bool) -> bool:
    if precedente is None or precedente.taille != ligne.taille:
        return False
    if nouvelle_page:
        # ponctuation finale, éventuellement suivie d'espaces, de ) ou de »
        return re.search(r"[.:;!?][\s)»]*$", texte_de(precedente)) is None
    return precedente.y - ligne.y < 1.6 * ligne.taille


# Les lignes deviennent du Markdown : titres repérés à leur taille, paragraphes recollés, listes à puces
def vers_markdown(pages: list[Page]) -> str:
    lignes = [ligne for page in pages for ligne in page]
    corps = _taille_du_corps(lignes)
    # bord gauche du texte
    marge = min(ligne.morceaux[0].x for ligne in lignes if ligne.taille == corps)
    # Les tailles plus grandes que le corps, de la plus grande à la plus petite : #, ##, ###
    titres = sorted({ligne.taille for ligne in lignes if ligne.taille > corps}, reverse=True)

    blocs: list[str] = []
    precedente: Ligne | None = None
    for page in pages:
        i = 0
        while i < len(page):
            tableau = lire_tableau(page, i)
            if tableau:
                markdown, fin = tableau
                entete, _, *rangees = markdown.split("\n")
                # Un tableau coupé par un saut de page : son en-tête est répété en haut de la page suivante
                if i == 0 and blocs and blocs[-1].startswith(f"{entete}\n"):
                    blocs.append("\n".join([blocs.pop(), *rangees]))
                else:
                    blocs.append(markdown)
                i = fin  # on reprend à la ligne qui suit le tableau
                precedente = None
                continue
            ligne = page[i]
            texte = texte_de(ligne)
            niveau = titres.index(ligne.taille) + 1 if ligne.taille in titres else 0
            if _suite(precedente, ligne, i == 0):
                blocs.append(recoller(blocs.pop(), texte))
            elif niveau > 0:
                blocs.append(f"{'#' * min(niveau, 4)} {texte}")
            elif ligne.morceaux[0].x > marge + 10 and not re.match(r"^\d+\.", texte):
                blocs.append(f"- {texte}")  # en retrait, sans numéro : un élément de liste dont la puce a disparu
            else:
                blocs.append(texte)
            precedente = ligne
            i += 1
    # les éléments d'une liste se suivent sans ligne vide
    return "\n\n".join(blocs).replace("\n\n- ", "\n- ")


def pdf_vers_markdown(chemin: str) -> str:
    pages = lire_pdf(chemin)
    if est_scanne(pages):
        raise ValueError(f"{chemin} : PDF scanné, sans texte à extraire (il faut un OCR)")
    return vers_markdown(retirer_repetitions(pages))
