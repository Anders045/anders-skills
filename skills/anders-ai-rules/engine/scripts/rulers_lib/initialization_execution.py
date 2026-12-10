"""Validate every participating scope, including read-only module sources."""

import base64
import stat

from .initialization_projection import snapshot_scope
from .initialization_home import home_identity, initialization_layout
from .module_contracts import checked_path, identity, content_hash
from .transactions import inspect_incomplete_transaction, restore_transaction


def execution_scope(plan, name, change):
    expected = plan["scopes"][name]
    if (
        change["path"] != expected["path"]
        or change["rulers_dir"] != expected["rulers_dir"]
        or set(change["files"]) != set(plan["changes"][name]["files"])
    ):
        raise ValueError("Execution scope differs from reviewed initialization plan")
    before = expected["inputs"]
    after = dict(before)
    for path, value in change["files"].items():
        if value is None:
            after.pop(path, None)
        else:
            after[path] = content_hash(base64.b64decode(value, validate=True))
    return before, after


def _reviewed_home_recovery(plan, execution, name, project, layout, transaction):
    before, after = execution_scope(plan, name, execution["changes"][name])
    actions = {action.path: action for action in transaction.actions}
    expected = {path for path in before.keys() | after.keys() if before.get(path) != after.get(path)}
    if actions and actions.keys() != expected:
        paths = ", ".join(sorted(actions.keys() ^ expected))
        raise ValueError("Home recovery journal targets differ from the approved scope: " + paths)
    for path, action in actions.items():
        if action.original_sha256 != before.get(path) or action.original_existed != (path in before):
            raise ValueError("Home recovery snapshot does not match reviewed input: " + path)
        if action.kind != ("replace" if path in after else "delete"):
            raise ValueError("Home recovery action differs from approved change: " + path)
        target = checked_path(project, path)
        if target.is_file():
            expected_mode = 0o644
            if action.snapshot_ref:
                snapshot = layout.transaction_root(transaction.transaction_id) / action.snapshot_ref
                expected_mode = stat.S_IMODE(snapshot.stat().st_mode)
            if stat.S_IMODE(target.stat().st_mode) != expected_mode:
                raise ValueError("Home recovery found changed file permissions; preserve work: " + path)
    actual = snapshot_scope(project, plan, name)
    if not actions and actual == after:
        return
    for path in sorted(before.keys() | after.keys() | actual.keys()):
        allowed = (before.get(path), after.get(path)) if path in actions else (before.get(path),)
        if actual.get(path) not in allowed:
            raise ValueError("Home recovery found changes outside the interrupted writes; preserve work: " + path)


def verify_scopes(plan, execution, root, *, recover=False):
    if plan["mode"] == "home" and home_identity(root) != plan["home_identity"]:
        raise ValueError("Home target directory or Git identity changed; replan")
    if set(execution["changes"]) != set(plan["changes"]):
        raise ValueError("Initialization execution targets changed")
    for name, scope in plan["scopes"].items():
        project = checked_path(root, scope["path"]) if scope["path"] else root
        if recover:
            layout = initialization_layout(
                plan, project, plan["changes"].get(name, scope)
            )
            incomplete = inspect_incomplete_transaction(layout)
            if incomplete:
                txn_id = identity({"plan": plan["digest"], "scope": name})[7:23]
                if (
                    name not in execution["changes"]
                    or incomplete.transaction_id != txn_id
                ):
                    raise ValueError("Unrelated transaction requires separate repair")
                recovery_conditions = {}
                if plan["mode"] == "home":
                    from .initialization import verify_current_initialization_scope, verify_candidate_inputs

                    def before_restore():
                        verify_current_initialization_scope(plan, root)
                        verify_candidate_inputs(plan, root)
                        _reviewed_home_recovery(plan, execution, name, project, layout, incomplete)

                    before_restore()
                    recovery_conditions = {
                        "expected_journal_sha256": incomplete.journal_sha256,
                        "before_restore": before_restore,
                    }
                restore_transaction(
                    layout=layout,
                    transaction_id=txn_id,
                    expected_lock_sha256=incomplete.lock_sha256,
                    expected_lock_nonce=incomplete.lock_nonce,
                    **recovery_conditions,
                )
    for name, scope in plan["scopes"].items():
        project = root / scope["path"]
        actual = snapshot_scope(project, plan, name)
        before = scope["inputs"]
        allowed = [before]
        if name in execution["changes"]:
            allowed = list(execution_scope(plan, name, execution["changes"][name]))
        if actual not in allowed:
            raise ValueError(
                "Project inputs changed: " + name + "; preserve work and replan"
            )
