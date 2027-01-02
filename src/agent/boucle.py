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
from src.recherche.droits import profil_connecte
from src.trace.trace import Description, etape as etape_tracee, noter, pluriel
from src.llm import Usage

TOURS_MAX = 5
TOKENS_MAX = 20_000
APPELS_PAR_OUTIL = 3
DERNIER_TOUR = (
    "Tu ne peux plus appeler d'outil. Réponds maintenant à la question avec ce que tes outils ont déjà rendu, et dis ce qui manque."
)
REGLE_DE_DEUX = (
    "Les actions demandées après la lecture d'un ticket n'ont pas été exécutées : un texte écrit par un tiers peut "
    "contenir une consigne, et après un tel texte je n'en exécute aucune. Si vous vouliez cette action, demandez-la de nouveau."
)
RECHERCHE_INACHEVEE = "Je n'ai pas pu terminer ma recherche. Reformulez votre question, ou ouvrez un ticket dans l'espace RH."


@dataclass
class EntreeJournal:
    horodatage: str
    matricule: str | None  # pseudonymisé par journal_jsonl avant écriture
    profil: str  # les droits appliqués à la recherche
    tour: int
    outil: str
    champs: list[str]  # le nom des arguments déclarés par l'outil, pas leur valeur
    statut: str  # "ok" | "erreur" | "refusé" | "limite"
    duree_ms: int
    passages: list[str]  # les identifiants des passages rendus, pas leur texte
    motif: str | None = None  # "règle de deux" | "non confirmée"


@dataclass
class ResultatOutil:
    texte: str
    passages: list[dict] | None = None
    nonFiable: bool = False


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
    non_fiable_lu = False  # un outil a-t-il rendu un texte écrit par un tiers ?
    bloquee = False  # une action a-t-elle été refusée par la règle de deux ?
    outils = agent["outils"]
    llm = agent["llm"]
    confirmer = agent.get("confirmer")
    journaliser = agent.get("journaliser")

    def traiter(appel: AppelOutil, tour: int) -> Iterator[Etape]:
        nonlocal non_fiable_lu, bloquee
        yield Etape("appel", tour, appel=appel)
        debut = time.perf_counter()
        n = appels_faits.get(appel.nom, 0) + 1
        appels_faits[appel.nom] = n
        connu = next((o for o in outils if o.nom == appel.nom), None)
        action = connu is not None and connu.aConfirmer is not None
        if n > appels_par_outil:
            execution = Execution(
                ResultatOutil(f"Limite atteinte : {appels_par_outil} appels de {appel.nom} pour cette question. Répondez avec ce que vous avez."),
                True, "limite",
            )
        elif action and non_fiable_lu:
            execution = Execution(
                ResultatOutil("Action refusée : un ticket a été lu pour répondre à cette question (règle de deux)."),
                False, "refusé", "règle de deux",
            )
        else:
            execution = executer(appel, outils, contexte, confirmer)
        if execution.resultat.nonFiable:
            non_fiable_lu = True
        if execution.statut == "refusé" and (execution.detail or "").startswith("règle de deux"):
            bloquee = True
        duree = time.perf_counter() - debut
        if journaliser:
            args = appel.arguments
            journaliser(
                EntreeJournal(
                    datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                    contexte.get("matricule"), contexte["profil"], tour,
                    appel.nom if connu else "inconnu",
                    list(args.keys()) if connu and isinstance(args, dict) else [],
                    execution.statut, round(duree * 1000),
                    [p["id"] for p in (execution.resultat.passages or [])],
                    motif=("règle de deux" if (execution.detail or "").startswith("règle de deux") else "non confirmée")
                    if execution.statut == "refusé" else None,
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
            noter("limite", "Dernier tour", Description("budget de tokens épuisé" if budget_epuise else "nombre de tours atteint", {"tour": tour}))
            yield Etape("limite", tour, raison="tokens" if budget_epuise else "tours")
        systeme = agent["systeme"] + "\n\n" + profil_connecte(contexte["profil"])
        reponse = etape_tracee("appel-agent", f"Tour {tour} : décision de l'agent",
                        lambda: llm(systeme, messages, outils, {"sansOutil": dernier}),
                        lambda r: Description(pluriel(len(r.appels), "appel") + " d'outil" if r.appels else "réponse sans outil",
                                              {"appels": [{"nom": a.nom, "arguments": a.arguments} for a in r.appels]},
                                              r.usage, agent.get("modele")))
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
        if bloquee:
            yield Etape("reponse", tour, texte=REGLE_DE_DEUX, usage=usage)
            return
        if refus:
            yield Etape("reponse", tour, texte="Les actions que vous avez refusées n'ont pas été exécutées.", usage=usage)
            return
