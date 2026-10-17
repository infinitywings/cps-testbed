"""Optional OpenAI-compatible JSON client; no model unload/admin operations."""
from __future__ import annotations
import json
import os
from pathlib import Path
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .config import fields, integer, number, boolean, read_json, parse_json


class ModelRequestError(RuntimeError):
    def __init__(self, reason, accounting):
        super().__init__(reason)
        self.accounting = accounting


def validate_service(config):
    keys = {"provider", "base_url", "model", "api_key_env", "enable_thinking", "max_tokens", "timeout_seconds", "concurrency"}
    fields(config, keys, keys, "model service")
    for key in ("base_url", "model", "api_key_env"):
        if not isinstance(config[key], str) or not config[key]:
            raise ValueError(f"model service {key} must be a nonempty string")
    url = urlsplit(config["base_url"])
    if (config["provider"] != "openai_compatible" or url.scheme not in {"http", "https"}
            or not url.hostname or url.username or url.password or url.query or url.fragment):
        raise ValueError("invalid model service URL/provider")
    if type(config["concurrency"]) is not int or config["concurrency"] != 1:
        raise ValueError("this synchronous client uses concurrency=1")
    integer(config["max_tokens"], "max_tokens", 1)
    number(config["timeout_seconds"], "timeout_seconds", 1, 300)
    boolean(config["enable_thinking"], "enable_thinking")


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
        validate_service(config)
        self.config = dict(config)
        self._key = local_key(config["api_key_env"], env_file)

    def request_json(self, messages, *, seed=None):
        payload = {"model": self.config["model"], "messages": messages, "temperature": 0,
            "enable_thinking": self.config["enable_thinking"], "max_tokens": self.config["max_tokens"],
            "response_format": {"type": "json_object"}}
        if seed is not None:
            payload["seed"] = integer(seed, "model seed")
        req = urllib.request.Request(self.config["base_url"].rstrip("/") + "/chat/completions",
            data=json.dumps(payload).encode(), headers={"Authorization": "Bearer " + self._key, "Content-Type": "application/json"})
        start = time.perf_counter()
        accounting = {"calls": 1, "requested_model": self.config["model"], "model": None,
                      "usage": {}, "response_content": None, "finish_reason": None,
                      "completion_token_reservation": self.config["max_tokens"]}
        try:
            with open_model_request(req, timeout=self.config["timeout_seconds"]) as response:
                result = json.load(response)
            choice = result["choices"][0]
            content = choice["message"]["content"]
            accounting.update(model=result.get("model"), response_content=content,
                              finish_reason=choice.get("finish_reason"))
            # Preserve known usage even if content is malformed or truncated.
            for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
                value = result.get("usage", {}).get(key)
                if type(value) is int and value >= 0:
                    accounting["usage"][key] = value
            if "reasoning_content" in choice["message"]:
                accounting["reasoning_content"] = choice["message"]["reasoning_content"]
            if accounting["model"] != self.config["model"]:
                raise ValueError("model identity mismatch")
            if accounting["finish_reason"] in {"length", "content_filter", "tool_calls"}:
                raise ValueError("model did not finish a JSON plan normally")
            value = parse_json(content, "model response")
            if not isinstance(value, dict):
                raise ValueError("model JSON response must be an object")
        except Exception as exc:
            # Do not expose request headers, key, or arbitrary error response bodies.
            accounting["latency_seconds"] = time.perf_counter() - start
            raise ModelRequestError(f"model request failed ({type(exc).__name__})", accounting) from None
        accounting["latency_seconds"] = time.perf_counter() - start
        return value, accounting


def probe(path, env_file):
    service = JsonModelService(read_json(path), env_file=env_file)
    result, accounting = service.request_json([{"role": "user", "content": 'Return exactly a JSON object with "ready": true.'}])
    return {"json_response": result, **accounting}
