## ADDED Requirements

### Requirement: Public helper coverage gate
The system SHALL require at least 80 percent line coverage separately for search_cache, mcp_contract, grade_import, learning_evidence and guidance. Missing coverage reports MUST fail rather than be treated as successful.

#### Scenario: Reject insufficient or missing coverage
- **GIVEN** 五个公共模块报告齐全，每个有效行100、覆盖行80。
- **WHEN** 将任一模块覆盖行改79，或删除该模块测量。
- **THEN** 检查返回非0；只有全部模块行覆盖率至少80%才返回0。

### Requirement: Fixed HTTP performance gate
The system SHALL run the same fixed HTTP benchmark command locally and in CI before image construction. Each of twelve cases MUST have P95 at most 500 ms, throughput at least 10 requests per second, zero errors and at least 20 samples.

#### Scenario: Reject bad metrics and incomplete workload
- **GIVEN** 缓存开关两状态、提交/查询/检索三接口、并发1/4、预热1秒测量2秒重复1次、2worker各4线程。
- **WHEN** P95超过500ms、吞吐低于10/s、出现一个错误、样本少于20、数值非法或矩阵缺项。
- **THEN** 检查返回非0；只有12项全部达标才退出0。

### Requirement: Reproducible current risk evidence
The system SHALL retain separate concurrency, transaction and authorization results with commands, criteria, observations and source identity. AI self-review MUST NOT be presented as independent human approval.

#### Scenario: Run risk checks without touching demonstration data
- **GIVEN** 使用临时数据库、模型替身和隔离测试账号。
- **WHEN** 执行make check-risk。
- **THEN** 并发、事务、权限分别生成JUnit；四条热点SQL计划可查看；审核记录写全四要素，尚未执行的人工项保持待验证。
