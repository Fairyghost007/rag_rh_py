# Propager les droits de Google Drive vers les niveaux d'accès de Rhéa (tous, manager, rh).
# Règle : Rhéa ne montre jamais un document à quelqu'un qui ne pourrait pas le lire dans Drive.
from src.recherche.droits import NIVEAUX, PROFILS


def profils_du(droit: dict, annuaire: dict) -> list[str]:
    if droit.get("deleted"):
        return []
    if droit["type"] == "anyone":
        return list(PROFILS)
    if droit["type"] == "domain":
        return list(PROFILS) if annuaire.get("domaine") and (droit.get("domain") or "").lower() == annuaire["domaine"].lower() else []
    if droit["type"] == "group":
        email = (droit.get("emailAddress") or "").lower()
        if not email:
            return []
        if (annuaire["groupes"].get("salarie") or "").lower() == email:
            return list(PROFILS)  # le groupe des salariés contient tout le monde
        return [p for p in PROFILS if (annuaire["groupes"].get(p) or "").lower() == email]
    return []  # une personne seule, dont le propriétaire et le compte de service, n'ouvre aucun profil


def niveau_des_droits(droits: list[dict], annuaire: dict) -> dict:
    lecteurs = {p for d in droits for p in profils_du(d, annuaire)}
    for niveau in ("tous", "manager", "rh"):
        profils = [p for p in PROFILS if niveau in NIVEAUX[p]]
        if all(p in lecteurs for p in profils):
            return {"niveau": niveau}
    if not lecteurs:
        return {"refus": "partagé avec aucun groupe de Kalyo"}
    return {"refus": f"lu dans Drive par {', '.join(sorted(lecteurs))} seulement : aucun niveau de Rhéa ne correspond"}


def acces_par_les_droits(client, annuaire: dict):
    def determiner(id_: str) -> dict:
        try:
            droits = client.droits(id_)
        except Exception as erreur:
            if getattr(erreur, "status", None) in (403, 404):
                return {"refus": f"droits illisibles ({erreur.status})"}
            raise  # quota épuisé ou panne : la synchronisation s'arrête sans rien retirer du miroir
        return niveau_des_droits(droits, annuaire)

    return determiner
