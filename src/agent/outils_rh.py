# Les outils métier de Rhéa : le solde de congés du salarié connecté, son profil, l'indemnité d'un trajet en voiture
# personnelle, l'ouverture d'un ticket. L'identité du salarié vient toujours du contexte (la session), jamais d'un argument
from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.agent.outil import ResultatOutil, definir_outil
from src.rh.bareme import detail, indemnite
from src.rh.donnees import CATEGORIES, lire_profil, lire_solde, mois_revolus, ouvrir_demande

ANONYME = "Aucun salarié n'est connecté : cet outil ne peut rien consulter. Proposez de se connecter à l'espace RH."


class SansParametres(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ParamsKm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    km: float = Field(gt=0, le=5000, description="La distance du trajet, en kilomètres")
    puissance_cv: int = Field(ge=1, le=50, description="La puissance fiscale du véhicule, en chevaux fiscaux (CV), sur la carte grise")


class ParamsTicket(BaseModel):
    model_config = ConfigDict(extra="forbid")

    categorie: str = Field(description="La catégorie du ticket dans l'espace RH")
    objet: str = Field(min_length=5, max_length=120, description="L'objet du ticket, en une ligne")
    message: str = Field(min_length=10, max_length=2000, description="La demande du salarié, reformulée clairement, sans donnée de santé")

    @field_validator("categorie")
    @classmethod
    def categorie_valide(cls, valeur):
        if valeur not in CATEGORIES:
            raise ValueError(f"catégorie invalide : {valeur}")
        return valeur


def _fr(n: float, decimales: int = 2) -> str:
    return f"{n:,.{decimales}f}".replace(",", "X").replace(".", ",").replace("X", " ")


def _nombre(n) -> str:
    return _fr(n).rstrip("0").rstrip(",")


def _euros(n) -> str:
    return f"{_fr(n)} €"


def consulter_solde(base):
    def executer(args, contexte):
        matricule = contexte.get("matricule")
        if not matricule:
            return ResultatOutil(ANONYME)
        s = lire_solde(base, matricule)
        if not s:
            return ResultatOutil(f"Aucun solde trouvé pour le matricule {matricule}.")
        rtt = (
            f"RTT de l'année civile : {_nombre(s['rtt_acquis'] - s['rtt_pris'])} jours restants "
            f"({_nombre(s['rtt_acquis'])} acquis, {_nombre(s['rtt_pris'])} pris), à poser avant le 31 décembre."
            if s["forfait_jours"] else "RTT : ce salarié n'est pas au forfait jours, il n'en a pas."
        )
        texte = "\n".join([
            f"Solde du salarié connecté (matricule {s['matricule']}), mis à jour le {s['maj_le']} :",
            f"- congés payés acquis du 1er juin 2025 au 31 mai 2026 : {_nombre(s['cp_reliquat'])} jours, à poser avant le 31 mai 2027 ;",
            f"- congés payés en cours d'acquisition depuis le 1er juin 2026 : {_nombre(s['cp_en_cours'])} jours ;",
            f"- {rtt}",
        ])
        return ResultatOutil(texte)

    return definir_outil(
        "consulter_solde",
        "Donne le solde de congés payés et de RTT du salarié qui pose la question. Sans paramètre : le salarié est celui de "
        "la session ; le solde d'un autre salarié ne peut pas être consulté.",
        SansParametres, executer,
    )


def consulter_profil(base):
    def executer(args, contexte):
        matricule = contexte.get("matricule")
        if not matricule:
            return ResultatOutil(ANONYME)
        p = lire_profil(base, matricule)
        if not p:
            return ResultatOutil(f"Aucun salarié trouvé pour le matricule {matricule}.")
        mois = mois_revolus(str(p["date_entree"]), contexte["date"])
        anciennete = f"{mois // 12} an(s) et {mois % 12} mois" if mois >= 12 else f"{mois} mois"
        texte = "\n".join([
            f"Profil du salarié connecté (matricule {p['matricule']}) :",
            f"- site : {p['site']} ; service : {p['service']} ; poste : {p['poste']} ; manager : {p['manager'] or 'aucun'} ;",
            f"- entré chez Kalyo le {p['date_entree']} : {anciennete} d'ancienneté révolus au {contexte['date']} ;",
            f"- temps de travail : {p['temps_travail']} % ; forfait jours : {'oui' if p['forfait_jours'] else 'non'}.",
        ])
        return ResultatOutil(texte)

    return definir_outil(
        "consulter_profil",
        "Donne la situation du salarié qui pose la question (et de lui seul) : site, service, poste, manager, date d'entrée "
        "et ancienneté, temps de travail, forfait jours. Sans paramètre : le salarié est celui de la session. Quand une règle "
        "dépend de cette situation (ancienneté, site, temps partiel), appelez aussi chercher_documents pour la règle.",
        SansParametres, executer,
    )


def calculer_indemnite_km():
    def executer(args, contexte):
        km, cv = args.km, args.puissance_cv
        texte = (
            f"Indemnité pour {_nombre(km)} km avec un véhicule de {cv} CV : {_euros(indemnite(km, cv))} "
            f"({detail(km, cv)}), si c'est le premier trajet professionnel de l'année. Au-delà de 5 000 km dans l'année, "
            "la tranche change : l'outil de notes de frais cumule les kilomètres et applique la bonne. Barème indicatif de la "
            "politique notes de frais (POL-NF-01, article 9) ; le barème publié par l'administration fiscale fait foi."
        )
        return ResultatOutil(texte)

    return definir_outil(
        "calculer_indemnite_km",
        "Calcule l'indemnité kilométrique d'un trajet professionnel en voiture personnelle, avec le barème de la politique "
        "notes de frais de Kalyo. Ne faites jamais ce calcul vous-même. Si la distance ou la puissance manque, demandez-la au salarié.",
        ParamsKm, executer,
    )


def ouvrir_ticket(base):
    def a_confirmer(args):
        message = " ".join(args.message.split())
        return f"ouvrir un ticket « {args.categorie} » dans l'espace RH : « {args.objet} », avec ce message : « {message} »"

    def executer(args, contexte):
        matricule = contexte.get("matricule")
        if not matricule:
            return ResultatOutil("Aucun salarié n'est connecté : aucun ticket n'a été ouvert. Proposez de se connecter à l'espace RH.")
        numero = ouvrir_demande(base, {"matricule": matricule, "categorie": args.categorie, "objet": args.objet, "message": args.message})
        return ResultatOutil(
            f"Ticket n° {numero} ouvert dans la catégorie « {args.categorie} », objet « {args.objet} ». "
            "Le service RH répondra dans l'espace RH."
        )

    return definir_outil(
        "ouvrir_ticket",
        "Ouvre un ticket dans l'espace RH, au nom du salarié connecté. À appeler dès que le salarié demande d'ouvrir un "
        "ticket, avec ce qu'il a dit, sans lui redemander son accord : l'appel crée le ticket, l'annoncer sans appeler ne "
        "crée rien. Ne l'appelez pas s'il ne l'a pas demandé.",
        ParamsTicket, executer, a_confirmer,
    )
