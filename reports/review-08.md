# 审核08：门禁缺口

- **手段**：Codex同一会话AI自审，对照AGENTS.md与.cursor/rules/review.mdc；脚本coverage与HTTP压测。
- **查了什么**：Makefile公共函数覆盖率、性能绝对阈值及CI构建顺序。发现原来只有单元测试和缓存收益分析，没有逐文件覆盖率门槛，也没有绝对P95/吞吐准入。
- **判据**：五模块行覆盖率逐文件≥80%；固定12项P95≤500ms、吞吐≥10/s、错误0、样本≥20；缺失必须失败；CI执行同一命令后才构建。
- **结果**：新增check_coverage.py/check_performance.py、quality_gates测试、规则与CI步骤。真实coverage.json及bench/results.json已产生，实测达标。临时坏P95夹具红、恢复绿证据见quality/gate/，命令`python -m scripts.verify_quality_red_green`。不把同一AI自审当组员批准，规则和CI变更仍待人工复核。
