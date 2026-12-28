# Le serveur HTTP de Rhéa avec FastAPI : POST /ask répond en flux, au format Server-Sent Events ; GET / sert la page de chat
from __future__ import annotations

import json
from pathlib import Path
import sys

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.api.rhea import Dependances, repondre_en_flux

TAILLE_MAX = 16 * 1024  # 16 Kio : largement assez pour une question
PAGE = Path("public/index.html")


class Demande(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=1000)


# Un événement SSE : son nom, ses données en JSON sur une ligne, et une ligne vide qui le termine
def evenement_sse(nom: str, donnees: object) -> str:
    return f"event: {nom}\ndata: {json.dumps(donnees, ensure_ascii=False)}\n\n"


def creer_serveur(dependances: Dependances) -> FastAPI:
    app = FastAPI(title="Rhéa")

    @app.get("/")
    def page():
        return FileResponse(PAGE, media_type="text/html; charset=utf-8")

    @app.post("/ask")
    async def ask(request: Request):
        # Un autre site ouvert dans le navigateur ne peut pas envoyer de JSON ici sans l'accord du serveur (CORS),
        # qui ne le donne pas : exiger ce type l'empêche de lancer des appels au LLM
        if not request.headers.get("content-type", "").startswith("application/json"):
            return JSONResponse(status_code=415, content={"erreur": "Content-Type: application/json attendu"})
        corps = await request.body()
        if len(corps) > TAILLE_MAX:
            return JSONResponse(status_code=413, content={"erreur": "corps trop gros"})
        try:
            demande = Demande.model_validate_json(corps)
        except ValidationError as erreur:
            genres = {e["type"] for e in erreur.errors()}
            if "string_too_short" in genres:
                message = "la question est vide"
            elif "string_too_long" in genres:
                message = "la question dépasse 1 000 caractères"
            else:
                message = "JSON invalide"
            return JSONResponse(status_code=400, content={"erreur": message})
        except Exception:
            return JSONResponse(status_code=400, content={"erreur": "JSON invalide"})

        def flux():
            try:
                for evenement in repondre_en_flux(demande.question.strip(), dependances):
                    yield evenement_sse(evenement["nom"], evenement["donnees"])
            except Exception as erreur:
                # Le détail reste dans le terminal du serveur : un message d'erreur peut contenir une clé ou un chemin
                print("Erreur pendant la réponse :", erreur, file=sys.stderr)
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
