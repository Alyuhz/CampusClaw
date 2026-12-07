# 验收门禁与报告更新

原因：原清单公共函数没有覆盖率阈值，性能只判断缓存收益，没有绝对准入；报告仍用历史85用例等旧数据。
影响：新增coverage开发依赖；make test对五个公共模块逐文件要求80%行覆盖率；新增check-performance要求12项固定HTTP负载全部达标；CI构建前增加同一命令；增加独立check-risk。
验证：全量check、安全check-security、性能check-performance、三查check-risk，以及坏报告非零/正常报告零的补充证据见reports/quality/。
不改运行环境、演示数据或Git提交。规则和CI变更需要组员人工复核，本机AI记录不替代该批准。阈值在首次本轮测量前确定，未为过测而降低。
