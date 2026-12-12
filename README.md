# Anders Skills

- [anders-ai-rules](skills/anders-ai-rules/SKILL.md) sets up and maintains Agent rules for a project.
- [anders-home-repo-init](skills/anders-home-repo-init/SKILL.md) sets up an Anders Home Repo and its inventory for working across repositories.

## Install or update

Run the same command to install both Skills or pick up a newer release. Choose your coding agent when prompted. Add `-g` for user-wide installation.

```sh
npx -y skills@latest add Anders045/anders-skills --skill '*'
```

The installer requires Node.js 22.20 or later. Running the Skills requires Python 3.11 or later. Home Repo also requires Git 2.31 or later and PyYAML when reading custom inventories.

For a Home using earlier names, run `anders-home-repo-init` again in the original Home and review the updated workflow. Use `anders-start` for new tasks after committing that baseline. Resume older tasks with the original scripts in their own worktrees.

## Use

Open the target project in your coding agent and send one of these prompts.

> Use `anders-ai-rules` to initialize Agent rules for the current project.

> Use `anders-home-repo-init` to initialize Anders Home in the current directory.

> Use `anders-ai-rules` to capture our approved order list design for future lists. Exclude detail pages. Show me the rule, evidence, exceptions and activation scope before applying.

The Home workflow points to the generated Git maintenance tool and its optional OpenIDEA extension.

中文用户可以重复运行上面的命令安装或更新两套 Skill。之后在 Agent 里说「使用 `anders-ai-rules` 初始化当前项目的 Agent 规则」或「使用 `anders-home-repo-init` 初始化当前目录的 Anders Home」。

维护时直接说「把这个页面确认过的工具栏和空状态沉淀到同类列表的项目规则，详情页除外。先给我看差异」。应用后用一个新需求验证。
续做可提供完整任务号，先读 `resume --summary`。旧任务仍使用原工作树中的入口。
有中断计划时保留原安装包、计划、审阅稿、执行记录及批准材料，先用原构建恢复。

## Build

Engine `ai-rulers-engine 1.1.0`

Source revision `0a8ed7120a3317f37859776516350c71241872ed`

| Skill package | SHA-256 |
| --- | --- |
| `anders-ai-rules.skill` | `362d9c7f371fea77f6e68785d21fc5180b886feba43e6b6782b6dd6ceaed3c1c` |
| `anders-home-repo-init.skill` | `cec393c2c46af4158d76721a65e7dfdb1e7dd89bbd297c6abb5d975c8d828ef7` |
