# La minimisation : n'indexer que ce qui sert à répondre. Un numéro de téléphone, une adresse électronique, un IBAN,
# un numéro de sécurité sociale ou le nom d'un collègue n'expliquent aucune règle RH : masqués avant le découpage,
# ils n'entrent dans aucun passage ni dans aucun vecteur. Ce qui reste (une maladie, une situation familiale) est gardé,
# et seul le service RH lit les tickets (droits.py). Un ticket masqué reste une donnée personnelle pour Kalyo, qui
# garde l'original et l'annuaire : c'est une pseudonymisation, pas une anonymisation.
from pathlib import Path
import re

import regex

MASQUES: list[tuple[str, regex.Pattern, str]] = [
    ("IBAN", regex.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b"), "[IBAN]"),
    ("sécurité sociale", regex.compile(r"\b[12] ?\d{2} ?(?:0[1-9]|1[0-2]) ?(?:\d{2}|2[AB]) ?\d{3} ?\d{3} ?\d{2}\b"), "[n° de sécurité sociale]"),
    # Pas le mot de passe d'une chaîne de connexion, qui serait masqué avant d'être reconnu comme un secret
    ("adresse électronique", regex.compile(r"(?<!:\/\/[^\s:/@[]*:(?!\d+[/?#])[^\s@]*)[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[adresse électronique]"),
    ("téléphone", regex.compile(r"(?:\+33 ?|\b0)\d(?:[ .]?\d{2}){4}\b"), "[téléphone]"),
]


def lire_annuaire(chemin: str = "corpus/soldes/soldes.sql") -> list[str]:
    """Les noms complets des salariés fictifs, lus dans l'annuaire ; un petit corpus sans annuaire continue."""
    try:
        sql = Path(chemin).read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    return [f"{m[1]} {m[2]}" for m in re.finditer(r"\('K\d{4}', '((?:[^']|'')+)', '((?:[^']|'')+)'", sql)]


def masquer(texte: str, noms: list[str] | None = None) -> tuple[str, dict[str, int]]:
    """Le texte masqué, et le nombre de masques posés par catégorie."""
    masques: dict[str, int] = {}
    resultat = texte
    for nom, motif, remplacement in MASQUES:
        resultat = motif.sub(lambda _m, n=nom, r=remplacement: (masques.__setitem__(n, masques.get(n, 0) + 1), r)[1], resultat)
    if noms:
        tous = re.compile(
            r"(?<![^\W\d_])(" + "|".join(re.escape(n) for n in sorted(noms, key=len, reverse=True)) + r")(?![^\W\d_])"
        )
        resultat = tous.sub(lambda _m: (masques.__setitem__("nom", masques.get("nom", 0) + 1), "[nom]")[1], resultat)
    return resultat, masques
