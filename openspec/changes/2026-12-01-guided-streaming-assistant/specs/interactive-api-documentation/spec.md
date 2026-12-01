# Spec Delta

## Purpose

把现有知识库和新增解题会话的真实接口合同放到浏览器可访问的OpenAPI和Swagger中，使组员能依据文档完成登录、配置、提问与错误重现，而不是依赖口头补充或与实际认证不一致的示例。

## ADDED Requirements

### Requirement: 完整且一致的OpenAPI
系统 SHALL 公开/openapi.json与/swagger/，规格采用OpenAPI 3.0.3，覆盖全部现有及新增主要业务操作。每项声明参数、必填/边界、成功与400/401/403/404/409/503等实际错误、Bearer/CSRF、幂等性；SSE声明事件、顺序、流前/流中错误和HTTP200不等于业务成功。

#### Scenario: DOC-01 合同覆盖与校验
- **前置条件**：应用路由清单和新旧功能均可访问。
- **WHEN / 操作**：读取规格并运行结构校验、操作与路由对照，对照实际成功/失败响应。
- **THEN / 可观测结果**：所有非静态业务操作有唯一operationId和匹配HTTP方法/路径；仅公开入口security为空，写接口含CSRF说明，未实现的接口不出现在规格中；JSON包裹和SSE事件样例与实际一致。

### Requirement: 同源Swagger真实试调
Swagger SHALL 使用固定版本的本地静态资源，同源打开即可工作，不依赖外部CDN；主要接口支持Try it out，令牌仅保留在当前页面内存。界面 MUST 说明先登录得到绑定Cookie/Bearer、每次写获取新CSRF；流式请求可查看真实事件文本，主会话页承担增量展示。

#### Scenario: DOC-02 浏览器登录到会话试调
- **前置条件**：全新浏览器上下文、未设置令牌，无外部CDN网络。
- **WHEN / 操作**：打开Swagger，登录并设置Bearer，试调检索、教师提示词/技能、创建会话和发送消息；再用学生身份尝试教师写入。
- **THEN / 可观测结果**：页面本地资源均200；正常操作返回文档约定结果，连续写入使用不同CSRF且Cookie保留；学生403、匿名401、跨班404；刷新后不残留Bearer或口令到localStorage。
