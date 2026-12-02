# MCP 工具服务规约

## Purpose

让 CampusClaw 可以通过独立服务发现并调用课程解题所需的只读工具，使用明确的参数结构与稳定的错误响应来验证部署和工具行为。

## ADDED Requirements

### Requirement: 独立服务与认证
自建服务 SHALL 通过 Compose 与应用同网，在 POST /mcp 提供 JSON-RPC 2.0，并提供公开 GET /health。MCP 认证 SHALL 使用环境提供的 Bearer 令牌。令牌 MUST 不随镜像、前端、日志或响应发出。

#### Scenario: 服务就绪并完成握手
- **GIVEN** 工具服务配置了令牌且容器就绪
- **WHEN** 检查 /health 并以正确令牌调用 initialize
- **THEN** 健康检查返回 200，握手返回一致的请求 id、协议版本和工具能力

#### Scenario: 拒绝未认证访问
- **GIVEN** 服务已配置令牌
- **WHEN** 分别省略和使用错误令牌访问 /mcp
- **THEN** 均返回 401 和可读错误，且未执行工具

### Requirement: 工具发现与执行
服务 SHALL 提供 tools/list 和 tools/call。发现结果 SHALL 包含 formula_hint 和 unit_convert 的名称、适用范围说明与 JSON Schema。工具 SHALL 按声明验证参数并返回文本内容。

#### Scenario: 发现并调用只读工具
- **GIVEN** 客户端已认证并握手
- **WHEN** 列出工具，再请求三角形面积提示或把 100 cm 换算为 m
- **THEN** 清单含完整声明，返回公式提示或 1 m，文本仅包含解题数据

#### Scenario: 处理非法请求
- **GIVEN** 客户端已认证
- **WHEN** 提交损坏 JSON、未知方法、未知工具或不符合 schema 的参数
- **THEN** 返回对应的 JSON-RPC 错误 code 和可读 message，工具无执行副作用
