# Les options de recherche des outils d'évaluation : elles changent les réglages de Rhéa le temps d'une exécution,
# pour en comparer d'autres sans toucher au code. Une option booléenne s'active par son nom et se désactive par --no-
import argparse

from src.recherche.reglages import CANDIDATS_LLM, MODES, RECLASSEURS, TRANSFORMATIONS, reglages_par_defaut


def options_recherche(parser):
    parser.add_argument("--mode", choices=MODES)
    parser.add_argument("--poids", help="en hybride : « 1,0.5 »")
    parser.add_argument("--candidats", type=int)
    parser.add_argument("--vocabulaire", action=argparse.BooleanOptionalAction)
    parser.add_argument("--reclassement", action=argparse.BooleanOptionalAction)
    parser.add_argument("--reclasseur", choices=RECLASSEURS)
    parser.add_argument("--transformation", choices=TRANSFORMATIONS)
    parser.add_argument("--filtres-extraits", dest="filtresExtraits", action=argparse.BooleanOptionalAction)
    parser.add_argument("--condensation", action=argparse.BooleanOptionalAction)
    parser.add_argument("--diversite", type=float)
    return parser


def lire_reglages(args) -> dict:
    r = reglages_par_defaut()
    if getattr(args, "mode", None) is not None:
        r["mode"] = args.mode
    if getattr(args, "poids", None) is not None:
        try:
            poids = [float(p) for p in args.poids.split(",")]
        except ValueError:
            raise ValueError("--poids attend deux nombres positifs, par exemple --poids 1,0.5") from None
        if len(poids) != 2 or any(p < 0 for p in poids) or sum(poids) == 0:
            raise ValueError("--poids attend deux nombres positifs, pas tous deux nuls")
        r["poids"] = poids
    if getattr(args, "candidats", None) is not None:
        if args.candidats < 1:
            raise ValueError("--candidats attend un nombre entier positif")
        r["candidats"] = args.candidats
    for cle in ("vocabulaire", "reclassement", "reclasseur", "transformation", "filtresExtraits", "condensation"):
        if getattr(args, cle, None) is not None:
            r[cle] = getattr(args, cle)
    if getattr(args, "diversite", None) is not None:
        if not (0 <= args.diversite <= 1):
            raise ValueError("--diversite attend un nombre entre 0 et 1")
        r["diversite"] = args.diversite
    if r["reclassement"] and r["diversite"] is not None:
        raise ValueError("--reclassement et --diversite ne se combinent pas : choisissez l'un ou l'autre")
    if r["reclassement"] and r["candidats"] > CANDIDATS_LLM:
        raise ValueError(f"Le LLM reclasse {CANDIDATS_LLM} candidats au plus : ajoutez --candidats {CANDIDATS_LLM}")
    return r


def decrire(r: dict) -> str:
    return ", ".join(
        p for p in [
            f"hybride {'/'.join(map(str, r['poids']))}" if r["mode"] == "hybride" else r["mode"],
            "vocabulaire" if r["vocabulaire"] and r["mode"] != "vectorielle" else None,
            f"reclassement {r['reclasseur']} sur {r['candidats']}" if r["reclassement"] else None,
            r["transformation"],
            "filtres extraits" if r["filtresExtraits"] else None,
            "condensation" if r["condensation"] else None,
            f"MMR {r['diversite']}" if r["diversite"] is not None else None,
        ] if p
    )
