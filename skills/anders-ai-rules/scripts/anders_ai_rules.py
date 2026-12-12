#!/usr/bin/env python3
"""Run Anders AI Rules or delegate an explicit Home request to the installed Home Skill."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def main():
    arguments = sys.argv[1:]
    entry = Path(os.path.abspath(__file__)).parents[1]
    if arguments[:1] == ["home"]:
        home = entry.with_name("anders-home-repo-init")
        script = home / "scripts/home_repo_init.py"
        if not (home / "SKILL.md").is_file() or not script.is_file():
            print("ERROR: Install anders-home-repo-init alongside anders-ai-rules for this Home request.", file=sys.stderr)
            return 1
        engine_scripts = home / "engine/scripts"
        if not (engine_scripts / "rulers_init.py").is_file() or not (engine_scripts / "rulers_lib/__init__.py").is_file():
            print(
                "ERROR: anders-home-repo-init needs its local engine. For source verification, "
                "copy the shared engine into a temporary Home Skill directory.",
                file=sys.stderr,
            )
            return 1
        arguments = arguments[1:]
    else:
        script = entry / "engine/scripts/rulers_init.py"
        if arguments in ([], ["-h"], ["--help"]):
            print("For a Home Repo, use: anders_ai_rules.py home {init-plan,init-apply} ...", flush=True)
    return subprocess.run([sys.executable, "-B", str(script), *arguments]).returncode


if __name__ == "__main__":
    sys.exit(main())
