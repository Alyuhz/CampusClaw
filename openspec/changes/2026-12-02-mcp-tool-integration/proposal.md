# Proposal

## Why

CampusClaw 的解题会话已有本班检索和流式回答。教师需要为解题技能接入可发现、可断开、可审计的只读工具，学生可以获得公式提示和单位换算结果。

## What Changes

- 在现有 Compose 工程中新增独立 MCP 工具服务，提供 `formula_hint` 与 `unit_convert`。
- 在解题助手的教师配置区增加服务登记、连接、断开、工具清单和调用记录。技能可保存已连接工具的引用。
- 在流式会话中加入模型选工具、宿主校验与执行、受限循环、预先推送工具状态和调用记录。
- 补齐 Swagger、接口测试、Compose 验证及四项同伴交叉验证记录。

## Capabilities

### New Capabilities

- `mcp-tool-service` 支持带令牌的 JSON-RPC 与两项只读工具。
- `mcp-teacher-management` 覆盖班级隔离、连接状态和技能引用校验。
- `mcp-guided-tool-calls` 覆盖流式编排、降级、审计与验收。

### Modified Capabilities

当前主规约库为空。与活动变更 `2026-12-01-guided-streaming-assistant` 的兼容关系记录在设计中，归档时核对两个变更的规约衔接。

## Impact

在现有 Flask、SQLite、FTS5 和原生前端上增量实现。新增数据库迁移、教师 API、技能字段及 SSE 元数据，复用 Bearer、CSRF、Swagger 与 apitest。现有知识库、普通问答及未配置 MCP 的技能保持原有行为。
