# MCP 教师管理规约

## Purpose

让教师登记、连接和断开本班工具服务，按当下发现的目录维护解题技能，同时保持跨班资源不可见，管理响应只提供配置状态。

## ADDED Requirements

### Requirement: 管理权限和令牌保密
应用 SHALL 对 MCP 管理入口逐次校验 Bearer、教师角色及班级归属，写入口 SHALL 沿用 CSRF。服务响应 SHALL 包含 has_token 布尔值。班级 SHALL 取自会话。

#### Scenario: 教师登记和读取
- **GIVEN** 教师已登录并取得 CSRF 令牌，宿主已通过环境配置服务令牌
- **WHEN** 填写名称与 Base URL 登记服务并列出服务
- **THEN** 返回本班服务和 has_token=true，完整响应无令牌值

#### Scenario: 拒绝学生和跨班读取
- **GIVEN** 两班各有自己的教师和服务
- **WHEN** 学生调用管理接口，另一班教师读取该服务或工具清单
- **THEN** 分别返回 403 和 404，后者与访问不存在 id 的响应体完全一致

### Requirement: 连接状态与技能引用
连接 SHALL 顺序完成 initialize 和 tools/list，成功时整体替换清单。失败或断开 SHALL 标记未连接并清空清单。技能保存 SHALL 校验引用格式、同班服务、连接状态和当前发现清单。

#### Scenario: 重复连接且绑定工具
- **GIVEN** 自建服务可达且发现清单有两个工具
- **WHEN** 教师连续连接两次，并保存 formula_hint@campus-tools
- **THEN** 界面始终显示两个工具，技能保存成功

#### Scenario: 发现或握手失败
- **GIVEN** 工具服务不可达，或握手成功但发现失败
- **WHEN** 教师进行连接
- **THEN** 界面显示未连接和失败阶段，工具清单为空，普通检索和流式会话仍可用

#### Scenario: 保存无效引用和断开
- **GIVEN** 教师可编辑本班技能
- **WHEN** 保存格式错误、未知、跨班或已断开服务的工具引用
- **THEN** 返回可读校验错误且旧版本保持，断开后的服务清单为空
