import json
import time
from typing import Any, Generator

import requests

from phantom.core.config import DEFAULT_OLLAMA_MODEL, DEFAULT_OLLAMA_URL
from phantom.core.database import get_setting
from phantom.core.logging import get_logger
from phantom.modules.ai.tools import (
    build_knowledge_context,
    build_projects_context,
    build_servers_context,
    build_system_context,
)

logger = get_logger("ai_provider")

# Short cache to avoid hitting /api/tags synchronously on every chat message
_STATUS_CACHE: tuple[float, bool, list[str]] = (0.0, False, [])
_STATUS_CACHE_TTL = 25.0


def get_ollama_base_url() -> str:
    """Return the configured or default Ollama host URL."""
    return get_setting("ollama_url", DEFAULT_OLLAMA_URL).strip() or DEFAULT_OLLAMA_URL


def check_ollama_status(force_refresh: bool = False) -> tuple[bool, list[str]]:
    """Test connection to local Ollama and return installed model tags (cached for 25s)."""
    global _STATUS_CACHE
    now = time.monotonic()
    cached_at, cached_online, cached_models = _STATUS_CACHE
    if not force_refresh and (now - cached_at) < _STATUS_CACHE_TTL:
        return cached_online, list(cached_models)

    url = f"{get_ollama_base_url()}/api/tags"
    try:
        resp = requests.get(url, timeout=1.5)
        if resp.status_code == 200:
            data = resp.json()
            models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
            _STATUS_CACHE = (now, True, models)
            return True, list(models)
    except Exception:
        pass

    _STATUS_CACHE = (now, False, [])
    return False, []


def clear_ollama_status_cache() -> None:
    """Invalidate the cached Ollama status check."""
    global _STATUS_CACHE
    _STATUS_CACHE = (0.0, False, [])


def generate_offline_response(prompt: str, context: dict[str, Any]) -> str:
    """Intelligent fallback assistant when local Ollama is offline or uninstalled."""
    p_lower = prompt.lower()

    # 1. Stored document matches take priority when relevant excerpts exist
    doc_ctx = context.get("knowledge", "")
    if doc_ctx and any(k in p_lower for k in ("doc", "document", "pdf", "summary", "summarize", "note", "page", "chapter", "find", "search")):
        return (
            f"### 📄 Document Search Results (Offline Mode)\n\n"
            f"{doc_ctx}\n\n"
            f"*Tip: Start Ollama (`ollama run qwen2.5-coder:3b` or `llama3.2:3b`) for full AI summarization.*"
        )

    # 2. Error / Exception analysis
    if any(k in p_lower for k in ("error", "exception", "traceback", "failed", "crash", "eaddrinuse")):
        return (
            f"### 🛠️ Diagnostic Assistant Analysis\n\n"
            f"**Common Failure Patterns Detected:**\n"
            f"1. **Port In Use (EADDRINUSE / WinError 10048):** Check the System & Ports tab to identify and free conflicting background processes.\n"
            f"2. **Missing Dependencies:** Verify that your project's virtual environment or `node_modules` is active.\n"
            f"3. **Path Traversal / Permissions:** Ensure file operations don't target locked Windows directories or restricted system roots.\n\n"
            f"*Tip: Start local Ollama for full log and traceback analysis.*"
        )

    # 3. Project inquiries
    if any(k in p_lower for k in ("project", "repo", "git", "codebase", "branch", "commit", "readme")):
        projects_txt = context.get("projects", build_projects_context())
        return (
            f"### 👻 Phantom Project Analysis\n\n"
            f"{projects_txt}\n\n"
            f"**Recommendation:** Open any project in your editor or manage its launch profiles in **Projects & Servers**."
        )

    # 4. System performance or hardware
    if any(k in p_lower for k in ("system", "cpu", "ram", "memory", "resource", "load", "stat")):
        sys_txt = context.get("system", build_system_context())
        return (
            f"### ⚡ Phantom System Diagnostics\n\n"
            f"{sys_txt}\n\n"
            f"**Status:** Hardware resources sampled in real-time via `psutil`."
        )

    # 5. Server or task inquiries
    if any(k in p_lower for k in ("server", "port", "run", "dev", "task", "service")):
        srv_txt = context.get("servers", build_servers_context())
        return (
            f"### 🚀 Phantom Server Status\n\n"
            f"{srv_txt}\n\n"
            f"**Tip:** Configure and launch tasks in the **Projects & Servers → Servers & Tasks** tab."
        )

    # 6. Return document matches if query happened to match stored docs
    if doc_ctx:
        return (
            f"### 📄 Matching Document Excerpts (Offline Mode)\n\n"
            f"{doc_ctx}\n\n"
            f"*(Local Ollama is offline. Start Ollama on {get_ollama_base_url()} for full answers.)*"
        )

    return (
        f"### 👻 Phantom Assistant (Local Mode)\n\n"
        f"I can inspect your coding projects, monitor CPU/RAM, check dev ports, and search stored documents.\n\n"
        f"**Quick Prompts to Try:**\n"
        f"• *'What projects do I have registered?'*\n"
        f"• *'Show my system health and open dev ports.'*\n"
        f"• *'Summarize my selected document.'*\n\n"
        f"*(Local Ollama is currently offline. Start Ollama on {get_ollama_base_url()} for full generation.)*"
    )


def stream_ai_chat(
    messages: list[dict[str, str]],
    model_name: str | None = None,
    attach_project: bool = True,
    attach_system: bool = True,
    attach_knowledge: bool = True,
    project_id: int | None = None,
    doc_id: int | None = None,
) -> Generator[str, None, None]:
    """Stream chat response from Ollama, or fallback to offline diagnostic engine."""
    online, available_models = check_ollama_status()
    last_user_msg = messages[-1]["content"] if messages else ""

    ctx: dict[str, str] = {}
    if attach_system:
        ctx["system"] = build_system_context()
    if attach_project:
        ctx["projects"] = build_projects_context(project_id=project_id)
        ctx["servers"] = build_servers_context()
    if attach_knowledge:
        ctx["knowledge"] = build_knowledge_context(last_user_msg, doc_id=doc_id)

    if not online:
        yield generate_offline_response(last_user_msg, ctx)
        return

    model = model_name or (available_models[0] if available_models else DEFAULT_OLLAMA_MODEL)

    system_prompt = (
        "You are Phantom AI, a fast local developer cockpit assistant on Windows. "
        "Help manage coding projects, diagnose server errors, and summarize stored documents with page citations. "
        "Be concise, technical, and actionable.\n\n"
    )
    if ctx:
        system_prompt += "--- CONTEXT FROM USER'S SYSTEM ---\n"
        for k, v in ctx.items():
            if v:
                system_prompt += f"\n[{k.upper()}]\n{v}\n"
        system_prompt += "----------------------------------\n"

    augmented_messages = [{"role": "system", "content": system_prompt}, *messages]

    url = f"{get_ollama_base_url()}/api/chat"
    payload = {
        "model": model,
        "messages": augmented_messages,
        "stream": True,
        "keep_alive": "15m",
        "options": {
            "num_ctx": 4096,
            "temperature": 0.2,
        },
    }

    try:
        # Split timeout: fast connect (3s), generous first-token/read (60s) for local model loading
        with requests.post(url, json=payload, stream=True, timeout=(3, 60)) as resp:
            if resp.status_code != 200:
                yield f"[Ollama Error {resp.status_code}]: Falling back to local diagnostic engine.\n\n"
                yield generate_offline_response(last_user_msg, ctx)
                return

            for line in resp.iter_lines():
                if line:
                    chunk = json.loads(line.decode("utf-8"))
                    token = chunk.get("message", {}).get("content", "")
                    if token:
                        yield token
                    if chunk.get("done", False):
                        break
    except Exception as exc:
        logger.warning("Ollama streaming error: %s. Using offline fallback.", exc)
        yield f"[Connection Notice: Ollama unreachable ({exc})]\n\n"
        yield generate_offline_response(last_user_msg, ctx)
