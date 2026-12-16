"""Concrete chat providers + AI settings management."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import httpx

from ...config import get_settings
from ...core.utils import AppError, new_id, utcnow, ValidationError
from ...db import get_db
from .base import AIProviderError, AIResult, PROVIDER_CATALOG, PROVIDER_IDS

DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"


def _client(timeout: float) -> httpx.Client:
    return httpx.Client(timeout=timeout)


@dataclass
class AISettings:
    user_id: str
    provider: str = "builtin"
    model: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    external_ai_consent: bool = False
    updated_at: str | None = None

    @property
    def is_external(self) -> bool:
        return self.provider == "openai_compatible"

    @property
    def uses_llm(self) -> bool:
        return self.provider in ("ollama", "openai_compatible")


def _normalize_base_url(url: str | None, default: str) -> str:
    value = (url or "").strip() or default
    if not value.lower().startswith(("http://", "https://")):
        raise ValidationError("Base URL must start with http:// or https://")
    return value.rstrip("/")


def get_ai_settings(user_id: str) -> AISettings:
    """Load settings for a user, applying environment overrides for credentials."""
    db = get_db()
    row = db.query_one("SELECT * FROM ai_settings WHERE user_id = ?", (user_id,))
    if not row:
        db.execute(
            "INSERT INTO ai_settings (user_id, provider, external_ai_consent, updated_at) VALUES (?, 'builtin', 0, ?)",
            (user_id, utcnow()),
        )
        row = db.query_one("SELECT * FROM ai_settings WHERE user_id = ?", (user_id,))
    settings = get_settings()
    ai = AISettings(
        user_id=user_id,
        provider=row["provider"] or "builtin",
        model=row["model"],
        base_url=row["base_url"],
        api_key=row["api_key"],
        external_ai_consent=bool(row["external_ai_consent"]),
        updated_at=row["updated_at"],
    )
    if ai.provider == "openai_compatible":
        if not ai.api_key and settings.env_openai_api_key:
            ai.api_key = settings.env_openai_api_key
        if not ai.base_url and settings.env_openai_base_url:
            ai.base_url = settings.env_openai_base_url
        if not ai.model and settings.env_openai_model:
            ai.model = settings.env_openai_model
    elif ai.provider == "ollama":
        if not ai.base_url and settings.env_ollama_base_url:
            ai.base_url = settings.env_ollama_base_url
        if not ai.model and settings.env_ollama_model:
            ai.model = settings.env_ollama_model
    return ai


def _public_provider() -> list[dict[str, Any]]:
    return [dict(p) for p in PROVIDER_CATALOG]


def public_ai_settings(user_id: str) -> dict[str, Any]:
    """AI settings safe to return to the client (secrets never included)."""
    ai = get_ai_settings(user_id)
    settings = get_settings()
    api_key = ai.api_key
    active_label = next((p["label"] for p in PROVIDER_CATALOG if p["id"] == ai.provider), ai.provider)
    effective_external = ai.provider == "openai_compatible"
    stored_key = (get_db().query_one("SELECT api_key FROM ai_settings WHERE user_id = ?", (user_id,)) or {}).get("api_key")
    if not api_key:
        key_source = None
    elif stored_key:
        key_source = "stored_locally"
    else:
        key_source = "environment"
    warnings: list[str] = []
    if effective_external and not ai.external_ai_consent:
        warnings.append(
            "An external provider is configured but consent is not granted. External AI features will fall back to the built-in engine until you consent."
        )
    if ai.provider == "ollama" and not ai.model:
        warnings.append("No Ollama model is selected. Choose a model in Settings → AI Provider.")
    if ai.provider == "openai_compatible" and not api_key:
        warnings.append("No API key is configured for the OpenAI-compatible provider. Add one in Settings → AI Provider.")
    env_overrides = {
        "openai_api_key": bool(settings.env_openai_api_key),
        "openai_base_url": bool(settings.env_openai_base_url),
        "openai_model": bool(settings.env_openai_model),
        "ollama_base_url": bool(settings.env_ollama_base_url),
        "ollama_model": bool(settings.env_ollama_model),
    }
    return {
        "active_provider": ai.provider,
        "active_label": active_label,
        "model": ai.model,
        "base_url": ai.base_url,
        "api_key_set": bool(api_key),
        "api_key_last4": api_key[-4:] if api_key and len(api_key) >= 4 else None,
        "api_key_source": key_source,
        "external_ai_consent": ai.external_ai_consent,
        "is_external_active": effective_external,
        "uses_llm": ai.uses_llm,
        "external_ai_ready": effective_external and ai.external_ai_consent and bool(api_key) and bool(ai.model),
        "warnings": warnings,
        "providers": _public_provider(),
        "env_overrides_present": env_overrides,
        "updated_at": ai.updated_at,
        "notes": [
            "The built-in engine is free and works fully offline for parsing, scoring, matching, gap analysis and grounded rewrite suggestions.",
            "Ollama runs open models locally at no API cost; resume text is sent only to the Ollama URL you configure.",
            "OpenAI-compatible endpoints are third-party services that may charge you. Calls are made only when you enable consent and trigger an AI-assisted action.",
            "API keys are stored locally in your Futurionyx database, are never returned by the API, and are never written to logs.",
        ],
    }


def update_ai_settings(user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    current = get_ai_settings(user_id)
    db = get_db()
    stored = db.query_one("SELECT * FROM ai_settings WHERE user_id = ?", (user_id,)) or {}
    provider = payload.get("provider", current.provider) or "builtin"
    if provider not in PROVIDER_IDS:
        raise ValidationError(f"Unknown AI provider '{provider}'. Choose one of: {', '.join(sorted(PROVIDER_IDS))}.")

    model = payload.get("model", current.model)
    base_url = payload.get("base_url", current.base_url)
    if isinstance(model, str):
        model = model.strip() or None
    if isinstance(base_url, str):
        base_url = base_url.strip() or None

    # API key handling: never echo the stored key; allow explicit clearing.
    api_key = stored.get("api_key")
    if payload.get("clear_api_key"):
        api_key = None
    elif payload.get("api_key"):
        api_key = str(payload["api_key"]).strip()
        if len(api_key) > 512:
            raise ValidationError("The API key is unexpectedly long.")

    external_consent = payload.get("external_ai_consent", current.external_ai_consent)
    if not isinstance(external_consent, bool):
        raise ValidationError("external_ai_consent must be true or false.")

    if provider == "builtin":
        model = None
        base_url = None
    elif provider == "ollama":
        base_url = _normalize_base_url(base_url, DEFAULT_OLLAMA_BASE_URL)
        if not model:
            raise ValidationError("Select an Ollama model name (for example llama3.2 or qwen2.5).")
    elif provider == "openai_compatible":
        base_url = _normalize_base_url(base_url, DEFAULT_OPENAI_BASE_URL)
        if not model:
            raise ValidationError("Enter the model name for your OpenAI-compatible provider (for example gpt-4o-mini).")
        env_key = get_settings().env_openai_api_key
        if not api_key and not env_key:
            raise ValidationError(
                "An API key is required for the OpenAI-compatible provider. Paste your key (stored locally) or set FUTURIONYX_OPENAI_API_KEY."
            )

    db.execute(
        "UPDATE ai_settings SET provider = ?, model = ?, base_url = ?, api_key = ?, external_ai_consent = ?, updated_at = ? WHERE user_id = ?",
        (provider, model, base_url, api_key, 1 if external_consent else 0, utcnow(), user_id),
    )
    return public_ai_settings(user_id)


# --------------------------------------------------------------------------- #
# Provider implementations
# --------------------------------------------------------------------------- #
class OpenAIChatProvider:
    id = "openai_compatible"
    label = "OpenAI-compatible API"
    is_external = True

    def __init__(self, base_url: str, api_key: str, model: str):
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.model = model

    def chat(self, system: str, prompt: str, max_tokens: int = 900) -> AIResult:
        timeout = get_settings().ai_timeout_seconds
        url = f"{self.base_url}/chat/completions"
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
            "max_tokens": max_tokens,
        }
        try:
            with _client(timeout) as client:
                response = client.post(url, json=body, headers={"Authorization": f"Bearer {self._api_key}"})
        except httpx.TimeoutException as exc:
            raise AIProviderError(f"The AI provider at {self.base_url} timed out after {int(timeout)}s. Try again or check that the service is reachable.", self.id) from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(f"Could not connect to the AI provider at {self.base_url}. Check the base URL and your network connection.", self.id) from exc
        if response.status_code >= 400:
            raise AIProviderError(self._friendly_error(response.status_code), self.id)
        try:
            data = response.json()
            text = data["choices"][0]["message"]["content"]
            if not isinstance(text, str):
                raise ValueError("content is not text")
        except Exception as exc:
            raise AIProviderError("The AI provider returned an unexpected response format.", self.id) from exc
        return AIResult(text=text, provider=self.id, model=self.model, generated_by=f"openai-compatible:{self.model}", is_external=True)

    @staticmethod
    def _friendly_error(status: int) -> str:
        if status in (401, 403):
            return f"The AI provider rejected the API key (HTTP {status}). Check your credentials in Settings → AI Provider."
        if status == 404:
            return "The configured model or endpoint was not found (HTTP 404). Check the model name and base URL."
        if status == 429:
            return "The AI provider rate-limited the request (HTTP 429) or your account has no remaining quota. Check your plan or try again later."
        if status == 402:
            return "The AI provider reports insufficient credits (HTTP 402)."
        if status >= 500:
            return f"The AI provider returned a server error (HTTP {status}). Try again later."
        return f"The AI provider rejected the request (HTTP {status}). Check your model and provider settings."

    def test(self) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            result = self.chat("You are a connectivity test.", "Reply with the single word: OK", max_tokens=8)
            latency = int((time.perf_counter() - started) * 1000)
            return {"ok": True, "message": f"Connected to {self.model}. The provider replied: {result.text.strip()[:40] or 'OK'}", "latency_ms": latency, "cost_notice": "This test made one small request to the external provider, which may be billable on your account."}
        except AIProviderError as exc:
            return {"ok": False, "message": exc.message, "latency_ms": int((time.perf_counter() - started) * 1000)}


class OllamaChatProvider:
    id = "ollama"
    label = "Ollama (local models)"
    is_external = False

    def __init__(self, base_url: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.model = model

    def chat(self, system: str, prompt: str, max_tokens: int = 900) -> AIResult:
        timeout = get_settings().ai_timeout_seconds
        url = f"{self.base_url}/api/chat"
        body = {
            "model": self.model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "options": {"temperature": 0.2, "num_predict": max_tokens},
        }
        try:
            with _client(timeout) as client:
                response = client.post(url, json=body)
        except httpx.TimeoutException as exc:
            raise AIProviderError(f"Ollama at {self.base_url} timed out after {int(timeout)}s. Local models can be slow on first load — try again or use a smaller model.", self.id) from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(f"Could not connect to Ollama at {self.base_url}. Make sure Ollama is installed and running (`ollama serve`).", self.id) from exc
        if response.status_code == 404:
            raise AIProviderError(f"Ollama does not have the model '{self.model}'. Pull it first with `ollama pull {self.model}`.", self.id)
        if response.status_code >= 400:
            raise AIProviderError(f"Ollama returned an error (HTTP {response.status_code}). Check the model name and Ollama logs.", self.id)
        try:
            data = response.json()
            text = data["message"]["content"]
            if not isinstance(text, str):
                raise ValueError("content is not text")
        except Exception as exc:
            raise AIProviderError("Ollama returned an unexpected response format.", self.id) from exc
        return AIResult(text=text, provider=self.id, model=self.model, generated_by=f"ollama:{self.model}", is_external=False)

    def test(self) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            with _client(min(get_settings().ai_timeout_seconds, 20)) as client:
                response = client.get(f"{self.base_url}/api/tags")
            if response.status_code >= 400:
                return {"ok": False, "message": f"Ollama responded with HTTP {response.status_code}.", "latency_ms": int((time.perf_counter() - started) * 1000)}
            models = [m.get("name") for m in response.json().get("models", []) if isinstance(m, dict)]
            installed = any((m or "").split(":")[0] == self.model.split(":")[0] for m in models)
            latency = int((time.perf_counter() - started) * 1000)
            if not installed:
                return {"ok": False, "message": f"Ollama is reachable, but model '{self.model}' was not found. Installed models: {', '.join(models) or 'none'}. Run `ollama pull {self.model}`.", "latency_ms": latency, "models": models}
            return {"ok": True, "message": f"Ollama is reachable and model '{self.model}' is installed.", "latency_ms": latency, "models": models}
        except httpx.TimeoutException:
            return {"ok": False, "message": f"Ollama at {self.base_url} timed out.", "latency_ms": int((time.perf_counter() - started) * 1000)}
        except httpx.HTTPError:
            return {"ok": False, "message": f"Could not connect to Ollama at {self.base_url}. Make sure it is running (`ollama serve`).", "latency_ms": int((time.perf_counter() - started) * 1000)}


def build_provider(ai: AISettings, require_consent: bool = True):
    """Create the configured chat provider, or None for the built-in engine.

    ``require_consent`` gates features that send resume/career data to external
    providers. The connectivity test passes ``False`` because it sends only a
    generic "Reply with OK" probe — never resume or profile content.
    """
    if ai.provider == "ollama":
        if not ai.model:
            raise AIProviderError("No Ollama model is configured.", "ollama")
        return OllamaChatProvider(ai.base_url or DEFAULT_OLLAMA_BASE_URL, ai.model)
    if ai.provider == "openai_compatible":
        if require_consent and not ai.external_ai_consent:
            raise AIProviderError(CONSENT_MESSAGE_FALLBACK, "openai_compatible")
        if not ai.api_key or not ai.model:
            raise AIProviderError("The OpenAI-compatible provider is missing an API key or model name. Check Settings → AI Provider.", "openai_compatible")
        return OpenAIChatProvider(ai.base_url or DEFAULT_OPENAI_BASE_URL, ai.api_key, ai.model)
    return None


CONSENT_MESSAGE_FALLBACK = (
    "Sending resume or career data to an external AI provider requires your explicit consent. "
    "Enable 'Allow external AI processing' in Settings → AI Provider, or keep using the built-in engine."
)


def test_ai_connection(user_id: str) -> dict[str, Any]:
    ai = get_ai_settings(user_id)
    if ai.provider == "builtin":
        return {"ok": True, "message": "The built-in engine is ready. It runs locally and makes no external calls.", "latency_ms": 0}
    try:
        # Connectivity tests send only a generic probe (no resume or profile data),
        # so they may run before external-processing consent is granted.
        provider = build_provider(ai, require_consent=False)
        return provider.test()
    except AIProviderError as exc:
        return {"ok": False, "message": exc.message, "latency_ms": 0}


def try_llm_json(user_id: str, system: str, prompt: str, max_tokens: int = 1200) -> dict[str, Any]:
    """Attempt a JSON LLM call using the configured provider.

    Returns a dict:
      {"ok": bool, "data": dict|None, "generated_by": str, "note": str|None}
    Never raises for configuration/consent/provider failures — callers fall back
    to deterministic logic and surface ``note`` to the user.
    """
    from .base import extract_json_object

    ai = get_ai_settings(user_id)
    if ai.provider == "builtin":
        return {"ok": False, "data": None, "generated_by": "builtin", "note": None, "skipped": True}
    try:
        provider = build_provider(ai)
        result = provider.chat(system, prompt, max_tokens=max_tokens)
        data = extract_json_object(result.text)
        return {"ok": True, "data": data, "generated_by": result.generated_by, "note": None}
    except AIProviderError as exc:
        note = str(exc.message)
        if ai.provider == "openai_compatible" and not ai.external_ai_consent:
            note = "External AI was skipped because consent is not granted in Settings → AI Provider. Used the built-in deterministic engine instead."
        else:
            note = f"AI provider unavailable ({note}). Used the built-in deterministic engine instead."
        return {"ok": False, "data": None, "generated_by": "builtin", "note": note}
    except Exception as exc:  # defensive: never leak secrets or crash the feature
        return {"ok": False, "data": None, "generated_by": "builtin", "note": f"AI provider call failed ({type(exc).__name__}). Used the built-in deterministic engine instead."}
