# La recherche hybride : la recherche vectorielle et la recherche plein texte, lancées chacune avec ses candidats, puis
# fusionnées par leurs rangs (fusion.py). Le score de chaque passage reste sa similarité cosinus avec la question
from src.recherche.fusion import fusionner
from src.recherche.plein_texte import chercher_plein_texte
from src.recherche.vectorielle import Filtres, chercher, similarites
from src.stockage.base import Base


def chercher_hybride(
    base: Base,
    mots_cles: str,
    vecteur: list[float],
    k: int,
    filtres: Filtres | None = None,
    *,
    candidats: int = 50,
    poids: tuple[float, float] = (1, 1),
) -> list[dict]:
    filtres = filtres or Filtres()
    vectoriels = chercher(base, vecteur, candidats, filtres)
    lexicaux = chercher_plein_texte(base, mots_cles, candidats, filtres)
    ordre = fusionner(
        [[r["id"] for r in vectoriels], [r["id"] for r in lexicaux]], list(poids)
    )[:k]
    # Un passage trouvé par le seul plein texte n'a pas encore de similarité cosinus : on la demande à la base
    par_id = {r["id"]: r for r in vectoriels}
    manquants = [id_ for id_ in ordre if id_ not in par_id]
    for r in similarites(base, vecteur, manquants):
        par_id[r["id"]] = r
    return [par_id[id_] for id_ in ordre]
