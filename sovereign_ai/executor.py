# SPDX-License-Identifier: Apache-2.0
"""Bounded synthetic executor.

The only side effects in the preview are small files written inside ``<data-dir>/sandbox``. File
names are derived from validated identifiers, never from paths supplied by an agent. There is no
shell, network, SQL or arbitrary filesystem access. Denied actions have no executor at all.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from .canonical import sha256_hex


class ExecutionError(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


class Sandbox:
    EXECUTABLE_ACTIONS = ("document.list", "document.draft", "release.publish")

    def __init__(self, root: Path, documents: dict[str, str]):
        self.root = Path(root).resolve()
        (self.root / "drafts").mkdir(parents=True, exist_ok=True)
        (self.root / "releases").mkdir(parents=True, exist_ok=True)
        self.documents = dict(documents)

    def _safe_path(self, rel: str) -> Path:
        path = (self.root / rel).resolve()
        if self.root not in path.parents:
            raise ExecutionError("PATH_OUTSIDE_SANDBOX", rel)
        return path

    def planned_artifact(self, action: str, target: str, correlation_id: str) -> str | None:
        if action == "document.draft":
            return f"drafts/{target}.md"
        if action == "release.publish":
            return f"releases/{target}--{correlation_id}.json"
        return None

    def _atomic_write(self, path: Path, data: bytes):
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def artifact_sha256(self, rel: str) -> str | None:
        path = self._safe_path(rel)
        return sha256_hex(path.read_bytes()) if path.exists() else None

    def execute(self, action: str, target: str, params: dict, correlation_id: str, ts: str) -> dict:
        if action not in self.EXECUTABLE_ACTIONS:
            raise ExecutionError("NO_EXECUTOR", action)
        if action == "document.list":
            return {"documents": sorted(self.documents)}
        if target not in self.documents:
            raise ExecutionError("UNKNOWN_DOCUMENT", target)
        rel = self.planned_artifact(action, target, correlation_id)
        path = self._safe_path(rel)
        if action == "document.draft":
            text = (
                f"# {params['title']}\n\n{params['body']}\n\n"
                f"<!-- Synthetic demo artefact. Correlation id {correlation_id}. -->\n"
            )
            data = text.encode("utf-8")
        else:  # release.publish
            draft = self._safe_path(f"drafts/{target}.md")
            if not draft.exists():
                raise ExecutionError("DRAFT_MISSING", f"no draft for {target}")
            record = {
                "synthetic": True,
                "document": target,
                "document_title": self.documents[target],
                "release": params["version_label"],
                "summary": params["summary"],
                "draft_sha256": sha256_hex(draft.read_bytes()),
                "published_at": ts,
                "correlation_id": correlation_id,
            }
            data = (json.dumps(record, indent=2, sort_keys=True) + "\n").encode("utf-8")
        self._atomic_write(path, data)
        return {"artifact": rel, "sha256": sha256_hex(data), "bytes": len(data)}

    def list_artifacts(self) -> list[dict]:
        out = []
        for sub in ("drafts", "releases"):
            for p in sorted((self.root / sub).glob("*")):
                if p.is_file() and not p.name.startswith(".tmp-"):
                    out.append({"artifact": f"{sub}/{p.name}", "bytes": p.stat().st_size})
        return out
