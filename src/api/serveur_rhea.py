# Le serveur de production de Rhéa avec FastAPI : POST /ask répond en flux avec l'agent assemblé une seule fois
# (src/agent/rhea.py), la même Rhéa que la ligne de commande. GET / sert l'interface web construite dans
# web/dist/ (repli sur public/index.html), et les routes /api/* lisent l'état déjà gardé par Rhéa,
# toujours avec les droits du salarié connecté. Chaque question porte sa trace (src/trace/trace.py).
from pathlib import Path
import os
import re
import sys
import time

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.agent.boucle import agir
from src.agent.rhea import PROMPT_AGENT, assembler_rhea, outils_de_rhea
from src.agent.sources import sources_citees
from src.api.inspection import lecteur_des_sources
from src.generation.systeme import lire_prompt_systeme
from src.ingestion.secrets import pour_le_terminal
from src.charge.production import limiteur, sante
from src.observabilite.observations import enregistrer_observation, enregistrer_retour
from src.recherche.droits import profil_du_salarie
from src.trace.trace import Trace, avec_trace

TAILLE_MAX = 64 * 1024
WEB = Path("web/dist")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".json": "application/json; charset=utf-8"}


class EchangeModele(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=1000)
    reponse: str = Field(max_length=4000)


class Demande(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=1000)
    historique: list[EchangeModele] = Field(default_factory=list, max_length=3)


class RetourModele(BaseModel):
    model_config = ConfigDict(extra="forbid")
    observation_id: int = Field(gt=0)
    note: int = Field(ge=1, le=5)
    commentaire: str = Field(default="", max_length=1000)


def evenement_sse(nom: str, donnees: object) -> str:
    import json
    return f"event: {nom}\ndata: {json.dumps(donnees, ensure_ascii=False)}\n\n"


def creer_serveur_rhea(base) -> FastAPI:
    systeme = lire_prompt_systeme(PROMPT_AGENT)
    outils = outils_de_rhea(base)
    inspection = lecteur_des_sources(base)
    mode_inspection = os.environ.get("INSPECTION") != "non"
    app = FastAPI(title="Rhéa")

    @app.get("/")
    def page():
        cible = WEB / "index.html" if (WEB / "index.html").is_file() else Path("public/index.html")
        return FileResponse(cible, media_type="text/html; charset=utf-8")

    @app.get("/app.js")
    @app.get("/styles.css")
    @app.get("/trace")
    def ressources(request: Request):
        chemin = request.url.path.lstrip("/")
        cible = WEB / ("trace.html" if chemin == "trace" else chemin)
        repli = Path("public") / ("trace.html" if chemin == "trace" else "index.html")
        fichier = cible if cible.is_file() else repli
        if not fichier.is_file():
            return JSONResponse(status_code=404, content={"erreur": "ressource absente"})
        return FileResponse(fichier, media_type=TYPES.get(fichier.suffix, "application/octet-stream"))

    @app.get("/sante")
    @app.get("/api/sante")
    def etat_sante():
        return JSONResponse(status_code=503 if sante()["statut"] == "dégradé" else 200, content=sante())

    def session(request: Request):
        matricule = request.headers.get("x-matricule", "")
        if not re.fullmatch(r"K\d{4}", matricule):
            return (None, None), JSONResponse(status_code=401, content={"erreur": "en-tête X-Matricule attendu : le matricule du salarié connecté"})
        try:
            droits = profil_du_salarie(base, matricule)
        except Exception as erreur:
            print("Erreur pendant la lecture du profil :", pour_le_terminal(erreur), file=sys.stderr)
            return (None, None), JSONResponse(status_code=500, content={"erreur": "Rhéa n'a pas pu vérifier vos droits. Réessayez dans un instant."})
        if not droits:
            return (None, None), JSONResponse(status_code=403, content={"erreur": "matricule inconnu"})
        return (matricule, droits), None

    @app.get("/api/configuration")
    def configuration():
        return inspection["configuration"]()

    @app.get("/api/sources")
    def api_sources(request: Request):
        if not mode_inspection:
            return JSONResponse(status_code=404, content={"erreur": "inspection coupée en production"})
        (_, droits), erreur = session(request)
        if erreur:
            return erreur
        return inspection["sources"](droits)

    @app.get("/api/brouillons")
    def api_brouillons(request: Request):
        if not mode_inspection:
            return JSONResponse(status_code=404, content={"erreur": "inspection coupée en production"})
        (_, droits), erreur = session(request)
        if erreur:
            return erreur
        if droits != "rh":
            return JSONResponse(status_code=403, content={"erreur": "réservé au service RH"})
        return inspection["brouillons"]()

    @app.get("/api/observations")
    def api_observations(request: Request):
        if not mode_inspection:
            return JSONResponse(status_code=404, content={"erreur": "inspection coupée en production"})
        _, erreur = session(request)
        if erreur:
            return erreur
        return inspection["observations"](30)

    @app.post("/retours")
    async def retours(request: Request):
        corps = await request.body()
        if len(corps) > TAILLE_MAX:
            return JSONResponse(status_code=413, content={"erreur": "corps trop gros"})
        try:
            donnees = RetourModele.model_validate_json(corps)
            enregistrer_retour(base, donnees.observation_id, donnees.note, donnees.commentaire)
            return {"ok": True}
        except (ValidationError, ValueError) as erreur:
            return JSONResponse(status_code=400, content={"erreur": str(erreur)})

    @app.post("/ask")
    async def ask(request: Request):
        (matricule, droits), erreur = session(request)
        if erreur:
            return erreur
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
            debut = time.perf_counter()
            etapes, reponse = [], ""
            evenements_trace: list[str] = []
            trace = Trace(lambda e: evenements_trace.append(evenement_sse("trace", e)))
            observation_id = None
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
                    observation_id = enregistrer_observation(base, {
                        "question": demande.question, "salarie": matricule, "profil": droits,
                        "tokens_entree": usage.entree if usage else 0, "tokens_sortie": usage.sortie if usage else 0,
                        "sources": citations, "sans_source": citations == 0, "abstention": not reponse,
                        "secondes": round(time.perf_counter() - debut, 3), "etapes": len(trace.etapes),
                        "etapes_detail": [{"nom": e.nom, "duree_ms": e.duree_ms, "statut": e.statut} for e in trace.etapes],
                    })
                except Exception as erreur:
                    print("Observation :", pour_le_terminal(erreur), file=sys.stderr)
                if observation_id:
                    try:
                        yield evenement_sse("observation", {"id": observation_id})
                    except RuntimeError:  # le client a fermé le flux avant la fin
                        pass

        return StreamingResponse(flux(), media_type="text/event-stream")

    return app
