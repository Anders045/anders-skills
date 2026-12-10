"""Shared human review inputs for rule maintenance."""
from __future__ import annotations

from pathlib import Path

from .module_contracts import checked_path, content_hash, identity


REVIEW_RULE_FILES = (
    "references/activation.md",
    "references/maintenance.md",
    "references/rule-quality.md",
    "references/lifecycle.md",
    "references/skill-interop.md",
)


def review_rules_fingerprint(engine_root: Path) -> str:
    engine_root = engine_root.resolve()
    try:
        return identity({
            relative: content_hash(checked_path(engine_root, relative, required=True).read_bytes())
            for relative in REVIEW_RULE_FILES
        })
    except (OSError, ValueError) as exc:
        raise ValueError(f"Cannot read shared review rules: {exc}") from exc
