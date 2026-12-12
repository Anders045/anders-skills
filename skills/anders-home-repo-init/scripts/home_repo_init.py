#!/usr/bin/env python3
"""Plan and apply Home project files and the selected business repository directory."""
from __future__ import annotations

import argparse
import ast
import base64
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote


SKILL = Path(__file__).resolve().parents[1]
ENGINE = SKILL / "engine"
sys.path.insert(0, str(ENGINE / "scripts"))

from rulers_lib.initialization import choose_rulers_dir
from rulers_lib.initialization_home import (
    HOME_CACHE, HOME_MANIFEST_READER, HOME_START_SCRIPT, HOME_START_SKILL, HOME_WORKFLOW,
    active_home_worktrees, checked_home_path, home_identity, home_rules_context, validate_home_paths,
)
from rulers_lib.module_contracts import content_hash, identity, json_bytes, read_json
from rulers_lib.rule_loading import references

from home_manifest import EMPTY_MANIFEST, read_manifest
from home_source_root import create_source_directories, missing_source_directories, read_registered_inventory


PREVIOUS_READERS = {
    "sha256:cada8bebb2f84b76fb0719c90da76e1d425d4e24ef05fed78a1e2d7d466d77e4",
    "sha256:a267fe2afd7e954d074c2a6e8ab9f99c65dcd2e69d37192a12c9c51988e2a6bf",
}
# Unmodified 1.0.0 generated entries from 0a49bee, including the appended sources block.
PREVIOUS_DEFAULTS = {
    HOME_START_SCRIPT: "sha256:ae0c4ac2801c2e3e8e766c31cd0ef9cde2020ba3dca42dff4e2fe76a33050954",
    HOME_START_SKILL: "sha256:4eae4f78732241304462d985f7fb547404ca9d73ea7816460231b05197181c62",
    HOME_WORKFLOW: "sha256:fff7e36252e37705a96eba10788472660780932cb7c0cc4e228e58336cac1e1c",
}


def _is_previous_default(target, content, rulers_dir):
    if target not in PREVIOUS_DEFAULTS or content is None:
        return False
    normalized = content.replace(b"\r\n", b"\n")
    if target == HOME_START_SCRIPT:
        assignment = b"RULERS_DIR = " + json.dumps(rulers_dir).encode() + b"\n"
        normalized = normalized.replace(assignment, b"RULERS_DIR = {{RULERS_DIR_LITERAL}}\n", 1)
    return content_hash(normalized) == PREVIOUS_DEFAULTS[target]


MAINTENANCE_TOOLS = {
    "scripts/home_repos.py": "home_repos.py",
    "scripts/home_repos_openidea.py": "home_repos_openidea.py",
}
TEMPLATES = {
    "README.md": "README.md",
    HOME_WORKFLOW: "workflow.md",
    HOME_START_SKILL: "SKILL.md",
    HOME_START_SCRIPT: Path(HOME_START_SCRIPT).name,
    **MAINTENANCE_TOOLS,
}
ENTRY_MARKERS = (b"<!-- anders-home-repo:begin -->", b"<!-- anders-home-repo:end -->")
PROFILE_MARKERS = (b"<!-- anders-home-workflow:begin -->", b"<!-- anders-home-workflow:end -->")
SOURCES_MARKERS = (b"<!-- anders-home-sources:begin -->", b"<!-- anders-home-sources:end -->")


def _canonical_root(raw):
    path = Path(raw).expanduser()
    if path.is_symlink():
        raise ValueError("Home root must not be a symbolic link")
    return path.resolve()


def _template(name, **values):
    content = (SKILL / "templates" / (name + ".tmpl")).read_bytes()
    for key, value in values.items():
        content = content.replace(b"{{" + key.encode() + b"}}", value.encode("utf-8"))
    return content


def _read(root, relative):
    path = checked_home_path(root, relative)
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError(f"Expected a regular Home file: {relative}")
    return path.read_bytes()


def _previous_home_prefix(entry, profile):
    """Read the installed namespace from Home's two managed entry points."""
    prefixes = {
        prefix
        for content, section in ((entry, b"repo"), (profile, b"workflow"))
        for prefix in re.findall(rb"(?m)^<!-- ([a-z]+)-home-" + section + rb":(?:begin|end) -->\r?$", content)
        if prefix == b"anders" or prefix.upper() + b" Home Repo" in content
    }
    if len(prefixes) > 1:
        raise ValueError("Conflicting Home prefixes in AGENTS.md or PROJECT_PROFILE.md. Review both entries.")
    return next(iter(prefixes - {b"anders"}), None)


def _previous_spelling(template, prefix):
    return template.replace(b"anders-", prefix + b"-").replace(b"Anders ", prefix.upper() + b" ")


def _rename_default_document(current, generated, prefix):
    if current is None:
        return generated
    if prefix and current.replace(b"\r\n", b"\n") == _previous_spelling(generated, prefix):
        return generated.replace(b"\n", b"\r\n") if b"\r\n" in current else generated
    return current


def _rename_home_block(content, block, prefix, target):
    """Only a complete, unedited block can be replaced in the reviewed candidate."""
    if not prefix:
        return content
    block = block.rstrip(b"\n")
    previous = _previous_spelling(block, prefix)
    lines = previous.splitlines()
    counts = content.count(lines[0]), content.count(lines[-1])
    if counts == (0, 0):
        return content
    if counts == (1, 1):
        for newline in (b"\n", b"\r\n"):
            old = previous.replace(b"\n", newline)
            if old in content:
                return content.replace(old, block.replace(b"\n", newline), 1)
    raise ValueError(f"Existing {target} has a customized or incomplete Home block. Review it before renaming.")


def _with_marked_entry(current, addition, markers, *, target="AGENTS.md"):
    before, after = markers
    normalized = current.replace(b"\r\n", b"\n")
    count = normalized.count(before), normalized.count(after)
    if count == (0, 0):
        return _append(current, addition)
    if count == (1, 1):
        start, end = normalized.index(before), normalized.index(after)
        if start < end and normalized[start:end + len(after)] == addition.rstrip(b"\n"):
            return current
    raise ValueError(f"Existing {target} has conflicting Anders Home markers. Review the entry before planning.")


def _append(current, addition):
    newline = b"\r\n" if b"\r\n" in current else b"\n"
    separator = (b"" if current.endswith(b"\n") else newline) + newline if current else b""
    return current + separator + addition.replace(b"\n", newline)


def _with_workflow_pointer(profile, root, rulers_dir, previous_prefix=None):
    link = os.path.relpath(root / HOME_WORKFLOW, root / rulers_dir)
    before, after = PROFILE_MARKERS
    pointer = before + f"\n- [Anders Home Repo 工作流]({link})\n".encode("utf-8") + after + b"\n"
    profile = _rename_home_block(profile, pointer, previous_prefix, f"{rulers_dir}/PROJECT_PROFILE.md")
    if before in profile or after in profile:
        normalized = profile.replace(b"\r\n", b"\n")
        if normalized.count(before) != 1 or normalized.count(after) != 1 or pointer not in normalized:
            raise ValueError(
                f"Existing {rulers_dir}/PROJECT_PROFILE.md has a conflicting Home workflow pointer. "
                "Review the existing pointer before planning."
            )
        return profile
    identity_section = re.search(rb"(?m)^##[ \t]+" + "项目身份".encode() + rb"[ \t]*(?=\r?$)", profile)
    if not identity_section:
        return _append(profile, "## 项目身份\n\n".encode() + pointer)
    newline = b"\r\n" if b"\r\n" in profile else b"\n"
    end = identity_section.end()
    return profile[:end] + newline * 2 + pointer.replace(b"\n", newline).rstrip(b"\r\n") + profile[end:]


def _with_local_ignores(content, repositories):
    newline = b"\r\n" if b"\r\n" in content else b"\n"
    for path in (*repositories, ".codegraph", HOME_CACHE):
        pattern = f"/{path}/".encode("utf-8")
        parts = path.split("/")
        equivalent = {("/".join(parts[:index]) + "/").encode("utf-8")
                      for index in range(1, len(parts) + 1)}
        lines = content.splitlines()
        matches = [index for index, line in enumerate(lines) if line.lstrip(b"/") in equivalent]
        if matches and not any(line.startswith(b"!") for line in lines[matches[-1] + 1:]):
            continue
        if content and not content.endswith(b"\n"):
            content += newline
        content += pattern + newline
    return content


def _write_candidate(root, relative, data):
    path = checked_home_path(root, relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as stream:
            stream.write(data)
    except FileExistsError:
        if not path.is_file() or path.read_bytes() != data:
            raise ValueError(f"Home candidate changed: {relative}; prepare a fresh review") from None


def _supports_task_entry(content):
    """Check the public routes without executing a customized Home script."""
    try:
        tree = ast.parse(content)
    except (SyntaxError, ValueError):
        return False
    main = next((node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main"), None)
    if not main or b"__main__" not in content:
        return False
    commands = {}
    summaries = set()
    for node in ast.walk(main):
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            call = node.value
            if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                    and call.func.attr == "add_parser" and call.args and isinstance(call.args[0], ast.Constant)):
                commands[node.targets[0].id] = call.args[0].value
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "add_argument" and isinstance(node.func.value, ast.Name)
                and any(isinstance(arg, ast.Constant) and arg.value == "--summary" for arg in node.args)):
            summaries.add(node.func.value.id)
    return ({"source", "start", "resume", "attach"} <= set(commands.values())
            and any(commands.get(key) == "resume" for key in summaries)
            and any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "checked_origin" for node in ast.walk(tree)))


def _validate_existing_workflow(content):
    prose = re.sub(r"<!--.*?-->", "", content.decode("utf-8"), flags=re.DOTALL)
    command = (
        r"\bpython(?:3(?:\.\d+)?)?[ \t]+(?:-\S+[ \t]+)*"
        r"['\"]?(?:[\w./-]*/)?anders_start\.py['\"]?[ \t]+(source|start|attach)\b"
    )
    routes = set(re.findall(command, prose))
    skill = "../" + HOME_START_SKILL
    links = {unquote(link.strip("<>")) for link in references(prose)[1]}
    for route, section in (("start", "开工"), ("attach", "首次修改业务仓")):
        if f"{skill}#{section}" in links:
            routes.add(route)
    # The generated workflow already links to the Skill on its start trigger line.
    if re.search(r"(?m)^- 准备建任务分支[^\n]*\]\(" + re.escape(skill) + r"\)", prose):
        routes.add("start")
    missing = [route for route in ("source", "start", "attach") if route not in routes]
    if missing:
        raise ValueError(
            f"Existing {HOME_WORKFLOW} is missing Anders routes for {', '.join(missing)}. "
            "Document the local anders_start.py commands or link start and attach to their anders-start steps. "
            "Review or relocate the existing workflow before adoption."
        )


def _validate_existing_payload(target, current, generated):
    if current == generated or target == "README.md":
        return
    if target == HOME_WORKFLOW:
        _validate_existing_workflow(current)
        return
    if target == HOME_START_SKILL:
        frontmatter = re.match(rb"\A---\r?\n(.*?)\r?\n---(?:\r?\n|\Z)", current, re.DOTALL)
        compatible = bool(frontmatter and re.search(
            rb"(?m)^name:[ \t]+(?P<quote>['\"]?)anders-start(?P=quote)[ \t]*\r?$", frontmatter.group(1),
        ) and re.search(rb"(?m)^description:[ \t]+\S", frontmatter.group(1)))
    else:
        if not _supports_task_entry(current):
            raise ValueError(f"Customized {target}: preserve local changes and review origin checks "
                             "and resume --summary against the new template before adoption.")
        return
    if not compatible:
        raise ValueError(f"Existing {target} cannot serve as the Anders Home entry. Review or relocate it before adoption.")


def _default_branch_block(content, assignment):
    functions = [node for node in ast.parse(content).body
                 if isinstance(node, ast.FunctionDef) and node.name == "_repository_base"]
    if len(functions) != 1:
        return None
    matches = [
        (statement.orelse, index)
        for statement in functions[0].body if isinstance(statement, ast.If)
        for index, node in enumerate(statement.orelse)
        if ast.dump(node) == assignment
    ]
    return matches[0] if len(matches) == 1 else None


def _with_unconfirmed_base_check(current, generated):
    if current == generated:
        return current
    assignment = ast.dump(ast.parse('branch = repo["main_branch"]').body[0])
    selected = _default_branch_block(current, assignment)
    if selected is None:
        raise ValueError(f"Cannot verify the default branch in customized {HOME_START_SCRIPT}. Review the null-branch guard.")
    block, position = selected
    template, template_position = _default_branch_block(generated, assignment)
    guard = template[template_position + 1]
    if len(block) <= position + 1:
        raise ValueError(f"No default-branch lookup follows the assignment in {HOME_START_SCRIPT}")
    following = block[position + 1]
    if ast.dump(following) == ast.dump(guard):
        return current
    original = block[position]
    if original.end_lineno >= following.lineno:
        raise ValueError(f"Separate the default-branch lookup from its assignment in {HOME_START_SCRIPT} before adoption")
    lines = current.splitlines(keepends=True)
    indent = lines[original.lineno - 1][:original.col_offset]
    newline = b"\r\n" if lines[original.end_lineno - 1].endswith(b"\r\n") else b"\n"
    insert = b"".join(indent + line.encode() + newline for line in ast.unparse(guard).splitlines())
    candidate = b"".join(lines[:original.end_lineno]) + insert + b"".join(lines[original.end_lineno:])
    try:
        ast.parse(candidate)
    except SyntaxError as error:
        raise ValueError(f"Could not preserve the indentation in {HOME_START_SCRIPT} while adding the null-branch guard") from error
    return candidate


def prepare(root, name, manifest_path, explicit_rulers_dir, *, plan_source_root):
    git_identity = home_identity(root)
    rulers_dir = choose_rulers_dir(root, explicit_rulers_dir)
    validate_home_paths(root, rulers_dir, [])
    name = (name or root.name).strip()
    if not name or len(name) > 120 or not name.isprintable():
        raise ValueError("Use a single-line Home name of at most 120 characters")
    name = re.sub(r"([\\`*_<>\[\]])", r"\\\1", name)

    existing_manifest = _read(root, "repos.yaml")
    if manifest_path:
        candidate = Path(manifest_path).expanduser()
        if candidate.is_symlink() or not candidate.is_file():
            raise ValueError("Manifest candidate must be a regular YAML file")
        manifest = candidate.read_bytes()
    else:
        manifest = existing_manifest
    source_directory = None
    if plan_source_root:
        source_root, repositories = read_registered_inventory(manifest, root)
        source_directory = {
            "path": source_root,
            "missing_directories": missing_source_directories(root, rulers_dir, source_root, git_identity),
        }
    else:
        if manifest is None:
            manifest = EMPTY_MANIFEST
        source_root, repositories = read_manifest(manifest, root)
    clone_roots = sorted(f"{source_root}/{repo['path']}" for repo in repositories)
    previous_roots = []
    if existing_manifest is not None and existing_manifest != manifest:
        previous_source, previous = read_manifest(existing_manifest, root)
        previous_roots = [f"{previous_source}/{repo['path']}" for repo in previous]
    exclusions = sorted(set(clone_roots) | set(previous_roots))
    validate_home_paths(root, rulers_dir, exclusions)

    entry = _read(root, "AGENTS.md") or b""
    existing_profile = _read(root, rulers_dir + "/PROJECT_PROFILE.md")
    previous_prefix = _previous_home_prefix(entry, existing_profile or b"")
    files = {}
    maintenance_replacements = []
    for target, template in TEMPLATES.items():
        current = _read(root, target)
        generated = _template(template, HOME_NAME=name, RULERS_DIR_LITERAL=json.dumps(rulers_dir))
        if _is_previous_default(target, current, rulers_dir):
            if b"\r\n" in current:
                generated = generated.replace(b"\n", b"\r\n")
            current = None
        if current is not None and target not in MAINTENANCE_TOOLS:
            _validate_existing_payload(target, current, generated)
        desired = current if current is not None else generated
        if target == "README.md":
            desired = _rename_default_document(current, generated, previous_prefix)
        elif target in MAINTENANCE_TOOLS:
            desired = generated
            if current is not None and current != desired:
                maintenance_replacements.append(target)
        elif target == HOME_WORKFLOW:
            desired = _with_marked_entry(desired, _template("sources-workflow.md"), SOURCES_MARKERS, target=HOME_WORKFLOW)
        elif target == HOME_START_SCRIPT and current is not None:
            desired = _with_unconfirmed_base_check(current, generated)
        if desired != current:
            files[target] = desired
    reader = (SKILL / "scripts/home_manifest.py").read_bytes()
    installed_reader = _read(root, HOME_MANIFEST_READER)
    if installed_reader is None or content_hash(installed_reader) in PREVIOUS_READERS:
        files[HOME_MANIFEST_READER] = reader
    elif installed_reader != reader:
        raise ValueError(
            f"Existing {HOME_MANIFEST_READER} differs from the packaged manifest reader. Review it before adoption."
        )
    if manifest != existing_manifest:
        files["repos.yaml"] = manifest
    entry_block = _template("AGENTS.md")
    updated = _rename_home_block(entry, entry_block, previous_prefix, "AGENTS.md")
    updated = _with_marked_entry(updated, entry_block, ENTRY_MARKERS)
    if updated != entry:
        files["AGENTS.md"] = updated
    ignore = _read(root, ".gitignore") or b""
    ignore_roots = set(clone_roots)
    for repo in repositories:
        alternate = f"sources/{repo['path']}"
        if alternate in ignore_roots or os.path.lexists(root / alternate):
            continue
        try:
            validate_home_paths(root, rulers_dir, [alternate])
        except (OSError, ValueError):
            continue  # An optional task location must not hide existing or managed Home content.
        ignore_roots.add(alternate)
    updated_ignore = _with_local_ignores(ignore, sorted(ignore_roots))
    if updated_ignore != ignore:
        files[".gitignore"] = updated_ignore

    default = _template("PROJECT_PROFILE.md", HOME_NAME=name, RULERS_DIR=rulers_dir)
    default = _with_workflow_pointer(default, root, rulers_dir)
    profile = _rename_default_document(existing_profile, default, previous_prefix)
    if profile != default:
        profile = _with_workflow_pointer(profile, root, rulers_dir, previous_prefix)
    include_profile = profile != existing_profile
    if include_profile:
        files["PROJECT_PROFILE.md"] = profile

    prefix = ".rulers-work/anders-home/" + identity({
        "files": {path: content_hash(data) for path, data in files.items()},
        "excluded_roots": exclusions,
    })[7:]
    candidates = {target: prefix + "/files/" + target for target in files}
    for path, data in files.items():
        _write_candidate(root, candidates[path], data)

    scope = prefix + "/scope.json"
    home_files = {target: path for target, path in candidates.items() if target != "PROJECT_PROFILE.md"}
    _write_candidate(root, scope, json_bytes({"files": home_files, "excluded_roots": exclusions}))
    inputs = None
    if include_profile:
        inputs = prefix + "/profile.json"
        _write_candidate(root, inputs, json_bytes({
            "projects": {"workspace": {"profile": candidates["PROJECT_PROFILE.md"]}},
        }))
    policy = "strict-cn" if _read(root, rulers_dir + "/RULERS_STATE.json") is None else None
    return rulers_dir, scope, inputs, policy, len(repositories), source_directory, maintenance_replacements


def _engine(*args):
    result = subprocess.run(
        [sys.executable, "-B", str(ENGINE / "scripts/rulers_init.py"), *map(str, args)],
        capture_output=True, text=True,
    )
    if result.returncode:
        raise ValueError((result.stderr or result.stdout).strip().removeprefix("ERROR: "))
    return json.loads(result.stdout)


def _report_rules(result, root, rulers_dir):
    home = result["home"]
    home["rules_state"], home["policy"], home["rules_next_action"] = home_rules_context(root, rulers_dir)
    home["active_worktrees"] = active_home_worktrees(
        root, home, rulers_dir, pending_review=result.get("status") == "review",
    )


def _reviewed_manifest(root, plan, source_root):
    changes = plan["changes"].get(plan["root_scope"], {}).get("files", {})
    if "repos.yaml" in changes:
        encoded = changes["repos.yaml"]
        manifest = base64.b64decode(encoded, validate=True) if encoded is not None else None
    else:
        manifest = _read(root, "repos.yaml")
    selected, _ = read_registered_inventory(manifest, root)
    if source_root != selected:
        raise ValueError("Approved directory must match the reviewed repos.yaml source_root")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    plan_parser = subparsers.add_parser("init-plan")
    plan_parser.add_argument("--project-root", required=True)
    plan_parser.add_argument("--home-name")
    plan_parser.add_argument("--rulers-dir")
    plan_parser.add_argument("--manifest")
    plan_parser.add_argument("--output")
    plan_parser.add_argument("--plan-source-root", action="store_true",
                             help="preview the directory for an explicit repos.yaml source_root")
    apply_parser = subparsers.add_parser("init-apply")
    apply_parser.add_argument("--plan", required=True, type=Path)
    apply_parser.add_argument("--reviewed-by", default="")
    apply_parser.add_argument("--evidence", default="")
    apply_parser.add_argument("--create-source-root", metavar="APPROVED_RELATIVE_PATH",
                              help="create the reviewed source_root after applying the file plan")
    options = parser.parse_args()
    try:
        if options.command == "init-plan":
            root = _canonical_root(options.project_root)
            rulers_dir, scope, inputs, policy, count, source_directory, replacements = prepare(
                root, options.home_name, options.manifest, options.rulers_dir,
                plan_source_root=options.plan_source_root,
            )
            args = ["init-plan", "--project-root", root, "--rulers-dir", rulers_dir, "--home-scope", scope]
            for option, value in (("--candidates", inputs), ("--policy", policy), ("--output", options.output)):
                if value is not None:
                    args.extend([option, value])
            result = _engine(*args)
            result["home"]["registered_repositories"] = count
            if source_directory is not None:
                result["home"]["source_directory"] = source_directory
            if replacements:
                result["home"]["maintenance_replacements"] = replacements
        else:
            plan = read_json(options.plan)
            if plan.get("mode") != "home":
                raise ValueError("Home apply requires a reviewed Home initialization plan")
            root = Path(plan["project_root"])
            rulers_dir = plan["rulers_dir"]
            source_root = options.create_source_root
            if source_root is not None:
                if not options.reviewed_by.strip() or not options.evidence.strip():
                    raise ValueError("Creating the business repository directory requires reviewer and evidence")
                manifest = _reviewed_manifest(root, plan, source_root)
                missing_source_directories(root, rulers_dir, source_root, home_identity(root))
            result = _engine(
                "init-apply", "--plan", options.plan,
                "--reviewed-by", options.reviewed_by, "--evidence", options.evidence,
            )
            if source_root is not None:
                git_identity = home_identity(root)
                if git_identity != plan["home_identity"] or _read(root, "repos.yaml") != manifest:
                    raise ValueError("Home or repos.yaml changed before directory creation; replan")
                missing_source_directories(root, rulers_dir, source_root, git_identity)
                created = create_source_directories(root, source_root)
                if missing_source_directories(root, rulers_dir, source_root, git_identity):
                    raise ValueError("Business repository directory is missing after creation")
                result["home"]["source_directory"] = {"path": source_root, "created_directories": created}
                if created:
                    result["operation"] = "apply"
        _report_rules(result, root, rulers_dir)
    except (KeyError, OSError, RuntimeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
