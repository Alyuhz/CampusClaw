# 评审 04：独立目录复核（本机 contributor 已执行；Alyuhz 本人复核待执行）

执行者/机器/时间：本机 LAPTOP-DSUN63TE（WSL2）的 contributor（姓名：____，待本人
填写），2026-12-07 06:24–06:28 UTC，AI 辅助操作与记录。
**复核安排**：Alyuhz 将在自己的机器上独立再做一遍（命令见文末），结果待填写；
本记录不冒充 Alyuhz 本人或跨机器结论。

- **手段**：从 GitHub 全新克隆基线 `eb7d596` 到独立目录
  `/home/ayz/review-campusclaw-04`，按 README 用 uv 建独立 `.venv`（Python 3.12），
  `.env` 沿用本机配置（密钥不出本机）；运行 `make check` 与 `make check-security`，
  并以脚本独立重放 SEC-02-A、SEC-03-A。
- **查了什么**：双门禁全量；SEC-03-A 学生上传 403 且三表无变化；SEC-02-A 跨班与
  不存在同体 404、伪造 class_id 不扩权；另核对 Makefile/scripts/CI/OpenSpec 未放宽
  （基线到修复的 diff 仅 `requirements-dev.lock` 一行）。
- **判据**：照 security-fix-log.md 三段式；状态/响应体/行数与机器结论一致。
- **结果**：
  1. `make check` 退出 0；`make check-security` 退出 2——干净基线独立复现 filelock
     4.2.10 的 30 条 CVE 拦截，与远端 CI run 47757003615 的失败一致（先红）。
  2. 应用修复（cherry-pick 为 `7018854`，内容与远端 `7984336` 相同）并装
     filelock 4.3.3 后 `make check-security` 退出 0（39+36 通过，后绿）。
  3. 重放 10 项断言全过：三表前置 [0,0,0]；学生上传 403/code=1204 后三表仍
     [0,0,0]；教师上传 201；本班检索 1 命中、跨班 []、伪造 class_id 仍 []；
     跨班与不存在详情均 404/code=1304 且响应体逐字节一致。
- **证据**：脚本 `reports/evidence/review04-replay.py`，结果
  `reports/evidence/review04-replay.json`；门禁输出 /tmp/r04-check.log、
  /tmp/r04-security.log、/tmp/r04-security-fixed.log（本机临时文件）。
- **新增用例/规则**：重放脚本固化为可复跑反例证据；filelock 拦截→升级→复绿过程
  补记入 `reports/gate-red-green.md`，无需人工再判。
- **签名**：本机 contributor（姓名待填），2026-12-07T06:28Z；Alyuhz 本人复核待执行。

## Alyuhz 本人机器复跑命令

```bash
git clone https://github.com/Alyuhz/CampusClaw.git && cd CampusClaw
cp .env.example .env   # 填本机配置；HTTP 开发须 COOKIE_SECURE=false
make setup             # 或 python -m venv .venv && .venv/bin/pip install -r requirements-dev.lock
make check && make check-security
make run               # 另开终端保持服务
.venv/bin/python reports/evidence/review04-replay.py "$PWD" "$(git rev-parse --short HEAD)"
```