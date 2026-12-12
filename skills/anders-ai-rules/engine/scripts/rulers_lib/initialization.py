"""Default initialization discovery, shared by preparation and reviewed application."""

from pathlib import Path

from .module_contracts import (
    checked_path,
    read_json,
    identity,
    content_hash,
    write_plan,
    engine_identity,
)
from .module_git import discover_modules
from .paths import resolve_layout
from .initialization_home import (
    checked_home_path, git_for_home_topology, home_identity, home_rules_context, home_summary,
    initialization_layout, normalize_home_scope, read_home_scope,
)

INITIALIZATION_PLAN_SCHEMA_VERSION = 2


def choose_rulers_dir(root, explicit=None):
    if explicit is not None:
        return explicit
    import re
    from .root_entry import find_managed_blocks

    for name in ("AGENTS.md", "CLAUDE.md"):
        entry = root / name
        if entry.is_symlink():
            raise ValueError("Project entry must not be a symlink")
        if entry.is_file():
            blocks = find_managed_blocks(entry.read_text(encoding="utf-8"))
            if len(blocks) == 1:
                match = re.search(r"`([^`\n]+)/AGENTS\.md`", blocks[0].group())
                if match:
                    return match[1]
    return "documents/rulers"


def discover_initialization(*, project_root, rulers_dir=None, excluded=None, home_scope=None):
    root = Path(project_root).resolve()
    from .initialization_gitignore import check_gitignore_path

    check_gitignore_path(root)
    selected_dir = choose_rulers_dir(root, rulers_dir)
    home = {}
    if home_scope is not None:
        home = {
            "home_identity": home_identity(root),
            "home_scope": read_home_scope(root, home_scope, selected_dir),
            "home_scope_file": home_scope,
        }
    layout = resolve_layout(root, selected_dir)
    from .initialization_projection import SKIP

    if set(Path(layout.rulers_dir).parts) & SKIP:
        raise ValueError(
            "Rules directory conflicts with initialization scratch or dependency directories"
        )
    state_path = layout.rulers_root / "RULERS_STATE.json"
    try:
        if home:
            checked_path(root, selected_dir + "/RULERS_STATE.json")
            if state_path.exists() and not state_path.is_file():
                raise ValueError("expected a regular file")
        state = read_json(state_path) if state_path.is_file() else {}
    except (OSError, ValueError) as exc:
        if home:
            raise ValueError(f"Invalid State at {selected_dir}/RULERS_STATE.json; use plan-repair: {exc}") from exc
        raise
    previous_exclusions = [] if home else state.get("initialization", {}).get("excluded_modules", [])
    inherited = excluded is None
    excluded = sorted(set(previous_exclusions if inherited else excluded))
    topology = {"gitmodules_hash": None, "modules": []}
    if (layout.project_root / ".gitmodules").exists():
        topology = (
            discover_modules(layout.project_root, read_git=git_for_home_topology, read_checkout=False)
            if home else discover_modules(layout.project_root)
        )
    if home:
        home["home_scope"] = normalize_home_scope(
            root, selected_dir, home["home_scope"], topology, home["home_identity"], state,
        )
    names = {m["name"] for m in topology["modules"]}
    if home:
        excluded = sorted(names)
    elif not inherited and set(excluded) - names:
        raise ValueError("Excluded module is not a discovered direct submodule")
    excluded = sorted(set(excluded) & names)
    root_scope = "workspace"
    while not home and root_scope in names:
        root_scope = "_" + root_scope
    modules = {}
    for module in topology["modules"]:
        name = module["name"]
        record = {} if home else state.get("modules", {}).get(name, {})
        source_dir = record.get("source", {}).get("rulers_dir") or (
            choose_rulers_dir(layout.project_root / module["path"])
            if module["initialized"] and name not in excluded
            else "documents/rulers"
        )
        manifest = record.get("source", {}).get("manifest", "MODULE_EXPORT.json")
        source = checked_path(layout.project_root, module["path"])
        ready = False
        if module["initialized"] and name not in excluded:
            ready = (
                checked_path(source, source_dir) / "RULERS_STATE.json"
            ).is_file() and checked_path(source, source_dir + "/" + manifest).is_file()
        action = (
            "excluded"
            if name in excluded
            else "unavailable"
            if not module["initialized"]
            else "check-sync"
            if ready
            else "prepare-source"
        )
        modules[name] = {
            "git": module,
            "rulers_dir": source_dir,
            "manifest": manifest,
            "action": action,
        }
    return {
        "project_root": str(layout.project_root),
        "rulers_dir": layout.rulers_dir,
        "mode": "home" if home else "workspace" if modules else "single-project",
        "root_scope": root_scope,
        "topology": topology,
        "excluded_modules": excluded,
        "modules": modules,
        "missing_modules": [] if home else sorted(set(state.get("modules", {})) - names),
        "root_action": "check-existing" if state else "prepare-profile",
        **home,
    }


def add_initialization_commands(subparsers):
    parser = subparsers.add_parser(
        "init-plan",
        help="Discover the workspace and prepare one reviewed initialization plan",
    )
    parser.add_argument("--project-root", default=".")
    parser.add_argument("--rulers-dir")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--exclude-module", action="append", default=None)
    selection.add_argument("--include-all-modules", action="store_true")
    parser.add_argument("--candidates")
    parser.add_argument("--policy")
    parser.add_argument("--home-scope", help="Validated Home adapter input under .rulers-work")
    parser.add_argument("--output")
    parser = subparsers.add_parser("init-apply")
    parser.add_argument("--plan", required=True)
    parser.add_argument("--reviewed-by", default="")
    parser.add_argument("--evidence", default="")


def dispatch_initialization(args, *, skill_root):
    if args.command == "init-apply":
        plan_path = Path(args.plan)
        plan = read_json(plan_path)
        result = apply_initialization(
            plan,
            skill_root=skill_root,
            reviewed_by=args.reviewed_by,
            evidence=args.evidence,
            plan_path=plan_path,
        )
        if plan["mode"] == "home":
            result["home"] = home_summary(plan)
        return result
    plan = build_review_plan(
        skill_root=skill_root,
        project_root=Path(args.project_root).resolve(),
        rulers_dir=args.rulers_dir,
        excluded=[] if args.include_all_modules else args.exclude_module,
        candidates=args.candidates,
        policy=args.policy,
        home_scope=args.home_scope,
    )
    output = args.output or ".rulers-work/init-" + plan["digest"][7:23] + ".json"
    destination = Path(output)
    relative = (
        destination.relative_to(plan["project_root"]).as_posix()
        if destination.is_absolute()
        else destination.as_posix()
    )
    if not relative.startswith(".rulers-work/") or destination.suffix != ".json":
        raise ValueError("Initialization plans belong under .rulers-work/")
    if plan["mode"] == "home":
        checked_home_path(Path(plan["project_root"]), relative)
    write_plan(destination, plan, root=Path(plan["project_root"]))
    from .initialization_review import review_markdown

    review_path = checked_path(
        Path(plan["project_root"]), relative.removesuffix(".json") + ".review.md"
    )
    review_bytes = review_markdown(plan).encode("utf-8")
    if content_hash(review_bytes) != plan["review_sha256"]:
        raise ValueError("Review inputs changed during planning; replan")
    if review_path.exists():
        if not review_path.is_file() or review_path.read_bytes() != review_bytes:
            raise ValueError("Review output changed; choose a new output path")
    else:
        with review_path.open("xb") as report:
            report.write(review_bytes)
    summary = {
        "mode": plan["mode"],
        "status": plan["status"],
        "plan_path": output,
        "review_path": review_path.relative_to(plan["project_root"]).as_posix(),
        "modules": len(plan["modules"]),
        "root_scope": plan["root_scope"],
        "preparation": plan["preparation"][:6],
        "preparation_count": len(plan["preparation"]),
    }
    if plan["mode"] == "home":
        summary["home"] = home_summary(plan)
    return summary


def candidate_settings(root, candidates, policy):
    from .initialization_projection import files_under

    settings = (
        read_json(checked_path(root, candidates, required=True))
        if candidates
        else {"projects": {}}
    )
    if set(settings) - {"projects", "resolutions"} or not isinstance(
        settings.get("projects", {}), dict
    ):
        raise ValueError(
            "Candidates require projects mapping (workspace and module names)"
        )
    resolutions = settings.get("resolutions", [])
    if not isinstance(resolutions, list) or any(
        not isinstance(r, dict)
        or set(r) != {"module", "workspace_rule", "module_rule", "decision", "reason"}
        or r.get("decision") != "keep-scoped"
        or not all(isinstance(v, str) and v for v in r.values())
        for r in resolutions
    ):
        raise ValueError(
            "Ownership resolutions require module, workspace_rule, module_rule, keep-scoped decision and reason"
        )
    inputs = {candidates} if candidates else set()
    for name, project in settings.get("projects", {}).items():
        if not isinstance(project, dict) or set(project) - {
            "profile",
            "domains",
            "export_manifest",
            "adjustments",
            "readiness",
        }:
            raise ValueError("Unknown project candidate fields: " + name)
        domains = project.get("domains", {})
        if not isinstance(domains, dict):
            raise ValueError("Candidate domains must map names to directories")
        readiness = project.get("readiness", {})
        if not isinstance(readiness, dict) or any(
            not isinstance(domain, str) or domain not in domains
            or not isinstance(path, str) or not path
            for domain, path in readiness.items()
        ):
            raise ValueError("Readiness must map explicit domain candidates to source files")
        from .readiness import _source_paths

        for domain, relative in readiness.items():
            source = checked_path(root, relative, required=True)
            coverage = _source_paths(read_json(source))
            settings.setdefault("readiness_inputs", {}).setdefault(name, {})[domain] = {
                "source": relative,
                "coverage": coverage,
            }
        refs = [
            project[k]
            for k in ("profile", "export_manifest", "adjustments")
            if k in project
        ] + list(domains.values()) + list(readiness.values())
        if project.get("adjustments"):
            adjustment = read_json(
                checked_path(root, project["adjustments"], required=True)
            )
            from .module_adjustments import validate_adjustment_definition

            validate_adjustment_definition(adjustment)
            refs += list(adjustment.get("replace", {}).values()) + [
                v["path"] for v in adjustment.get("add", {}).values()
            ]
        for relative in refs:
            source = checked_path(root, relative)
            if source.is_file():
                inputs.add(relative)
            elif source.is_dir():
                if any(p.is_symlink() for p in source.rglob("*")):
                    raise ValueError("Candidate directories cannot contain symlinks")
                inputs.update(
                    p.relative_to(root).as_posix() for p in files_under(source)
                )
            else:
                raise ValueError("Candidate input missing: " + relative)
    settings["inputs"] = sorted(inputs)
    settings["policy"] = policy
    return settings


def referenced_inputs(root, discovery, settings):
    """Keep both installed and proposed evidence pinned through recovery."""
    from .reconcile import observed_files

    kept = set()
    for name, scope in [(discovery["root_scope"], discovery), *discovery["modules"].items()]:
        if scope.get("action") in ("excluded", "unavailable"):
            continue
        main = name == discovery["root_scope"]
        project = root if main else root / scope["git"]["path"]
        rules = checked_path(project, scope["rulers_dir"])
        candidate = settings.get("projects", {}).get(name, {})
        references = set()
        inputs = {"profile": "PROJECT_PROFILE.md"}
        if not main:
            inputs["export_manifest"] = scope["manifest"]
        for key, installed in inputs.items():
            sources = [checked_path(rules, installed)]
            if key in candidate:
                sources.append(checked_path(root, candidate[key], required=True))
            for source in sources:
                if not source.is_file():
                    continue
                try:
                    if key == "profile":
                        references.update(path for _, path, _ in observed_files(source.read_text(encoding="utf-8")))
                    else:
                        evidence = read_json(source).get("evidence", [])
                        if isinstance(evidence, list):
                            references.update(path for path in evidence if isinstance(path, str))
                except ValueError:
                    # Legacy formats may lack structured evidence. Keep all inputs.
                    return None
        kept.update((project.relative_to(root) / path).as_posix() for path in references)
    return sorted(kept)


def input_scopes(root, discovery):
    from .initialization_projection import snapshot_scope

    scopes = {
        discovery["root_scope"]: {
            "path": "",
            "rulers_dir": discovery["rulers_dir"],
            "inputs": snapshot_scope(root, discovery, discovery["root_scope"]),
        }
    }
    for name, module in discovery["modules"].items():
        if module["action"] not in ("excluded", "unavailable"):
            scopes[name] = {
                "path": module["git"]["path"],
                "rulers_dir": module["rulers_dir"],
                "inputs": snapshot_scope(root / module["git"]["path"], discovery, name),
            }
    return scopes


def stable_topology(discovery):
    return [
        {k: v for k, v in m["git"].items() if k != "dirty"}
        for m in discovery["modules"].values()
    ]


def verify_initialization_scope(plan, current):
    if current["mode"] != plan["mode"]:
        raise ValueError("Initialization mode changed; replan")
    if plan["mode"] == "home":
        if current["home_identity"] != plan["home_identity"]:
            raise ValueError("Home target directory or Git identity changed; replan")
        if current["home_scope"]["index_sha256"] != plan["home_scope"]["index_sha256"]:
            raise ValueError("Home Git index changed; replan")
        if current["home_scope"] != plan["home_scope"]:
            raise ValueError("Home repository scope changed; replan")
    if stable_topology(current) != stable_topology(plan):
        raise ValueError("Module topology changed; replan")


def verify_current_initialization_scope(plan, root):
    current = discover_initialization(
        project_root=root, rulers_dir=plan["rulers_dir"], excluded=plan["excluded_modules"],
        home_scope=plan.get("home_scope_file"),
    )
    verify_initialization_scope(plan, current)
    if plan["mode"] == "home":
        validate_home_outputs(root, plan, plan["changes"])


def verify_candidate_inputs(plan, root):
    from .module_contracts import file_identity

    locate = checked_home_path if plan["mode"] == "home" else checked_path
    for path, digest in plan["candidate_inputs"].items():
        if file_identity(locate(root, path, required=True)) != digest:
            raise ValueError(f"Candidate changed: {path}; replan without overwriting completed work")


def validate_home_outputs(root, plan, changes):
    from .transactions import validate_transaction_target

    for scope in changes.values():
        if scope["path"]:
            raise ValueError(f"Home change scope must stay in the original Home: {scope['path']}")
        layout = initialization_layout(plan, root, scope)
        for path in scope["files"]:
            validate_transaction_target(layout, path, restore_original=True)


def encode_changes(changes):
    import base64

    return {
        name: {
            **scope,
            "files": {
                p: base64.b64encode(content).decode() if content is not None else None
                for p, content in scope["files"].items()
            },
        }
        for name, scope in changes.items()
    }


def build_review_plan(
    *, skill_root, project_root, rulers_dir, excluded, candidates, policy, home_scope=None
):
    from .initialization_projection import project_batch
    from .module_contracts import file_identity

    root = Path(project_root).resolve()
    discovery = discover_initialization(
        project_root=root, rulers_dir=rulers_dir, excluded=excluded, home_scope=home_scope,
    )
    if discovery["mode"] == "home":
        status, existing_policy, next_action = home_rules_context(root, discovery["rulers_dir"])
        if next_action not in (None, "none"):
            raise ValueError(
                f"Home rules are {status} at {discovery['rulers_dir']}/RULERS_STATE.json; "
                f"resolve through {next_action} or the original approved interrupted plan before adoption"
            )
        if existing_policy and policy not in (None, existing_policy):
            raise ValueError(f"Home adoption preserves the existing {existing_policy} policy")
        if candidates:
            checked_home_path(root, candidates, required=True)
    settings = candidate_settings(root, candidates, policy)
    if set(settings.get("projects", {})) - {
        discovery["root_scope"],
        *discovery["modules"],
    }:
        raise ValueError("Candidate project is not in this workspace")
    if discovery["mode"] != "home":
        discovery["referenced_inputs"] = referenced_inputs(root, discovery, settings)
    scopes = input_scopes(root, discovery)
    input_paths = set(settings["inputs"])
    if discovery["mode"] == "home":
        input_paths.update(discovery["home_scope"]["files"].values())
        input_paths.add(home_scope)
        settings["inputs"] = sorted(input_paths)
    locate = checked_home_path if discovery["mode"] == "home" else checked_path
    inputs = {p: file_identity(locate(root, p, required=True)) for p in sorted(input_paths)}
    recipe = {
        **discovery,
        "initialization_plan_version": INITIALIZATION_PLAN_SCHEMA_VERSION,
        "engine_id": engine_identity(),
        "candidates": candidates,
        "policy": policy,
        "scopes": scopes,
        "candidate_inputs": inputs,
    }
    if discovery["mode"] == "home":
        from .plans import _tree_fingerprint

        recipe["engine_script_template_fingerprint"] = _tree_fingerprint(skill_root)
    if settings.get("readiness_inputs"):
        recipe["readiness_inputs"] = {
            name: {
                domain: {**record, "sha256": inputs[record["source"]]}
                for domain, record in declarations.items()
            }
            for name, declarations in settings["readiness_inputs"].items()
        }
    batch_id = identity(recipe)
    changes, pending = project_batch(
        skill_root=skill_root,
        root=root,
        discovery=discovery,
        settings=settings,
        review={
            "reviewed_by": "pending-review",
            "evidence": "pending-review",
            "reviewed_at": "1970-01-01T00:00:00+00:00",
        },
        batch_id=batch_id,
    )
    if discovery["mode"] == "home":
        validate_home_outputs(root, discovery, changes)
    encoded = encode_changes(changes)
    plan = {
        **recipe,
        "batch_id": batch_id,
        "changes": encoded,
        "preparation": pending,
        "status": "review"
        if changes
        else "preparation"
        if any(p.get("kind") != "unavailable" for p in pending)
        else "noop",
    }
    from .initialization_review import review_markdown
    plan["review_sha256"] = content_hash(review_markdown(plan).encode("utf-8"))
    plan["digest"] = identity(plan)
    return plan


def apply_initialization(plan, *, skill_root, reviewed_by="", evidence="", plan_path=None):
    import base64
    from datetime import datetime, timezone
    from .module_contracts import require_protocol
    from .initialization_projection import snapshot_scope
    from .initialization_materialization import approved_changes, verify_execution
    from .mutations import mutation
    from .transactions import ReplaceAction, DeleteAction

    require_protocol(
        plan, "initialization_plan_version", INITIALIZATION_PLAN_SCHEMA_VERSION
    )
    if plan.get("digest") != identity({k: v for k, v in plan.items() if k != "digest"}):
        raise ValueError("Initialization plan digest mismatch")
    if plan["engine_id"] != engine_identity():
        raise ValueError("Initialization implementation changed; replan")
    root = Path(plan["project_root"])
    if plan["mode"] == "home":
        from .plans import _tree_fingerprint

        if plan["engine_script_template_fingerprint"] != _tree_fingerprint(skill_root):
            raise ValueError("Home initialization scripts or templates changed; replan")
        if home_identity(root) != plan["home_identity"]:
            raise ValueError("Home target directory or Git identity changed; replan")
    from .initialization_review import verify_review
    verify_review(plan, plan_path)
    verify_current_initialization_scope(plan, root)
    if plan["status"] == "preparation":
        raise ValueError("Prepare the listed candidates before applying")
    if plan["status"] != "noop" and (not reviewed_by.strip() or not evidence.strip()):
        raise ValueError(
            "Initialization requires reviewer and evidence for the consolidated changes"
        )
    locate = checked_home_path if plan["mode"] == "home" else checked_path
    execution_path = locate(
        root, ".rulers-work/init-" + plan["digest"][7:23] + ".execution.json"
    )
    if execution_path.exists():
        execution = read_json(execution_path)
        if (
            execution.get("digest")
            != identity({k: v for k, v in execution.items() if k != "digest"})
            or execution["plan_digest"] != plan["digest"]
        ):
            raise ValueError("Initialization execution record is invalid")
    else:
        fresh = build_review_plan(
            skill_root=skill_root,
            project_root=root,
            rulers_dir=plan["rulers_dir"],
            excluded=plan["excluded_modules"],
            candidates=plan["candidates"],
            policy=plan["policy"],
            home_scope=plan.get("home_scope_file"),
        )
        if fresh != plan:
            raise ValueError("Initialization inputs changed; replan")
        if plan["status"] == "noop":
            return {
                "operation": "noop",
                "changed_files": [],
                "preparation": plan["preparation"],
            }
        review = {
            "reviewed_by": reviewed_by,
            "evidence": evidence,
            "reviewed_at": datetime.now(timezone.utc).isoformat(),
        }
        execution = {
            "plan_digest": plan["digest"],
            "review": review,
            "changes": approved_changes(plan, review),
            "preparation": plan["preparation"],
        }
        execution["digest"] = identity(execution)
        if plan["mode"] == "home":
            checked_home_path(root, execution_path.relative_to(root).as_posix())
        write_plan(execution_path, execution, root=root)
    verify_execution(plan, execution, reviewed_by, evidence)
    verify_candidate_inputs(plan, root)
    from .initialization_execution import verify_scopes, execution_scope

    verify_scopes(plan, execution, root, recover=True)
    changed = []
    for name in sorted(
        execution["changes"], key=lambda n: (n == plan["root_scope"], n)
    ):
        scope = execution["changes"][name]
        project = checked_path(root, scope["path"]) if scope["path"] else root
        layout = initialization_layout(plan, project, scope)
        txn_id = identity({"plan": plan["digest"], "scope": name})[7:23]
        verify_scopes(plan, execution, root)
        before, after = execution_scope(plan, name, scope)
        actual = snapshot_scope(project, plan, name)
        if actual == after:
            continue
        if actual != before:
            raise ValueError(
                "Project inputs changed: " + name + "; preserve work and replan"
            )
        with mutation(layout, transaction_id=txn_id) as transaction:
            if plan["mode"] == "home":
                verify_current_initialization_scope(plan, root)
                verify_candidate_inputs(plan, root)
            if snapshot_scope(project, plan, name) != before:
                raise ValueError("Project changed before initialization write")
            actions = [
                DeleteAction(path)
                if value is None
                else ReplaceAction(path, base64.b64decode(value, validate=True))
                for path, value in scope["files"].items()
            ]
            changed.extend(
                str(Path(scope["path"]) / p) for p in transaction.apply(actions)
            )
    return {
        "operation": "apply" if changed else "noop",
        "changed_files": changed,
        "preparation": execution["preparation"],
    }
