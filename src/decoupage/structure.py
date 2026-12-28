# Découpage structurel : on coupe d'abord aux titres, puis entre les paragraphes. Un bloc trop grand
# est redécoupé à son tour : aux lignes, puis aux fins de phrase, et en dernier recours entre deux mots
from __future__ import annotations

from dataclasses import dataclass
import re

from src.decoupage.chunk import Chunk
from src.decoupage.mesure import Mesure
from src.ingestion.document import Document


@dataclass
class Section:
    titres: list[str]  # le chemin de titres, du plus haut au plus proche
    titre: str  # la ligne du titre, « ## Article 5. … »
    corps: str


# 1. Les sections : le texte coupé à chaque titre Markdown, chacune avec le chemin de ses titres.
# Dans un bloc de code, une ligne qui commence par « # » est un commentaire, pas un titre
def sections(markdown: str) -> list[Section]:
    liste = [Section([], "", "")]
    chemin: list[str] = []
    dans_code = False
    for ligne in markdown.split("\n"):
        if ligne.startswith("```"):
            dans_code = not dans_code
        titre = None if dans_code else re.match(r"^(#{1,6}) (.+)", ligne)
        if titre:
            niveau = len(titre.group(1))
            chemin[niveau - 1 :] = [titre.group(2)]  # remplace le titre de son niveau et ceux en dessous
            liste.append(Section(list(chemin), ligne, ""))
        else:
            liste[-1].corps += f"{ligne}\n"
    return [section for section in liste if section.corps.strip() != ""]  # un titre suivi d'un sous-titre n'a pas de texte à lui


# 2. Les blocs d'une section : paragraphes, listes, tableaux, séparés par une ligne vide.
# Un bloc de code (entre deux lignes ```) reste entier, même s'il contient des lignes vides
def blocs(corps: str) -> list[str]:
    liste: list[str] = []
    lignes: list[str] = []
    dans_code = False
    for ligne in corps.split("\n"):
        if ligne.startswith("```"):
            dans_code = not dans_code
        if ligne.strip() == "" and not dans_code:
            if lignes:
                liste.append("\n".join(lignes))
            lignes = []
        else:
            lignes.append(ligne)
    if lignes:
        liste.append("\n".join(lignes))
    return liste


# 3. Regrouper des morceaux qui se suivent, tant que leur réunion ne dépasse pas la taille
def regrouper(morceaux: list[str], taille: int, mesure: Mesure, joint: str = "\n\n") -> list[str]:
    groupes: list[str] = []
    for morceau in morceaux:
        avec = groupes[-1] + joint + morceau if groupes else ""
        if avec and mesure(avec) <= taille:
            groupes[-1] = avec
        else:
            groupes.append(morceau)
    return groupes


# 4. Redécouper un bloc trop grand, avec des séparateurs de plus en plus fins.
# Chaque morceau garde son séparateur : mis bout à bout, les morceaux redonnent le bloc
SEPARATEURS = [r"(?<=\n)", r"(?<=[.!?] )", r"(?<= )"]  # la ligne, la fin de phrase, l'espace entre deux mots


def redecouper(bloc: str, taille: int, mesure: Mesure, niveau: int = 0) -> list[str]:
    if mesure(bloc) <= taille or niveau == len(SEPARATEURS):
        return [bloc]
    repete = a_repeter(bloc) if niveau == 0 else None
    if repete:
        return decouper_en_repetant(repete, bloc[len(repete) + 1 :].split("\n"), taille, mesure)
    morceaux = [
        sous_morceau
        for morceau in re.split(SEPARATEURS[niveau], bloc)
        for sous_morceau in redecouper(morceau, taille, mesure, niveau + 1)
    ]
    return regrouper(morceaux, taille, mesure, "")


# 5. Une phrase qui annonce une liste ou un tableau (elle finit par « : ») reste collée au bloc qui la suit
def coller_introductions(liste: list[str]) -> list[str]:
    resultat: list[str] = []
    for bloc in liste:
        if resultat and resultat[-1].endswith(":"):
            resultat[-1] += f"\n{bloc}"
        else:
            resultat.append(bloc)
    return resultat


# 6. Ce qu'il faut répéter quand on coupe un bloc : la phrase d'introduction s'il y en a une (elle finit par « : »),
# puis la ligne des titres de colonnes d'un tableau et sa ligne de tirets
def a_repeter(bloc: str) -> str | None:
    lignes = bloc.split("\n")
    debut = 1 if lignes[0].endswith(":") else 0  # la ligne où commence le tableau ou la liste
    if (
        debut + 1 < len(lignes)
        and lignes[debut].startswith("|")
        and lignes[debut + 1].startswith("| ---")
    ):
        return "\n".join(lignes[: debut + 2])
    if debut == 1 and debut < len(lignes) and re.match(r"^(- |\d+\. )", lignes[debut]):
        return lignes[0]  # une liste à tirets ou numérotée
    return None


# Couper entre deux rangées (ou deux éléments de liste), en répétant ce qui doit l'être en haut de chaque morceau :
# une rangée n'est jamais séparée de la ligne des titres de ses colonnes
def decouper_en_repetant(repete: str, lignes: list[str], taille: int, mesure: Mesure) -> list[str]:
    morceaux: list[str] = []
    for ligne in lignes:
        avec = f"{morceaux[-1]}\n{ligne}" if morceaux else ""
        if avec and mesure(avec) <= taille:
            morceaux[-1] = avec
        else:
            morceaux.append(f"{repete}\n{ligne}")
    return morceaux


# Découper un document : chaque section en chunks d'au plus `taille`, sans jamais mélanger deux sections
def decouper_document(document: Document, taille: int, mesure: Mesure) -> list[Chunk]:
    chunks: list[Chunk] = []
    for section in sections(document.texte):
        # Le titre de la section ouvre chacun de ses chunks : une réponse de la FAQ garde sa question, un alinéa son article
        titre = f"{section.titre}\n\n" if section.titre else ""
        place = taille - mesure(titre)  # ce qui reste pour le texte
        morceaux = [
            morceau
            for bloc in coller_introductions(blocs(section.corps))
            for morceau in redecouper(bloc, place, mesure)
        ]
        for morceau in regrouper(morceaux, place, mesure):
            texte = titre + morceau.strip()
            chunks.append(
                Chunk(
                    id=f"{document.id}#{len(chunks) + 1}",
                    document=document.id,
                    titres=section.titres if section.titres else [document.titre],
                    texte=texte,
                    taille=mesure(texte),
                )
            )
    return chunks
