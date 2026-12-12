#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("需要 Python 3.11 或更高版本。请用已确认的解释器绝对路径重新运行本命令。")
sys.dont_write_bytecode = True

from rulers_lib.validation import (
    build_runtime_context,
    inspect_project,
    runtime_context_json,
    validate_project,
    validate_template,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate ai-rulers templates or runtime files.")
    parser.add_argument("--mode", choices=("template", "candidate", "runtime", "context", "indexes", "load"), required=True)
    parser.add_argument("--project-root", default=".")
    parser.add_argument("--rulers-dir", default="documents/rulers")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--domain", action="append", default=[], dest="domains")
    parser.add_argument("--rule", action="append", default=[])
    parser.add_argument("--module", action="append", default=[], dest="modules")
    parser.add_argument("--workspace-domain", action="append", default=[])
    parser.add_argument("--workspace-rule", action="append", default=[])
    args = parser.parse_args()
    indexes = args.mode == "indexes"
    if indexes and (not args.domains or args.modules or args.rule):
        parser.error("--mode indexes requires --domain NAME without --module or --rule")
    if (args.workspace_domain or args.workspace_rule) and not args.modules:
        parser.error("Workspace selectors require --module; use --domain/--rule for standalone projects")

    if args.mode == "template":
        engine_root = Path(__file__).resolve().parents[1]
        issues = validate_template(engine_root)
    elif args.mode in {"context", "indexes", "load"}:
        try:
            inspection = inspect_project(
                project_root=Path(args.project_root),
                rulers_dir=args.rulers_dir,
            )
            if args.mode in {"indexes", "load"}:
                from rulers_lib.rule_loading import build_load_bundle
                if args.modules:
                    from rulers_lib.module_loading import module_bundle
                    bundle = module_bundle(inspection,names=args.modules,domains=args.domains,rules=args.rule,
                        workspace_domains=args.workspace_domain,workspace_rules=args.workspace_rule)
                else:
                    bundle = build_load_bundle(inspection, domains=args.domains, rules=args.rule, indexes=indexes)
                if not bundle["within_budget"]:
                    hint = "use --mode load and follow the domain INDEX" if indexes else "narrow domain/rule selection"
                    raise ValueError(f"Selected rules exceed load budget; {hint}")
                if indexes:
                    bundle["navigation_only"] = True
                warnings = bundle.pop("warnings")
                if warnings:
                    if args.format == "json":
                        bundle["warnings"] = [issue.to_dict() for issue in warnings]
                    else:
                        for issue in warnings:
                            print(f"[{issue.code}] {issue.scope} {issue.path} · {issue.message}", file=sys.stderr)
                print(bundle["content"] if args.format == "text" else json.dumps({k:v for k,v in bundle.items() if k != "content"}, ensure_ascii=False))
                return 0
            if args.modules or (inspection.state or {}).get("modules"):
                from rulers_lib.module_loading import module_context
                context = module_context(inspection,names=args.modules,domains=args.domains,workspace_domains=args.workspace_domain)
            else:
                context = build_runtime_context(inspection,requested_domains=args.domains)
            output = runtime_context_json(context)
            sys.stdout.buffer.write(output + b"\n")
            return 0
        except (SystemExit, KeyboardInterrupt):
            raise
        except Exception as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    else:
        issues = validate_project(
            mode=args.mode,
            project_root=Path(args.project_root),
            rulers_dir=args.rulers_dir,
        )

    has_errors = any(issue.severity == "error" for issue in issues)
    if args.format == "json":
        report = {"mode": args.mode, "issues": [issue.to_dict() for issue in issues]}
        if args.mode == "template" and not has_errors:
            from rulers_lib.module_contracts import engine_identity
            from rulers_lib.plans import _tree_fingerprint
            from rulers_lib.review_rules import review_rules_fingerprint
            from rulers_lib.version import RELEASE_VERSION

            report["engine"] = {
                "release_version": RELEASE_VERSION,
                "initialization_id": engine_identity(),
                "script_template_fingerprint": _tree_fingerprint(engine_root),
                "review_rules_fingerprint": review_rules_fingerprint(engine_root),
            }
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif issues:
        status = "failed" if has_errors else "reported warnings"
        print(f"Rulers {args.mode} validation {status}:")
        for issue in issues:
            print(f"- [{issue.code}] {issue.message}" + (f" ({issue.path})" if issue.path else ""))
    else:
        print(f"Rulers {args.mode} validation passed.")
    return 1 if has_errors else 0


if __name__ == "__main__":
    sys.exit(main())
