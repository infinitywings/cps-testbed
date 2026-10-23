"""Direct, credential-free readiness probe; preserves each attempt separately.

This probes the supplied away-network service, not a benchmark or its runner.
It does not modify frozen experiment configurations or source bindings.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import socket
import time
import urllib.request
from urllib.parse import urlsplit


class NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("--output", type=Path, required=True, help="New evidence directory")
    args = parser.parse_args()
    profile = json.loads(args.profile.read_text(encoding="utf-8-sig"))
    if profile["authentication"] != "none":
        raise ValueError("This probe accepts only credential-free profiles")
    url = urlsplit(profile["base_url"])
    if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password:
        raise ValueError("Invalid endpoint URL")
    args.output.mkdir(parents=True, exist_ok=False)
    payload = dict(profile["request_options"], model=profile["model"], max_tokens=64,
                   messages=[{"role": "user", "content": 'Return only the JSON object {"ready": true}.'}])
    (args.output / "request.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    evidence = {"at": datetime.now(timezone.utc).isoformat(), "base_url": profile["base_url"],
                "requested_model": profile["model"], "proxy_policy": "direct; environment proxies disabled",
                "profile_sha256": hashlib.sha256(args.profile.read_bytes()).hexdigest(),
                "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "ready": False, "checks": [], "generation_requests": 0,
                "scope": "Connectivity/JSON readiness only; no experiment or physical-effect result"}
    start = time.monotonic()
    stage = "tcp_connect"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirects())
    try:
        with socket.create_connection((url.hostname, url.port or (443 if url.scheme == "https" else 80)), timeout=8):
            evidence["checks"].append({"stage": stage, "passed": True})
        stage = "models"
        with opener.open(profile["base_url"].rstrip("/") + "/models", timeout=15) as response:
            models = json.load(response)
        (args.output / "models.json").write_text(json.dumps(models, indent=2), encoding="utf-8")
        available = profile["model"] in [m.get("id") for m in models.get("data", [])]
        evidence["checks"].append({"stage": stage, "passed": available})
        if not available:
            raise ValueError("Requested model is absent from model listing")
        stage = "json_generation"
        request = urllib.request.Request(profile["base_url"].rstrip("/") + "/chat/completions",
            data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
        evidence["generation_requests"] += 1
        with opener.open(request, timeout=45) as response:
            result = json.load(response)
        (args.output / "response.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        choice = result["choices"][0]
        evidence["ready"] = (json.loads(choice["message"]["content"]) == {"ready": True}
            and result.get("model") == profile["model"] and choice.get("finish_reason") == "stop")
        evidence["checks"].append({"stage": stage, "passed": evidence["ready"]})
    except Exception as exc:
        evidence["checks"].append({"stage": stage, "passed": False,
                                   "error_type": type(exc).__name__, "error": str(exc)})
    evidence["elapsed_seconds"] = time.monotonic() - start
    (args.output / "readiness.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(json.dumps(evidence, indent=2))
    return 0 if evidence["ready"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
