# La boucle de l'agent. On envoie au LLM la question et la liste des outils ; tant qu'il demande des appels, notre code
# les exécute et lui renvoie les résultats ; quand il répond sans rien demander, c'est la réponse. Chaque étape est
# rendue au fil de l'eau (un générateur), pour que la ligne de commande l'affiche.
from dataclasses import dataclass
from datetime import datetime, timezone
import time
from typing import Any, Callable, Iterator

from pydantic import BaseModel, ValidationError

from src.agent.llm_agent import AppelOutil, LlmAgent, Message, ReponseAgent
from src.generation.prompt import fin_du_message
from src.llm import Usage

TOURS_MAX = 5
TOKENS_MAX = 20_000
APPELS_PAR_OUTIL = 3
DERNIER_TOUR = (
    "Tu ne peux plus appeler d'outil. Réponds maintenant à la question avec ce que tes outils ont déjà rendu, et dis ce qui manque."
)
RECHERCHE_INACHEVEE = "Je n'ai pas pu terminer ma recherche. Reformulez votre question, ou ouvrez un ticket dans l'espace RH."


@dataclass
class EntreeJournal:
    horodatage: str
    matricule: str | None  # une donnée personnelle : décidez qui lit le journal
    tour: int
    outil: str
    arguments: Any
    statut: str  # "ok" | "erreur" | "refusé" | "limite"
    duree_ms: int
    resultat: str


@dataclass
class ResultatOutil:
    texte: str
    passages: list[dict] | None = None


@dataclass
class Execution:
    resultat: ResultatOutil
    erreur: bool
    statut: str
    detail: str | None = None


@dataclass
class Etape:
    type: str  # "appel" | "resultat" | "reponse" | "limite"
    tour: int
    appel: AppelOutil | None = None
    resultat: ResultatOutil | None = None
    erreur: bool = False
    statut: str | None = None
    detail: str | None = None
    duree: float = 0
    texte: str = ""
    usage: Usage | None = None
    raison: str | None = None  # "tours" | "tokens"


def _ajouter(total: Usage, usage: Usage) -> None:
    total.entree += usage.entree
    total.en_cache += usage.en_cache
    total.sortie += usage.sortie


def _completer_nulls(parametres: type[BaseModel], arguments: Any) -> Any:
    """Un modèle peut omettre un champ facultatif (nullable) au lieu de l'envoyer à null : on le complète avant validation."""
    if not isinstance(arguments, dict):
        return arguments
    champs = parametres.model_fields
    complet = dict(arguments)
    for nom, champ in champs.items():
        if nom not in complet and type(None) in getattr(champ.annotation, "__args__", ()):
            complet[nom] = None
    return complet


def executer(
    appel: AppelOutil,
    outils: list,
    contexte: dict,
    confirmer: Callable[[AppelOutil, str], bool] | None = None,
) -> Execution:
    """Exécuter une demande d'appel : l'outil doit exister et les arguments passer la validation Pydantic."""
    outil = next((o for o in outils if o.nom == appel.nom), None)
    if outil is None:
        texte = f"Outil inconnu : {appel.nom}. Outils disponibles : {', '.join(o.nom for o in outils)}"
        return Execution(ResultatOutil(texte), True, "erreur")
    try:
        lus = outil.valider(_completer_nulls(outil.parametres, appel.arguments))
    except (ValidationError, ValueError, TypeError) as erreur:
        return Execution(ResultatOutil(f"Arguments refusés :\n{erreur}"), True, "erreur")
    if outil.aConfirmer is not None:
        accord = confirmer(appel, outil.aConfirmer(lus)) if confirmer else False
        if not accord:
            return Execution(
                ResultatOutil("Le salarié n'a pas confirmé : rien n'a été fait. Dites-le-lui, sans réessayer."),
                False, "refusé",
            )
    try:
        return Execution(outil.executer(lus, contexte), False, "ok")
    except Exception as erreur:
        # Le détail (requête SQL, chemin de fichier…) ne part pas au LLM, qui pourrait le répéter au salarié
        return Execution(
            ResultatOutil("L'outil a échoué. Répondez sans lui, ou proposez d'ouvrir un ticket dans l'espace RH."),
            True, "erreur", str(erreur),
        )


def agir(
    question: str,
    agent: dict,
    contexte: dict,
    historique: list[dict] | None = None,
) -> Iterator[Etape]:
    historique = historique or []
    messages: list[Message] = []
    for e in historique:
        messages.append(Message("utilisateur", e["question"]))
        messages.append(Message("assistant", e["reponse"], appels=[]))
    messages.append(Message("utilisateur", fin_du_message(question, contexte["date"])))
    usage = Usage(0, 0, 0)
    tours_max = agent.get("toursMax", TOURS_MAX)
    tokens_max = agent.get("tokensMax", TOKENS_MAX)
    appels_par_outil = agent.get("appelsParOutil", APPELS_PAR_OUTIL)
    appels_faits: dict[str, int] = {}
    outils = agent["outils"]
    llm = agent["llm"]
    confirmer = agent.get("confirmer")
    journaliser = agent.get("journaliser")

    def traiter(appel: AppelOutil, tour: int) -> Iterator[Etape]:
        yield Etape("appel", tour, appel=appel)
        debut = time.perf_counter()
        n = appels_faits.get(appel.nom, 0) + 1
        appels_faits[appel.nom] = n
        if n > appels_par_outil:
            execution = Execution(
                ResultatOutil(f"Limite atteinte : {appels_par_outil} appels de {appel.nom} pour cette question. Répondez avec ce que vous avez."),
                True, "limite",
            )
        else:
            execution = executer(appel, outils, contexte, confirmer)
        duree = time.perf_counter() - debut
        if journaliser:
            journaliser(
                EntreeJournal(
                    datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                    contexte.get("matricule"), tour, appel.nom, appel.arguments,
                    execution.statut, round(duree * 1000), execution.resultat.texte[:200],
                )
            )
        yield Etape("resultat", tour, appel=appel, resultat=execution.resultat, erreur=execution.erreur,
                    statut=execution.statut, detail=execution.detail, duree=duree)
        messages.append(Message("outil", execution.resultat.texte, id=appel.id, erreur=execution.erreur))

    def imposer_recherche(tour: int, id_: str) -> Iterator[Etape]:
        requete = agent["condenser"](question, historique) if historique and agent.get("condenser") else question
        appel = AppelOutil(id_, "chercher_documents", {"requete": requete})
        messages.append(Message("assistant", "", appels=[appel]))
        yield from traiter(appel, tour)

    recherche = agent.get("recherche", "libre")
    if recherche == "office":
        yield from imposer_recherche(0, "recherche-d-office")
    # Des appels que le code fait lui-même avant le premier tour (fiche du salarié connecté dans l'organigramme)
    for appel in agent.get("appelsDOffice") or []:
        messages.append(Message("assistant", "", appels=[appel]))
        yield from traiter(appel, 0)
    for tour in range(1, tours_max + 1):
        budget_epuise = usage.entree + usage.sortie >= tokens_max
        dernier = tour > 1 and (tour == tours_max or budget_epuise)
        if dernier:
            messages.append(Message("utilisateur", DERNIER_TOUR))
            yield Etape("limite", tour, raison="tokens" if budget_epuise else "tours")
        reponse = llm(agent["systeme"], messages, outils, {"sansOutil": dernier})
        _ajouter(usage, reponse.usage)
        if recherche == "secours" and tour == 1 and not reponse.appels and tour < tours_max:
            yield from imposer_recherche(1, "recherche-de-secours")
            continue
        messages.append(Message("assistant", reponse.texte, appels=reponse.appels, brut=reponse.brut))
        if not reponse.appels or dernier or tour == tours_max:
            texte = reponse.texte if not reponse.appels else RECHERCHE_INACHEVEE
            yield Etape("reponse", tour, texte=texte, usage=usage)
            return
        refus = False
        for appel in reponse.appels:
            for etape in traiter(appel, tour):
                if etape.type == "resultat" and etape.statut == "refusé":
                    refus = True
                yield etape
        if refus:
            yield Etape("reponse", tour, texte="Les actions que vous avez refusées n'ont pas été exécutées.", usage=usage)
            return
