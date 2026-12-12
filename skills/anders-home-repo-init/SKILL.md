---
name: anders-home-repo-init
description: Prepare one reviewed plan to initialize an independent Anders Home Repo or adopt an existing Home. Use for Home rules, repository inventory, workflow, and installation of project-local task and repository maintenance tools.
metadata:
  runtime: Python 3.11+ and Git 2.31+; locally available PyYAML for supplied manifests.
---

# Anders Home Repo 初始化

1. 绑定当前工程的原始 Git 根或已准备好的 Home 目录，使用绝对路径。名称默认为目录名。按[业务仓清单](references/repository-inventory.md)盘点本地仓库并准备清单。`repos.yaml` 已登记 `source_root` 时沿用。没有清单或字段时，向用户确认统一存放目录，并把确认的路径填入候选。
2. 先核对解释器版本，选择 Python 3.11 或更新版本作为 `<PYTHON>`。计划、应用和验收使用同一个解释器。自定义清单先验证该解释器能导入 PyYAML。从配有 `engine/` 的本 Skill 目录调用 CLI。源码验证时在临时 Skill 目录装配共用引擎。审阅计划保存在 Home 的 `.rulers-work/`。

```bash
"<PYTHON>" scripts/home_repo_init.py init-plan --project-root "<HOME_ROOT>" --plan-source-root
# 需要新增或更新清单时，追加 --manifest "<CANDIDATE_YAML>"
```

3. 处理 `preparation` 后提审。展示 `review_path` 的实际文件差异、登记候选及证据、排除目录、Git 状态，以及 `home.source_directory.missing_directories` 列出的待创建目录。保留已登记 clone、直接 Git submodule 和现有工作树的规则版本报告。`noop` 且没有待建目录时直接报告结果。其余情况请用户一次确认所列 Home 文件范围、登记范围及目录创建。子仓和旧任务采用新规则时各自审核。

```bash
"<PYTHON>" scripts/home_repo_init.py init-apply --plan "<HOME_ROOT>/<PLAN_PATH>" \
  --reviewed-by "<REVIEWER>" --evidence "<ACTUAL_APPROVAL>"
# 获批创建目录时，追加 --create-source-root="<APPROVED_RELATIVE_PATH>"
```

4. 核对生效的 `repos.yaml` 和业务仓目录。若批准过创建目录，检查 `home.source_directory.created_directories`。验证实际安装的 `--mode runtime`、`--mode context` 和 `--mode load --format text`。从 Profile 打开项目工作流，核对「维护业务仓」和两个项目内脚本。在原 Home 运行 `python3 -B scripts/home_repos.py plan` 验证预览入口。报告登记结果、待确认项、规则状态、Git 根和可检出基线。
5. `git init`、clone、commit 和 push 各自确认范围和授权。首次 commit 先按适用规则审阅范围和提交信息。生成的 Home 工作流说明提交基线后怎样使用项目级 `anders-start`。

固定入口已有人工修改时，先核对现有内容和实际差异。从旧命名升级时，确认根入口和 Profile 只引导到新的 Home 工作流，核对旧工作流里的项目约定。旧任务报告比较已检出的 Git 规则树、实际规则文件、根加载入口、Home 工作流和项目级 `anders-start`。旧任务在原任务工作树中沿用原任务号和原入口，保留本机缓存及审阅记录。

State 损坏或规则阻塞时，按诊断的 AI Rulers 步骤单独审阅修复。文件应用或目录创建中断时，用同一构建、计划、审阅人、依据和获批目录参数再次执行 `init-apply`。保留现场及执行记录。遇到输入变化或人工编辑冲突时，按诊断处理并重新审阅。

从 1.0.0 接管时核对原版任务脚本和清单读取器的差异。保留人工定制，确认新任务入口提供 `resume --summary`，
按已登记的地址核实 `source` 的 `origin_check`。旧任务仍在原工作树使用原入口。
