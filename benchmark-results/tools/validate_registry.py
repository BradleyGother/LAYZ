#!/usr/bin/env python3
"""Validate the privacy and essential structure of LAZY benchmark registry JSON files."""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_KEYS = {"pnpdeviceid", "serialnumber", "deviceuuid", "macaddress", "ipaddress", "hostname", "computername", "username", "email", "token", "password"}

def fail(path: Path, message: str) -> None:
    raise ValueError(f"{path.relative_to(ROOT)}: {message}")

def walk_privacy(value, path: Path, trail=""):
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = re.sub(r"[^a-z]", "", str(key).lower())
            if normalized in FORBIDDEN_KEYS:
                fail(path, f"privacy-sensitive field is not allowed: {key}")
            walk_privacy(child, path, f"{trail}.{key}")
    elif isinstance(value, list):
        for child in value:
            walk_privacy(child, path, trail)

def validate(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        fail(path, "top-level JSON value must be an object")
    required = ["schema_version", "record_id", "record_type", "submitted_at_utc", "verification", "software", "hardware", "models", "protocol", "device_results"]
    for key in required:
        if key not in data:
            fail(path, f"missing required field: {key}")
    if data["schema_version"] != "1.0":
        fail(path, "unsupported schema_version")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{5,79}", data["record_id"]):
        fail(path, "record_id must be a unique lowercase slug")
    if data["record_type"] not in {"baseline", "community"}:
        fail(path, "record_type must be baseline or community")
    if data["verification"].get("status") not in {"verified", "pending_review", "inconclusive", "rejected"}:
        fail(path, "invalid verification status")
    hw = data["hardware"]
    if not isinstance(hw.get("cpu"), dict) or not hw["cpu"].get("model"):
        fail(path, "hardware.cpu.model is required")
    if not isinstance(hw.get("gpus"), list):
        fail(path, "hardware.gpus must be an array")
    if not isinstance(data["device_results"], list) or not data["device_results"]:
        fail(path, "device_results must be a non-empty array")
    if not isinstance(data["models"], list) or not data["models"]:
        fail(path, "models must be a non-empty array")
    if data["protocol"].get("runs_per_test", 0) < 1:
        fail(path, "protocol.runs_per_test must be at least 1")
    for result in data["device_results"]:
        if result.get("status") not in {"PASS", "INCONCLUSIVE", "FAIL"}:
            fail(path, "invalid device result status")
        if result.get("text", {}).get("average_generation_tokens_per_second", -1) < 0:
            fail(path, "text throughput must be non-negative")
        if result.get("vision", {}).get("average_wall_seconds", -1) < 0:
            fail(path, "vision wall time must be non-negative")
    submission = data.get("submission")
    if submission is not None:
        if not isinstance(submission, dict) or not re.fullmatch(r"[A-Za-z0-9-]{1,39}", submission.get("github_login", "")):
            fail(path, "submission.github_login must be a public GitHub login")
        label = submission.get("machine_label", "")
        if not isinstance(label, str) or not label.strip() or len(label) > 60:
            fail(path, "submission.machine_label must contain 1–60 characters")
    application = data.get("application_metrics")
    if application is not None:
        if not isinstance(application, dict):
            fail(path, "application_metrics must be an object")
        lazy_version = data.get("software", {}).get("lazy_version")
        if not isinstance(lazy_version, str) or not lazy_version.strip() or lazy_version.strip().lower() == "unknown":
            fail(path, "application benchmark requires an exact, non-empty software.lazy_version; unversioned application results are not accepted")
        if application.get("lazy_version_source") != "GET /health -> version":
            fail(path, "application benchmark must record its LAZY version source")
        for key in ("lazy_health_latency_seconds", "desktop_status_latency_seconds", "chat_round_trip_seconds"):
            value = application.get(key)
            if value is not None and (not isinstance(value, (int, float)) or value < 0):
                fail(path, f"application_metrics.{key} must be a non-negative number")
        if "desktop_available" in application and not isinstance(application["desktop_available"], bool):
            fail(path, "application_metrics.desktop_available must be boolean")
        for key in ("text_inference", "vision_inference"):
            value = application.get(key)
            if value is not None and not isinstance(value, dict):
                fail(path, f"application_metrics.{key} must be an object")
    walk_privacy(data, path)
    return data["record_id"]

def main():
    files = sorted((ROOT / "baselines").glob("*.json")) + sorted((ROOT / "submissions").glob("*.json"))
    if not files:
        print("No benchmark records found.", file=sys.stderr)
        return 1
    seen = set()
    try:
        for path in files:
            record_id = validate(path)
            if record_id in seen:
                raise ValueError(f"duplicate record_id: {record_id}")
            seen.add(record_id)
            print(f"PASS {path.relative_to(ROOT)} [{record_id}]")
    except (ValueError, json.JSONDecodeError, KeyError, TypeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print(f"Validated {len(files)} benchmark record(s).")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
