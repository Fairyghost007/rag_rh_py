# L'outil de recherche : la recherche de Rhéa, que le LLM appelle quand il en a besoin, avec la requête qu'il a choisie.
# Les passages sont balisés comme dans le pipeline figé, mais se citent par leur source : l'agent peut chercher
# plusieurs fois, des numéros se répéteraient d'une recherche à l'autre
from pydantic import BaseModel, ConfigDict, Field

from src.agent.outil import ResultatOutil, definir_outil
from src.generation.abstention import SEUIL, hors_corpus, meilleur_score
from src.generation.prompt import BUDGET_PASSAGES, baliser, choisir, estimer_tokens
from src.ingestion.injection import est_un_ticket

Chercher = callable


class ParamsChercher(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requete: str = Field(
        min_length=3, max_length=300,
        description="Une question complète en français, comme le salarié la poserait, et non une liste de mots-clés",
    )


def chercher_documents(chercher):
    def executer(args, contexte):
        resultats = chercher(args.requete, contexte["date"], contexte["profil"])
        if hors_corpus(resultats):
            meilleur = meilleur_score(resultats)
            texte = (
                f"Aucun passage assez proche de « {args.requete} » (meilleur score {meilleur:.3f}, sous le seuil de {SEUIL}). "
                "La documentation ne traite peut-être pas cette question : cherchez autrement, ou dites-le au salarié."
            )
            return ResultatOutil(texte, [])
        passages = choisir(resultats, BUDGET_PASSAGES, estimer_tokens)["passages"]
        return ResultatOutil("\n\n".join(baliser(p) for p in passages), passages, nonFiable=any(est_un_ticket(p) for p in passages))

    return definir_outil(
        "chercher_documents",
        "Cherche dans la documentation RH de Kalyo (politiques, accords, FAQ, intranet) les passages utiles à une question "
        "sur les règles RH (congés, télétravail, notes de frais, paie, mutuelle, formation, astreintes) ou sur la vie pratique "
        "des sites de Lyon et de Nantes (horaires, accès, stationnement, contacts). Renvoie des passages "
        "balisés, à citer par leur source entre crochets. Pour comparer deux cas (deux sites, deux périodes), cherchez chacun "
        "séparément ; si les passages ne répondent pas, cherchez une autre fois avec d'autres mots.",
        ParamsChercher,
        executer,
    )
