# 项目规则维护

```yaml
metadata:
  applies_to:
    - "{{RULERS_DIR}}/**"
  trigger_keywords:
    - rule maintenance
  must_load_with: []
```

用户可直接说「以后订单列表沿用这个页面，详情页除外」或「把退款重试的限制写进项目规则」。
调用 `anders-ai-rules`，按包内 `engine/references/maintenance.md` 处理。普通开发和一次试验不自动沉淀。
先说明原因、作用域、证据、冲突和验证，再审阅候选目录的正文与索引差异。
全局入口仅管加载；领域 INDEX 管条件路由；叶子管专题约束；事实进入 Profile。
已有领域先用 rules-draft，使用 rules-plan/rules-apply 同步文件、链接、清单与删除记录。变化领域审阅后再激活。
用下次真实请求核对能否从索引找到并加载约束，再核对一个范围外的任务。
模板升级保留项目定制；不得把意外文件丢失当作批准删除。
