# Anders Skills

- [anders-ai-rules](skills/anders-ai-rules/SKILL.md) sets up and maintains Agent rules for a project.
- [anders-home-repo-init](skills/anders-home-repo-init/SKILL.md) sets up an ADS Home Repo and its inventory for working across repositories.

## Install or update

Run the same command to install both Skills or pick up a newer release. Choose your coding agent when prompted. Add `-g` for user-wide installation.

```sh
npx -y skills@latest add Anders045/anders-skills --skill '*'
```

The installer requires Node.js 22.20 or later. Running the Skills requires Python 3.11 or later. Home Repo also requires Git 2.31 or later and PyYAML when reading custom inventories.

On an existing setup, the same command installs the Anders-named entries. Use the new names in future prompts.

## Use

Open the target project in your coding agent and send one of these prompts.

> Use `anders-ai-rules` to initialize Agent rules for the current project.

> Use `anders-home-repo-init` to initialize ADS Home in the current directory.

The Home workflow points to the generated Git maintenance tool and its optional OpenIDEA extension.

中文用户可以重复运行上面的命令安装或更新两套 Skill。之后在 Agent 里说「使用 `anders-ai-rules` 初始化当前项目的 Agent 规则」或「使用 `anders-home-repo-init` 初始化当前目录的 ADS Home」。
