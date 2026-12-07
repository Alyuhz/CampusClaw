# CampusClaw 项目报告

仓库：https://github.com/Alyuhz/CampusClaw 。组号、真实姓名与成员分工请成员核对填写；不以Git作者名或提交次数推断真实姓名及工作量。演示视频链接：待录制上传后填写。

## 1 一句话介绍

CampusClaw 为教师和学生提供按班级隔离的资料检索、AI辅导与工具调用、账号成绩导入和趋势分析，以及个人学习建议和错题复习，帮助把课程资料、考试表现与后续学习连起来。

## 2 AI 写了什么

全部代码和规约由AI生成是课程默认前提。本次使用的Harness是 **Codex**；仓库还保存兼容Cursor的`.cursor/rules/`，规则文件存在不等于证明本轮使用了Cursor。

代码和规约之外的AI产出如下，每项均有仓库落点：

| 产出 | 内容 | 位置 |
|---|---|---|
| 常驻规则 | 授权、数据访问、秘密与完成定义，七类核查的问题/手段/判据 | [AGENTS.md](AGENTS.md)、[review.mdc](.cursor/rules/review.mdc)、[testing.mdc](.cursor/rules/testing.mdc)及`.cursor/rules/`其余规范 |
| 测试用例 | 正常、失败、边界；接口内容与落库核对；越权和注入反例 | `tests/`、`apitest/cases/`；新增[成绩并发与回滚](apitest/cases/test_account_grade_import.py)、[质量阈值](tests/test_quality_gates.py)、[SQL计划](tests/test_query_plans.py) |
| 评审记录 | 每份写手段、对象、判据、实际结果，区分AI与人工 | [review-08](reports/review-08.md)、[review-09](reports/review-09.md)、[review-10](reports/review-10.md)；历史`review-02`～`review-07`保留 |
| 高风险检查 | 并发幂等、事务回滚、身份与班级隔离 | [并发](reports/risk-concurrency.md)、[事务](reports/risk-transaction.md)、[权限](reports/risk-authz.md) |
| 压测与判定 | HTTP负载、缓存前后实验、P95/吞吐/错误率失败阈值 | [bench.py](scripts/bench.py)、[analyze_bench.py](scripts/analyze_bench.py)、[check_performance.py](scripts/check_performance.py)、[报告](reports/bench.md) |
| 验证编排 | 功能、安全、覆盖率、性能、三查与CI构建顺序 | [Makefile](Makefile)、[CI](.github/workflows/check.yml)、[check_coverage.py](scripts/check_coverage.py)、[命令登记](reports/commands.md) |
| 使用说明 | 环境外置、启动、账号、导入与验证命令 | [README.md](README.md)、[数据字典](docs/data-dictionary.md) |
| 证据索引与报告 | 七类清单、场景映射、当前实测原始输出、结果摘要 | [清单](reports/quality/checklist.md)、[本次映射](reports/quality/traceability.md)、[实测汇总](reports/quality/verification.json)、本文件 |

七类检查均有核查问题、检查手段和可判定标准，全文见[七类清单](reports/quality/checklist.md)，常驻于`AGENTS.md`与`.cursor/rules/review.mdc`：

| 类别 | 核查问题与手段 | 判据 |
|---|---|---|
| 接口入口 | 脚本接口用例校验参数、身份和资源归属 | 非法400、未登录401；跨班与不存在404完整响应一致 |
| 业务逻辑 | AI对照规约；脚本断言正常/失败/边界业务结果 | 对应用例通过；未实现功能不计绿 |
| 数据库 | 脚本捕获实际SQL解释计划、迁移与故障回滚 | 指定热点无裸业务全表扫描；事务失败无残留 |
| 公共函数 | 单元测试及逐文件行覆盖率门禁 | 五个指定公共模块各≥80%，缺失失败；不宣称全应用达80% |
| 错误处理 | 超时、重复提交、依赖失败故障注入 | 错误码、降级与终态有断言，不伪装成功 |
| 安全 | 依赖审计、全历史密钥扫描、安全反例 | 未处置漏洞0、秘密扫描无命中、反例全绿 |
| 性能 | 固定HTTP负载及绝对阈值检查 | 12项各P95≤500ms、吞吐≥10/s、错误率0、样本≥20 |

## 3 审核记录

优先采用模块迭代中已有的审核与配套测试，本轮交付检查单独标注。以下为AI自审或脚本记录，不冒充同伴批准：

| 文件 | 手段 | 查了什么与结论 |
|---|---|---|
| [review-06](reports/review-06.md) | 模块迭代中的AI自审 + 脚本 | 发现非ASCII指标凭据返回500；补反例并修改比较方式后复测401，用例持续回归 |
| [review-08](reports/review-08.md) | 交付阶段AI对照规则 + 脚本 | 发现公共函数缺覆盖率门槛、性能缺绝对准入；已补规则、测试与CI步骤，坏测量会失败 |
| [review-09](reports/review-09.md) | 脚本 | 成绩并发重试、审计失败回滚、热点查询计划及权限；三查有独立JUnit可复跑 |
| [review-10](reports/review-10.md) | AI自审 + 脚本 | 报告旧测试数量、旧功能描述与当前代码不一致；已更新结论及证据指向，保留历史记录 |

模块已有用例见`tests/test_api.py`、`tests/test_guided_conversations.py`、`tests/test_guidance_evals.py`及`apitest/cases/test_learning.py`。成绩并发、审计失败与SQL计划检查是本轮补充，不倒写成最初开发即已具备。

每份均写全“用什么手段查／查了什么／判据／结果”。至少两份包含AI或脚本发现，不能用它们替代规则要求的组员人工复核。

## 4 高风险三查

统一复跑：`make check-risk`，使用临时数据库，不读写演示数据。每组命令展开在Makefile，原始结果在`reports/quality/risk-*.xml`。

- **并发**：CSRF仅消费一次、并行迁移、学习生成互斥，以及同一成绩导入请求并发重投；判据为201+200且只一份考试/成绩/回执。见[记录](reports/risk-concurrency.md)。
- **事务**：资料成功审计失败、成绩审计失败与整批非法行拒绝；判据503或400且业务、关联表和回执无残留。另对四条真实热点查询做索引计划检查。见[记录](reports/risk-transaction.md)。
- **权限**：无效身份矩阵、检索双路径班级过滤、教师写入及底层接口权限、成绩归属；判据为拒绝且无残留，跨班不可见。见[记录](reports/risk-authz.md)。

历史双worker重启、租约崩溃实验仍保留在原记录，未把旧文件存在写成本轮重跑。当前HTTP性能测量确实使用2 worker×4线程，不能据此声称所有崩溃场景都重新测过。

## 5 门禁与演示

当前本地结果与源码摘要见[verification.json](reports/quality/verification.json)，全量、接口、覆盖率、安全、性能和三查的日志均在`reports/quality/`。

- `make check`：格式、编译、全量测试、五模块覆盖率、接口、布局、秘密扫描与归档规约检查。
- `make check-security`：扫描、依赖审计与安全/引导回归；服务不可达或审计无效时同样失败。
- `make check-performance`：与本地完全同命令挂入CI，全部门禁通过后才构建镜像。
- [先红后绿](reports/gate-red-green.md)：保留历史隔离副本`make check`坏断言红→恢复绿；新增当前阈值测试临时副本P95夹具500→501红→恢复绿。后者是补充证据，不能冒充本次远端CI。
- [压测](reports/bench.md)：历史90组合缓存改进保留；新增固定短压测原始数据，不把短测当生产容量或饱和点证明。

未完成、不能由本地AI代填的事项：本次日志记录提交前工作区的本地验证，远端CI及当前main保护需以实际结果另行核验；需组员独立人工复核规则/CI变更和功能意图，录制真实运行与功能演示，补视频地址；三名真实使用者反馈和同伴跨账号验证仍按[feedback.md](reports/feedback.md)及原待办实际执行。历史因账单失败而直接合入的记录不能由新增绿证据抹去，也不能写成当时已过门禁。

演示以实际系统能力为准：教师导入全班成绩→学生趋势图→生成有依据建议→继续对话；补充资料检索、真实MCP工具调用记录和私有错题复习。项目资料提交是同步201，没有异步批改202任务，不把同步流程写成异步四步通过。

本轮推送后CI实际暴露无缓存并发检索P95=595ms超标；随后新增读写竞争红用例并启用WAL，保持FULL同步与原性能阈值。修复与同环境对比见[CI性能修复](reports/ci-performance-fix/README.md)，最新本地结果见该目录verification.json，远端结果以GitHub Actions实际运行为准。

## 6 复盘

已记录的一次具体返工：Dockerfile使用Gunicorn不支持的`--factory`参数，镜像构建成功但启动退出；修复入口并加入实际进程健康检查，历史记录的修复到首次健康验证壁钟59.95秒，见[rework.md](reports/rework.md)。这是历史实测，不是本轮重新计时。可执行改法：发布前执行`python scripts/verify_image.py`，检查进程启动、健康与运行用户，不能只看构建成功。汇报时需说明该检查覆盖范围，不能推断所有未来发布必然无故障。
