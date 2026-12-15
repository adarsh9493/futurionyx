"""AI provider abstraction layer.

Futurionyx never hardcodes a single model or vendor. Three provider kinds are
supported:

* ``builtin``          — deterministic engine that runs locally and costs nothing.
* ``ollama``           — local generative models served by Ollama.
* ``openai_compatible``— any OpenAI-compatible chat completions endpoint using a
                         user-provided API key (may incur the provider's charges).

External providers are only contacted when the user has explicitly configured
them AND granted consent. No paid API call is ever made silently.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Protocol


class AIProviderError(Exception):
    """Raised when a provider call fails. Messages must never contain secrets."""

    def __init__(self, message: str, provider: str = ""):
        super().__init__(message)
        self.message = message
        self.provider = provider


CONSENT_MESSAGE = (
    "Sending resume or career data to an external AI provider requires your explicit consent. "
    "Enable 'Allow external AI processing' in Settings → AI Provider, or keep using the built-in "
    "engine (free, local, no data leaves this machine)."
)


@dataclass
class AIResult:
    text: str
    provider: str
    model: str | None
    generated_by: str
    is_external: bool


class ChatProvider(Protocol):
    id: str
    label: str
    model: str | None
    is_external: bool

    def chat(self, system: str, prompt: str, max_tokens: int = 900) -> AIResult: ...


PROVIDER_CATALOG: list[dict[str, Any]] = [
    {
        "id": "builtin",
        "label": "Futurionyx Built-in Engine",
        "kind": "builtin",
        "requires_api_key": False,
        "is_local": True,
        "may_cost_money": False,
        "description": (
            "Free, deterministic analysis and rewriting that runs entirely on this machine. "
            "No external calls, no API key, no cost. Used for parsing, scoring, matching, gap "
            "analysis and grounded rewrite suggestions."
        ),
    },
    {
        "id": "ollama",
        "label": "Ollama (local models)",
        "kind": "local_llm",
        "requires_api_key": False,
        "is_local": True,
        "may_cost_money": False,
        "description": (
            "Run open models on your own computer through Ollama (e.g. llama3.2, qwen2.5, mistral). "
            "Free, but requires Ollama installed and running. Your resume text is sent only to "
            "localhost."
        ),
    },
    {
        "id": "openai_compatible",
        "label": "OpenAI-compatible API",
        "kind": "external_llm",
        "requires_api_key": True,
        "is_local": False,
        "may_cost_money": True,
        "description": (
            "Connect any OpenAI-compatible chat completions endpoint (OpenAI, OpenRouter, Groq, "
            "Together, LM Studio server, vLLM, etc.) with your own API key. These providers may "
            "charge you per token — Futurionyx never makes a call without your consent."
        ),
    },
]

PROVIDER_IDS = {p["id"] for p in PROVIDER_CATALOG}


def extract_json_object(text: str) -> dict[str, Any]:
    """Parse a JSON object from an LLM response, tolerating code fences."""
    raw = (text or "").strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        value = json.loads(raw)
        if isinstance(value, dict):
            return value
        raise ValueError("not an object")
    except (ValueError, TypeError):
        pass
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end > start:
        try:
            value = json.loads(raw[start:end + 1])
            if isinstance(value, dict):
                return value
        except (ValueError, TypeError):
            pass
    raise AIProviderError("The AI provider returned a response that was not valid JSON.")
