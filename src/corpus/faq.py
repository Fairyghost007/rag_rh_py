# Lecture de la FAQ RH : une entrée par question, avec sa réponse
from dataclasses import dataclass
from pathlib import Path


@dataclass
class EntreeFaq:
    id: str
    question: str
    reponse: str


def charger_faq(chemin: str = "corpus/faq/faq-rh.md") -> list[EntreeFaq]:
    texte = Path(chemin).read_text(encoding="utf-8")
    # Chaque entrée commence par un titre « ## ». Ce qui précède le premier (en-tête YAML, introduction) est ignoré
    entrees = []
    for i, bloc in enumerate(texte.split("\n## ")[1:], start=1):
        question, *reponse = bloc.split("\n")
        entrees.append(EntreeFaq(f"FAQ-RH#{i}", question.strip(), "\n".join(reponse).strip()))
    return entrees