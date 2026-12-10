"""Human review projection of consolidated initialization changes."""

import base64
import json
from difflib import unified_diff
from pathlib import Path

from .initialization_home import HOME_TARGETS, checked_home_path
from .module_contracts import content_hash


def verify_home_review(plan, plan_path):
    root = Path(plan["project_root"])
    if plan_path is None:
        raise ValueError("Home apply requires the reviewed plan file and its adjacent review artifact")
    path = Path(plan_path).absolute()
    if not path.is_relative_to(root / ".rulers-work") or path.suffix != ".json":
        raise ValueError("Home apply requires a plan under the original .rulers-work directory")
    checked_home_path(root, path.relative_to(root).as_posix(), required=True)
    review = path.with_suffix(".review.md").relative_to(root).as_posix()
    report = checked_home_path(root, review)
    if not report.is_file():
        raise ValueError("Home review artifact is missing: " + review)
    if content_hash(report.read_bytes()) != plan.get("review_sha256"):
        raise ValueError("Home review artifact changed; restore the reviewed file or replan")


def review_markdown(plan):
    home = plan["mode"] == "home"
    lines = [
        "# 初始化审阅计划",
        "",
        f"状态：{plan['status']}；模式：{plan['mode']}",
        "",
        "本次批准仅涵盖下列 Home 文件。Git 初始化、clone、commit 和 push 各自审核。"
        if home else "批准范围包含下列主、子工程写入。待处理项保持原规则；没有跨仓库原子 Git 提交。",
        "",
    ]
    if home:
        target = plan["home_identity"]
        scope = plan["home_scope"]
        input_count = len(plan["scopes"][plan["root_scope"]]["inputs"])
        lines.extend([
            f"- Home 目标 `{target['path']}`",
            f"- Git 状态 `{target['git_state']}`，分支 `{target['branch'] or 'none'}`，可检出提交 `{target['head'] or 'none'}`",
            f"- Home 预演与快照共纳入 {input_count} 个文件，包含 .gitignore 下仍受 Git 跟踪的 Home 文件。",
            "- 排除目录 " + "、".join(f"`{path}`" for path in scope["excluded_roots"]),
            "- Git 忽略的未跟踪产物按 Home 的忽略规则排除；仍纳入 AI Rulers 规则和固定 Home 文件。",
            "",
        ])
        for repo in scope["repositories"]:
            lines.append(f"- `{repo['path']}` · `{repo['kind']}` · `{repo['status']}`，保留原工作区。")
    for item in plan["preparation"]:
        lines.append(f"- 待处理 {item['scope']}：{item['reason']}")
    for name, declarations in plan.get("readiness_inputs", {}).items():
        lines.extend([
            "", f"## {name}：规则准备覆盖输入", "",
            "引用路径相对该工程代码根；此声明仅随本次集中内容批准，不授予生产操作权限。",
            "", "```json", json.dumps(declarations, ensure_ascii=False, indent=2), "```",
        ])
    for name, scope in plan["changes"].items():
        framework_diffs = []
        lines.extend(
            [
                "",
                f"## {name}",
                "",
                f"代码根：`{scope['path'] or '.'}`；规则目录：`{scope['rulers_dir']}`",
                "",
            ]
        )
        for path, encoded in scope["files"].items():
            action = (
                "删除"
                if encoded is None
                else "修改"
                if (Path(plan["project_root"]) / scope["path"] / path).exists()
                else "新增"
            )
            lines.append(f"- {action} `{path}`")
        for path, encoded in scope["files"].items():
            if path.endswith("/source.json") and encoded is not None:
                packet = json.loads(base64.b64decode(encoded))
                facts = {
                    k: packet[k]
                    for k in (
                        "commands",
                        "evidence",
                        "core_decisions",
                        "profile_scopes",
                    )
                }
                facts["source"] = {
                    k: packet["source"][k]
                    for k in ("head", "dirty", "rulers_dir", "manifest")
                }
                lines.extend(
                    [
                        "",
                        f"### {path}：来源与适用依据",
                        "",
                        "```json",
                        json.dumps(facts, ensure_ascii=False, indent=2),
                        "```",
                    ]
                )
            if path.endswith("/RULERS_STATE.json") and encoded is not None:
                state = json.loads(base64.b64decode(encoded))
                summary = {
                    "policy": state["policy"].get("id"),
                    "profile": state["profile"]["status"],
                    "domains": {
                        d: v.get("level", 0) for d, v in state["domains"].items()
                    },
                    "modules": {
                        n: v.get("phase") for n, v in state.get("modules", {}).items()
                    },
                }
                readiness = {
                    domain: {
                        "level3_ready": value.get("level3_ready", False),
                        "declaration": value["review"]["readiness"],
                    }
                    for domain, value in state["domains"].items()
                    if isinstance(value.get("review"), dict)
                    and "readiness" in value["review"]
                }
                if readiness:
                    summary["readiness"] = readiness
                lines.extend(
                    [
                        "",
                        f"### {path}：批准后状态",
                        "",
                        "```json",
                        json.dumps(summary, ensure_ascii=False, indent=2),
                        "```",
                    ]
                )
            if not home and (
                (not path.endswith(".md") and path != ".gitignore") or "/core/" in path
            ):
                continue
            old = Path(plan["project_root"]) / scope["path"] / path
            before = (
                old.read_bytes().decode("utf-8", errors="backslashreplace")
                if old.is_file()
                else ""
            )
            after = (
                base64.b64decode(encoded).decode("utf-8", errors="backslashreplace")
                if encoded is not None
                else ""
            )
            diff = "".join(
                unified_diff(
                    before.splitlines(keepends=True),
                    after.splitlines(keepends=True),
                    fromfile="current/" + path,
                    tofile="candidate/" + path,
                )
            )
            destination = lines
            if (
                home and path not in HOME_TARGETS and path.startswith(scope["rulers_dir"] + "/")
                and path != scope["rulers_dir"] + "/PROJECT_PROFILE.md"
            ):
                destination = framework_diffs
            destination.extend(["", f"### {path}", "", "```diff", diff.rstrip(), "```"])
        if framework_diffs:
            lines.extend([
                "", "<details>", "<summary>AI Rulers 文件完整差异</summary>",
                *framework_diffs, "", "</details>",
            ])
    lines.extend(
        [
            "",
            (
                "State 的预演值 pending-review 和固定时间将在应用时填入本次实际审阅人、批准依据和时间。"
                if home else
                "框架 core 和脚本更新按同一 Skill 来源列出；具体正文可从计划 changes 解码核对。State 和来源快照的审阅身份将在应用时记录。"
            ),
            "",
        ]
    )
    return "\n".join(lines)
