# L'agent de Rhéa confié à LangGraph, qui tient ici la place de Mastra : le graphe (LLM → outils → LLM) remplace
# notre boucle maison, avec les mêmes outils, le même prompt et le même modèle Groq.
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from src.agent.llm_agent import AppelOutil, Message, creer_llm_agent
from src.agent.outil import Outil


class Etat(TypedDict):
    messages: Annotated[list[Message], lambda a, b: a + b]
    reponse: str


def agent_mastra(outils: list[Outil], contexte: dict, instructions: str, tours_max: int = 5):
    llm = creer_llm_agent()

    def appel_llm(etat: Etat) -> dict:
        r = llm(instructions, etat["messages"], outils)
        appels = [Message("assistant", r.texte, appels=r.appels)]
        if not r.appels:
            return {"messages": appels, "reponse": r.texte}
        return {"messages": appels}

    def authentifier(etat: Etat) -> str:
        dernier = etat["messages"][-1]
        return "outils" if dernier.role == "assistant" and dernier.appels else END

    def executer_outils(etat: Etat) -> dict:
        dernier = next((m for m in reversed(etat["messages"]) if m.role == "assistant" and m.appels), None)
        resultats = []
        for appel in dernier.appels or []:
            outil = next((o for o in outils if o.nom == appel.nom), None)
            if outil is None:
                texte = f"Outil inconnu : {appel.nom}"
            else:
                try:
                    texte = outil.executer(outil.valider(appel.arguments), contexte).texte
                except Exception as erreur:
                    texte = f"L'outil a échoué : {erreur}"
            resultats.append(Message("outil", texte, id=appel.id))
        return {"messages": resultats}

    graphe = StateGraph(Etat)
    graphe.add_node("llm", appel_llm)
    graphe.add_node("outils", executer_outils)
    graphe.add_edge(START, "llm")
    graphe.add_conditional_edges("llm", authentifier, {"outils": "outils", END: END})
    graphe.add_edge("outils", "llm")
    return graphe.compile()
