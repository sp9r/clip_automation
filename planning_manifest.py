"""Deterministic manifest for the standalone Phase 2 planning path."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from planning_artifacts import artifact_hash, sha256_file


MANIFEST_SCHEMA_VERSION = "planning_manifest.v1"
STAGES = (
    "candidate_generation",
    "candidate_evaluation",
    "clip_decision",
    "clip_planning",
    "contract_generation",
)


def new_manifest(*, input_fingerprint: str, provider_versions: dict[str, str] | None = None) -> dict[str, Any]:
    return {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "input_fingerprint": input_fingerprint,
        "provider_versions": dict(sorted((provider_versions or {}).items())),
        "stages": {
            stage: {
                "state": "pending",
                "schema_version": None,
                "artifact_path": None,
                "artifact_sha256": None,
                "input_fingerprint": input_fingerprint,
                "provider": None,
                "status": "pending",
                "error": None,
            }
            for stage in STAGES
        },
    }


def record_stage(
    manifest: dict[str, Any],
    stage: str,
    *,
    state: str,
    artifact_path: str | os.PathLike | None = None,
    schema_version: str | None = None,
    input_fingerprint: str | None = None,
    provider: dict[str, str] | None = None,
    error: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if stage not in STAGES:
        raise ValueError(f"unknown planning stage: {stage}")
    if state not in {"pending", "running", "completed", "degraded", "fallback", "failed"}:
        raise ValueError(f"unsupported planning stage state: {state}")
    item = manifest["stages"][stage]
    item.update(
        {
            "state": state,
            "status": state,
            "schema_version": schema_version,
            "artifact_path": str(artifact_path) if artifact_path is not None else None,
            "artifact_sha256": sha256_file(artifact_path) if artifact_path is not None and Path(artifact_path).is_file() else None,
            "input_fingerprint": input_fingerprint or manifest["input_fingerprint"],
            "provider": dict(provider) if provider else None,
            "error": error,
        }
    )
    return manifest


def write_manifest(path: str | os.PathLike, manifest: dict[str, Any]) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as file:
            json.dump(manifest, file, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def load_manifest(path: str | os.PathLike) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as file:
        manifest = json.load(file)
    if not isinstance(manifest, dict) or manifest.get("schema_version") != MANIFEST_SCHEMA_VERSION:
        raise ValueError("unsupported planning manifest")
    for stage in STAGES:
        if stage not in manifest.get("stages", {}):
            raise ValueError(f"planning manifest is missing stage: {stage}")
    return manifest


def planning_input_fingerprint(input_hashes: dict[str, str], settings: dict[str, Any]) -> str:
    return artifact_hash({"input_hashes": dict(sorted(input_hashes.items())), "settings": settings})
