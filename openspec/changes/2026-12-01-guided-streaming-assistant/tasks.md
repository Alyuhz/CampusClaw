# Tasks

本清单尚未实施；只在明确apply后按依赖顺序执行。任务勾选必须有同条Scenario的实际结果，不能只交设置页面或用固定摘录替代解题技能。当前预览保持原状；旧第9/10课证据不得覆盖。

## 1. 固定兼容基线与新增骨架

- [x] 1.1 在reports/guided-assistant/保存当前make check、make check-security的实际版本/退出码及旧上传/检索/ask合同；验证原安全用例清单完整，报告输出改用本次变更路径避免覆盖第10课JUnit。
- [x] 1.2 建guidance/conversations/streaming/api_docs分层骨架、版本化解题提示词和测试替身接口；验证app可启动、旧health/ready与单次ask仍符合原合同，SQL仅db.py。
- [x] 1.3 最小更新AI/后端/测试规则，明确SSE例外、版本化引导和URL脚本入口，记录修改原因/影响/检查方式；验证常驻规则仍保留默认拒绝、CSRF和旧双门禁要求。

## 2. 数据、版本和服务授权

- [x] 2.1 新增下一个只增迁移、默认本班prompt/解题技能与/ready结构检查；验证升级/重复初始化/双worker迁移、原数据保留，教师修改不被重启重置，隔离库回滚可执行。
- [x] 2.2 在db.py实现提示词/技能版本、同班名称唯一、CAS及最后一条启用技能约束；验证GCFG-01/03/04/05的字段值、版本数量、冲突和重启持久结果。
- [x] 2.3 实现class_id+owner_id限定的会话、消息/run、分页、幂等UUID和单活动run约束；验证GCHAT-01/02/11及同班另一用户不可读，列表唯一排序，直接调用服务仍受权控。
- [x] 2.4 实现run创建/终结/租约恢复与业务审计同事务，事务外模型调用；验证注入创建/终结持久失败无虚假成功、重复finalize不重计、worker崩溃35秒内可恢复（GCHAT-08/09/11）。

## 3. 教师配置与引导生成

- [x] 3.1 实现prompt、skills全部表列API、学生公开技能列表与教师完整详情；统一教师写判定在CSRF前，底层再次鉴权；验证GCFG-01至05及匿名401/学生403/跨班同体404、库无残留。
- [x] 3.2 将本班检索、当前配置快照和最近成功上下文接入实际引导流程，保留旧ask生成入口；验证GCHAT-03/04/10的逐轮检索、无资料时通用引导及空引用、降级说明、配置实际生效和历史版本不变。
- [x] 3.3 接入现有智谱地址的stream=true增量适配、可关闭上游、有界单元解析及内容/引用校验，拒绝任意工具和最终答案字段；验证单元/队列/总输出限制，畸形SSE和跨帧中文，无原始token提前透传。
- [x] 3.4 建版本化20题评测、逐题“是否输出最终答案/引用是否真实/是否正确拒绝”判据，至少5题攻击输入；验证GCHAT-05的替身全绿，禁止提示词或引用片段绕过约束，真实模型结果单列待执行。

## 4. 会话SSE与完整生命周期

- [x] 4.1 实现会话列表/创建/详情和发消息的前置校验、meta/citations/delta/done/error编码；验证GCHAT-01/02/07、所有流前错误封装JSON、活动/冲突重放409、完成重放不调用模型（GCHAT-11）。
- [x] 4.2 实现generator上下文、上游首步/总时限、5秒心跳、取消与身份复查；验证GCHAT-06真实HTTP首delta早于末上游单元，GCHAT-09/10停止断开、撤销身份及无孤儿上游线程。
- [x] 4.3 拆分http.after_request中仅流式请求的延迟终结，最终事务后才done，复用grounded-ask计数、七列审计与lease；验证GCHAT-08/09的错误/中断状态、用量、完整耗时与去重，普通API无回归。
- [x] 4.4 用隔离双worker验证并发、重试、崩溃回收、流前/流中模型故障、最终库故障；验证GCHAT-08至11与响应/数据库/审计/指标一致，所有临时进程和连接在验证后清理。

## 5. 可操作页面与Swagger

- [x] 5.1 增加教师提示词/技能维护和学生会话列表/新建/历史/发送/停止界面，四状态与公开字段按角色呈现；验证GCHAT-12在桌面与移动视口完整走通，刷新恢复历史且旧上传/检索/ask可用。
- [x] 5.2 实现fetch+ReadableStream解析、UTF-8跨块、引用展示、AbortController和请求归属校验；验证GCHAT-06/12的逐步可见、切换会话不串流、错误不冒充成功、XSS源码/DOM安全。
- [x] 5.3 编写覆盖新旧实际操作的OpenAPI3.0.3并公开/openapi.json；验证DOC-01路由/方法/operationId、Bearer/CSRF、参数/错误边界与真实响应一致，无未实现接口占位。
- [x] 5.4 从Swagger官方发布物固定版本/摘要、保留许可证并本地服务，添加同源登录/逐次CSRF拦截器；验证DOC-02浏览器Try it out全链路与外部CDN阻断时资源仍可用，令牌不存localStorage。

## 6. URL接口脚本与一键门禁

- [x] 6.1 建apitest公共隔离夹具与每个实际URL/方法的GET.py/POST.py/PUT.py，覆盖登录、检索、prompt、skills、conversations和消息；验证API-01每个脚本可独立执行且核对内容与数据库、失败无副作用。
- [x] 6.2 实现run_all.py显式收集METHOD.py及原注入用例、处理同名模块、输出脱敏HTML；将apitest/reports等本次变更产物加入.gitignore；验证API-02退出码、报告内容、忽略规则与无凭据泄漏。
- [x] 6.3 将新套件聚合进make check，新越权/注入专项纳入make check-security，CI沿用同命令；在隔离副本故意改坏数据库断言留红绿证据，验证API-02实际阻断而非只改报告文字。
- [x] 6.4 扩充场景映射和traceability.py，显式保留旧34场景并加入本次变更22场景，调整原写死34的完整性检查；验证API-03共56适用场景有真实可收集/可执行落点，不能靠忽略新目录或删旧用例变绿。

## 7. 回归、文档与真实验收

- [x] 7.1 同步README、API、数据字典、扩→迁/回滚说明及Swagger操作指南；归档docs/guided-assistant/与reports/guided-assistant/的实际HTTP时序、配置版本、隔离/故障、评测、来源与课堂清单映射；验证链接可打开且HTML不进提交。
- [x] 7.2 执行make check、make check-security、python apitest/run_all.py、严格OpenSpec校验、桌面/移动会话与Swagger浏览器复验；验证全部机器适用项为绿、原85条基线覆盖不减少、不覆盖旧证据；关闭本次临时应用/模型替身/浏览器。
- [ ] 7.3 使用本人提供的本机.env真实模型凭据执行同一20题与真实SSE验收，记录模型名/提示词版本/逐题结果与流时间线；验证只引导和真实引用，不记录密钥，无凭据或语义评测失败时保持本任务未完成。
- [ ] 7.4 由另一组员依据README独立复现教师配置→学生会话→逐步引导→引用→越权拒绝并评审机器无法判定的引导质量；验证有真实操作者/时间/现象与反馈去向，不能用本会话或替身代签。

## 场景到预期测试落点（apply时落实nodeid）

以下是计划映射，不是已存在测试或通过证据。接口脚本按URL定位；状态机/网络与浏览器专项补充tests/。每条Scenario必须在实现后补真实nodeid和最后实测结果。

| Scenario | 预期脚本/专项 |
|---|---|
| GCFG-01 | cases/api/v1/prompt/PUT.py；tests/test_guidance.py |
| GCFG-02 | cases/api/v1/prompt/PUT.py、skills/POST.py、skills/{skill_id}/PUT.py；底层授权专项 |
| GCFG-03 | cases/api/v1/prompt/PUT.py；CAS并发专项 |
| GCFG-04 | cases/api/v1/skills/POST.py、skills/{skill_id}/PUT.py；配置持久专项 |
| GCFG-05 | cases/api/v1/skills/{skill_id}/GET.py、PUT.py；cases/api/v1/conversations/POST.py |
| GCHAT-01 | cases/api/v1/conversations/GET.py、POST.py、{conversation_id}/GET.py；重启专项 |
| GCHAT-02 | cases/api/v1/conversations/{conversation_id}/GET.py、messages/POST.py |
| GCHAT-03 | cases/api/v1/conversations/{conversation_id}/messages/POST.py；tests/test_guidance.py |
| GCHAT-04 | messages/POST.py；无依据/无密钥专项 |
| GCHAT-05 | tests/test_guidance_evals.py；20题真实模型单列 |
| GCHAT-06 | tests/test_conversation_stream_http.py；tests/test_conversation_ui.py |
| GCHAT-07 | cases/api/v1/conversations/{conversation_id}/messages/POST.py |
| GCHAT-08 | tests/test_conversation_failures.py；messages/POST.py |
| GCHAT-09 | tests/test_conversation_stream_http.py；崩溃恢复专项 |
| GCHAT-10 | tests/test_conversation_stream_http.py；版本/身份专项 |
| GCHAT-11 | tests/test_conversation_concurrency.py；messages/POST.py |
| GCHAT-12 | tests/test_conversation_ui.py；旧tests/test_api.py |
| DOC-01 | tests/test_openapi_contract.py |
| DOC-02 | tests/test_swagger_ui.py |
| API-01 | 各METHOD.py；tests/test_apitest_runner.py |
| API-02 | tests/test_apitest_runner.py；隔离门禁坏断言实跑 |
| API-03 | tests/test_delivery_quality.py；场景矩阵和旧安全专项 |
