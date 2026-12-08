# CampusClaw 项目报告

- 项目：CampusClaw 班级学习空间
- 组员：肖雨潇、吕雨钊
- 成员与分工：肖雨潇——辅导助手、MCP工具、成绩导入与分析、前端和测试（`campusclaw/`、`apitest/cases/`、`reports/ci-performance-fix/README.md`）；吕雨钊——规则、依赖修复、报告与证据整理（`.cursor/rules/review.mdc`、`requirements-dev.lock`、`reports/gate-red-green.md`、`reports/review-04.md`、`reports/review-07.md`）。
- 仓库：https://github.com/Alyuhz/CampusClaw
- 演示视频：[CampusClaw-演示录屏-剪辑版.mp4](https://pan.baidu.com/s/1AlfhVaLoJ6YSUH8VwIs7QA?pwd=tbtk)；提取码：`tbtk`
- Harness：Codex；支撑记录：仓库根目录 `reports/`
- 报告日期：2026-12-08

## 1 一句话介绍

CampusClaw 面向班级教师和学生，集中管理课程资料、AI解题问答、成绩和错题，帮助解决资料分散、学习记录难以衔接复习安排的问题，按班级与个人权限隔离数据。

## 2 AI 写了什么

项目代码、规约及文档由AI生成，使用Harness为Codex。代码与规约以外的产出如下：

| 产出 | 内容与仓库位置 |
|---|---|
| 常驻规则 | `AGENTS.md`、`.cursor/rules/review.mdc`：七类核查问题、手段与判据 |
| 测试用例 | `tests/test_security.py`、`tests/test_sqlite_concurrency.py`、`apitest/cases/test_account_grade_import.py`：身份与跨班反例、读写竞争、成绩重复提交和故障回滚断言 |
| 审核记录 | `reports/review-06.md`、`reports/review-09.md`、`reports/review-11.md`：发现、判据、修复与复测 |
| 三查记录 | `reports/risk-concurrency.md`、`reports/risk-transaction.md`、`reports/risk-authz.md`：用例与结果 |
| 压测与验证编排 | `scripts/bench.py`、`reports/bench.md`、`Makefile`、`.github/workflows/check.yml` |
| 使用说明 | `README.md`：环境准备、启动、功能与验证命令 |

七类清单全文：`reports/quality/checklist.md`，常驻规则见上述规则文件。

| 类别 | 核查问题 | 手段与判据 |
|---|---|---|
| 接口入口 | 参数、身份、状态码是否正确 | 脚本断言非法400、未登录401、资源归属与404响应 |
| 业务逻辑 | 正常与失败分支是否符合规约 | AI对照规约，脚本核对响应及实际落库结果 |
| 数据库 | 事务、迁移和热点查询是否正确 | 故障回滚、并行迁移、指定SQL解释计划 |
| 公共函数 | 空值与边界是否覆盖 | 单元测试，五个指定模块各≥80%行覆盖率 |
| 错误处理 | 超时、重试及依赖异常如何处理 | 故障注入，断言错误码、降级与失败终态 |
| 安全 | 是否越权、注入或泄露秘密 | 安全反例、秘密扫描与依赖审计 |
| 性能 | 并发下是否满足阈值 | 12组HTTP测量各P95≤500ms、吞吐≥10/s、错误率0、样本≥20 |

## 3 审核记录

| 记录 | 手段及检查内容 | 判据 | 实际结果 |
|---|---|---|---|
| `reports/review-06.md` | AI自审及回归：错误指标凭据 | 错误凭据应401，不能500 | 非ASCII凭据曾500，修复比较方式并补反例后401 |
| `reports/review-09.md` | 脚本：成绩并发、审计故障回滚及权限 | 重试不重复，失败无残留，跨班不可见 | 对应测试通过，保存JUnit与复跑命令 |
| `reports/review-11.md` | CI及并发脚本：检索与审计读写竞争 | 保持500ms阈值，读写竞争回归通过 | CI曾测得P95约595ms；修复后远端检查通过 |

## 4 高风险三查

三项复跑命令见第5节；对应测试包含在全量测试中。2026-12-07保存的最新分组结果为并发6项、事务5项、权限12项通过，原始输出：`reports/ci-performance-fix/check-risk.txt`、`reports/ci-performance-fix/risk-concurrency.xml`、`reports/ci-performance-fix/risk-transaction.xml`、`reports/ci-performance-fix/risk-authz.xml`。

- **并发（脚本）**：对同一成绩请求同时提交2次，断言返回201和200，数据库只有1份考试、2条成绩、1份回执；另查CSRF单次消费、并行初始化、生成互斥与SQLite读写竞争。记录：`reports/risk-concurrency.md`。
- **事务（脚本）**：注入审计写入故障，断言返回503且考试、成绩、内部档案和回执全部回滚；非法行整批拒绝，不留下半批数据。记录：`reports/risk-transaction.md`。
- **权限（脚本）**：不同班级及角色账号访问检索、会话与成绩，断言未登录401、角色越权403、跨班不可见，非法写入不落库。记录：`reports/risk-authz.md`。

上述并发成绩用例实际使用2个请求；本项目采用同步成绩导入。

## 5 门禁与演示

前置条件：按 `README.md` 安装 `requirements-dev.lock` 中的完整开发依赖，并准备项目虚拟环境 `.venv`（包含coverage、pytest、Ruff等）。然后在仓库根目录执行；这些测试使用临时数据，无需启动演示服务，依赖审计需要联网：

```bash
make check
make check-security
```

三查复跑命令：`make check-risk`，记录：`reports/risk-concurrency.md`、`reports/risk-transaction.md`、`reports/risk-authz.md`。性能复跑命令：`make check-performance`，记录：`reports/bench.md`。

2026-12-07保存的功能、安全、三查和性能四项检查均退出0。全量测试197项、接口独立运行50项通过，两组存在重叠，不相加；安全检查及依赖审计通过。命令、时间、退出码及日志见 `reports/ci-performance-fix/verification.json`；原始日志为 `reports/ci-performance-fix/check.txt`、`reports/ci-performance-fix/check-security.txt`、`reports/ci-performance-fix/check-risk.txt`、`reports/ci-performance-fix/check-performance.txt`。这些是已保存结果，不声称本报告生成时重新运行。

CI配置位于 `.github/workflows/check.yml`。真实性能失败运行： https://github.com/Alyuhz/CampusClaw/actions/runs/47846856482 ，并发检索P95=595.04ms超过500ms；修复后运行： https://github.com/Alyuhz/CampusClaw/actions/runs/47853961545 ，功能、安全、性能及镜像构建通过。修复记录：`reports/review-11.md`；详细过程：`reports/ci-performance-fix/README.md`。另保留隔离副本 `make check` 坏断言失败、恢复后通过的记录：`reports/gate-red-green.md`；原始输出：`reports/lesson10/gate/red.txt`、`reports/lesson10/gate/green.txt`、`reports/lesson10/gate/result.json`。

MCP功能第一次提交的PR #5检查0/2，未合并并关闭；修复后重新提交的PR #6检查2/2，通过批准后合并。PR记录：https://github.com/Alyuhz/CampusClaw/pull/5 、https://github.com/Alyuhz/CampusClaw/pull/6 。对应关系由项目成员确认，状态来自提供的GitHub截图。

演示录屏约2分31秒，包含开场介绍、验证命令运行结果和核心功能操作，下载链接见报告头部。

本报告文件核对记录：`reports/report-audit-2026-12-08.md`。

## 6 复盘

一次实际返工：Docker镜像构建成功，但Gunicorn不支持 `--factory` 参数，容器启动即退出。原因是只检查构建和本机测试，遗漏真实启动验证。修正入口为 `campusclaw:create_app()`，补健康检查与并行初始化回归后，两worker正常启动、健康检查通过。证据：`reports/rework.md`、`reports/evidence/docker-runtime-before.txt`、`reports/evidence/docker-runtime.txt`。后续发布必须验证真实启动、健康与非root运行。历史脚本 `scripts/verify_image.py` 固定使用旧镜像标签 `campusclaw:lesson09-security`，不作为本报告当前环境的直接复跑命令。历史记录的修复至健康验证壁钟间隔59.95秒含构建等待，不能当成纯编码耗时，也没有量化证明这是所有返工中成本最大的一次。
