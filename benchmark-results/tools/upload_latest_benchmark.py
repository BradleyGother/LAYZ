#!/usr/bin/env python3
"""Safely submit the newest local LAZY benchmark as a GitHub pull request."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPOSITORY = "BradleyGother/LAYZ"
BASE_BRANCH = "main"
ROOT = Path(__file__).resolve().parents[2]
LOCAL_RUNS = ROOT / "benchmark-results" / "local-runs"
VALIDATOR = ROOT / "benchmark-results" / "tools" / "validate_registry.py"


def run(command: list[str], cwd: Path | None = None, capture: bool = False) -> str:
    try:
        result = subprocess.run(
            command, cwd=cwd, check=True, text=True,
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.STDOUT if capture else None,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(f"Required command not found: {command[0]}") from exc
    except subprocess.CalledProcessError as exc:
        output = (exc.stdout or "").strip()
        raise RuntimeError(output or f"Command failed: {' '.join(command)}") from exc
    return (result.stdout or "").strip() if capture else ""


def main() -> int:
    print("LAZY benchmark uploader")
    print("=======================")
    candidates = sorted(LOCAL_RUNS.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not candidates:
        print("No local benchmark JSON found in benchmark-results/local-runs.")
        print("Run the benchmark first, then start this uploader again.")
        return 1

    source = candidates[0]
    try:
        record = json.loads(source.read_text(encoding="utf-8"))
        record_id = record.get("record_id", "")
        if not record_id or Path(record_id).name != record_id:
            raise ValueError("The benchmark record_id is missing or unsafe.")
        if record.get("record_type") != "community":
            raise ValueError("Only community benchmark records can be submitted.")
        if record.get("verification", {}).get("status") != "pending_review":
            raise ValueError("Unexpected verification status; refusing upload.")
        version = record.get("software", {}).get("lazy_version", "unknown")
        text_rate = record.get("device_results", [{}])[0].get("text", {}).get("average_generation_tokens_per_second", "n/a")
        vision_time = record.get("device_results", [{}])[0].get("vision", {}).get("average_wall_seconds", "n/a")
        print(f"Selected: {source.name}")
        print(f"LAZY version: {version}")
        print(f"Text generation: {text_rate} tokens/s")
        print(f"Vision response: {vision_time} seconds")
        print("The submission will be public in the LAYZ GitHub repository.")
        answer = input("Upload this result and open a pull request? [Y/N]: ").strip().lower()
        if answer not in {"y", "yes"}:
            print("Cancelled. No files were uploaded.")
            return 0

        run(["gh", "auth", "status"], capture=True)
        run(["git", "--version"], capture=True)
        with tempfile.TemporaryDirectory(prefix="lazy-benchmark-upload-") as temporary:
            clone = Path(temporary) / "LAYZ"
            print("Downloading the current repository and preparing a separate submission branch...")
            run(["gh", "repo", "clone", REPOSITORY, str(clone), "--", "--depth", "1"])
            user = json.loads(run(["gh", "api", "user"], capture=True))
            login = user.get("login")
            user_id = user.get("id")
            if not login or not user_id:
                raise RuntimeError("Could not identify the authenticated GitHub account.")
            run(["git", "config", "user.name", login], cwd=clone)
            run(["git", "config", "user.email", f"{user_id}+{login}@users.noreply.github.com"], cwd=clone)

            suggested = " · ".join([record.get("hardware", {}).get("cpu", {}).get("model", "Computer"), ", ".join(g.get("name", "") for g in record.get("hardware", {}).get("gpus", []) if g.get("name"))]).strip(" ·")[:60] or "My computer"
            machine_label = " ".join((input(f"Machine label [{suggested}]: ").strip() or suggested).split())[:60]
            record["submission"] = {"github_login": login, "machine_label": machine_label}

            destination_dir = clone / "benchmark-results" / "submissions"
            destination_dir.mkdir(parents=True, exist_ok=True)
            destination = destination_dir / f"{record_id}.json"
            if destination.exists():
                raise RuntimeError("This benchmark record already exists in the repository; refusing to overwrite it.")
            destination.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\\n", encoding="utf-8")

            print("Checking benchmark structure and privacy rules...")
            run([sys.executable, str(clone / "benchmark-results" / "tools" / "validate_registry.py")], cwd=clone)
            branch = f"benchmark/submit-{record_id}"
            run(["git", "checkout", "-b", branch], cwd=clone)
            run(["git", "add", str(destination.relative_to(clone))], cwd=clone)
            run(["git", "commit", "-m", f"Submit benchmark {record_id}"], cwd=clone)
            # Every contributor pushes to their own fork, never to the project owner's repository.
            print(f"Preparing your personal GitHub fork for @{login}...")
            try:
                run(["gh", "api", f"repos/{login}/{REPOSITORY.split('/')[1]}"], capture=True)
            except RuntimeError:
                run(["gh", "repo", "fork", REPOSITORY, "--remote=false"], capture=True)
            fork_remote = "contributor"
            run(["git", "remote", "add", fork_remote, f"https://github.com/{login}/{REPOSITORY.split('/')[1]}.git"], cwd=clone)
            print(f"Pushing to your own fork: {login}/{REPOSITORY.split('/')[1]}...")
            run(["git", "push", "--set-upstream", fork_remote, branch], cwd=clone)
            body = (
                "Automated community benchmark submission from the LAZY local benchmark uploader.\n\n"
                f"- Record: `{record_id}`\n- LAZY version: `{version}`\n"
                "- The registry validator passed before upload.\n"
                "- This record is pending review and is not treated as a verified baseline."
            )
            print("Opening the benchmark submission pull request...")
            pr_url = run([
                "gh", "pr", "create", "--repo", REPOSITORY,
                "--base", BASE_BRANCH, "--head", f"{login}:{branch}",
                "--title", f"Submit LAZY benchmark: {record_id}",
                "--body", body,
            ], capture=True)
            print("\nUpload complete.")
            print("Pull request: " + pr_url)
            print("The historical baseline is unchanged until the submission is reviewed and merged.")
        return 0
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        print("\nUPLOAD NOT COMPLETED: " + str(exc), file=sys.stderr)
        print("Your local benchmark file has been kept unchanged.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
