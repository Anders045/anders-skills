# 统一 Reconcile 参考

当项目证据或已批准决策发生变化时，通过 reconcile 流程更新受影响的领域规则。

## 触发条件

`VR121` 是复核提示。它检查 observed 事实中可识别的仓内相对文件路径，如 `README.md`、
`docs/style.md#L8`。带空格的文件名用反引号包裹，也可写成仓内 Markdown 链接。文件缺失或经过符号链接时，按运行校验给出的画像行号核实移动、替代或撤销。
在主工程加载模块时，只检查这次实际使用的已导出事实，按模块的 Git 根定位依据。导出清单中要求校验哈希的文件仍遵循原有校验。
提示不撤销批准，不推断文件内容语义，不代替对外部决定、内容变化和命令有效性的人工核对。

- 新增代码目录、框架或基础设施
- 已批准架构决策变更（approved evidence 改变）
- 依赖、工具链或 CI/CD 变化
- 新领域变得相关（数据库、认证、部署等）

## 流程

1. plan --operation reconcile --candidate-profile PATH --changed-path PATH...
2. 审阅 Context 输出的 affected_domains 和 domain_actions
3. apply --plan plan.json --reviewed-by NAME --evidence REF
4. 验证 Context 刷新后 load graph 正确

## 约束

- evidence-only 变更不降级领域
- affected active domain 降为 Draft/Level0 需重新审阅
- retired domain 保留文件但移除 route
- 全局 phase 保持 runtime_ready
- 没有事实、策略或模板版本变化时必须零 diff
