---
name: anders-ai-rules
description: >
  Generate and maintain a progressive Agent rules framework for greenfield or
  brownfield projects. Use for initialization, adding/editing/removing or reorganizing
  rulers, reconciling project decisions and evidence, and upgrading or repairing an
  installation. Initialization automatically discovers direct Git submodules; also use
  for explicit module export, sync and workspace adjustments.
  Also use for "以后都按这个设计做", "把这次的样式沉淀下来", "记住这个业务约束",
  auditing stale or verbose project rules, and diagnosing why a rule was missed.
  Delegate explicit Anders Home Repo initialization or adoption to anders-home-repo-init.
  Ordinary feature coding and standalone prose editing are outside scope.
metadata:
  runtime: Python 3.11+ on macOS/Linux; Windows requires WSL. No third-party runtime dependencies.
---

# Anders AI Rules

生成可持续维护的项目规范脚手架。AI 负责证据发现、规则内容和语义审阅；脚本负责
路径、差异、状态、依赖、事务和加载清单。

## 入口与边界

- 先读 `engine/references/lifecycle.md`，检查目标项目实际文件；开发本 Skill 时使用隔离目标。
- 脚本路径相对本 Skill 目录，project-root 指向目标项目；命令可从任意目录执行。
- 机器权威为目标 `RULERS_STATE.json`；日常任务按目标入口直接 load 已知选择，未知范围用 Context。
- 证据分为 observed 实现事实、approved 用户设计决定；未确认项保持未决。
- 审阅记录绑定用户实际批准的内容，不自行编造批准；合成审阅仅用于隔离测试。
- 项目定制与删除决定由目标清单保存；模板是建议起点，不强制保留所有专题文件。

## 任务路由

| 任务 | 读取 |
| --- | --- |
| 初始化／再次初始化 | `engine/references/initialization.md`，缺少候选时再读 `engine/references/discovery.md`、`engine/references/generation.md` |
| 新增、修改、删除、移动、合并或拆分 ruler | `engine/references/maintenance.md` |
| 沉淀页面风格、业务约束，修正后续任务没遵守的规则，精简示例 | `engine/references/rule-quality.md` 和 `engine/references/maintenance.md` |
| 项目事实或批准决定变化 | `engine/references/incremental.md` |
| 恢复、升级、修复 | `engine/references/lifecycle.md` |
| 旧版无 State 安装迁移 | `engine/references/migration-v1.md` |
| 根入口冲突／已有 CLAUDE | `engine/references/root-entry-merge.md` |
| 画像或领域批准与激活 | `engine/references/activation.md` |
| Git submodule 登记、模块规则导出／同步、组合调整、集中规则拆分迁移 | `engine/references/module-workflows.md` |

## 默认初始化

明确的新建或接管 Anders Home Repo 请求只交给已安装的 `anders-home-repo-init`。同一 Skill 目录的命令是
`python3 scripts/anders_ai_rules.py home init-plan --project-root <HOME_ROOT>`。从其他发现目录安装
时直接使用该 Home Skill 的入口。委派前检查 Home 的本地引擎。源码验证在临时 Home Skill
目录中装配共用引擎。缺少 Home Skill 时提示安装，等待用户选择。普通项目使用下列流程。

```bash
python3 engine/scripts/rulers_init.py init-plan --project-root <ABSOLUTE_PROJECT_ROOT>
```

自动发现当前根与直接子模块，默认全选；读取准备清单并按 initialization reference
准备缺少的主、子工程候选。再次运行生成增量计划，status=noop 时直接结束。
新安装默认 project-native，已有策略保留；未初始化模块等待接入，不自动拉取。

展示 review_path 中的实际差异，集中说明归属冲突与未完成范围。用户审阅后：

```bash
python3 engine/scripts/rulers_init.py init-apply --plan <PLAN_JSON> \
  --reviewed-by <REVIEWER> --evidence <REVIEW_EVIDENCE>
```

初始化批准涵盖计划列明的主、子工程写入与规则适用性。已批准绿地设计可用于生成候选，
无需等待代码存在；未决内容不冒充事实。底层单项目 plan/apply 仍用于明确的生命周期维护。

## 维护与验证

用户可以只指出一次改动、一个页面、一个反例或一项决定。由 Agent 定位依据、所属领域和现有规则，
无需用户先指定文件或命令。仅本次试验不入规则。意图不清时只确认会影响后续任务的范围。
已有领域用 `rules-draft` 取完整草稿，首次接入用 `init-plan`。提审时用下一次任务举例，
说明以后什么会沿用、什么仍可自由选择。应用后核对代表任务与不应受影响的相邻任务。

规则内容用 rules-plan/rules-apply，按 `engine/references/maintenance.md` 准备并审阅实际差异。
画像变化使用 reconcile，按 `engine/references/incremental.md` 核对证据和受影响范围。

```bash
python3 <RULERS_DIR>/scripts/validate_rulers.py --mode candidate --project-root <PROJECT_ROOT>
python3 <RULERS_DIR>/scripts/validate_rulers.py --mode runtime --project-root <PROJECT_ROOT>
```

自定义目录时每个命令追加 `--rulers-dir <RULERS_DIR>`。相同输入重复运行应零差异。
每阶段报告已做、已验证、剩余与阻塞；校验不通过时不声明可用。语义冲突由来源和审阅
解决，静态检查只证明结构与状态；不得用结构测试宣称真实模型效果已验证。
