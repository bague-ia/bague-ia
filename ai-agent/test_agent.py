"""Script de test terminal pour valider l'Étape 1 (/ai-agent).

Exemples d'utilisation :
  python test_agent.py
  python test_agent.py --prompt "Note que je dois acheter du café demain"
  python test_agent.py --url http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


DEFAULT_TESTS = [
    (
        "Test 1 — Outil save_note",
        "Ajoute une tâche pour demain : acheter des piles CR2032 et du café.",
        "save_note",
    ),
    (
        "Test 2 — Outil web_search",
        "Fais une recherche web sur les caractéristiques du Seeed Studio XIAO nRF52840 Sense.",
        "web_search",
    ),
]


def send_command(text: str, server_url: str | None) -> dict[str, Any]:
    """Envoie la commande au serveur FastAPI (live via HTTP ou in-process via TestClient)."""
    payload = {"text": text}
    if server_url:
        import httpx

        url = f"{server_url.rstrip('/')}/command"
        resp = httpx.post(url, json=payload, timeout=60.0)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code} : {resp.text}")
        return resp.json()

    from fastapi.testclient import TestClient
    from main import app

    with TestClient(app) as client:
        resp = client.post("/command", json=payload)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code} : {resp.text}")
        return resp.json()


def print_result(label: str, prompt: str, data: dict[str, Any]) -> None:
    """Affiche proprement la commande, les outils exécutés et la réponse."""
    print("=" * 70)
    print(label)
    print(f"Commande envoyée : {prompt}")
    tools_called = data.get("tools_called", [])
    if tools_called:
        print(f"Outils exécutés ({len(tools_called)}) :")
        for t in tools_called:
            preview = str(t.get("result", "")).replace("\n", " ")
            if len(preview) > 160:
                preview = preview[:160] + "..."
            print(f"  - {t.get('name')}({t.get('args')}) -> {preview}")
    else:
        print("Outils exécutés : aucun")

    print(f"Réponse Gemini :\n{data.get('reply', '')}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Test CLI de l'agent IA (/ai-agent)")
    parser.add_argument(
        "--prompt",
        type=str,
        default=None,
        help="Commande personnalisée à envoyer à l'agent.",
    )
    parser.add_argument(
        "--url",
        type=str,
        default=None,
        help="URL d'un serveur uvicorn déjà lancé (ex: http://127.0.0.1:8000). "
        "Si omis, utilise FastAPI TestClient directement.",
    )
    args = parser.parse_args()

    if not args.url:
        from agent import get_api_key

        try:
            get_api_key()
        except RuntimeError as exc:
            print(f"[ERREUR CONFIG] {exc}", file=sys.stderr)
            return 1

    if args.prompt:
        try:
            data = send_command(args.prompt, args.url)
            print_result("Test personnalisé", args.prompt, data)
            return 0
        except Exception as exc:
            print(f"[ERREUR] {exc}", file=sys.stderr)
            return 1

    all_passed = True
    for label, prompt, expected_tool in DEFAULT_TESTS:
        try:
            data = send_command(prompt, args.url)
            print_result(label, prompt, data)
            called_names = [t.get("name") for t in data.get("tools_called", [])]
            if expected_tool in called_names:
                print(f"[OK] L'outil '{expected_tool}' a bien été déclenché.")
            else:
                print(
                    f"[ATTENTION] Outil attendu '{expected_tool}', reçu : {called_names}"
                )
                all_passed = False
        except Exception as exc:
            print(f"[ERREUR] {label} : {exc}", file=sys.stderr)
            all_passed = False

    notes_path = BASE_DIR / "notes.md"
    if notes_path.exists():
        print("=" * 70)
        print(f"Contenu actuel de {notes_path.name} :")
        print(notes_path.read_text(encoding="utf-8").strip())

    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
