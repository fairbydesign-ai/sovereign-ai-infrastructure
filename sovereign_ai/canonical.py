# SPDX-License-Identifier: Apache-2.0
"""Canonical JSON serialisation and hashing.

Every evidence record is hashed over its canonical form: UTF-8 JSON with sorted keys, no
insignificant whitespace and no floating-point numbers. The standalone verifier
(``sovereign_ai/verify.py``) re-implements the same three lines on purpose, so that it can be
copied and audited on its own.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

GENESIS_HASH = "0" * 64


def canonical_bytes(obj) -> bytes:
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_hash(obj) -> str:
    return sha256_hex(canonical_bytes(obj))


def iso_utc(epoch_seconds: float) -> str:
    return datetime.fromtimestamp(epoch_seconds, timezone.utc).isoformat(timespec="milliseconds").replace(
        "+00:00", "Z"
    )
