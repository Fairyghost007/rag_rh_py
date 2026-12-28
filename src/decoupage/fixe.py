# Découpage à taille fixe : des fenêtres de même taille qui avancent dans le texte, en se chevauchant
import re

from src.decoupage.mesure import Mesure, en_caracteres


# Les mots du texte, chacun avec les blancs qui le précèdent : mis bout à bout, ils redonnent le texte exact
def mots(texte: str) -> list[str]:
    return re.findall(r"\s*\S+", texte)


# Chaque chunk fait au plus `taille` (mesurée en caractères ou en tokens), sans jamais couper un mot.
# Le suivant reprend la fin du précédent, sur au plus `chevauchement`
def decouper_fixe(
    texte: str, taille: int, chevauchement: int = 0, mesure: Mesure = en_caracteres
) -> list[str]:
    liste = mots(texte)
    tailles = [mesure(mot) for mot in liste]
    chunks: list[str] = []
    debut = 0
    while debut < len(liste):
        # 1. Avancer mot par mot tant que la fenêtre ne dépasse pas la taille (un mot trop long passe seul)
        fin = debut
        total = 0
        while fin < len(liste) and (fin == debut or total + tailles[fin] <= taille):
            total += tailles[fin]
            fin += 1
        chunks.append("".join(liste[debut:fin]).strip())
        if fin == len(liste):
            break
        # 2. Reculer depuis la fin, mot par mot, pour reprendre jusqu'à `chevauchement` dans le chunk suivant
        reprise = fin
        repris = 0
        while reprise > debut + 1 and repris + tailles[reprise - 1] <= chevauchement:
            reprise -= 1
            repris += tailles[reprise]
        debut = reprise
    return chunks
