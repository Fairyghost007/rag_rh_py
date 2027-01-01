# Les passages qui serviront à répondre, parmi les textes en vigueur ce jour-là et ouverts à tous les salariés.
# Les étapes s'ajoutent les unes aux autres, chacune mesurée sur le jeu d'évaluation avant d'entrer dans les réglages
from datetime import date

from src.embeddings.fournisseurs import nom_du_modele, vectoriser
from src.llm import Llm, creer_llm
from src.recherche.diversite import mmr
from src.recherche.filtres_extraits import a_des_indices, extraire_filtres
from src.recherche.fusion import fusionner
from src.recherche.hybride import chercher_hybride
from src.recherche.plein_texte import chercher_plein_texte
from src.recherche.reglages import reglages_par_defaut
from src.recherche.rerank import par_le_llm, reclasser
from src.recherche.transformations import transformer
from src.recherche.droits import NIVEAUX, base_pour
from src.recherche.vectorielle import Filtres, chercher, similarites, vecteurs
from src.recherche.vocabulaire import enrichir
from src.stockage.base import Base
from src.stockage.schema import lire_indexation


def aujourdhui() -> str:
    return date.today().isoformat()


class Outils:
    def __init__(self, llm: Llm | None = None):
        self.llm = llm


_outils_par_defaut: Outils | None = None


def outils_par_defaut() -> Outils:
    global _outils_par_defaut
    if _outils_par_defaut is None:
        _outils_par_defaut = Outils(creer_llm())
    return _outils_par_defaut


def _llm(outils: Outils) -> Llm:
    if outils.llm is None:
        raise ValueError("Ces réglages demandent un LLM : passez-le dans les outils")
    return outils.llm


def _chercher_une_fois(base: Base, requete: str, k: int, filtres: Filtres, reglages: dict) -> list[dict]:
    mots_cles = enrichir(requete) if reglages["vocabulaire"] else requete
    if reglages["mode"] == "plein-texte":
        return chercher_plein_texte(base, mots_cles, k, filtres)
    (vecteur,) = vectoriser([requete], "requete")
    if reglages["mode"] == "hybride":
        return chercher_hybride(
            base, mots_cles, vecteur, k, filtres,
            candidats=reglages["candidats"], poids=tuple(reglages["poids"]),
        )
    return chercher(base, vecteur, k, filtres)


def _avec_similarites(base: Base, question: str, resultats: list[dict]) -> list[dict]:
    (vecteur,) = vectoriser([question], "requete")
    scores = {r["id"]: r["score"] for r in similarites(base, vecteur, [r["id"] for r in resultats])}
    return [{**r, "score": scores.get(r["id"], r["score"])} for r in resultats]


# k : passages à rendre ; profondeur : pour les traces, combien de candidats rendre au-delà de k
def trouver_passages(
    base: Base,
    question: str,
    k: int,
    profil: str,
    jour: str | None = None,
    reglages: dict | None = None,
    outils: Outils | None = None,
    profondeur: int | None = None,
) -> list[dict]:
    reglages = reglages or reglages_par_defaut()
    base = base_pour(base, profil)
    outils = outils or outils_par_defaut()
    profondeur = profondeur if profondeur is not None else k
    jour = jour or aujourdhui()
    if reglages["reclassement"] and reglages["diversite"] is not None:
        raise ValueError("Reclassement et diversité ne se combinent pas : choisissez l'un ou l'autre")
    indexation = lire_indexation(base)
    if indexation and indexation.modele != nom_du_modele():
        raise ValueError(
            f"La base a été indexée avec {indexation.modele}, le projet est réglé sur {nom_du_modele()} : "
            "relancez python -m src.outils.indexer --reconstruire"
        )
    # 1. Les filtres : acces (Rhéa ne lit ni les documents réservés aux managers ni les tickets) ; la date du jour,
    # sauf si la question en précise une autre
    filtres = Filtres(en_vigueur_le=jour, acces=list(NIVEAUX[profil]))
    extraits = (
        extraire_filtres(question, jour, _llm(outils))
        if reglages["filtresExtraits"] and a_des_indices(question)
        else {}
    )
    # 2. Les requêtes : la question, ou ce que le LLM en a fait
    requetes = (
        transformer(question, reglages["transformation"], _llm(outils))
        if reglages["transformation"]
        else [question]
    )
    if reglages["transformation"] in ("multiplier", "decomposer"):
        requetes = list(dict.fromkeys([question, *requetes]))
    # 3. Une recherche par requête, avec assez de candidats pour les étapes qui choisissent ensuite
    choix = len(requetes) > 1 or reglages["reclassement"] or reglages["diversite"] is not None
    n = max(k, reglages["candidats"]) if choix else max(k, profondeur)

    def chercher_tout(f: dict) -> list[list[dict]]:
        # extraire_filtres rend les clés du JSON du LLM (enVigueurLe), Filtres attend le nom Python (en_vigueur_le)
        fusion = {**filtres.__dict__, **{("en_vigueur_le" if k == "enVigueurLe" else k): v for k, v in f.items()}}
        return [_chercher_une_fois(base, q, n, Filtres(**fusion), reglages) for q in requetes]

    listes = chercher_tout(extraits)
    # Un filtre extrait à tort peut écarter tous les passages : on cherche sans les filtres extraits
    if extraits and all(not l for l in listes):
        listes = chercher_tout({})
    resultats = listes[0]
    if len(listes) > 1:
        par_id = {r["id"]: r for liste in listes for r in liste}
        resultats = [par_id[id_] for id_ in fusionner([liste for liste in listes])[:n] if id_ in par_id]
    # 4. Le score de chaque passage doit être sa similarité cosinus avec la question (seuil d'abstention)
    if reglages["mode"] == "plein-texte" or reglages["transformation"]:
        resultats = _avec_similarites(base, question, resultats)
    # 5. Le choix des k passages parmi les candidats : reclassement par Groq, MMR, ou les premiers
    rendre = max(k, profondeur)
    if reglages["reclassement"]:
        return reclasser(question, resultats, par_le_llm(_llm(outils)), rendre)
    if reglages["diversite"] is not None:
        v = vecteurs(base, [r["id"] for r in resultats])
        return mmr([{**r, "vecteur": v[r["id"]]} for r in resultats if r["id"] in v], rendre, reglages["diversite"])
    return resultats[:rendre]
