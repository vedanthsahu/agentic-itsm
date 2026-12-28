"""What a report was made with, and limits that scores must not fall below."""
from __future__ import annotations

import hashlib
import platform
import subprocess
from importlib import metadata
from pathlib import Path
from typing import Dict, List, Sequence

from evaluation.dataset import DatasetError

PACKAGES = ("sentence-transformers", "transformers", "torch", "numpy")


def dataset_fingerprint(path) -> str:
    """The same for the same content, whatever line endings Git wrote."""
    files = sorted(Path(path).glob("*.jsonl"))
    if not files:
        raise DatasetError(f"{path}: no .jsonl files")
    digest = hashlib.sha256()
    for file in files:
        digest.update(file.name.encode() + b"\0" + file.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return digest.hexdigest()[:16]


def _code_version() -> str:
    def git(*args):
        return subprocess.run(["git", *args], cwd=Path(__file__).parent, capture_output=True, text=True,
                              check=True, timeout=30).stdout.strip()
    try:
        changed = git("status", "--porcelain", "--untracked-files=no", "--", "..")
        return git("rev-parse", "--short=12", "HEAD") + (" with uncommitted changes" if changed else "")
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _model_revision(name: str) -> str:
    """The revision in the local download folder, which is the one that was loaded."""
    try:
        from huggingface_hub import try_to_load_from_cache
        for repo in (name, f"sentence-transformers/{name}"):
            found = try_to_load_from_cache(repo, "config.json") if repo.count("/") == 1 else None
            if isinstance(found, str):
                return Path(found).parent.name[:12]
    except ImportError:
        pass
    return "unknown"


def _package_version(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return "not installed"


def origin(dataset, models: Sequence[str]) -> dict:
    return {"code": _code_version(), "dataset_sha256": dataset_fingerprint(dataset),
            "packages": {"python": platform.python_version(), **{p: _package_version(p) for p in PACKAGES}},
            "models": {m: _model_revision(m) for m in models}}


def below_limits(results: Dict[str, dict], limits: Dict[str, Dict[str, float]]) -> List[str]:
    """One line per problem. A limit that cannot be checked is a problem too, so that a renamed
    system or metric does not switch the check off unnoticed."""
    if not any(limits.values()):
        return ["the limits file contains no limits"]
    problems = []
    for system, metrics in limits.items():
        if system not in results:
            problems.append(f"{system}: was not run")
            continue
        for metric, least in metrics.items():
            score = results[system]["metrics"].get(metric)
            if score is None:
                problems.append(f"{system}: has no metric {metric}")
            elif score < least:
                problems.append(f"{system}: {metric} is {score:.4f}, below the limit {least:.4f}")
    return problems
