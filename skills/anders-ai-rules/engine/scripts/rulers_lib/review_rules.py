"""Shared human review inputs for rule maintenance."""
from __future__ import annotations

import re
from pathlib import Path

from .module_contracts import checked_path, content_hash, identity


def example_lines(text: str) -> int:
    """Count fenced example bodies for review, excluding the first metadata block."""
    from .validation import FENCED_YAML_RE
    metadata = FENCED_YAML_RE.search(text)
    if metadata and "must_load_with:" in metadata.group(1):
        text = text[:metadata.start()] + text[metadata.end():]
    fence = None
    lines = 0
    for line in text.splitlines():
        if fence is None:
            match = re.match(r" {0,3}(`{3,}|~{3,})", line)
            if match:
                fence = match[1]
        elif line.strip().startswith(fence) and not line.strip().strip(fence[0]):
            fence = None
        else:
            lines += 1
    return lines


def content_review(changes, texts, sizes, prefix):
    changed = sorted(changes["added"] + changes["modified"])
    examples = {}
    for name in changed:
        count = example_lines(texts[prefix + name])
        if count:
            examples[name] = count
    return {
        "example_lines": examples,
        "changed_indexes": sorted(name for name in changed + changes["deleted"] if Path(name).name == "INDEX.md"),
        "changed_bytes": {name: sizes[name] for name in changed},
    }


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
