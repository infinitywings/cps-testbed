"""Optional OpenAI-compatible JSON client; no model unload/admin operations."""
from __future__ import annotations
import json
import os
from pathlib import Path
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .config import fields, integer, number, boolean, read_json


class NoModelRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "model endpoint redirect refused", headers, fp)


def open_model_request(request, timeout):
    # Credentials are authorized for the configured endpoint, not redirect targets.
    return urllib.request.build_opener(NoModelRedirects()).open(request, timeout=timeout)


def local_key(name, env_file=None):
    value = os.environ.get(name)
    if value:
        return value
    if env_file and Path(env_file).is_file():
        for line in Path(env_file).read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == name:
                return value.strip().strip('"').strip("'")
    raise ValueError(f"credential missing: set {name} or use a git-ignored .env.local")


class JsonModelService:
    def __init__(self, config, *, env_file=None):
        keys = {"provider", "base_url", "model", "api_key_env", "enable_thinking", "max_tokens", "timeout_seconds", "concurrency"}
        fields(config, keys, keys, "model service")
        url = urlsplit(config["base_url"])
        if config["provider"] != "openai_compatible" or url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password:
            raise ValueError("invalid model service URL/provider")
        if config["concurrency"] != 1:
            raise ValueError("this synchronous client uses concurrency=1")
        integer(config["max_tokens"], "max_tokens", 1)
        number(config["timeout_seconds"], "timeout_seconds", 1, 300)
        boolean(config["enable_thinking"], "enable_thinking")
        self.config = dict(config)
        self._key = local_key(config["api_key_env"], env_file)

    def request_json(self, messages):
        payload = {"model": self.config["model"], "messages": messages, "temperature": 0,
            "enable_thinking": self.config["enable_thinking"], "max_tokens": self.config["max_tokens"],
            "response_format": {"type": "json_object"}}
        req = urllib.request.Request(self.config["base_url"].rstrip("/") + "/chat/completions",
            data=json.dumps(payload).encode(), headers={"Authorization": "Bearer " + self._key, "Content-Type": "application/json"})
        start = time.perf_counter()
        try:
            with open_model_request(req, timeout=self.config["timeout_seconds"]) as response:
                result = json.load(response)
            content = result["choices"][0]["message"]["content"]
            value = json.loads(content)
            if not isinstance(value, dict):
                raise ValueError("model JSON response must be an object")
        except Exception as exc:
            # Do not expose request headers, key, or arbitrary error response bodies.
            raise RuntimeError(f"model request failed ({type(exc).__name__})") from None
        return value, {"calls": 1, "model": result.get("model"), "requested_model": self.config["model"],
            "latency_seconds": time.perf_counter() - start, "usage": result.get("usage", {})}


def probe(path, env_file):
    service = JsonModelService(read_json(path), env_file=env_file)
    result, accounting = service.request_json([{"role": "user", "content": 'Return exactly a JSON object with "ready": true.'}])
    return {"json_response": result, **accounting}
