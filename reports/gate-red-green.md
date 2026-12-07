# 安全门禁红绿证据

实际入口：`make check-security`，依次执行密钥扫描和两份依赖锁审计；任一失败返回非零，CI 也执行。漏洞库不可达、工具错误、过期或错配例外同样阻断。

本次红绿在隔离临时 Git 仓库执行相同真实门禁路径，只放合成风险，不用真实密钥；处理方式为移除临时风险文件。它证明门禁有效，不能冒充真实泄露轮换。

| 项目 | 红运行 | 绿运行 |
|---|---|---|
| 命令 | make check-security SECURITY_ROOT=<isolated-fixture> | 相同命令 |
| 实际退出码 | 2 | 0 |
| 密钥扫描 | 命中合成文件，失败 | 无命中，通过 |
| 依赖审计 | 最终锁文件，无未处置风险 | 同上 |
| 输出 | [gate-red.txt](evidence/gate-red.txt) | [gate-green.txt](evidence/gate-green.txt) |

被测基线：`e42b90293e1f3c0eb57dd26f127274801048e5e3`；工作区摘要：`0c07e9d4a9327d1e77b5345d5619ca176eec8dfbcb768cba88f9fb7817c0aa01`；夹具提交：`06d6309a683f156433b6fe80d781070a4ae86750`。所有业务修改未提交。
工具版本：Python 3.12.16、pip-audit 2.10.1；执行日期 2026-11-11。机器记录：[gate-red-green.json](evidence/gate-red-green.json)。业务真实门禁另见 [check-security-final.txt](evidence/check-security-final.txt)，退出 0。

依赖前后真实报告另归档，不与合成风险红绿混用。无真实泄露命中，没有执行轮换或改写共享仓库历史。

## 第十课隔离坏断言实验

手段：`python -m scripts.gate_red_green`，复制工作树与只读来源的Git历史到临时目录；只在副本把健康测试期望200改为299，运行同一条`make check`，恢复原文后再跑。主工作区测试不改坏。

四件证据：[坏断言diff](lesson10/gate/mutation.diff)、[红屏](lesson10/gate/red.txt)、[红绿退出码和版本](lesson10/gate/result.json)、[绿屏](lesson10/gate/green.txt)。红退出2，恢复后绿0。该脚本可复跑。

本地没有创建修复提交；版本用基线完整SHA与源文件摘要定位，真实修复提交编号待维护者提交后补齐，不能冒充提交证据。本课保留上方第九课记录，最终门禁见 [本课核验](lesson10/final-verification.json)。

## 本地提交补记

2026-11-13：第十课修复与恢复后代码的实际交付提交为`44a83af6439e8e1de9436be7f4197b921f2ca264`。原实验的工作区摘要与先红后绿输出保持原样；没有将隔离副本的故意坏断言编造为项目提交。SEC分项编号见[提交索引](submission-commits.md)。提交后的双门禁再次通过，见[真实核验](submission/committed-verification.json)。

## 2026-12-07 依赖审计真实红绿（filelock CVE）

非合成风险：新发布的 CVE-2026-1443xx 系列（30 条）命中锁定的 filelock 4.2.10，
门禁在真实主干上拦截。

| 阶段 | 运行 | 退出码 | 证据 |
|---|---|---|---|
| 红（远端主干） | CI run 47757003615，`make check-security` 依赖审计 unhandled=30 | 2 | https://github.com/Alyuhz/CampusClaw/actions/runs/47757003615 |
| 红（独立目录复现） | review-04 干净克隆 eb7d596 跑同一条门禁 | 2 | [review-04](review-04.md) |
| 修复 | filelock 4.2.10→4.3.3（官方修复版本 4.3.0+），仅改 requirements-dev.lock 一行；远端提交 7984336 | — | 提交 diff 单文件 |
| 绿（本地） | make check 与 make check-security | 0 / 0 | 39+36 安全用例通过 |
| 绿（独立目录） | review-04 应用修复后复跑 | 0 | [review-04](review-04.md) |
| 绿（远端） | CI run 47763696863（双门禁+镜像构建） | success | [ci-filelock-green.json](evidence/ci-filelock-green.json) |

复跑命令：`make check-security`（审计读锁文件）；升级后
`.venv/bin/python -m pip_audit -r requirements-dev.lock --no-deps --disable-pip`
输出 No known vulnerabilities found。
## 2026-12-07 新门禁的补充红绿证据

复跑：`python -m scripts.verify_quality_red_green`。只复制质量测试文件到临时目录，将合格夹具P95从500改501；同一测试命令红（退出1），恢复原文件绿（退出0）。[修改diff](quality/gate/mutation.diff)、[红输出](quality/gate/red.txt)、[绿输出](quality/gate/green.txt)、[机器记录](quality/gate/result.json)。这证明新增性能阈值的边界可阻断；不冒充真实生产性能故障或本次完整make check红绿，完整make check坏断言红绿仍为上文历史记录。

本次没有创建提交；被测基准提交及未提交工作区摘要见quality/gate/result.json与quality/verification.json。修复提交编号待成员审核后实际提交时补填，不能用基准HEAD冒充修复提交。当前完整make check已执行通过，见[当前输出](quality/check.txt)。
