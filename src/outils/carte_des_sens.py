# Carte des sens : les questions de la FAQ, projetées en deux dimensions pour voir les sujets proches se regrouper.
# Lancement : python -m src.outils.carte_des_sens (écrit carte-des-sens.svg à la racine du projet)
import math
import re
from pathlib import Path

from src.embeddings.fournisseurs import vectoriser

# 1. Les questions de la FAQ, et un thème pour chacune, qui donnera la couleur du point
faq = Path("corpus/faq/faq-rh.md").read_text(encoding="utf-8")
questions = [bloc.split("\n")[0].strip() for bloc in faq.split("\n## ")[1:]]
THEMES = [
    ("Télétravail", r"télétravail|domicile|jours fixes", "#2563eb"),
    ("Congés et absences", r"congé|RTT|absence|malade|mariage|PACS|naissance|déménagement", "#16a34a"),
    ("Frais et transport", r"frais|repas|hôtel|trajets|transport|vélo|titres-restaurant", "#d97706"),
    ("Paie et mutuelle", r"paie|mutuelle|conjoint|dispensé", "#9333ea"),
    ("Autres", r".", "#64748b"),
]


def theme_de(question: str) -> tuple[str, str, str]:
    return next(theme for theme in THEMES if re.search(theme[1], question, re.IGNORECASE))


# 2. Un vecteur par question, calculé par le fournisseur d'embeddings choisi dans .env
vecteurs = vectoriser(questions, "requete")

# 3. Analyse en composantes principales (ACP) : on cherche les deux directions dans lesquelles
# les points s'étalent le plus, puis on projette chaque vecteur sur ces deux directions
dim = len(vecteurs[0])


def produit(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


moyenne = [sum(v[j] for v in vecteurs) / len(vecteurs) for j in range(dim)]
centres = [[x - moyenne[j] for j, x in enumerate(v)] for v in vecteurs]


def direction_principale(points: list[list[float]]) -> list[float]:
    direction = [math.sin(j + 1) for j in range(dim)]  # départ quelconque
    for _ in range(200):
        projections = [produit(p, direction) for p in points]
        direction = [
            sum(p[j] * projections[i] for i, p in enumerate(points))
            for j in range(dim)
        ]
        longueur = math.sqrt(produit(direction, direction))
        direction = [x / longueur for x in direction]
    return direction


axe1 = direction_principale(centres)
axe2 = direction_principale(
    [[x - produit(p, axe1) * axe1[j] for j, x in enumerate(p)] for p in centres]
)
points = [(produit(p, axe1), produit(p, axe2)) for p in centres]

# 4. Dessin en SVG : un point par question, coloré selon son thème
L, H, marge = 1200, 760, 40


def echelle(valeurs: list[float], debut: float, fin: float):
    bas, haut = min(valeurs), max(valeurs)
    return lambda v: debut + ((v - bas) / (haut - bas)) * (fin - debut)


ex = echelle([p[0] for p in points], marge, L - 290)  # place à droite pour les libellés
ey = echelle([p[1] for p in points], marge, H - marge)
occupes: list[tuple[float, float]] = []  # libellés déjà placés, pour décaler ceux qui se chevauchent


def libre(x: float, y: float) -> bool:
    return not any(abs(ox - x) < 250 and abs(oy - y) < 15 for ox, oy in occupes)


def placer(x: float, y: float) -> float:
    decalage = 0.0  # on essaie juste au-dessus, puis juste en dessous, puis un peu plus loin
    while not libre(x, y + decalage):
        decalage = -decalage if decalage > 0 else 15 - decalage
    occupes.append((x, y + decalage))
    return y + decalage


def echapper(texte: str) -> str:
    return texte.replace("&", "&amp;").replace("<", "&lt;")


elements = []
for i, (x, y) in enumerate(points):
    _, _, couleur = theme_de(questions[i])
    libelle = questions[i][:36] + "…" if len(questions[i]) > 38 else questions[i]
    y_libelle = placer(ex(x), ey(y))
    trait = (
        ""
        if y_libelle == ey(y)
        else (  # libellé décalé : un trait le relie à son point
            f'<line x1="{ex(x):.1f}" y1="{ey(y):.1f}" x2="{ex(x) + 9:.1f}" y2="{y_libelle:.1f}" stroke="#94a3b8"/>'
        )
    )
    elements.append(
        trait
        + f'<circle cx="{ex(x):.1f}" cy="{ey(y):.1f}" r="7" fill="{couleur}"/>'
        + f'<text x="{ex(x) + 10:.1f}" y="{y_libelle + 4:.1f}" font-size="13" fill="#334155">{echapper(libelle)}</text>'
    )
legende = [
    f'<circle cx="{30 + i * 190}" cy="{H + 20}" r="7" fill="{couleur}"/>'
    + f'<text x="{42 + i * 190}" y="{H + 25}" font-size="15" fill="#0f172a">{nom}</text>'
    for i, (nom, _, couleur) in enumerate(THEMES)
]
svg = (
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{L}" height="{H + 45}" font-family="Segoe UI, Arial, sans-serif">'
    + f'<rect width="100%" height="100%" fill="#ffffff"/>{"".join(elements)}{"".join(legende)}</svg>'
)
Path("carte-des-sens.svg").write_text(svg, encoding="utf-8")
print(f"{len(questions)} questions projetées : carte-des-sens.svg")
