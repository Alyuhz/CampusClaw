# 当前验证结果

四组门禁均退出0，详见verification.json；完整输出在check.txt、check-security.txt、check-performance.txt、check-risk.txt。工作区尚未提交，不声明远端CI通过。

| 公共模块 | 覆盖行/有效行 | 行覆盖率 |
|---|---:|---:|
| search_cache | 26/26 | 100.00% |
| mcp_contract | 21/25 | 84.00% |
| grade_import | 191/227 | 84.14% |
| learning_evidence | 23/24 | 95.83% |
| guidance | 53/56 | 94.64% |

覆盖率只对以上模块设80%行门槛，非全应用覆盖率声明。性能12项均达预设阈值；三查并发4、事务/计划5、权限12项。SQL计划详见sql-plans.json。

本次调试曾因新增依赖与无末尾换行的锁文件粘连而导致审计输出无效，已修正且重新完整安全门禁通过；失败输出保留security-invalid-lock-attempt.txt。没有把工具无法运行算绿色。

待人工：规则/CI变更独立复核、真实用户与同伴验证、演示视频及成员信息；当前本地操作不提交、不推送、不更改演示数据库。
