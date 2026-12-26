import json
import re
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


def get_ollama_base_url() -> str:
    """Return the configured or default Ollama host URL."""
    return get_setting("ollama_url", DEFAULT_OLLAMA_URL).strip() or DEFAULT_OLLAMA_URL


def check_ollama_status() -> tuple[bool, list[str]]:
    """Test connection to local Ollama and return list of installed model tags."""
    url = f"{get_ollama_base_url()}/api/tags"
    try:
        resp = requests.get(url, timeout=1.5)
        if resp.status_code == 200:
            data = resp.json()
            models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
            return True, models
    except Exception:
        pass
    return False, []


def generate_offline_response(prompt: str, context: dict[str, Any]) -> str:
    """Intelligent fallback assistant when local Ollama is offline or uninstalled."""
    p_lower = prompt.lower()

    # 1. Error / Exception analysis
    if any(k in p_lower for k in ("error", "exception", "traceback", "failed", "crash", "eaddrinuse")):
        return (
            f"### 🛠️ Diagnostic Assistant Analysis\n\n"
            f"**Common Failure Patterns Detected:**\n"
            f"1. **Port In Use (EADDRINUSE / WinError 10048):** Check the Dev Port Inspector in Phantom to identify and stop conflicting background processes.\n"
            f"2. **Missing Dependencies:** Verify that your project's virtual environment or `node_modules` is active.\n"
            f"3. **Path Traversal / Permissions:** Ensure file operations don't target locked Windows directories or restricted system roots.\n\n"
            f"*Tip: If you start a local Ollama instance (`ollama run llama3`), Phantom will switch to full generative model inference automatically!*"
        )

    # 2. Project inquiries
    if any(k in p_lower for k in ("project", "repo", "git", "codebase", "branch")):
        projects_txt = context.get("projects", build_projects_context())
        return (
            f"### 👻 Phantom Project Analysis\n\n"
            f"{projects_txt}\n\n"
            f"**Recommendation:** You can open any project in your preferred editor or launch its configured development commands directly from the Projects page."
        )

    # 3. System performance or hardware
    if any(k in p_lower for k in ("system", "cpu", "ram", "memory", "resource", "load", "stat")):
        sys_txt = context.get("system", build_system_context())
        return (
            f"### ⚡ Phantom System Diagnostics\n\n"
            f"{sys_txt}\n\n"
            f"**Status:** Hardware resources sampled in real-time via `psutil`. Open ports and processes can be inspected in detail on the System Monitor page."
        )

    # 4. Server or task inquiries
    if any(k in p_lower for k in ("server", "port", "run", "dev", "task", "service")):
        srv_txt = context.get("servers", build_servers_context())
        return (
            f"### 🚀 Phantom Server Status\n\n"
            f"{srv_txt}\n\n"
            f"**Tip:** Launch profiles with port-conflict detection can be defined and launched under the Server Control page."
        )

    # 5. General developer query
    return (
        f"### 👻 Phantom Assistant (Local Mode)\n\n"
        f"I am Phantom's built-in developer assistant. I can inspect your local coding projects, monitor CPU/RAM, check active dev ports, search college documents, and guide your workflows.\n\n"
        f"**Quick Prompts to Try:**\n"
        f"• *'What projects do I have registered?'*\n"
        f"• *'Show my system health and open dev ports.'*\n"
        f"• *'Are any servers running right now?'*\n\n"
        f"*(Local Ollama is currently offline. Start Ollama on {get_ollama_base_url()} to enable arbitrary natural language generation.)*"
    )


def stream_ai_chat(
    messages: list[dict[str, str]],
    model_name: str | None = None,
    attach_project: bool = True,
    attach_system: bool = True,
    attach_knowledge: bool = True,
) -> Generator[str, None, None]:
    """Stream chat response from Ollama, or fallback to offline diagnostic engine."""
    online, available_models = check_ollama_status()
    last_user_msg = messages[-1]["content"] if messages else ""

    # Build context
    ctx = {}
    if attach_system:
        ctx["system"] = build_system_context()
    if attach_project:
        ctx["projects"] = build_projects_context()
        ctx["servers"] = build_servers_context()
    if attach_knowledge:
        ctx["knowledge"] = build_knowledge_context(last_user_msg)

    if not online:
        yield generate_offline_response(last_user_msg, ctx)
        return

    # Use specified model or first available or default
    model = model_name or (available_models[0] if available_models else DEFAULT_OLLAMA_MODEL)

    # Build prompt messages including injected context
    augmented_messages = []
    system_prompt = (
        "You are Phantom AI, an intelligent developer cockpit assistant on Windows. "
        "You help manage coding projects, monitor system health, diagnose build/server errors, "
        "and retrieve study documents. Be concise, technical, and actionable.\n\n"
    )
    if ctx:
        system_prompt += "--- CONTEXT FROM USER'S SYSTEM ---\n"
        for k, v in ctx.items():
            if v:
                system_prompt += f"\n[{k.upper()}]\n{v}\n"
        system_prompt += "----------------------------------\n"

    augmented_messages.append({"role": "system", "content": system_prompt})
    augmented_messages.extend(messages)

    url = f"{get_ollama_base_url()}/api/chat"
    payload = {
        "model": model,
        "messages": augmented_messages,
        "stream": True,
    }

    try:
        with requests.post(url, json=payload, stream=True, timeout=10) as resp:
            if resp.status_code != 200:
                yield f"[Ollama Error {resp.status_code}]: Falling back to local diagnostic engine.\n\n"
                yield generate_offline_response(last_user_msg, ctx)
                return

            for line in resp.iter_lines():
                if line:
                    chunk = json.loads(line.decode("utf-8"))
                    msg = chunk.get("message", {})
                    token = msg.get("content", "")
                    if token:
                        yield token
                    if chunk.get("done", False):
                        break
    except Exception as exc:
        logger.warning("Ollama streaming error: %s. Using offline fallback.", exc)
        yield f"[Connection Notice: Ollama unreachable ({exc})]\n\n"
        yield generate_offline_response(last_user_msg, ctx)
