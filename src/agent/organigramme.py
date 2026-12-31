# L'outil organigramme de Rhéa : qui est le manager de qui, qui travaille dans quelle équipe. Il répond aux questions
# relationnelles (« qui valide mes congés ? », « qui est le manager de mon manager ? ») que la recherche dans les
# documents ne sait pas traiter : la réponse n'est presque jamais écrite dans un passage, elle se lit en suivant des liens.
# La fiche rendue est un passage comme les autres, avec sa source au format des autres (ORGANIGRAMME-K0042#1)
from pydantic import BaseModel, Field

from src.agent.outil import ResultatOutil, definir_outil
from src.generation.prompt import baliser
from src.graphe.organigramme import chaine, equipe, nom_complet, trouver

SITES = {"lyon": "Lyon", "nantes": "Nantes"}
EQUIPE_MAX = 20


def fiche(p: dict) -> str:
    return f"{nom_complet(p)} ({p['matricule']}), {p['poste']}, service {p['service']}, site de {SITES.get(p['site'], p['site'])}"


class ParamsOrganigramme(BaseModel):
    personne: str | None = Field(
        default=None,
        description="Le nom, le prénom et le nom, ou le matricule (K0042) d'une personne de Kalyo ; null pour le salarié connecté",
    )


def consulter_organigramme(base):
    def executer(args: ParamsOrganigramme, contexte: dict) -> ResultatOutil:
        personne = args.personne
        matricule = contexte.get("matricule")
        if personne:
            trouvees = trouver(base, personne)
            if not trouvees:
                return ResultatOutil(
                    f"Personne ne s'appelle « {personne} » dans l'organigramme de Kalyo. Cet outil cherche un nom ou un matricule : "
                    "pour un rôle (une référente, un responsable), cherchez d'abord son nom dans la documentation."
                )
            if len(trouvees) > 1:
                return ResultatOutil(f"Plusieurs personnes correspondent à « {personne} » : {'; '.join(fiche(p) for p in trouvees)}. Précisez laquelle.")
            matricule = trouvees[0]["matricule"]
        if not matricule:
            return ResultatOutil("Aucun salarié n'est connecté : précisez de qui il s'agit (nom ou matricule).")
        liste = chaine(base, matricule)
        if not liste:
            return ResultatOutil(f"Aucun salarié trouvé pour le matricule {matricule}.")
        lui, *managers = liste
        directs, total = equipe(base, matricule)
        qui = personne and fiche(lui) or f"Le salarié connecté : {fiche(lui)}"
        lignes = [
            f"{qui}.",
            "- Pas de manager : cette personne fait partie de la direction." if not managers else f"- Manager : {fiche(managers[0])}.",
        ]
        if len(managers) > 1:
            lignes.append("- Au-dessus : " + ", puis ".join(fiche(p) for p in managers[1:]) + ".")
        if directs:
            liste_noms = ", ".join(f"{nom_complet(p)} ({p['poste']})" for p in directs[:EQUIPE_MAX])
            suite = f", et {len(directs) - EQUIPE_MAX} autres" if len(directs) > EQUIPE_MAX else ""
            lignes.append(f"- Équipe directe ({len(directs)} personnes) : {liste_noms}{suite}.")
            if total > len(directs):
                lignes.append(f"- En tout, {total} personnes dépendent de cette personne, directement ou non.")
        passage = {
            "id": f"ORGANIGRAMME-{lui['matricule']}#1",
            "document": f"ORGANIGRAMME-{lui['matricule']}",
            "titres": ["Organigramme de Kalyo", nom_complet(lui)],
            "texte": "\n".join(lignes),
            "score": 1,
        }
        return ResultatOutil(baliser(passage), [passage])

    return definir_outil(
        "consulter_organigramme",
        "Donne la place d'une personne dans l'organigramme de Kalyo : son poste, son manager, la chaîne de ses managers "
        "jusqu'à la direction, et son équipe (noms et effectif) si elle en a une. Sans paramètre : le salarié qui pose la "
        "question. À appeler pour toute question sur un manager, un responsable, une équipe, ou pour savoir qui valide une "
        "demande ou qui contacter : la documentation ne nomme que quelques managers, l'organigramme les connaît tous. La "
        "règle elle-même (délai, démarche) est dans les documents, avec chercher_documents. Renvoie une fiche balisée, à citer par sa source entre crochets.",
        ParamsOrganigramme,
        executer,
    )
