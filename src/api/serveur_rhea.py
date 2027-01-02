# Le serveur de production de Rhéa avec FastAPI : POST /ask répond en flux avec l'agent assemblé une seule fois
# (src/agent/rhea.ts), la même Rhéa que la ligne de commande. Chaque question porte sa trace (src/trace/trace.py).
from pathlib import Path
import sys

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.agent.boucle import agir
from src.agent.rhea import PROMPT_AGENT, assembler_rhea, outils_de_rhea
from src.agent.sources import sources_citees
from src.generation.systeme import lire_prompt_systeme
from src.ingestion.secrets import pour_le_terminal
from src.charge.production import limiteur, sante
from src.observabilite.observations import enregistrer_observation
from src.recherche.droits import profil_du_salarie
from src.trace.trace import Trace, avec_trace

TAILLE_MAX = 64 * 1024


class EchangeModele(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=1000)
    reponse: str = Field(max_length=4000)


class Demande(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=1000)
    historique: list[EchangeModele] = Field(default_factory=list, max_length=3)


def evenement_sse(nom: str, donnees: object) -> str:
    import json
    return f"event: {nom}\ndata: {json.dumps(donnees, ensure_ascii=False)}\n\n"


def creer_serveur_rhea(base) -> FastAPI:
    systeme = lire_prompt_systeme(PROMPT_AGENT)
    outils = outils_de_rhea(base)
    app = FastAPI(title="Rhéa")

    @app.get("/")
    def page():
        return FileResponse("public/index.html", media_type="text/html; charset=utf-8")

    @app.get("/trace")
    def page_trace():
        return FileResponse("public/trace.html", media_type="text/html; charset=utf-8")

    @app.get("/sante")
    def etat_sante():
        return JSONResponse(status_code=503 if sante()["statut"] == "dégradé" else 200, content=sante())

    @app.post("/ask")
    async def ask(request: Request):
        import re
        matricule = request.headers.get("x-matricule", "")
        if not re.fullmatch(r"K\d{4}", matricule):
            return JSONResponse(status_code=401, content={"erreur": "en-tête X-Matricule attendu : le matricule du salarié connecté"})
        try:
            droits = profil_du_salarie(base, matricule)
        except Exception as erreur:
            print("Erreur pendant la lecture du profil :", pour_le_terminal(erreur), file=sys.stderr)
            return JSONResponse(status_code=500, content={"erreur": "Rhéa n'a pas pu vérifier vos droits. Réessayez dans un instant."})
        if not droits:
            return JSONResponse(status_code=403, content={"erreur": "matricule inconnu"})
        try:
            liberer = limiteur.entrer()
        except RuntimeError:
            return JSONResponse(status_code=503, content={"erreur": "serveur surchargé : réessayez dans un instant"})
        # La sortie du limiteur et l'observation se font dans flux(), même en cas d'erreur
        if not request.headers.get("content-type", "").startswith("application/json"):
            liberer()
            return JSONResponse(status_code=415, content={"erreur": "Content-Type: application/json attendu"})
        corps = await request.body()
        if len(corps) > TAILLE_MAX:
            liberer()
            return JSONResponse(status_code=413, content={"erreur": "corps trop gros"})
        try:
            demande = Demande.model_validate_json(corps)
        except ValidationError as erreur:
            liberer()
            return JSONResponse(status_code=400, content={"erreur": "la question est vide" if any("question" in str(e["loc"]) for e in erreur.errors()) else "JSON invalide"})

        def flux():
            import time
            debut = time.perf_counter()
            etapes, reponse = [], ""
            evenements_trace: list[str] = []
            trace = Trace(lambda e: evenements_trace.append(evenement_sse("trace", e)))
            try:
                agent = assembler_rhea(outils, {"systeme": systeme.texte, "matricule": matricule})
                contexte = {"date": __import__("datetime").date.today().isoformat(), "matricule": matricule, "profil": droits}
                historique = [e.model_dump() for e in demande.historique]
                # agir est un générateur synchrone : on le consomme d'un seul tenant dans le contexte de la trace
                def jouer():
                    return list(agir(demande.question, agent, contexte, historique))
                etapes = avec_trace(trace, jouer)
                for e in evenements_trace:
                    yield e
                for etape in etapes:
                    if etape.type == "resultat":
                        yield evenement_sse("appel", {"outil": etape.appel.nom, "statut": etape.statut, "duree_ms": round(etape.duree * 1000)})
                    elif etape.type == "reponse":
                        reponse = etape.texte
                passages = [p for e in etapes if e.type == "resultat" for p in (e.resultat.passages or [])]
                citees = sources_citees(reponse, passages)["citees"]
                yield evenement_sse("sources", [{"numero": i + 1, "source": p["id"], "titre": " > ".join(p["titres"]), "extraits": []} for i, p in enumerate(citees)])
                yield evenement_sse("texte", {"texte": reponse})
                usage = next((e.usage for e in reversed(etapes) if e.type == "reponse" and e.usage), None)
                yield evenement_sse("fin", {"usage": usage.__dict__ if usage else None, "prompt": f"v{systeme.version} {systeme.empreinte}", "etapes": len(trace.etapes)})
            except Exception as erreur:
                print("Erreur pendant la réponse :", pour_le_terminal(erreur), file=sys.stderr)
                yield evenement_sse("erreur", {"message": "Rhéa n'a pas pu terminer sa réponse. Réessayez dans un instant."})
            finally:
                liberer()
                # L'observation ne garde que des références, jamais le texte de la question ni de la réponse
                citations = sum(len(e.resultat.passages or []) for e in etapes if e.type == "resultat")
                usage = next((e.usage for e in reversed(etapes) if e.type == "reponse" and e.usage), None)
                try:
                    enregistrer_observation(base, {
                        "question": demande.question, "salarie": matricule, "profil": droits,
                        "tokens_entree": usage.entree if usage else 0, "tokens_sortie": usage.sortie if usage else 0,
                        "sources": citations, "sans_source": citations == 0, "abstention": not reponse,
                        "secondes": round(time.perf_counter() - debut, 3), "etapes": len(trace.etapes),
                        "etapes_detail": [{"nom": e.nom, "duree_ms": e.duree_ms, "statut": e.statut} for e in trace.etapes],
                    })
                except Exception as erreur:
                    print("Observation :", pour_le_terminal(erreur), file=sys.stderr)

        return StreamingResponse(flux(), media_type="text/event-stream")

    return app
