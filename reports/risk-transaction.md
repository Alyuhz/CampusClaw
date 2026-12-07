# 高风险三查：事务

## 手段与检查对象

AI检查db.py事务边界与只增003_delivery迁移；故障注入测试审计失败、数据版本回滚；备份恢复、重复/并发迁移脚本。

## 判据

上传的资料/切片/FTS/成功审计/班级版本必须一起提交或回滚；事务内不调用模型或网络；完成审计更新与指标去重聚合在同一事务。扩→迁，不删旧结构，错误不能当成功。

## 实际结果

- test_revision_rolls_back_with_audit：注入审计失败后上传503、业务为空、revision=0。
- 原审计失败回归与三表无残留仍保留；成功上传后另一实例能看到新revision。
- migration 003只新增class_revisions、metric_totals、metric_receipts、request_leases与索引；版本发现和DDL在BEGIN IMMEDIATE中串行，原数据备份/恢复与重复/并行初始化通过。
- finish_operation对审计完成数据和聚合去重一起commit，异常rollback；这不宣称所有进程瞬时崩溃窗口均已穷尽验证。

## 判定与边界

已覆盖的原子性/恢复场景通过，数据字典注明当前为扩→迁，无缩。新指标是正常存储条件下的完成请求计数；数据库不可用明确抓取失败，不用全0伪装健康。业务成功审计与HTTP结束聚合是两个明确阶段，不宣称跨网络客户端响应也有全局事务。

## 2026-12-07 当前工作区复测

- **手段**：脚本`make check-risk PYTHON=<测试虚拟环境>/bin/python`；每组实际nodeid见Makefile的check-risk目标。
- **查了什么**：资料审计失败、非法成绩行整批拒绝、成绩审计失败回滚；另查实际SQL热点计划。
- **判据**：失败返回503或400，业务/成绩/内部档案/回执无残留；四个指定业务查询无裸全表扫描。
- **实际结果**：本组JUnit见`quality/risk-transaction.xml`；可复跑命令和退出码登记在`quality/verification.json`。本轮结果独立于上文历史实验，不表示旧实机/崩溃实验全部重跑。

SQL计划只检查会话列表、个人成绩历史、FTS检索与LIKE回退；FTS虚拟索引和SQLite内部配置表不是业务表全扫，LIKE仍需扫描本班候选，不宣称全库所有查询无扫描。
