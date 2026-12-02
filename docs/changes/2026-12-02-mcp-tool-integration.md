# MCP 工具接入验证记录

## Compose 运行与凭据

在临时目录使用隔离的 Compose 项目 `campusclaw-mcp-verify` 构建并以 `up -d --wait` 启动。验收使用临时随机凭据及独立数据卷。

| 前置条件 | 操作 | 实际结果 |
| --- | --- | --- |
| 两个容器已构建 | 查看 Compose 健康状态并从应用容器取 `http://mcp-demo:8090/health` | app 与 mcp-demo 均 healthy，健康接口返回 200 |
| 应用与工具容器注入相同的临时令牌 | 在 app 容器使用项目的 MCP 客户端握手、发现并请求单位换算 | 发现 `formula_hint`、`unit_convert`，100 cm 返回 1 m |
| 容器仍运行且已导出两个镜像 | 在镜像元数据和解压后的全部层中搜索验收令牌 | 均无命中 |
| 主应用就绪 | 停止 MCP 容器后检查主应用 `/ready` | HTTP 200，`data.ready=true` |
| 验收结束 | 清理临时 Compose 容器、网络与数据卷 | 验收端口已释放，Docker Desktop 已退出 |

## 场景与用例

| 场景 | 验证位置 | 核对值 |
| --- | --- | --- |
| 协议、认证、非法参数 | `tests/test_mcp_server.py` | 请求 id、JSON-RPC 错误码、两种工具声明与输出 |
| 本班登记、令牌标记、跨班访问 | `apitest/cases/api/v1/mcp/servers/` | 角色拒绝、跨班和不存在的 404 响应逐字节相同，响应仅含令牌配置标记 |
| 两阶段连接与断开 | `apitest/cases/api/v1/mcp/servers/{server_id}/` | 重连仍为 2 项，发现失败清空目录，迟到连接返回 409 |
| 技能绑定、对话事件、重放、三态记录 | `apitest/cases/test_mcp_conversation.py` | 实际 HTTP 工具调用成功，正文前 meta 包含状态，重放不重复调用，断开后被拒且继续输出 |
| 轮次及累计上限、错误参数及越界候选 | `apitest/cases/test_mcp_conversation.py` | 降低阈值后只发生一次模型选用阶段，非法调用零 MCP 出站，SSE 仍到达 done |
| 指令式输出与长度上限 | `tests/test_mcp_server.py` | 含指令整条拒绝，普通长文本截断到 1000 字符 |
| 失去归属及记录隔离 | `apitest/cases/test_mcp_conversation.py`、`apitest/cases/api/v1/mcp/call-records/GET.py` | 改名后没有旧记录，教师仅能查本班，学生 403，超出分页上限返回 400 |
| Swagger 与教师界面 | `tests/test_mcp_browser.py` | Swagger 完成登记、连接、发现和技能保存，教师页显示工具、绑定与断开状态 |

对话自动化使用模型替身和真实本机 MCP 服务。验收期间未调用真实 GLM 模型。

## 门禁

- `make check` 退出码 0，pytest 139 条通过，随后独立 API 套件 26 条通过并生成本地 HTML。
- `make check-security` 退出码 0，密钥扫描通过，依赖审计未处理高危 0 条。
- `openspec validate 2026-12-02-mcp-tool-integration --strict` 通过。

## 同伴交叉验证

以下记录由同伴用自己的账号在同一环境完成。提交截图或脱敏日志时记录日期、操作者角色、请求、响应和判定。

| 核查 | 通过判据 | 状态 |
| --- | --- | --- |
| 服务与工具隔离 | 列表看不到其他班的服务，直接读取与不存在同为 404 且响应体一致 | 待同伴核查 |
| 令牌不回传 | 响应没有令牌字符串，配置状态为真 | 待同伴核查 |
| 断开后拒绝 | 断开后通过已绑定技能发送消息，状态为被拒且新增拒绝记录 | 待同伴核查 |
| 记录范围 | 仅能查看本人班级的调用记录 | 待同伴核查 |
