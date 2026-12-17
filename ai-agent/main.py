"""Serveur FastAPI minimaliste pour l'Étape 1 (/ai-agent)."""

from __future__ import annotations

import os
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from agent import DEFAULT_MODEL, run_agent

app = FastAPI(
    title="Bague IA - AI Agent (Étape 1)",
    description="Backend local gratuit recevant du texte transcrit et exécutant des actions via Gemini.",
    version="0.1.0",
)


class CommandRequest(BaseModel):
    text: str = Field(..., min_length=1, description="Texte transcrit envoyé à l'agent.")


class ToolCallRecord(BaseModel):
    name: str
    args: dict[str, Any]
    result: str


class CommandResponse(BaseModel):
    text: str
    reply: str
    tools_called: list[ToolCallRecord]


@app.get("/health")
def health() -> dict[str, Any]:
    """Vérifie l'état du serveur et la présence de la clé API."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    configured = bool(api_key and api_key != "collez_votre_cle_api_ici")
    return {
        "status": "ok",
        "model": os.getenv("GEMINI_MODEL", DEFAULT_MODEL),
        "api_key_configured": configured,
    }


@app.post("/command", response_model=CommandResponse)
def process_command(payload: CommandRequest) -> CommandResponse:
    """Traite une commande textuelle via Gemini et retourne la réponse + outils exécutés."""
    clean_text = payload.text.strip()
    if not clean_text:
        raise HTTPException(status_code=400, detail="Le champ 'text' ne peut pas être vide.")

    try:
        result = run_agent(clean_text)
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Erreur lors de l'appel à Gemini : {exc}") from exc

    return CommandResponse(
        text=clean_text,
        reply=result["reply"],
        tools_called=[ToolCallRecord(**t) for t in result["tools_called"]],
    )
