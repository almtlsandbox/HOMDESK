"""Connecteurs vers les modèles de langage, locaux ou infonuagiques.

Aucune dépendance externe : seulement urllib. Fournisseurs :
- ollama    : modèle local (http://localhost:11434)
- lmstudio  : modèle local, API compatible OpenAI (http://localhost:1234)
- anthropic : Claude (clé API)
- openai    : GPT (clé API)
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

PROVIDERS = {
    "search": {"label": "Recherche seule (sans IA)", "local": True},
    "ollama": {"label": "Ollama (local)", "local": True},
    "lmstudio": {"label": "LM Studio (local)", "local": True},
    "anthropic": {"label": "Claude (Anthropic)", "local": False},
    "openai": {"label": "GPT (OpenAI)", "local": False},
}


class LLMError(Exception):
    pass


def _post(url: str, payload: dict, headers: dict, timeout: int) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers}, method="POST")
    return _send(req, timeout)


def _get(url: str, headers: dict, timeout: int) -> dict:
    return _send(urllib.request.Request(url, headers=headers, method="GET"), timeout)


def _send(req, timeout):
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:500]
        raise LLMError(f"HTTP {exc.code} : {body}") from exc
    except urllib.error.URLError as exc:
        raise LLMError(f"Connexion impossible à {req.full_url} : {exc.reason}") from exc
    except TimeoutError as exc:
        raise LLMError("Délai dépassé") from exc


def model_for(provider: str, cfg, model: str | None) -> str:
    if model:
        return model
    return {
        "ollama": cfg.ollama_model,
        "lmstudio": cfg.lmstudio_model,
        "anthropic": cfg.anthropic_model,
        "openai": cfg.openai_model,
    }.get(provider, "")


def chat(provider: str, cfg, system: str, messages: list[dict], model: str | None = None,
         json_mode: bool = False, max_tokens: int = 1500) -> str:
    """messages = [{'role': 'user'|'assistant', 'content': str}]
    json_mode : demande une réponse JSON (objet) quand le fournisseur le permet."""
    model = model_for(provider, cfg, model)
    t = cfg.llm_timeout
    if provider == "ollama":
        payload = {"model": model, "stream": False,
                   "messages": [{"role": "system", "content": system}] + messages,
                   "options": {"num_ctx": 16384}}
        if json_mode:
            payload["format"] = "json"
        r = _post(cfg.ollama_url.rstrip("/") + "/api/chat", payload, {}, t)
        return r.get("message", {}).get("content", "")
    if provider in ("lmstudio", "openai"):
        if provider == "openai":
            if not cfg.openai_api_key:
                raise LLMError("Clé API OpenAI manquante (Réglages).")
            base, headers = "https://api.openai.com", {"Authorization": f"Bearer {cfg.openai_api_key}"}
        else:
            base, headers = cfg.lmstudio_url.rstrip("/"), {}
        payload = {"messages": [{"role": "system", "content": system}] + messages}
        if model:
            payload["model"] = model
        if json_mode and provider == "openai":
            payload["response_format"] = {"type": "json_object"}
        r = _post(base + "/v1/chat/completions", payload, headers, t)
        return r["choices"][0]["message"]["content"]
    if provider == "anthropic":
        if not cfg.anthropic_api_key:
            raise LLMError("Clé API Anthropic manquante (Réglages).")
        r = _post("https://api.anthropic.com/v1/messages",
                  {"model": model, "max_tokens": max_tokens, "system": system, "messages": messages},
                  {"x-api-key": cfg.anthropic_api_key, "anthropic-version": "2023-06-01"}, t)
        return "".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text")
    raise LLMError(f"Fournisseur inconnu : {provider}")


def list_models(provider: str, cfg) -> list[str]:
    t = 8
    if provider == "ollama":
        r = _get(cfg.ollama_url.rstrip("/") + "/api/tags", {}, t)
        return [m["name"] for m in r.get("models", [])]
    if provider == "lmstudio":
        r = _get(cfg.lmstudio_url.rstrip("/") + "/v1/models", {}, t)
        return [m["id"] for m in r.get("data", [])]
    if provider == "openai":
        if not cfg.openai_api_key:
            raise LLMError("Clé API OpenAI manquante.")
        r = _get("https://api.openai.com/v1/models", {"Authorization": f"Bearer {cfg.openai_api_key}"}, t)
        return sorted(m["id"] for m in r.get("data", []) if m["id"].startswith(("gpt", "o")))
    if provider == "anthropic":
        if not cfg.anthropic_api_key:
            raise LLMError("Clé API Anthropic manquante.")
        r = _get("https://api.anthropic.com/v1/models",
                 {"x-api-key": cfg.anthropic_api_key, "anthropic-version": "2023-06-01"}, t)
        return [m["id"] for m in r.get("data", [])]
    return []
