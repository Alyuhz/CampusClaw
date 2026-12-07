# 第十课评审07：交叉评审（本机 contributor 已执行；Alyuhz 本人复核待执行）

执行者/机器/时间：本机 LAPTOP-DSUN63TE（WSL2）的 contributor（姓名：____，待本人
填写），2026-12-07 06:33–06:40 UTC，AI 辅助操作与记录。
**复核安排**：Alyuhz 将在自己的机器上独立再做一遍，结果待填写；本记录不冒充
Alyuhz 本人或跨机器结论。

- **手段**：独立目录 `/home/ayz/review-campusclaw-07`。克隆时 GitHub git 通道
  不可达（TLS 中断），改从本地镜像克隆同一基线：`084d259`（= eb7d596 + filelock
  修复，内容与远端 `7984336` 相同）；uv 建独立 `.venv`，`.env` 沿用本机配置。
  一条 `make run` 启动（**Docker 本机不可用，Compose 路径未执行，不计**）。
- **查了什么**：双门禁全量；同步四步——登录、教师上传 201、学生问答 200 带引用、
  换班详情 404 同体；七类规则与变更文件核对（diff 仅锁文件一行）。
- **判据**：与 traceability 相同场景和预期；响应状态、引用字段、404 响应体逐字节
  一致。
- **结果**：
  1. `make check` 退出 0、`make check-security` 退出 0（39+36 通过）。
  2. 重放 5 项断言全过：教师/学生登录 200；上传 201；问答 200 且 citations 带
     chunk_id/起止行号/摘要可核验；换班与不存在详情 404/code=1304 同体。
  3. 过程中真实观察到：配置 GLM Key 但模型不可达时问答返回 503/code=1500
     （预期降级）；将评审目录 `GLM_API_KEY` 置空走确定性抽取路径后 200 带引用，
     符合"测试不访问真实 GLM"约束。该降级行为与 docs/api.md 一致，未改断言。
- **证据**：脚本 `reports/evidence/review07-replay.py`，结果
  `reports/evidence/review07-replay.json`；门禁输出 /tmp/r07-check.log、
  /tmp/r07-security.log；服务日志 /tmp/r07-server.log（本机临时文件）。
- **新增用例/规则**：重放脚本固化为可复跑证据；503 降级已有常驻用例覆盖，无需新规则。
- **未执行项**：Compose 一键启动、手机实机、外部反馈去向——本机无 Docker/实机，
  不计入通过。
- **签名**：本机 contributor（姓名待填），2026-12-07T06:40Z；Alyuhz 本人复核待执行。

## Alyuhz 本人机器复跑命令

```bash
git clone https://github.com/Alyuhz/CampusClaw.git && cd CampusClaw
cp .env.example .env   # 填本机配置；COOKIE_SECURE=false；GLM_API_KEY 留空走抽取路径
make setup
make check && make check-security
make run               # 另开终端保持服务
.venv/bin/python reports/evidence/review07-replay.py "$PWD" "$(git rev-parse --short HEAD)"
# 有 Docker 的机器另跑：docker compose up --build -d --wait && curl --fail http://127.0.0.1:5000/health
```