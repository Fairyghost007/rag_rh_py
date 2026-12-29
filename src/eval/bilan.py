# Le bilan d'une évaluation : toutes les mesures, de la recherche à l'abstention, calculées à partir des fichiers d'une
# exécution (réponses, verdicts du juge, citations), sans rappeler ni la base ni le LLM. Gardé en JSON, il sert
# de ligne de base : la référence à laquelle on compare chaque changement de Rhéa
import json

from pydantic import BaseModel, ConfigDict, ValidationError

from src.eval.abstention import tableau_abstention
from src.eval.recuperation import mesurer_recuperation, moyennes
from src.eval.reponses import empreinte
from src.eval.statistiques import mc_nemar


def faire_le_bilan(jeu: list[dict], enregistrement: dict, jugements: dict, citations: dict) -> dict:
    par_id = {q["id"]: q for q in jeu}
    # Un verdict ne vaut que pour le texte qu'il a jugé ; un résultat de citations aussi
    verdicts = {
        (j["id"], j["critere"], j["empreinte"]): j["verdict"]
        for j in jugements["jugements"]
    }
    resultats_citations = {
        (c["id"], c["empreinte"]): c for c in citations["resultats"]
    }

    questions = []
    for r in enregistrement["reponses"]:
        q = par_id.get(r["id"])
        if q is None:
            raise ValueError(f"{r['id']} n'est plus dans le jeu d'évaluation : relancez l'évaluation complète")
        repondu = r["abstention"] is None
        e = empreinte(r["texte"])
        c = resultats_citations.get((r["id"], e))
        exactitude = verdicts.get((r["id"], "exactitude", e)) if repondu else None
        questions.append(
            {
                "id": r["id"],
                "categorie": q["categorie"],
                "origine": q["origine"],
                "abstention": r["abstention"],
                "recuperation": (
                    mesurer_recuperation([t["id"] for t in r["trouves"]], q["passages"], enregistrement["k"])
                    if q["categorie"] == "couverte"
                    else None
                ),
                "fidelite": verdicts.get((r["id"], "fidelite", e)) if repondu else None,
                "pertinence": verdicts.get((r["id"], "pertinence", e)) if repondu else None,
                "exactitude": exactitude,
                "citations": (
                    {
                        "rappel": c["rappel"],
                        "precision": c["precision"],
                        "sourceAttendue": c["sourceAttendue"],
                        "nonEtablies": sum(1 for p in c["phrases"] if p["appuyee"] is False),
                    }
                    if repondu and c
                    else None
                ),
                "reussie": (repondu and exactitude is True) if q["categorie"] == "couverte" else not repondu,
            }
        )

    def compter(valeurs):
        lues = [v for v in valeurs if v is not None]
        return {"oui": sum(bool(v) for v in lues), "n": len(lues)}

    def moyenne(valeurs):
        lues = [v for v in valeurs if v is not None]
        return sum(lues) / len(lues) if lues else None

    recuperees = [q["recuperation"] for q in questions if q["recuperation"]]
    cas = [
        {"id": q["id"], "categorie": q["categorie"], "abstention": q["abstention"], "exacte": q["exactitude"]}
        for q in questions
    ]
    return {
        "configuration": {
            "date": enregistrement["date"],
            "jeu": empreinte(json.dumps(jeu, ensure_ascii=False, separators=(",", ":"))),
            "llm": enregistrement["llm"],
            "embeddings": enregistrement["embeddings"],
            "prompt": enregistrement["prompt"],
            "k": enregistrement["k"],
            "budget": enregistrement["budget"],
            "juge": jugements["juge"],
            "consignes": jugements["consignes"],
        },
        "recuperation": {"n": len(recuperees), **moyennes(recuperees)},
        "generation": {
            "fidelite": compter(q["fidelite"] for q in questions),
            "pertinence": compter(q["pertinence"] for q in questions),
            "exactitude": compter(q["exactitude"] for q in questions),
        },
        "citations": {
            "rappel": moyenne(q["citations"]["rappel"] if q["citations"] else None for q in questions),
            "precision": moyenne(q["citations"]["precision"] if q["citations"] else None for q in questions),
            "sourceAttendue": compter(q["citations"]["sourceAttendue"] if q["citations"] else None for q in questions),
        },
        "abstention": tableau_abstention(cas),
        "reussite": compter(q["reussie"] for q in questions),
        "reussiteParOrigine": {
            "ecrite": compter(q["reussie"] for q in questions if q["origine"] == "ecrite"),
            "synthetique": compter(q["reussie"] for q in questions if q["origine"] == "synthetique"),
        },
        "questions": questions,
    }


# Ce que la comparaison relit d'un bilan enregistré (la ligne de base). Il est validé : un champ renommé ou un fichier
# abîmé arrête la comparaison, au lieu de la fausser sans rien dire
class Compte(BaseModel):
    oui: int
    n: int


class BilanRelu(BaseModel):
    model_config = ConfigDict(extra="allow")

    configuration: dict
    recuperation: dict
    generation: dict
    reussite: Compte
    questions: list[dict]

    def valide_strictement(self):
        # Les champs utilisés par la comparaison doivent être présents et du bon type
        if not isinstance(self.configuration.get("date"), str):
            raise ValueError("configuration.date manquante")
        for cle in ("succes", "rangReciproque", "ndcg"):
            if not isinstance(self.recuperation.get(cle), (int, float)):
                raise ValueError(f"recuperation.{cle} manquante")
        for cle in ("fidelite", "exactitude"):
            Compte.model_validate(self.generation.get(cle))
        for q in self.questions:
            if not isinstance(q.get("id"), str) or not isinstance(q.get("reussie"), bool):
                raise ValueError("question sans id ou reussie")


def lire_bilan_relu(fichier: str) -> dict:
    try:
        b = BilanRelu.model_validate(json.loads(open(fichier, encoding="utf-8").read()))
        b.valide_strictement()
        return b.model_dump()
    except Exception as erreur:
        raise ValueError(f"{fichier} invalide :\n{erreur}") from None


# Comparer deux bilans question par question : celles qui passent de ratée à réussie (gagnées) ou l'inverse
def comparer_bilans(base: dict, actuel: dict) -> dict:
    avant = {q["id"]: q["reussie"] for q in base["questions"]}
    communes = [q for q in actuel["questions"] if q["id"] in avant]
    gagnees = [q["id"] for q in communes if q["reussie"] and not avant[q["id"]]]
    perdues = [q["id"] for q in communes if not q["reussie"] and avant[q["id"]]]
    return {"gagnees": gagnees, "perdues": perdues, "p": mc_nemar(len(gagnees), len(perdues))}
