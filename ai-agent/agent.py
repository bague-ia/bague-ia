"""Orchestration de l'agent IA avec le SDK officiel google-genai (gemini-3.5-flash-lite)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types

from tools import AVAILABLE_TOOLS, TOOL_REGISTRY

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DEFAULT_MODEL = "gemini-3.5-flash-lite"
MAX_TOOL_TURNS = 5

SYSTEM_INSTRUCTION = (
    "Tu es l'assistant IA d'une bague connectée vocale. "
    "Tu reçois des phrases courtes issues d'une transcription vocale. "
    "Réponds de façon claire, directe et concise dans la langue de l'utilisateur "
    "(français par défaut). "
    "Utilise l'outil `save_note` dès que l'utilisateur veut noter, mémoriser, "
    "ajouter une tâche ou créer un rappel. "
    "Utilise l'outil `web_search` dès que l'utilisateur demande une information "
    "récente, factuelle ou nécessitant une recherche sur Internet."
)


def get_api_key() -> str:
    """Récupère la clé API Gemini depuis les variables d'environnement."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "collez_votre_cle_api_ici":
        raise RuntimeError(
            "GEMINI_API_KEY est absente ou invalide. "
            "Copiez ai-agent/.env.example vers ai-agent/.env et renseignez votre clé Google AI Studio."
        )
    return api_key


def run_agent(user_text: str) -> dict[str, Any]:
    """Envoie le texte à Gemini 2.5 Flash et exécute les outils demandés."""
    api_key = get_api_key()
    model_name = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL

    client = genai.Client(api_key=api_key)
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        tools=AVAILABLE_TOOLS,
        temperature=0.2,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )

    contents: list[types.Content] = [
        types.Content(role="user", parts=[types.Part.from_text(text=user_text)])
    ]
    tools_called: list[dict[str, Any]] = []

    response = client.models.generate_content(
        model=model_name,
        contents=contents,
        config=config,
    )

    for _ in range(MAX_TOOL_TURNS):
        if not response.function_calls:
            break

        if response.candidates and response.candidates[0].content:
            contents.append(response.candidates[0].content)

        tool_parts: list[types.Part] = []
        for fc in response.function_calls:
            func_name = fc.name or ""
            func_args = dict(fc.args) if fc.args else {}
            tool_fn = TOOL_REGISTRY.get(func_name)

            if tool_fn is None:
                result = f"Outil inconnu : {func_name}"
            else:
                try:
                    result = str(tool_fn(**func_args))
                except Exception as exc:
                    result = f"Erreur d'exécution de {func_name} : {exc}"

            tools_called.append(
                {
                    "name": func_name,
                    "args": func_args,
                    "result": result,
                }
            )
            tool_parts.append(
                types.Part.from_function_response(
                    name=func_name,
                    response={"result": result},
                )
            )

        contents.append(types.Content(role="user", parts=tool_parts))
        response = client.models.generate_content(
            model=model_name,
            contents=contents,
            config=config,
        )

    return {
        "reply": response.text or "",
        "tools_called": tools_called,
    }
