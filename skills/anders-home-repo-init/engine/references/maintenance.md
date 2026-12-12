# 项目规则维护

适用于新增、修改、删除、移动、合并和拆分规则。先按 [rule-quality.md](rule-quality.md)
判断本次请求需要内容调整、路由修正还是无需改动，再准备最小完整差异。
规则变化统一走 rules-plan/rules-apply；同一不可变差异与明确范围的一次批准可覆盖采纳、校验和目标单域激活。

外部工作流技能组合的约定变化时，先读 [skill-interop.md](skill-interop.md)，核对是否
实际改变已绑定画像或规则。仅补 ticket、术语或候选讨论且无有效约束差异时，在所属文档完成，
无需启动规则维护；有差异时按本流程展示并采纳受影响范围。

## 执行范围

- core 两份最小安全/加载协议由框架升级维护；提交策略是可选策略；领域专题可裁剪。
- 修改、合并和移动时原位重写受影响含义，清除失效正文；跨域分别准备现有计划，保持
  每个可应用状态的引用与必要依赖完整，不承诺跨域原子事务。
- 已有规则满足请求时说明依据并结束，不为留下操作记录而重写、重复审阅或追加声明。

## 完整候选目录

已安装领域先运行下列命令。自定义目录显式传 `--rulers-dir`。读取返回的 `candidate_dir`、
`target_dir` 和 `suggested_plan`，按项目根定位。`files` 中的文件名相对 `candidate_dir`。
每次生成独立草稿，保留旧草稿，排除独立维护的嵌套领域。

```bash
python3 engine/scripts/rulers_init.py rules-draft --project-root <PROJECT_ROOT> --domain frontend-web
```

按任务选实际领域，如 Web 设计用 `frontend-web`，移动端用 `frontend-app`，后端业务用 `backend`。
尚未安装的领域按 [初始化流程](initialization.md) 准备最小完整候选。遇到漂移先核对人工修改。
在候选目录中完成所有修改，并同步 INDEX 和 must_load_with。候选是该领域期望保留的
完整 Markdown 文件集；缺少的文件表示删除，移动表现为删除旧路径并新增新路径。
可只保留 INDEX 和实际需要的叶子，不必保留 registry 推荐的全部文件。

```bash
python3 engine/scripts/rulers_init.py rules-plan --project-root <PROJECT_ROOT> \
  --domain frontend-web --candidate-dir <candidate_dir> \
  --reason "<本次决定及其依据>" --output <suggested_plan>
```

「以后沿用」「下次遵循」表示希望后续生效。具备条件时把单域激活列入待审计划，并明确告知用户。
「先给我看计划」只限制本次执行。明确只要草稿、暂不激活或仍有未决语义时不纳入激活。
需在同一批准内完成目标域激活时，按[审阅与激活](activation.md)核对条件，
规划阶段追加 `--activate-on-apply`。计划列明完整
候选差异、实际依赖、受影响域和唯一激活范围；执行时不能追加激活选项或扩大范围。
无该选项的旧调用仍只采纳候选并保留 draft，不自动激活。

检查 added/deleted/modified、activation_scope、affected_domains；展示实际正文 diff。
核对计划的 `content_review`。它给出改动后的文件字节数、变动索引和围栏示例行数（不计规则元数据）。
这些数据帮助定位应改为引用的示例。业务约束的充分性由任务和反例判断，不按行数删减。
先给出「适用任务、以后怎么做、例外、来源与验收」，再列变动及被删除的条目。无需用户决定文件名。
分别说明普通文字修订及会改变安全语义的调整。
存在 supersedes 时，一并展示旧待激活记录及替换恢复依据的影响；批准新计划才可替换，
不自动激活或回滚旧计划已采纳的内容。按 rule-quality 的最终候选复核要求审阅语义；
同时核对计划写入范围、依赖、激活范围及典型任务加载成本。

已有用户授权满足变更范围时继续，否则针对具体差异请求必要审阅。

```bash
python3 engine/scripts/rulers_init.py rules-apply --plan <PLAN_JSON> \
  --reviewed-by <REVIEWER> --evidence <REVIEW_EVIDENCE>
```

脚本核对引擎脚本和模板、共享审阅规则、State、候选、依赖及可选准备来源的身份，原子采纳正文、检查链接并更新
受管清单及 removed_files。正文变化使目标和实际受影响的依赖方回到 draft，保留项目的
目标目录、加载依赖和已批准删除。校验只阻塞全局问题、本域及真实加载依赖；无关领域
问题仍保留在完整 runtime 诊断中，不把它当成本次健康范围采纳失败。

`--activate-on-apply` 计划分两段事务：第一段采纳与校验，失败恢复旧内容和状态；第二段
只激活计划中的目标域。第二段失败保留第一段已批准内容和待激活记录；用同一计划及
原 reviewer/evidence 重跑，只继续第二段。候选、来源、有效依赖、引擎、共享审阅规则或非本计划的
State 输出变化时须重新计划。无正文差异但目标仍 draft 的显式激活计划也可以执行。
没有激活选项时，确认最终内容后另行 activate-domain；完整 runtime 用于报告全部问题。

State 的单条 maintenance_execution 保存当前或最近计划的原批准、阶段及输出身份，
last_operation 仅用于诊断。成功重复调用不改文件、审阅时间或再次写入批准。中断仅在
同计划 journal、原批准和实际输出都能核对时恢复；活跃写入者、其他事务和无法证明的
变更保持阻塞，使用 lifecycle 的明确恢复路径，不清理未知内容。
恢复按原计划保存的前态推导每一段应产生的内容；不得手改 State 或其自报摘要使旧批准重新生效。

模板升级保留 project_owned 文件；deleted 记录阻止默认文件重新出现。
新增未登记叶子可由 register-domain-candidate 采纳；删除既有文件应走此差异流程，
避免把意外丢失误认为批准删除。新增叶子必须通过领域 INDEX 链导航到达，登记、采纳和激活时检查。
父领域只比较和写入自身规则，已注册的嵌套领域子树保持独立。候选可以省略子树，或保留
与安装内容完全一致的副本；修改了其他领域的子树时应单独为那个领域创建维护计划。

## 可选生产规则准备声明

已有需要时，在项目内独立 JSON 文件声明 security、quality、rollback 三个非空路径列表，
路径使用项目相对的已采纳规则坐标。允许自定义路径及同一文件覆盖多项；语义充分性由
用户审阅。来源不得提供 ready、reviewer 或其他字段，也不得引用越界、符号链接或未采纳内容。

```bash
python3 engine/scripts/rulers_init.py rules-plan --project-root <PROJECT_ROOT> \
  --domain delivery --candidate-dir .rule-drafts/delivery \
  --reason "补充已批准生产规则覆盖" --activate-on-apply \
  --readiness-source .rule-readiness/delivery.json --output .rule-plans/readiness.json
```

`--readiness-source` 必须同时选择激活，来源路径、哈希和脚本编译的覆盖绑定进入同一
计划。只更新准备声明、正文和实际依赖未变且目标已有有效 Level 2 时，保留原正文审阅
与依赖方状态；在同一 review 中记录本次准备范围的实际批准来源，不冒充新的正文审阅。
准备更新失败不撤销原普通规则可信度。不提供声明只形成 Level 2。
规则准备状态只证明生产相关规则和流程已审阅，不证明具体版本或环境可发布，也不授予生产操作权限。

## 持续优化

应用后从空白任务视角回查。按入口发现领域、逐级阅读相关索引，再用实际 `load --format text`
核对代表任务拿到新增正文且旧要求已消失。再选一个不适用的相邻任务，确认它没有被迫加载专用规则，
同时仍能找到自己的约束。缺实际批准时只报告候选与预期。没有运行开发任务时只报告加载验证。

比较代表性任务的正确率、漏载、误放行、无必要确认和上下文成本。各模型均可按入口使用
validator `--mode load --domain NAME --rule PATH --format text` 获取相同规则的展开正文。
逐组比较协议去重和内容精简，记录模型、effort、宿主、权限与实际读取；没有行为评测数据时明确标记。
