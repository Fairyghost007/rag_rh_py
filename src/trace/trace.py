# La trace d'une question : chaque étape de Rhéa, sa durée, son modèle et ses tokens. contextvars fait suivre la
# trace à tout ce qui s'exécute pendant une question, même à travers les await. Hors trace (tests, commandes),
# les fonctions travaillent normalement sans rien enregistrer.
from contextvars import ContextVar
from dataclasses import dataclass, field
import inspect
from time import perf_counter

from src.ingestion.secrets import pour_le_terminal


@dataclass
class Description:
    resume: str
    details: dict | None = None
    usage: object | None = None
    modele: dict | None = None


@dataclass
class EtapeTracee:
    id: int
    parent: int | None
    nom: str
    titre: str
    debut_ms: int
    duree_ms: int
    statut: str
    resume: str
    details: dict = field(default_factory=dict)
    usage: object | None = None
    modele: dict | None = None

    def vers_dict(self) -> dict:
        d = {
            "id": self.id, "parent": self.parent, "nom": self.nom, "titre": self.titre,
            "debut_ms": self.debut_ms, "duree_ms": self.duree_ms, "statut": self.statut,
            "resume": self.resume, "details": self.details,
        }
        if self.usage is not None:
            d["usage"] = self.usage.__dict__ if hasattr(self.usage, "__dict__") else self.usage
        if self.modele is not None:
            d["modele"] = self.modele
        return d


class Trace:
    def __init__(self, ecouter=None):
        self.etapes: list[EtapeTracee] = []
        self.ecouter = ecouter
        self._origine = perf_counter()
        self._suivante = 1

    def numero(self) -> int:
        n = self._suivante
        self._suivante += 1
        return n

    def maintenant(self) -> int:
        return round((perf_counter() - self._origine) * 1000)

    def terminer(self, etape: EtapeTracee) -> None:
        self.etapes.append(etape)
        if self.ecouter:
            self.ecouter({"type": "fin", "etape": etape.vers_dict()})


_en_cours: ContextVar = ContextVar("trace_rhea", default=None)


def avec_trace(trace: Trace, fn):
    token = _en_cours.set({"trace": trace, "parent": None})
    try:
        return fn()
    finally:
        _en_cours.reset(token)


def trace_en_cours() -> Trace | None:
    contexte = _en_cours.get()
    return contexte["trace"] if contexte else None


def etape(nom: str, titre: str, fn, decrire=None):
    """Exécute fn dans une étape tracée ; decrire(resultat) → Description. Sans trace, appelle fn directement."""
    contexte = _en_cours.get()
    if not contexte:
        return fn()
    trace, parent = contexte["trace"], contexte["parent"]
    id_, debut, debut_ms = trace.numero(), perf_counter(), trace.maintenant()
    if trace.ecouter:
        trace.ecouter({"type": "debut", "etape": {"id": id_, "parent": parent, "nom": nom, "titre": titre, "debut_ms": debut_ms}})

    def finir(statut, description):
        trace.terminer(EtapeTracee(
            id_, parent, nom, titre, debut_ms, round((perf_counter() - debut) * 1000),
            statut, description.resume, description.details or {}, description.usage, description.modele,
        ))

    def decrire_sans_risque(resultat):
        try:
            return decrire(resultat) if decrire else Description("étape réussie")
        except Exception as erreur:
            return Description("étape réussie (description impossible)", {"erreur": pour_le_terminal(erreur)})

    token = _en_cours.set({"trace": trace, "parent": id_})
    try:
        resultat = fn()
    except Exception as erreur:
        _en_cours.reset(token)
        finir("erreur", Description(f"échec : {pour_le_terminal(erreur)}"))
        raise

    if inspect.isawaitable(resultat):
        async def attendre():
            nonlocal token
            try:
                r = await resultat
            except Exception as erreur:
                finir("erreur", Description(f"échec : {pour_le_terminal(erreur)}"))
                raise
            finally:
                _en_cours.reset(token)
            finir("ok", decrire_sans_risque(r))
            return r
        return attendre()

    _en_cours.reset(token)
    finir("ok", decrire_sans_risque(resultat))
    return resultat


def noter(nom: str, titre: str, description: Description) -> None:
    """Une décision instantanée, sans durée."""
    contexte = _en_cours.get()
    if not contexte:
        return
    trace, parent = contexte["trace"], contexte["parent"]
    id_, debut_ms = trace.numero(), trace.maintenant()
    if trace.ecouter:
        trace.ecouter({"type": "debut", "etape": {"id": id_, "parent": parent, "nom": nom, "titre": titre, "debut_ms": debut_ms}})
    trace.terminer(EtapeTracee(id_, parent, nom, titre, debut_ms, 0, "ok", description.resume, description.details or {}))


nombre = lambda x, decimales=3: f"{x:.{decimales}f}".replace(".", ",")  # noqa: E731
pluriel = lambda n, mot, multiple=None: f"{n} {mot if n <= 1 else (multiple or mot + 's')}"  # noqa: E731
apercu = lambda texte, longueur=160: texte if len(texte) <= longueur else texte[: longueur - 1] + "…"  # noqa: E731


def en_bref(p: dict) -> dict:
    return {"id": p["id"], "document": p["document"], "titre": " > ".join(p["titres"]), "score": round(float(p["score"]), 4)}
