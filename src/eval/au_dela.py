# Le jeu des questions « au-delà du texte ». Une question relationnelle se répond en suivant des liens
# entre personnes (qui est le manager de qui) ; une question statistique, en calculant sur un tableau (combien, quelle
# moyenne) ; une question globale porte sur tout le corpus (quels textes ont été remplacés). Les questions locales,
# celles que la recherche de Rhéa traite déjà, servent de témoins : elles ne doivent pas régresser. Une
# question visuelle se répond par un document qui n'existe qu'en image, un scan.
# La vérification est mécanique, sans juge : la réponse doit contenir chaque mot attendu (un nom, un nombre) et aucun
# mot interdit. Un mot attendu peut avoir des variantes, séparées par | : « trois|3 ». Une question globale n'a pas de
# réponse courte à vérifier : elle n'est pas notée
import json
from pathlib import Path
import re
import unicodedata

FAMILLES = ("locale", "relationnelle", "statistique", "visuelle", "globale")

PETITS = "zero un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize dix-sept dix-huit dix-neuf".split(" ")
DIZAINES = ["", "", "vingt", "trente", "quarante", "cinquante", "soixante", "soixante", "quatre-vingt", "quatre-vingt"]


def en_lettres(n: int) -> str:
    if n < 20:
        return PETITS[n]
    if n == 80:
        return "quatre-vingts"
    dizaine = n // 10
    reste = n - (dizaine - 1) * 10 if dizaine in (7, 9) else n % 10
    if reste == 0:
        return DIZAINES[dizaine]
    et = "et-" if (reste in (1, 11) and n < 80) else ""
    return f"{DIZAINES[dizaine]}-{et}{PETITS[reste]}"


NOMBRES = {en_lettres(n): str(n) for n in range(99, 1, -1)}
# Un nombre en toutes lettres, entouré de séparateurs de mots ; du plus grand au plus petit
EN_LETTRES = re.compile(
    r"(?<![a-zà-ÿ-])(?<!cent )(?<!cents )(?<!mille )(?:"
    + "|".join(m.replace("-", "[- ]") for m in NOMBRES)
    + r")(?!-?[a-zà-ÿ]|[- ](?:cent|mille))"
)


def normaliser(texte: str) -> str:
    r = "".join(c for c in unicodedata.normalize("NFD", texte) if unicodedata.category(c) != "Mn").lower()
    r = re.sub(r"(\d),(\d)", r"\1.\2", r)
    r = " ".join(r.split())
    return EN_LETTRES.sub(lambda m: NOMBRES.get(m.group(0).replace(" ", "-"), m.group(0)), r)


def contient(reponse: str, mot: str) -> bool:
    r, m = normaliser(reponse), normaliser(mot)
    if re.fullmatch(r"\d+(\.\d+)?", m):
        return re.search(rf"(?<![\d.]){re.escape(m)}(?![\d]|\.\d)", r) is not None
    return m in r


def lire_jeu_au_dela(fichier: str = "eval/jeu-c12.json") -> list[dict]:
    jeu = json.loads(Path(fichier).read_text(encoding="utf-8"))
    ids = [q["id"] for q in jeu]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{fichier} : identifiants en doublon")
    for q in jeu:
        if not re.fullmatch(r"[LRSVG]\d+", q["id"]) or q["famille"] not in FAMILLES:
            raise ValueError(f"{fichier} : question invalide {q['id']}")
        if q["famille"] == "globale" and (q.get("attendu") or q.get("interdit")):
            raise ValueError(f"{fichier} : une question globale n'est pas notée ({q['id']})")
    return jeu


def verdict(q: dict, reponse: str) -> str:
    if not q.get("attendu") and not q.get("interdit"):
        return "non notée"
    attendus = all(any(contient(reponse, v) for v in mot.split("|")) for mot in (q.get("attendu") or []))
    interdits = any(contient(reponse, mot) for mot in (q.get("interdit") or []))
    return "réussie" if attendus and not interdits else "manquée"
