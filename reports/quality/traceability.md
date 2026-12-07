# 本次新增场景与用例

| 场景 | 用例 |
|---|---|
| 公共函数逐文件80%与缺失阻断 | tests/test_quality_gates.py::test_coverage_threshold_is_per_module_and_missing_is_failure |
| P95/吞吐/错误率/样本阈值及非法值阻断 | tests/test_quality_gates.py::test_performance_rejects_bad_measurements |
| 缺失/重复矩阵、工作进程数不符 | tests/test_quality_gates.py::test_performance_rejects_missing_duplicate_and_wrong_workload |
| 成绩相同请求并发重投只生成一份 | apitest/cases/test_account_grade_import.py::test_account_import_concurrent_retry_has_one_exam |
| 成绩成功审计失败整批回滚 | apitest/cases/test_account_grade_import.py::test_account_import_audit_failure_rolls_back_everything |
| 当前热点查询计划索引 | tests/test_query_plans.py::test_hot_query_plans_use_indexes |
| 账号成绩导入、跨班/非法行原子拒绝 | apitest/cases/test_account_grade_import.py |
| 成绩建议、私有错题本及练习 | apitest/cases/test_learning.py |

本表是本次增量，不宣称旧traceability.md已列全当前所有新增规约。历史映射仍在reports/traceability.md；当前结果在quality目录JUnit和日志。
