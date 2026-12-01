# Proposal

## Why

当前系统只有资料上传、本班检索和同步单次问答，学生无法持续进行解题引导对话，教师也无法维护提示词与AI技能。补齐本次变更的可配置解题助手、真实增量输出、接口文档和逐接口回归，使学生能围绕本班资料循序学习，而不是只得到原文摘录。

## What Changes

- 教师维护本班提示词及技能：名称、触发词、启用状态、引导说明和版本；至少预置一条启用的解题引导技能。技能约束是只给提示/步骤/追问，不直接给最终答案；应用的安全策略不能由教师提示词、学生消息或检索文档覆盖。
- 新增个人会话创建、列表、详情、历史消息和发送消息；每轮先检索本班资料，保存命中引用及提示词/技能版本快照，以SSE增量输出可见引导。模型可用时使用真实上游流，不能把完整回答拿到后加sleep切字冒充流式。
- 扩展网页：教师提示词/技能面板、学生会话侧栏、消息列表、流式输出/停止/失败状态、引用出处。保留现有上传、检索、`POST /api/v1/ask`及其响应合同。
- 提供同源`/openapi.json`与`/swagger/`，覆盖现有与新增接口、Bearer JWT、一次性CSRF、参数/返回/错误及SSE事件；Swagger可真实试调主要接口。
- 按真实URL建立`apitest/cases/api/v1/.../<METHOD>.py`，一接口一脚本；新增`apitest/run_all.py`统一执行并输出本机HTML报告，核对返回与数据库，不提交HTML报告或凭证；现有注入回归不迁走、不删减。
- 回归现有第9/10课安全、审计、就绪、缓存、指标；流式请求必须在完成/失败/断开时结算审计、用量、耗时与lease，不能沿用当前after_request在生成器执行前记成功的路径。

### 本次边界

以用户提供的本次变更清单为验收范围，参考原型的提示词/技能/会话效果，不复制其额外的智能体管理、个人笔记、文件夹、资源市场或重建索引等能力。解题助手采用受控的“检索→技能引导→引用”流程，不增加任意代码执行、写库工具、自动批改、改分、异步任务或通用自主规划器；技能真实参与生成，不能把工程`.agents/skills`或固定摘录当作业务AI技能。

### 兼容与参考

2026-12-01已只读访问原型、Swagger和OpenAPI，确认参考采用`/api/prompt`、`/api/skills`、`/api/conversations`及Bearer；其响应是非封装JSON。当前仓库已固定`/api/v1/`、`{code,message,data}`与CSRF，本变更保留这些既有合同，路径目录跟随本项目实际URL，不另建`/api/login`别名。SSE是新增明确文档化的媒体类型例外。

- 原型：https://devops.hello1023.com/week05/
- Swagger：https://devops.hello1023.com/week05/swagger/
- 参考合同：https://devops.hello1023.com/week05/openapi.json

## Capabilities

### New Capabilities

- `teacher-guidance-configuration`：本班提示词/业务技能维护、不可变版本及角色/班级授权。
- `guided-streaming-conversations`：个人多轮会话、本班检索引用、受控解题引导、SSE和完整终态持久化。
- `interactive-api-documentation`：与实现一致的OpenAPI、Swagger试调和Bearer/CSRF/SSE说明。
- `endpoint-api-regression`：按URL组织的独立接口脚本、内容与数据库断言、一键HTML和失败阻断。

### Modified Capabilities

无。`openspec list --specs`当前为空；既有归档与第9/10课活动规约只作为兼容约束，不复制为近义能力。

## Impact

影响`campusclaw/app.py`装配、`assistant.py`生成边界、`auth.py`角色/CSRF判定、`http.py`流式终结、`db.py`持久与授权、只增迁移、提示词资源及前端。新增受控会话/配置业务模块和OpenAPI资源；保持SQL仅在db.py、事务外模型调用及SQLite/FTS5技术栈。

需同步README、API、数据字典、AI/后端规则、Makefile、CI与测试，原因是支持新的SSE媒体类型和实际接口回归，验证方式为规约场景、双门禁、流式断开/并发/故障测试和浏览器试调，不降低既有门禁。Swagger UI与校验工具仅规划使用官方发布物，实施前固定版本/来源/锁文件；本阶段不下载依赖，不调用真实模型，不修改或提交代码。真实模型行为评测须独立证据，替身通过不冒充真实模型通过。
