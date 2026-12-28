# Petits chunks pour chercher, grand contexte pour répondre : on vectorise des morceaux courts, précis,
# mais on rend au LLM un passage plus large, qui contient de quoi répondre
from __future__ import annotations

from dataclasses import dataclass
import re

from src.decoupage.mesure import Mesure
from src.decoupage.structure import blocs, coller_introductions, redecouper, regrouper, sections
from src.ingestion.document import Document


# Un morceau qu'on cherche, avec le passage qu'on rendra au LLM s'il est retrouvé
@dataclass
class Recherchable:
    id: str
    document: str
    titres: list[str]
    texte: str
    taille: int
    rendu: str
    contexte: str | None = None


# 1. Parent-enfant : le parent est une section entière. On ne le vectorise pas : il peut dépasser la limite du modèle.
# Ses enfants sont de petits morceaux de la section, vectorisés, qui rendent tous le texte du parent
def parents_et_enfants(document: Document, taille_enfant: int, mesure: Mesure) -> list[Recherchable]:
    enfants: list[Recherchable] = []
    for p, section in enumerate(sections(document.texte), start=1):
        titres = section.titres if section.titres else [document.titre]
        parent = "\n\n".join(partie for partie in (section.titre, section.corps.strip()) if partie)
        morceaux = [
            morceau
            for bloc in coller_introductions(blocs(section.corps))
            for morceau in redecouper(bloc, taille_enfant, mesure)
        ]
        for e, morceau in enumerate(regrouper(morceaux, taille_enfant, mesure), start=1):
            texte = morceau.strip()
            enfants.append(
                Recherchable(
                    id=f"{document.id}#{p}.{e}",
                    document=document.id,
                    titres=titres,
                    texte=texte,
                    taille=mesure(texte),
                    rendu=parent,
                )
            )
    return enfants


# 2. Fenêtre de phrases : chaque phrase est vectorisée seule, et rend la phrase entourée de ses voisines.
# Intl.Segmenter (Node) n'a pas d'équivalent dans la bibliothèque standard de Python : on coupe aux sauts de ligne
# et aux fins de phrase, en ignorant les abréviations courantes. Chaque phrase garde les blancs qui la suivent.
_ABREVIATIONS = {
    "m", "mme", "mlle", "mm", "mes", "dr", "pr", "me", "st", "ste",
    "av", "bd", "rue", "art", "al", "p", "pp", "n", "no", "cf", "ex",
    "env", "janv", "févr", "avr", "juin", "juil", "août", "sept", "oct",
    "nov", "déc", "tél", "réf", "min", "max",
}
_FIN_DE_PHRASE = re.compile(r'[.!?…]+["»”’)\]]*(?=\s|$)')


def _est_abreviation(texte: str, position: int) -> bool:
    avant = texte[:position].rstrip()
    dernier = re.search(r"(\S+)$", avant)
    if not dernier:
        return False
    mot = dernier.group(1).lower().rstrip(".")
    return mot in _ABREVIATIONS


def _phrases_d_une_ligne(ligne: str) -> list[str]:
    resultat: list[str] = []
    debut = 0
    for match in _FIN_DE_PHRASE.finditer(ligne):
        if match.group(0)[0] != "…" and _est_abreviation(ligne, match.start()):
            continue
        fin = match.end()
        while fin < len(ligne) and ligne[fin].isspace():
            fin += 1
        segment = ligne[debut:fin]
        if segment.strip():
            resultat.append(segment)
        debut = fin
    reste = ligne[debut:]
    if reste.strip():
        resultat.append(reste)
    return resultat


def phrases(texte: str) -> list[str]:
    return [
        phrase
        for ligne in re.findall(r"[^\n]*\n|[^\n]+", texte)
        for phrase in _phrases_d_une_ligne(ligne)
    ]


def phrases_et_fenetres(document: Document, rayon: int, mesure: Mesure) -> list[Recherchable]:
    resultat: list[Recherchable] = []
    for p, section in enumerate(sections(document.texte), start=1):
        titres = section.titres if section.titres else [document.titre]
        liste = phrases(section.corps)  # une fenêtre ne déborde jamais sur la section voisine
        for i, phrase in enumerate(liste):
            texte = phrase.strip()
            fenetre = "".join(liste[max(0, i - rayon) : i + rayon + 1]).strip()
            resultat.append(
                Recherchable(
                    id=f"{document.id}#{p}.{i + 1}",
                    document=document.id,
                    titres=titres,
                    texte=texte,
                    taille=mesure(texte),
                    rendu=fenetre,
                )
            )
    return resultat
