# 七类核查清单

2026-12-07本地验收范围。Harness：Codex。

| 核查类 | 核查问题 | 手段与复跑命令 | 通过判据 |
|---|---|---|---|
| 接口入口 | 非法参数、未登录和跨班访问是否被正确拒绝？ | 脚本：`make apitest`；`tests/test_security.py` | 非法400、未登录401、越权403；跨班与不存在404响应逐字节相同 |
| 业务逻辑 | 正常、失败与边界是否符合规约，而非仅有200？ | AI自审对照`openspec/`；脚本`make check` | 场景对应断言业务结果；本次新增映射见`reports/quality/traceability.md`；未实现功能不计绿 |
| 数据库 | 热点查询是否使用索引，失败写入能否回滚？ | 脚本：`make check-risk`中的`tests/test_query_plans.py`与迁移/回滚用例 | 四条指定业务查询无裸全表扫描；审计失败503且业务、切片/成绩与回执无残留；迁移并发安全 |
| 公共函数 | 空值、边界及核心校验是否被覆盖？ | 脚本：`make test`，`scripts/check_coverage.py` | search_cache、mcp_contract、grade_import、learning_evidence、guidance逐文件行覆盖率≥80%；缺失报告失败；分支覆盖只收集不设阈值 |
| 错误处理 | 超时、重投和依赖故障会不会被当作成功？ | 脚本：`tests/test_guided_conversations.py`、`tests/test_learning_support.py`、`tests/test_delivery.py`（随`make check`） | 错误码、降级标记和终态有断言；无凭据不伪装真实模型成功 |
| 安全 | 越权、注入、泄密和依赖漏洞是否被拦？ | 脚本：`make check-security`；AI对照安全规则 | 扫描无命中，未登记漏洞0；SQL/XSS/CSRF反例及权限用例全绿 |
| 性能 | 固定负载下是否达到明确阈值？ | 脚本：`make check-performance`；AI对比`reports/bench.md` | 两个缓存状态×三接口×并发1/4共12项；每项P95≤500ms、吞吐≥10/s、错误率0、样本≥20；缺项/非数值失败 |

检查范围说明：SQL计划来自执行实际db.py函数时捕获的SELECT；FTS5的虚拟索引和内部配置表不当成业务表全扫。LIKE回退只保证按班级索引收敛，仍需遍历本班候选内容，不宣称其为全文索引。短压测是CI回归门槛，不是生产SLO或饱和点证明。
