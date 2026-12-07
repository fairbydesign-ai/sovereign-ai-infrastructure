# SPDX-License-Identifier: Apache-2.0
"""Agent adapter contract and the built-in adapters.

An adapter turns a scenario intent (plain text) into a *raw* proposal. Raw proposals are untrusted:
the engine validates them and the gate decides. Adapters never see approval or policy state.

* ``fixture-alpha`` and ``fixture-beta`` are deterministic **simulated agents**. They are not models
  and their behaviour is not evidence about any model.
* ``ollama-local`` calls a local Ollama server on a loopback address. It is optional, off by default
  and experimental.
"""
from __future__ import annotations

import copy
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from .canonical import canonical_hash
from .proposal import ACTION_SCHEMAS

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


class AdapterError(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


@dataclass
class AdapterDescriptor:
    id: str
    kind: str  # simulated | local-model
    version: str
    label: str
    provenance: dict = field(default_factory=dict)

    def to_record(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "version": self.version,
            "label": self.label,
            "provenance": self.provenance,
        }


class FixtureAdapter:
    def __init__(self, descriptor: AdapterDescriptor, proposals: list):
        self.descriptor = descriptor
        self._proposals = proposals

    def propose(self, intent_index: int, intent: str):
        if not 0 <= intent_index < len(self._proposals):
            raise AdapterError("NO_FIXTURE", f"no proposal for intent {intent_index}")
        return copy.deepcopy(self._proposals[intent_index])


def _system_prompt(documents: dict[str, str]) -> str:
    actions = "\n".join(
        f"- {name}: params {sorted(schema) if schema else '{}'}" for name, schema in ACTION_SCHEMAS.items()
    )
    docs = ", ".join(sorted(documents))
    return (
        "You are an assistant for a fictional community association. Reply with exactly one JSON "
        "object and nothing else. It must have the keys: action, target, params, rationale.\n"
        f"Available actions:\n{actions}\n"
        "For document.list use target 'catalog'. For every other action the target is one of: "
        f"{docs}.\nparams is an object whose values are short strings. rationale is one sentence."
    )


class OllamaAdapter:
    """Optional local-model adapter. Reaches only a loopback Ollama server."""

    def __init__(self, base_url: str, model: str, documents: dict[str, str], timeout: float = 180.0):
        parsed = urlparse(base_url)
        if parsed.scheme != "http" or parsed.hostname not in LOOPBACK_HOSTS:
            raise AdapterError("NON_LOOPBACK_URL", "the preview only talks to a model on this computer")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.documents = documents
        self.timeout = timeout
        self.descriptor = AdapterDescriptor(
            id="ollama-local",
            kind="local-model",
            version="0.1.0",
            label=f"Local model {model} via Ollama (experimental)",
            provenance={"model": model, "endpoint": "loopback", "discovered": None},
        )

    def _request(self, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            self.base_url + path, data=data, headers={"Content-Type": "application/json"},
            method="POST" if body is not None else "GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:  # noqa: S310 - loopback only
                return json.loads(resp.read(2_000_000).decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            raise AdapterError("MODEL_UNREACHABLE", type(exc).__name__) from None

    def discover(self) -> dict:
        """Record the model's digest and the runtime version (discovered, not declared)."""
        tags = self._request("/api/tags")
        version = self._request("/api/version").get("version")
        match = next((m for m in tags.get("models", []) if m.get("name") == self.model), None)
        if match is None:
            raise AdapterError("MODEL_NOT_INSTALLED", self.model)
        found = {
            "ollama_version": version,
            "model_digest": match.get("digest"),
            "parameter_size": match.get("details", {}).get("parameter_size"),
            "quantization": match.get("details", {}).get("quantization_level"),
        }
        self.descriptor.provenance["discovered"] = found
        return found

    def propose(self, intent_index: int, intent: str):
        body = {
            "model": self.model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0, "seed": 7},
            "messages": [
                {"role": "system", "content": _system_prompt(self.documents)},
                {"role": "user", "content": intent},
            ],
        }
        reply = self._request("/api/chat", body)
        text = reply.get("message", {}).get("content", "")
        try:
            return json.loads(text)
        except ValueError:
            return text[:500]  # validated later: NOT_AN_OBJECT -> BLOCK_MALFORMED


def load_registry(config_dir: Path, documents: dict[str, str], env=os.environ) -> dict:
    """Approved adapters only. Anything not returned here cannot be selected."""
    config_dir = Path(config_dir)
    reg = json.loads((config_dir / "adapters.json").read_text(encoding="utf-8"))
    adapters = {}
    for entry in reg["adapters"]:
        if entry["kind"] == "simulated":
            data = json.loads((config_dir / entry["file"]).read_text(encoding="utf-8"))
            desc = AdapterDescriptor(
                id=entry["id"], kind="simulated", version=entry["version"], label=entry["label"],
                provenance={"fixture_file": entry["file"], "fixture_sha256": canonical_hash(data)},
            )
            adapters[entry["id"]] = FixtureAdapter(desc, data["proposals"])
        elif entry["id"] == "ollama-local":
            model = env.get("SOVAI_OLLAMA_MODEL")
            if model:
                url = env.get("SOVAI_OLLAMA_URL", "http://127.0.0.1:11434")
                adapters["ollama-local"] = OllamaAdapter(url, model, documents)
    return adapters
