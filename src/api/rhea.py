# Ce que Rhéa fait pour une question, en événements prêts à envoyer : le texte au fil de l'écriture du LLM,
# puis les sources citées (vérifiées quand le LLM donne des extraits), et la fin
from typing import Callable, Iterator

from src.generation.abstention import MESSAGE_ABSTENTION, appuyee, hors_corpus
from src.generation.citations import numeros_des_sources, verifier_citations
from src.generation.generateur import MorceauCitation, MorceauFin, MorceauTexte
from src.generation.prompt import PromptAugmente, assembler, estimer_tokens
from src.generation.systeme import PromptSysteme
from src.llm import Usage
from src.recherche.conversation import Echange


class Dependances:
    def __init__(
        self,
        chercher: Callable[[str, str, str], list[dict]],
        generer: Callable[[PromptAugmente], Iterator],
        systeme: PromptSysteme,
        budget: int,
        date: Callable[[], str],
        profil: str,
        condenser: Callable[[str, list[Echange]], str] | None = None,
    ):
        self.chercher = chercher
        self.generer = generer
        self.systeme = systeme
        self.budget = budget
        self.date = date
        self.profil = profil
        self.condenser = condenser


def repondre_en_flux(posee: str, dependances: Dependances, historique: list[Echange] | None = None) -> Iterator[dict]:
    historique = historique or []
    systeme, budget = dependances.systeme, dependances.budget
    version_du_prompt = f"v{systeme.version} {systeme.empreinte}"
    date = dependances.date()
    # 0. Une question de suite est condensée avec l'historique en une question autonome, annoncée à la page
    question = dependances.condenser(posee, historique) if historique and dependances.condenser else posee
    if question != posee:
        yield {"nom": "question", "donnees": {"question": question}}
    # 1. Avant le LLM qui rédige : une question trop loin de tous les passages n'obtient pas de réponse rédigée
    resultats = dependances.chercher(question, date, dependances.profil)
    prompt = assembler(
        question, resultats, systeme=systeme.texte, budget=budget, mesure=estimer_tokens, date=date
    )
    if hors_corpus(resultats) or not prompt.passages:
        yield {"nom": "abstention", "donnees": {"message": MESSAGE_ABSTENTION}}
        yield {"nom": "fin", "donnees": {"usage": None, "prompt": version_du_prompt}}
        return

    # 2. Le texte, morceau par morceau, dès que le LLM l'écrit ; les citations sont gardées pour la fin
    texte = ""
    citations = []
    usage: Usage | None = None
    for morceau in dependances.generer(prompt):
        if isinstance(morceau, MorceauTexte):
            texte += morceau.texte
            yield {"nom": "texte", "donnees": {"texte": morceau.texte}}
        elif isinstance(morceau, MorceauCitation):
            citations.append(morceau.citation)
        elif isinstance(morceau, MorceauFin):
            usage = morceau.usage

    # 3. Les sources, une fois la réponse complète : on ne connaît qu'alors les passages cités
    numeros = numeros_des_sources(texte, citations, prompt.passages)
    verifiees = verifier_citations(citations, prompt.passages)
    sources = [
        {
            "numero": n,
            "source": prompt.passages[n - 1]["id"],
            "titre": " > ".join(prompt.passages[n - 1]["titres"]),
            "extraits": [
                {"texte": c.texte_cite, "trouvee": c.trouvee}
                for c in verifiees
                if c.numero == n
            ],
        }
        for n in numeros
    ]
    yield {"nom": "sources", "donnees": sources}
    # 4. Le texte est déjà parti : si rien ne l'appuie, on demande à la page de le remplacer par le message d'abstention
    if not appuyee(numeros, verifiees):
        yield {"nom": "abstention", "donnees": {"message": MESSAGE_ABSTENTION}}
    yield {
        "nom": "fin",
        "donnees": {"usage": usage.__dict__ if usage else None, "prompt": version_du_prompt},
    }
