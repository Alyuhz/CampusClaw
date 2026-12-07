# 项目报告 · CampusClaw · 第__组

- 项目：CampusClaw——按班级隔离的课程知识库与带出处问答助手
- 成员与分工（以提交历史为据，`git log --format='%h %an %s'` 可核对）：
  - jiaweigege（11 次提交）：安全整改 SEC-01～SEC-08、第十课测试/观测/缓存交付——提交集中在 `campusclaw/` 安全修复与 `scripts/`，记录 `reports/security-fix-log.md`、`reports/bench.md`、`reports/lesson10/`
  - xiaoyuxiao（7 次提交）：仓库基线、辅导助手、MCP 工具集成、学生成绩统计——提交集中在 `campusclaw/assistant.py`、`campusclaw/mcp_orchestration.py`、`campusclaw/grades.py` 与 `openspec/changes/`
  - Alyuhz（1 次提交）：课程 7 项目基线搭建（`e42b902`）
  - （成员真实姓名与 git 账号对应：____）
- 仓库地址：https://github.com/Alyuhz/CampusClaw
- 演示视频下载地址：____（百度网盘/北大网盘，待上传后填写）
- 使用的 Harness：Cursor（规则文件 `.cursor/rules/*.mdc`）与 Codex（`skills/` 技能、`codex/*` 分支）
- 支撑记录目录：`reports/`（评审、三查、压测、门禁红绿证据）
- 提交日期：____（汇报当天）

## 1 一句话介绍

CampusClaw 面向高校课程的教师与学生，解决课程资料分散、班级间资料混用、答疑答案无出处的问题：资料按班级隔离，检索与问答只依据本班片段并附引用，解题会话只给引导不直接给答案。

## 2 AI 写了什么

全部代码、规约与文档均由 AI 生成（课程默认前提，一句带过）。代码与规约之外的 AI 产出：

- 规则文件：`AGENTS.md`（三条硬约束与实现约束）与 `.cursor/rules/` 8 份规则，其中 `.cursor/rules/review.mdc` 为七类核查清单
- 接口与回归用例：`apitest/cases/`（登录、检索、会话、MCP、成绩的接口用例与 CSRF/XSS/SQL 注入反例）、`tests/` 19 个测试文件
- 评审记录：`reports/review-02.md`～`review-07.md`（AI 自审与脚本门禁发现问题的清单与依据）
- 高风险三查记录：`reports/risk-concurrency.md`、`reports/risk-transaction.md`、`reports/risk-authz.md`
- 压测脚本与报告：`scripts/bench.py`、`scripts/analyze_bench.py` 与 `reports/bench.md`（90 组合、缓存开关对比）
- 验证命令编排：`Makefile` 的 `check`/`check-security` 目标；命令与运行时间登记在 `reports/commands.md`，场景↔用例映射在 `reports/traceability.md`（34 场景全部对应真实 nodeid）
- README：`README.md`（环境准备、启动与验证命令）

七类核查问题与检查手段（全文见 `.cursor/rules/review.mdc`）：

| 类 | 核查问题 | 检查手段 |
|---|---|---|
| 接口入口 | 参数校验、状态码、错误返回是否齐 | AI 自审 + 脚本 `apitest/cases` 接口用例 |
| 业务逻辑 | 状态流转与分支是否符合规约场景 | AI 自审对照 `openspec/` 场景 + 场景用例 |
| 数据库 | 事务边界、索引、迁移与回滚 | AI 自审 + 迁移/回滚/并发测试脚本 |
| 公共函数 | 边界值与空值是否处理 | 脚本单元测试 + 并发脚本 |
| 错误处理 | 错误码与降级路径是否完整 | 脚本故障注入用例 |
| 安全 | 越权、注入、密钥与依赖 | 脚本 `make check-security` + AI 自审 |
| 性能 | 慢查询、缓存收益、并发表现 | 同参数压测 + AI 归因（cProfile） |

## 3 审核记录

| # | 手段 | 查了什么 | 判据 | 结果 |
|---|---|---|---|---|
| 1 | 脚本 `make check` + `make check-security` | 51 条回归、依赖审计、密钥历史、镜像层 | 退出码 0；合成风险先非零后零；镜像 health=ok 且 UID 非零 | 全部通过，证据 `reports/evidence/make-check-final.txt` 等。记录：`reports/review-02.md` |
| 2 | AI 自审（对照 `AGENTS.md` 与 `.cursor/rules/`） | 班级取服务端、同体 404、SQL 仅 `db.py`、不删/跳用例 | 逐条规则对照实现 | 4 条真实红项同场景复测复绿；明确为同一会话自审，不冒充人工交叉评审。记录：`reports/review-03.md` |
| 3 | 脚本（双 worker、观测、同参数压测） | 告警触发/恢复、90 组合压测、严格规约校验 | 告警持续条件后 60 秒内实际接收；`openspec validate --strict` 退出 0 | 85 通过、安全 32 通过；三次检索收益方向一致且错误率 0。记录：`reports/review-05.md` |
| 4 | AI 自审（按七类逐类过） | 缓存跨班、多 worker 计数、CI 检出深度、凭据比较、就绪探针 | 七类规则逐条判据 | 发现并修复 4 项：短连接耗尽误计错误、CI 浅检出改 `fetch-depth: 0`、非 ASCII 凭据 500→恒时字节比较、就绪探针漏查依赖表（先补 5 条红用例）。记录：`reports/review-06.md` |

四条中两条脚本、两条 AI 自审。`reports/review-04.md`、`review-07.md` 已由本机
contributor 在独立目录执行（干净基线先红后绿、安全反例与同步四步重放全过）；
Alyuhz 本人将在自己机器再独立做一遍，待执行，复跑命令已附在两份记录文末。

## 4 高风险三查

- **并发**（脚本）：双 worker 真实 HTTP 下写后读与计数一致性、租约续约与崩溃过期。命令：`.venv/bin/python -m scripts.verify_workers`、`.venv/bin/python -m scripts.verify_lease_crash`。判据：跨 worker 写后下一请求可见、计数只增一次且重启不丢、35 秒续约/异常退出过期。结果：三能力各 10、重启不变、异常 25.06 秒归零（`reports/lesson10/workers.json`、`lease-crash.json`）。记录：`reports/risk-concurrency.md`
- **事务**（脚本）：故障注入——上传链路中审计写入失败后断言资料/切片/FTS/审计/班级版本同回滚。命令：`.venv/bin/python -m pytest tests/test_delivery.py -q`（含 `test_revision_rolls_back_with_audit`）。判据：注入失败后返回 503、业务表为空、revision=0；事务内不调模型/网络。结果：通过。记录：`reports/risk-transaction.md`
- **权限**（脚本）：接口矩阵跨班反例 + 指标端点独立凭据反例。命令：`make check-security`（含 `apitest/cases` 与 `tests/test_security_gate.py`）。判据：跨班与不存在资源返回逐字节一致的 404；指标端点无/错凭据 401，标签不含身份/班级/正文。结果：非 ASCII 凭据曾 500（`reports/lesson10/metrics-header-red.txt`），改 UTF-8 恒时字节比较后 401 复绿，用例常驻。记录：`reports/risk-authz.md`

## 5 门禁与演示

- 验证命令：`make check`（lint/compile/test/apitest/layout/secret-scan/spec-check，85 通过、退出 0）、`make check-security`（密钥扫描、依赖审计、32 条安全用例，高危 0、退出 0）；最近运行时间与输出登记在 `reports/commands.md`
- 先红后绿证据（两次）：第九课在隔离仓库注入合成密钥，`make check-security` 红（退出 2）→移除后绿（退出 0），证据 `reports/evidence/gate-red.txt`、`gate-green.txt`；第十课 `.venv/bin/python -m scripts.gate_red_green` 在副本把健康断言 200 改 299，`make check` 红（退出 2）→恢复绿（退出 0），证据 `reports/lesson10/gate/`（mutation.diff/red.txt/green.txt/result.json）。汇总：`reports/gate-red-green.md`
- CI：`.github/workflows/check.yml` 在 push/PR 时先跑双门禁再 `make image`。11 月的账号账单锁已解除（账户无待付款，公共仓库 Actions 免费）。filelock CVE 真实红绿：主干红 run 47757003615 → 修复分支绿 run 47763696863（双门禁+镜像构建 success，证据 `reports/evidence/ci-filelock-green.json`）；main 分支保护已开启：合入必须 `check` 工作流通过（strict、含管理员）
- 演示录屏（≤3 分钟，待录制上传）：依次跑 `make check`、`make check-security` 展示结果，再登录系统演示上传→检索→带引用问答→跨班 404 核心链路

## 6 复盘（不计分）

代价最大的一次返工：Dockerfile 用了 Gunicorn 不支持的 `--factory` 参数，容器启动即退出（`gunicorn: error: unrecognized arguments: --factory`）。原因是镜像构建只验证了构建成功、没验证进程能起。返工改为 `campusclaw:create_app()` 入口、迁移包进 `BEGIN IMMEDIATE` 并补并行初始化回归用例，从修复到首次健康验证壁钟 59.95 秒；此后发布前固定跑 `python scripts/verify_image.py`（health=ok、UID 10001、双 worker）。全过程见 `reports/rework.md`。