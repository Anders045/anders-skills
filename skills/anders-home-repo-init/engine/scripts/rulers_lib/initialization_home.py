"""Fixed file and Git identity boundary for explicit Home initialization."""
from __future__ import annotations

import os
import stat
import subprocess
from dataclasses import replace
from pathlib import Path

from .module_contracts import checked_path, content_hash, file_identity, read_json
from .paths import resolve_layout


HOME_WORKFLOW = "docs/anders-home-repo-workflow.md"
HOME_START_DIR = ".agents/skills/anders-start"
HOME_START_SKILL = f"{HOME_START_DIR}/SKILL.md"
HOME_START_SCRIPT = f"{HOME_START_DIR}/scripts/anders_start.py"
HOME_MANIFEST_READER = f"{HOME_START_DIR}/scripts/home_manifest.py"
HOME_DATA_DIR = ".anders-home-repo"
HOME_CACHE = f"{HOME_DATA_DIR}/cache"

# Installation, task checkout and active-worktree comparison share these paths.
HOME_TASK_FILES = frozenset({HOME_WORKFLOW, HOME_START_SKILL, HOME_START_SCRIPT, HOME_MANIFEST_READER})
HOME_TARGETS = HOME_TASK_FILES | {
    "README.md",
    "AGENTS.md",
    ".gitignore",
    "repos.yaml",
    "scripts/home_repos.py",
    "scripts/home_repos_openidea.py",
}
HOME_LOCAL_ROOTS = (".rulers-work", ".codegraph", HOME_CACHE)
HOME_FIXED_FILES = HOME_TARGETS | {"CLAUDE.md", "CHANGELOG.md", ".gitmodules"}
HOME_ACTIVITY_FILES = HOME_TASK_FILES | {"AGENTS.md", "CLAUDE.md"}
RULE_CACHE_DIRECTORIES = frozenset({".codegraph", "__pycache__", "node_modules", ".venv"})
GIT_LOCATION_VARS = {
    "GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX",
    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE", "GIT_SHALLOW_FILE",
    "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
    "GIT_CEILING_DIRECTORIES", "GIT_ATTR_SOURCE",
}


def home_git(root, *args, text=True, index_file=None, stdin_data=None):
    env = {key: value for key, value in os.environ.items() if key not in GIT_LOCATION_VARS}
    if index_file is not None:
        env["GIT_INDEX_FILE"] = os.fspath(index_file)
    # Metadata reads can invoke a repository-configured filesystem monitor.
    return subprocess.run(
        ["git", "-c", "core.fsmonitor=false", "--no-replace-objects", "-C", str(root), *args],
        capture_output=True, text=text,
        input=stdin_data, env={**env, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1", "LC_ALL": "C"},
    )


def git_for_home_topology(root, *args, allow_missing=False):
    result = home_git(root, *args)
    if result.returncode and not (allow_missing and result.returncode == 1):
        raise ValueError(f"Home Git topology inspection failed ({args[0]}): {result.stderr.strip()}")
    return result.stdout


def _directory_identity(path):
    info = path.stat()
    return {"device": info.st_dev, "inode": info.st_ino}


def home_identity(root: Path):
    if not root.is_dir() or root != root.resolve():
        raise ValueError("Use the canonical path of an existing Home directory")
    marker = root / ".git"
    if marker.is_symlink():
        raise ValueError("Home .git must not be a symbolic link")
    identity = {
        "path": str(root),
        "directory": _directory_identity(root),
        "git_state": "no-git",
        "git_directory": None,
        "branch": None,
        "head": None,
    }
    top = home_git(root, "rev-parse", "--show-toplevel")
    if top.returncode:
        if not marker.exists() and "not a git repository" in top.stderr:
            return identity
        raise ValueError("Cannot verify the original Home Git root: " + top.stderr.strip())
    if Path(top.stdout.removesuffix("\n")).resolve() != root:
        raise ValueError("Target is inside another Git worktree; use an independent Home root")
    git_dir = home_git(root, "rev-parse", "--absolute-git-dir")
    common = home_git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    superproject = home_git(root, "rev-parse", "--show-superproject-working-tree")
    if (
        not marker.is_dir() or git_dir.returncode or common.returncode
        or superproject.returncode or superproject.stdout.removesuffix("\n")
        or Path(git_dir.stdout.removesuffix("\n")).resolve() != marker
        or Path(common.stdout.removesuffix("\n")).resolve() != marker
    ):
        raise ValueError("Use the original Home Git root, outside a linked worktree or submodule")
    head = home_git(root, "rev-parse", "--verify", "HEAD^{commit}")
    branch = home_git(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    identity.update(
        git_state="committed" if head.returncode == 0 else "git-unborn",
        git_directory=_directory_identity(marker),
        branch=branch.stdout.strip() if branch.returncode == 0 else None,
        head=head.stdout.strip() if head.returncode == 0 else None,
    )
    return identity


def _relative(value):
    if (
        not isinstance(value, str) or value in {"", "."}
        or "\\" in value or Path(value).is_absolute() or Path(value).as_posix() != value
        or ".." in Path(value).parts
        or any(part.casefold() == ".git" for part in Path(value).parts)
        or any(ord(character) < 32 for character in value)
    ):
        raise ValueError(f"Unsafe Home path: {value!r}")
    return Path(value)


def home_paths_overlap(left, right):
    left_key = Path(left.as_posix().casefold())
    right_key = Path(right.as_posix().casefold())
    return left_key.is_relative_to(right_key) or right_key.is_relative_to(left_key)


def checked_home_path(root, relative, *, directory=False, required=False):
    """Keep Home-owned paths inside this checkout, even below ignored directories."""
    path = checked_path(root, relative, required=required)
    current = path if directory else path.parent
    while current != root:
        marker = current / ".git"
        if os.path.lexists(marker) or _is_bare_git_root(current):
            raise ValueError(f"Home-owned path belongs to another Git repository: {current.relative_to(root)}")
        current = current.parent
    return path


def _is_bare_git_root(path):
    if not ((path / "HEAD").is_file() and (path / "objects").is_dir()):
        return False
    git_dir = home_git(path, "rev-parse", "--absolute-git-dir")
    return git_dir.returncode == 0 and git_dir.stdout.removesuffix("\n") == str(path)


def validate_home_paths(root, rulers_dir, excluded_roots):
    """Check the fixed outputs and exclusions before the preview or a write."""
    rulers = _relative(rulers_dir)
    rules_path = checked_home_path(root, rulers_dir, directory=True)
    if rules_path.exists() and not rules_path.is_dir():
        raise ValueError("Home rules path must be a directory: " + rulers_dir)
    checked_home_path(root, ".rulers-work", directory=True)
    checked_home_path(root, rulers_dir + "/.transactions", directory=True)
    reserved = set(map(Path, HOME_FIXED_FILES | set(HOME_LOCAL_ROOTS)))
    if any(home_paths_overlap(rulers, item) for item in reserved):
        raise ValueError("Home rules directory overlaps a Home-managed path")
    for target in HOME_FIXED_FILES:
        path = checked_home_path(root, target)
        if path.exists() and not path.is_file():
            raise ValueError(f"Home target must be a regular file: {target}")
    if not isinstance(excluded_roots, list) or any(not isinstance(item, str) for item in excluded_roots):
        raise ValueError("Home excluded_roots must be a list of relative directory paths")
    accepted = []
    for value in excluded_roots:
        relative = _relative(value)
        path = checked_path(root, value)
        if path.exists() and not path.is_dir():
            raise ValueError(f"Home exclusion must be a directory: {value}")
        if any(home_paths_overlap(relative, target) for target in reserved | {rulers}):
            raise ValueError(f"Home exclusion overlaps a Home-managed path: {value}")
        if any(home_paths_overlap(relative, prior) for prior in accepted):
            raise ValueError(f"Home exclusions overlap: {value}")
        accepted.append(relative)


def read_home_scope(root, relative, rulers_dir):
    _relative(relative)
    description = checked_home_path(root, relative, required=True)
    if not description.is_relative_to(root / ".rulers-work") or description.suffix != ".json":
        raise ValueError("Home scope belongs under .rulers-work as a JSON file")
    scope = read_json(description)
    if set(scope) != {"files", "excluded_roots"}:
        raise ValueError("Home scope requires files and excluded_roots")
    files = scope["files"]
    if not isinstance(files, dict) or set(files) - HOME_TARGETS:
        raise ValueError("Home scope contains a file outside the Home allowlist")
    validate_home_paths(root, rulers_dir, scope["excluded_roots"])
    for relative_input in files.values():
        _relative(relative_input)
        source = checked_home_path(root, relative_input, required=True)
        if not source.is_relative_to(root / ".rulers-work"):
            raise ValueError("Home file candidates belong under .rulers-work")
    return scope


def initialization_exclusions(discovery):
    if discovery["mode"] == "home":
        return set(discovery["home_scope"]["excluded_roots"]) | {".git"}
    return {m["git"]["path"] for m in discovery["modules"].values()}


def home_git_paths(root, *args):
    result = home_git(root, *args, text=False)
    if result.returncode:
        raise ValueError("Cannot inspect Home Git paths: " + os.fsdecode(result.stderr).strip())
    return result.stdout


def home_index(root, git_identity):
    if git_identity["git_state"] == "no-git":
        return None, set(), set()
    staged = home_git_paths(root, "ls-files", "--stage", "-z")
    head = (
        home_git_paths(root, "ls-tree", "-r", "-z", git_identity["head"])
        if git_identity["head"] else b""
    )
    tracked, gitlinks = set(), set()
    for line in (*staged.split(b"\0"), *head.split(b"\0")):
        if line:
            fields, name = line.split(b"\t", 1)
            paths = gitlinks if fields.startswith(b"160000 ") else tracked
            paths.add(name.decode("utf-8"))
    return content_hash(staged), tracked, gitlinks


def _repository_identity(root, relative, *, submodule):
    path = checked_path(root, relative)
    if not path.is_dir():
        return {"status": "not-cloned"}
    for parent in path.parents:
        if parent == root:
            break
        if os.path.lexists(parent / ".git"):
            raise ValueError(f"Home exclusion is inside another Git worktree: {relative}")
    marker = path / ".git"
    if marker.is_symlink():
        raise ValueError(f"Home repository Git marker must not be a symlink: {relative}")
    if not marker.exists():
        if not submodule and any(path.iterdir()):
            raise ValueError(f"Registered Home path is populated but is not a clone: {relative}")
        return {"status": "not-cloned"}
    properties = home_git_paths(path, "rev-parse", "--path-format=absolute",
                                "--show-toplevel", "--git-dir", "--git-common-dir")
    top, git_dir, common = map(Path, os.fsdecode(properties).splitlines())
    if top != path or git_dir != common or (common.is_relative_to(root / ".git") and not submodule):
        raise ValueError(f"Registered Home path is not an original Git checkout: {relative}")
    if submodule:
        reported_root = home_git_paths(path, "rev-parse", "--show-superproject-working-tree")
        if Path(os.fsdecode(reported_root).removesuffix("\n")) != root:
            raise ValueError(f"Submodule does not belong to this Home: {relative}")
    return {
        "status": "checked-out",
        "directory": _directory_identity(path),
        "git_directory": _directory_identity(git_dir),
        "git_path": str(git_dir),
    }


def _worktrees(root, git_identity):
    if git_identity["git_state"] == "no-git":
        return []
    rows = home_git(root, "worktree", "list", "--porcelain", "-z", text=False)
    quoted_paths = rows.returncode != 0
    delimiter = b"\n" if quoted_paths else b"\0"
    # Older supported Git versions provide only the line-delimited form.
    output = home_git_paths(root, "worktree", "list", "--porcelain") if quoted_paths else rows.stdout
    worktrees = []
    for entry in output.split(delimiter * 2):
        record = {}
        for line in entry.split(delimiter):
            if not line:
                continue
            key, _, value = line.partition(b" ")
            if quoted_paths and key == b"worktree" and value.startswith(b'"') and value.endswith(b'"'):
                from codecs import escape_decode

                value = escape_decode(value[1:-1])[0]
            record[key.decode("ascii")] = value.decode("utf-8")
        if record.get("worktree") and record["worktree"] != str(root):
            worktrees.append(record)
    return worktrees


def _belongs_to_home(root, directory):
    if not directory.is_dir() or directory.resolve() != directory:
        return False
    result = home_git(directory, "rev-parse", "--path-format=absolute",
                      "--show-toplevel", "--git-common-dir")
    return result.returncode == 0 and result.stdout.splitlines() == [str(directory), str(root / ".git")]


def _observed_rule_files(worktree, rulers_dir):
    """Hash working files without Git filters or task-provided validation code."""
    rules_root = checked_home_path(worktree, rulers_dir, directory=True)
    observed = {name: file_identity(checked_home_path(worktree, name)) for name in HOME_ACTIVITY_FILES}
    if not rules_root.exists():
        return observed
    if not rules_root.is_dir():
        raise ValueError(f"Rules location is not a directory: {rules_root}")

    def unreadable(error):
        raise error

    ignored = RULE_CACHE_DIRECTORIES | {".plans", ".transactions", ".rulers-work"}
    for folder, dirs, files in os.walk(rules_root, onerror=unreadable, followlinks=False):
        directory = Path(folder)
        checked_home_path(worktree, directory.relative_to(worktree).as_posix(), directory=True)
        dirs[:] = [name for name in dirs if name not in ignored]
        for name in files:
            path = directory / name
            if stat.S_ISREG(path.lstat().st_mode):
                observed[path.relative_to(worktree).as_posix()] = content_hash(path.read_bytes())
    return observed


def active_home_worktrees(root, git_identity, rulers_dir, *, pending_review=False):
    """Report checked-out rule versions independently of the Home write approval."""
    worktrees = _worktrees(root, git_identity)
    if not worktrees:
        return []
    state_file = rulers_dir + "/RULERS_STATE.json"
    try:
        original = _observed_rule_files(root, rulers_dir)
    except (ValueError, OSError):
        original = None
    original_tree = home_git(root, "rev-parse", "--verify", "HEAD:" + rulers_dir)
    active = []
    for worktree in worktrees:
        path = Path(worktree["worktree"])
        record = {
            "path": str(path),
            "branch": worktree.get("branch", "").removeprefix("refs/heads/") or None,
            "head": worktree.get("HEAD"),
            "rules_tree": None,
            "rules_state_sha256": None,
            "different_observed_files": [],
            "adoption": "unverified",
        }
        if "prunable" not in worktree and _belongs_to_home(root, path):
            tree = home_git(path, "rev-parse", "--verify", "HEAD:" + rulers_dir)
            record["rules_tree"] = tree.stdout.strip() if tree.returncode == 0 else None
            try:
                task = _observed_rule_files(path, rulers_dir)
            except (ValueError, OSError):
                task = None
            if task is not None:
                record["rules_state_sha256"] = task.get(state_file)
            if original is not None and task is not None:
                differences = [name for name in sorted(original.keys() | task.keys())
                               if original.get(name) != task.get(name)]
                record["different_observed_files"] = differences
                needs_review = (pending_review or differences or task.get(state_file) is None
                                or record["rules_tree"] != original_tree.stdout.strip())
                record["adoption"] = "review-needed" if needs_review else "matches-home"
        active.append(record)
    return active


def home_rules_context(root, rulers_dir):
    from .validation import build_runtime_context, inspect_project

    state_file = checked_path(root, rulers_dir + "/RULERS_STATE.json")
    if not state_file.exists():
        return "uninstalled", None, None
    inspection = inspect_project(project_root=root, rulers_dir=rulers_dir)
    context = build_runtime_context(inspection)
    policy = (inspection.state or {}).get("policy") or {}
    return (
        "blocked" if context["blocked"] else context["phase"],
        policy.get("id") if isinstance(policy, dict) else None,
        context["next_action"],
    )


def home_summary(plan):
    scope = plan["home_scope"]
    workspace = plan["root_scope"]
    return {
        **plan["home_identity"],
        "repositories": scope["repositories"],
        "excluded_roots": scope["excluded_roots"],
        "home_input_count": len(plan["scopes"][workspace]["inputs"]),
        "approved_targets": sorted(plan["changes"].get(workspace, {}).get("files", {})),
    }


def normalize_home_scope(root, rulers_dir, raw, topology, git_identity, state):
    index, tracked, gitlinks = home_index(root, git_identity)
    modules = {module["path"] for module in topology["modules"]}
    if gitlinks != modules:
        paths = ", ".join(sorted(gitlinks ^ modules))
        raise ValueError("Home direct Git submodule declarations and tracked gitlinks differ: " + paths)

    registered = set(raw["excluded_roots"])
    repository_paths = registered | modules
    nested = {}
    for worktree in _worktrees(root, git_identity):
        path = Path(worktree["worktree"])
        if not path.is_relative_to(root):
            continue
        relative = path.relative_to(root).as_posix()
        if relative in repository_paths:
            raise ValueError(f"Home repository exclusion overlaps a linked worktree: {relative}")
        local = checked_path(root, relative)
        if local.exists() and not _belongs_to_home(root, local):
            raise ValueError(f"Home worktree registration is inconsistent: {relative}")
        nested[relative] = _directory_identity(local) if local.exists() else None
    validate_home_paths(root, rulers_dir, sorted(repository_paths | nested.keys()))
    excluded = repository_paths | nested.keys() | set(HOME_LOCAL_ROOTS) | {
        f"{rulers_dir}/.plans", f"{rulers_dir}/.transactions",
    }
    path_checks = [(Path(name), "tracked Home path") for name in sorted(tracked)]
    managed = state.get("managed_files", {})
    if not isinstance(managed, dict):
        raise ValueError(f"Invalid State managed_files: {rulers_dir}/RULERS_STATE.json; use plan-repair")
    path_checks.extend((_relative(name), "State-managed path") for name in sorted(managed))
    for relative, owner in path_checks:
        if any(home_paths_overlap(relative, Path(exclusion)) for exclusion in excluded):
            raise ValueError(f"Home exclusion overlaps a {owner}: {relative}")
        if owner == "State-managed path":
            checked_home_path(root, relative.as_posix())
    for relative in sorted(excluded):
        path = checked_path(root, relative)
        if path.exists() and not path.is_dir():
            raise ValueError(f"Home exclusion must be a directory: {relative}")
    return {
        "files": raw["files"],
        "excluded_roots": sorted(excluded),
        "index_sha256": index,
        "nested_worktrees": nested,
        "repositories": [
            {
                "path": relative,
                "kind": "direct-submodule" if relative in modules else "ordinary-clone",
                "registered": relative in registered,
                **_repository_identity(root, relative, submodule=relative in modules),
            }
            for relative in sorted(repository_paths)
        ],
    }


def home_files(root, discovery):
    """Enumerate Home inputs, including tracked paths that Git would ignore."""
    excluded = initialization_exclusions(discovery)
    rules = discovery["rulers_dir"]

    def outside(relative):
        return not any(relative == path or relative.startswith(path + "/") for path in excluded)

    def walk(directory, local_dirs=()):
        for folder, dirs, files in os.walk(directory, followlinks=False):
            for name in sorted(dirs + files):
                path = Path(folder) / name
                relative = path.relative_to(root).as_posix()
                if not outside(relative) or (name in dirs and name in local_dirs):
                    if name in dirs:
                        dirs.remove(name)
                    continue
                if path.is_symlink() or name not in dirs:
                    yield relative

    _, tracked, _ = home_index(root, discovery["home_identity"])
    if discovery["home_identity"]["git_state"] == "no-git":
        names = set(walk(root))
    else:
        pathspec = [":(top,exclude,literal)" + path for path in sorted(excluded)]
        untracked = home_git_paths(root, "ls-files", "--others", "--exclude-standard", "-z", "--", ".", *pathspec)
        names = {item.decode("utf-8").rstrip("/") for item in untracked.split(b"\0") if item}
        names.update(walk(root / rules, RULE_CACHE_DIRECTORIES))
        state_file = root / rules / "RULERS_STATE.json"
        if state_file.is_file():
            names.update(read_json(state_file).get("managed_files", {}))
    names.update(tracked)
    names.update(HOME_FIXED_FILES)
    checked_parents = {root}
    for relative in sorted(names):
        if not outside(relative):
            continue
        path = root / relative
        for parent in path.parents:
            if parent in checked_parents:
                break
            label = parent.relative_to(root).as_posix()
            checked_path(root, label)
            if os.path.lexists(parent / ".git"):
                raise ValueError(f"Unregistered Git worktree in Home scope: {label}")
            checked_parents.add(parent)
        try:
            mode = path.lstat().st_mode
        except (FileNotFoundError, NotADirectoryError):
            continue
        if stat.S_ISREG(mode) or stat.S_ISLNK(mode):
            yield relative, path
        elif path.is_dir() and os.path.lexists(path / ".git"):
            raise ValueError(f"Unregistered Git worktree in Home scope: {relative}")


def home_file_identity(path):
    if path.is_symlink():
        return "symlink:" + content_hash(os.fsencode(os.readlink(path)))
    return content_hash(path.read_bytes())


def initialization_layout(plan, project, scope):
    layout = resolve_layout(project, scope["rulers_dir"])
    if plan["mode"] == "home":
        return replace(layout, reviewed_home_targets=frozenset(scope.get("files", {})))
    return layout
