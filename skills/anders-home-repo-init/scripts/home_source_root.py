"""Validate and create the business repository directory selected for a Home."""
from __future__ import annotations

import os
from pathlib import Path

from rulers_lib.initialization_home import (
    HOME_FIXED_FILES, HOME_LOCAL_ROOTS, checked_home_path, home_index,
)

from home_manifest import EMPTY_MANIFEST, read_manifest


def read_registered_inventory(manifest: bytes | None, root: Path) -> tuple[str, list[dict]]:
    """Read an inventory with an explicit source_root for the directory operation."""
    if manifest is not None:
        inventory = read_manifest(manifest, root)
        if manifest == EMPTY_MANIFEST:
            return inventory
        import yaml

        if "source_root" in yaml.safe_load(manifest.decode("utf-8-sig")):
            return inventory
    raise ValueError("Confirm the business repository directory and supply an explicit source_root in repos.yaml")


def missing_source_directories(root: Path, rulers_dir: str, source_root: str, git_identity: dict) -> list[str]:
    """Check a manifest's relative source_root and list missing paths parent first."""
    relative = Path(source_root.casefold())
    reserved = (*HOME_FIXED_FILES, *HOME_LOCAL_ROOTS, rulers_dir)
    if ".git" in relative.parts or any(relative.is_relative_to(Path(name.casefold())) for name in reserved):
        raise ValueError(f"Business repository directory overlaps a Home-managed path: {source_root}")
    path = checked_home_path(root, source_root, directory=True)
    _, tracked, gitlinks = home_index(root, git_identity)
    ancestors = {part.as_posix() for part in (relative, *relative.parents)}
    if any(name.casefold() in ancestors for name in tracked | gitlinks):
        raise ValueError(f"Business repository directory crosses a tracked file or Git submodule: {source_root}")

    missing = []
    current = root
    for part in path.relative_to(root).parts:
        current /= part
        if current.is_dir():
            continue
        if os.path.lexists(current):
            raise ValueError(f"Business repository directory requires a directory at {current.relative_to(root)}")
        missing.append(current.relative_to(root).as_posix())
    return missing


def create_source_directories(root: Path, source_root: str) -> list[str]:
    """Create a validated source_root without following a redirected component."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open(root, flags)
    created = []
    current = Path()
    try:
        for part in Path(source_root).parts:
            current /= part
            try:
                child = os.open(part, flags, dir_fd=directory)
            except FileNotFoundError:
                try:
                    os.mkdir(part, dir_fd=directory)
                except FileExistsError:
                    pass  # A concurrent creation still has to pass the no-follow open.
                else:
                    created.append(current.as_posix())
                child = os.open(part, flags, dir_fd=directory)
            os.close(directory)
            directory = child
    finally:
        os.close(directory)
    return created
