# Le serveur HTTP de Rhéa avec FastAPI : POST /ask répond en flux, au format Server-Sent Events ; GET / sert la page de chat
from __future__ import annotations

import json
from pathlib import Path
import sys

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.api.rhea import Dependances, repondre_en_flux
from src.ingestion.secrets import pour_le_terminal
from src.recherche.droits import profil_du_salarie
from src.recherche.conversation import TOURS

TAILLE_MAX = 64 * 1024  # 64 Kio : une question et les derniers échanges
PAGE = Path("public/index.html")


class EchangeModele(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=1000)
    reponse: str = Field(max_length=4000)


class Demande(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=1000)
    historique: list[EchangeModele] = Field(default_factory=list, max_length=TOURS)


# Un événement SSE : son nom, ses données en JSON sur une ligne, et une ligne vide qui le termine
def evenement_sse(nom: str, donnees: object) -> str:
    return f"event: {nom}\ndata: {json.dumps(donnees, ensure_ascii=False)}\n\n"


def _message_erreur(erreur: ValidationError) -> str:
    genres = {e["type"] for e in erreur.errors()}
    if "string_too_short" in genres and any("question" in e["loc"] for e in erreur.errors() if e["type"] == "string_too_short"):
        locs = [e["loc"] for e in erreur.errors() if e["type"] == "string_too_short"]
        return "historique : une question est vide" if any("historique" in loc for loc in locs) else "la question est vide"
    if "string_too_long" in genres:
        return "la question dépasse 1 000 caractères"
    manquants = [e for e in erreur.errors() if e["type"] == "missing" and e["loc"] == ("reponse",)]
    if manquants:
        return "historique : chaque réponse doit être un texte"
    if "too_long" in genres and any("historique" in e["loc"] for e in erreur.errors()):
        return f"historique trop long : {TOURS} échanges au plus"
    return "JSON invalide"


def creer_serveur(dependances: Dependances, profil: Callable[[str], str | None] | None = None) -> FastAPI:
    app = FastAPI(title="Rhéa")

    @app.get("/")
    def page():
        return FileResponse(PAGE, media_type="text/html; charset=utf-8")

    @app.post("/ask")
    async def ask(request: Request):
        # L'identité : en-tête X-Matricule en local, session vérifiée en production. Le profil vient de l'annuaire.
        matricule = request.headers.get("x-matricule", "")
        import re

        if not re.fullmatch(r"K\d{4}", matricule):
            return JSONResponse(status_code=401, content={"erreur": "en-tête X-Matricule attendu : le matricule du salarié connecté"})
        try:
            droits = (profil or profil_du_salarie)(matricule)
        except Exception as erreur:
            print("Erreur pendant la lecture du profil :", pour_le_terminal(erreur), file=sys.stderr)
            return JSONResponse(status_code=500, content={"erreur": "Rhéa n'a pas pu vérifier vos droits. Réessayez dans un instant."})
        if not droits:
            return JSONResponse(status_code=403, content={"erreur": "matricule inconnu"})
        # Un autre site ouvert dans le navigateur ne peut pas envoyer de JSON ici sans l'accord du serveur (CORS)
        if not request.headers.get("content-type", "").startswith("application/json"):
            return JSONResponse(status_code=415, content={"erreur": "Content-Type: application/json attendu"})
        corps = await request.body()
        if len(corps) > TAILLE_MAX:
            return JSONResponse(status_code=413, content={"erreur": "corps trop gros"})
        try:
            demande = Demande.model_validate_json(corps)
        except ValidationError as erreur:
            return JSONResponse(status_code=400, content={"erreur": _message_erreur(erreur)})
        except Exception:
            return JSONResponse(status_code=400, content={"erreur": "JSON invalide"})

        def flux():
            try:
                pour_cette_session = Dependances(
                    dependances.chercher, dependances.generer, dependances.systeme, dependances.budget,
                    dependances.date, profil=droits, condenser=dependances.condenser,
                )
                for evenement in repondre_en_flux(
                    demande.question, pour_cette_session, [e.model_dump() for e in demande.historique]
                ):
                    yield evenement_sse(evenement["nom"], evenement["donnees"])
            except Exception as erreur:
                # Le détail reste dans le terminal du serveur : un message d'erreur peut contenir une clé ou un chemin
                print("Erreur pendant la réponse :", pour_le_terminal(erreur), file=sys.stderr)
                yield evenement_sse(
                    "erreur",
                    {"message": "Rhéa n'a pas pu terminer sa réponse. Réessayez dans un instant."},
                )

        return StreamingResponse(
            flux(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return app
