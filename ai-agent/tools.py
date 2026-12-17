"""Outils locaux 100 % gratuits pour l'agent IA de la bague connectée."""

from __future__ import annotations

import os
import warnings
from datetime import datetime
from pathlib import Path

try:
    from ddgs import DDGS  # type: ignore[import-not-found]
except ImportError:
    from duckduckgo_search import DDGS


BASE_DIR = Path(__file__).resolve().parent


def _resolve_notes_path() -> Path:
    """Retourne le chemin absolu du fichier Markdown des notes."""
    raw_path = os.getenv("NOTES_FILE", "notes.md")
    candidate = Path(raw_path)
    return candidate if candidate.is_absolute() else BASE_DIR / candidate


def save_note(content: str, category: str = "Note") -> str:
    """Sauvegarde une note, une idée, un rappel ou une tâche dans le fichier notes.md local.

    Utilise cet outil dès que l'utilisateur demande de noter, mémoriser,
    ajouter une tâche, créer un rappel ou enregistrer quelque chose.

    Args:
        content: Le texte de la note ou de la tâche à enregistrer.
        category: Catégorie courte (ex: "Note", "Tâche", "Rappel", "Idée", "Courses").
    """
    notes_path = _resolve_notes_path()
    notes_path.parent.mkdir(parents=True, exist_ok=True)

    if not notes_path.exists():
        notes_path.write_text("# Notes & Tâches\n\n", encoding="utf-8")

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    clean_category = category.strip() or "Note"
    clean_content = content.strip()
    entry = f"- [{timestamp}] **[{clean_category}]** {clean_content}\n"

    with notes_path.open("a", encoding="utf-8") as f:
        f.write(entry)

    return f"Note enregistrée dans {notes_path.name} : {entry.strip()}"


def web_search(query: str, max_results: int = 5) -> str:
    """Effectue une recherche web gratuite via DuckDuckGo.

    Utilise cet outil lorsque l'utilisateur pose une question nécessitant des
    informations récentes, factuelles, d'actualité, météo, prix ou recherche web.

    Args:
        query: La requête de recherche claire et concise.
        max_results: Nombre maximal de résultats à récupérer (entre 1 et 10).
    """
    limit = max(1, min(max_results, 10))
    try:
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                message=r".*duckduckgo_search.*renamed to.*ddgs.*",
                category=RuntimeWarning,
            )
            with DDGS() as ddgs:
                results = list(ddgs.text(query, max_results=limit))
    except Exception as exc:
        return f"Erreur lors de la recherche DuckDuckGo : {exc}"

    if not results:
        return f"Aucun résultat trouvé sur DuckDuckGo pour : {query}"

    formatted: list[str] = []
    for idx, item in enumerate(results, start=1):
        title = item.get("title", "Sans titre")
        href = item.get("href", "")
        body = item.get("body", "")
        formatted.append(f"{idx}. {title}\n   URL: {href}\n   Résumé: {body}")

    return "\n\n".join(formatted)


AVAILABLE_TOOLS = [save_note, web_search]
TOOL_REGISTRY = {fn.__name__: fn for fn in AVAILABLE_TOOLS}
