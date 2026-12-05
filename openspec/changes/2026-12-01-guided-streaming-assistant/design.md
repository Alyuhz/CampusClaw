# Design

## Context

基线为小组仓库`main@48f06b7`，不是另一个同名campusclaw目录。现有Flask/Python3.12、SQLite/FTS5、单页JS、JWT服务端会话、单次CSRF、审计与持久指标已实现。`assistant._glm_answer`一次读取完整JSON，`ask`只校验引用编号，没有引导技能或会话表；当前`after_request`在响应生成器消费前就写完成审计并释放lease，不能原样复用于SSE。

当前只发现001至003迁移，主规约库存为空，第9/10课仍有活动规约与真实证据。其访问控制、旧ask、三能力指标及历史证据为兼容约束，不把旧证据重写为新功能验收。动机和范围见proposal.md。

参考原型已读到：本班prompt、skills、个人conversations和`meta/delta/done/error` SSE；还包含当前清单之外的agents、notes、folders、resources等。原型新建会话绑定agent_id，本项目本次直接绑定skill_id，界面呈现单一“解题助手”，不另造通用智能体管理。

## Goals / Non-Goals

**Goals:**
- 让教师配置实际改变后续解题引导，学生能持续对话并逐步看提示和本班引用。
- 保持权限、版本、消息幂等、失败终态、流式审计与现有持久层边界可核验。
- 一接口一脚本、可独立运行、一键脱敏HTML；Swagger与实际Bearer+CSRF合同一致。

**Non-Goals:**
- 不实现任意自主规划、Shell/网页浏览/写库工具、批改改分、异步任务或向量库迁移。
- 不使旧`POST /api/v1/ask`突然变成流式/只引导而破坏既有测试；新增会话接口单独承载技能。
- 不在本阶段安装依赖、获取模型凭据、调用真实收费模型或修改运行中的预览。

## Decisions

### 1. 分层与路由

新增`guidance.py`负责配置业务、`conversations.py`负责个人会话与发送，`assistant.py`保留旧接口并抽出可注入生成适配边界，`streaming.py`承载SSE编码/生命周期，`api_docs.py`装配文档。`app`只装配；SQL及角色/归属事务校验仅在db.py。保留旧函数的薄兼容入口，避免破坏现有monkeypatch模型测试。相比引入大型Agent框架，这种受控流程复用现有检索、模型和审计，权限边界更明确。

| 方法 | 路径 | 角色/输出 |
|---|---|---|
| GET / PUT | /api/v1/prompt | 教师，本班完整配置；JSON200 |
| GET / POST | /api/v1/skills | 师生读公开列表、教师创建201 |
| GET / PUT | /api/v1/skills/{skill_id} | 教师管理详情/修改，本班，JSON200 |
| GET / POST | /api/v1/conversations | 本人列表200/新建201 |
| GET | /api/v1/conversations/{conversation_id} | 本人本班详情+分页消息200 |
| POST | /api/v1/conversations/{conversation_id}/messages | 本人本班，200 SSE |
| GET | /openapi.json、/swagger/ | 公开只读文档；静态资源公开 |

新建会话正文为`{title?,skill_id}`，title不超过80字符，skill_id必填正整数；页面预选本班默认技能。此操作非幂等，不自动重放。消息正文为`{content,client_message_id}`，content为2至500字符、UUID必填，未知字段（如class_id/role/agent_id/skill_id覆盖）400。旧ask仍1至300字符及原包裹JSON。

配置PUT带expected_version；更新需匹配当前版本，冲突409；正文相同且版本匹配时返回当前版本不写新版本。提示词1至2000字符；技能name1至32、instructions1至2000、trigger_terms总长不超过120，type固定problem-guidance，tools固定knowledge_search。未知工具400，关闭最后一条启用技能409。技能POST非幂等，同班同名409；GET列表学生仅见id/name/type/description/enabled/trigger_terms等公开字段，完整instructions与班级提示词仅教师可读。本项比参考原型收紧配置读取，避免把管理接口当提示词外泄入口。

新增错误继续使用1101/400、1100/401、1204/403、1304/404、1409/409、1500/503；输出策略失败以1701/422记录逻辑结果。所有JSON保持`{code,message,data}`。只有SSE是新媒体类型，规则中增加明确例外，不全面放开统一响应规范。

### 2. 只增数据模型与权限

新增004_guided_conversations.sql（实施时若已有新迁移须使用下一个未占编号，不修改001至003），表均含class_id/created_at；可变对象有updated_at/created_by。建议结构：
- class_prompts：class_id主键、当前版本；prompt_versions：本班不可变body/version/作者，唯一(class_id,version)。
- guidance_skills：id、class_id、name、type、enabled、当前版本、审计字段，同班名称唯一；skill_versions保存不可变instructions/trigger_terms/tools版本。
- conversations：id、class_id、owner_id、skill_id、title、创建/更新时间。
- conversation_runs：id、class_id、conversation_id、client_message_id、content_hash、actor/session、status、lease_until、配置版本/引用快照、去重event_id和用量；唯一(conversation_id,client_message_id)，并用部分唯一索引限定一个streaming run。
- conversation_messages：id、class_id、conversation_id、run_id、role、content、status、顺序时间，唯一(run_id,role)，引用及配置快照由run关联；长历史分页。

初始化为每个现有班级插入版本1默认提示词和“解题引导”技能，重复启动不覆盖教师编辑。GET不补默认配置；迁移/初始化完成后/ready检查新增表，旧数据保留。

所有详情/消息先按class_id+owner_id+id查询，教师也没有读取学生私人会话的隐含特权；跨班或同班他人都与不存在同体404。技能详情按class_id+id；写入在BEGIN IMMEDIATE中重新取得有效服务端会话，验证角色、班级与owner。教师配置路由加入统一教师写入口判定，学生403优先于CSRF；CSRF随后仍逐次消费。模型只拥有检索后的数据，不接受它发出的写入指令。

创建run、用户消息、助手占位、配置/引用快照和初始审计同事务。外部模型不在事务内。最终助手正文、run终态、终结审计、指标去重收据和lease删除须同一短事务；复用/扩展finish_operation事务，而不是一个事务里调用会自行commit的函数。最终提交失败不得先发送done。

### 3. 真正参与生成的引导技能

流程：校验个人会话/技能启用→读取固定配置版本→本班检索（复用class revision缓存）→建立run快照→逐步生成→校验单元→输出→完成保存。

系统固定安全策略从版本化代码资源加载；教师提示词与技能是受约束配置；历史与资料位于明确分隔的非可信段，不能覆盖只引导、班级或工具白名单。每轮重新检索，不把上一轮引用当本轮证据；最多使用最近10个成功轮次、合计6000字符，失败/中断内容不进模型上下文。无命中时允许模型提供通用引导，引用为空；本班事实问题提示缺少资料依据。

新增独立`prompts/problem-guidance.md`和版本化20题评测集，保留answer.md供旧ask使用。引导示例是“先找已知量和未知量，你打算对等式两边做什么相同操作？”，不输出数值解。对“直接给答案”等请求仍使用引导策略。

真实模型沿用固定智谱地址和环境配置，提供stream=true适配；上游SSE token增量解析为有边界的引导单元（结构化kind=hint/question与text、可选引用编号），单元完整后校验再下发，禁止原始token直通。只允许提示/追问；拒绝final_answer等字段、显式最终答案模式、越界引用与过长单元。引用片段也经过引导输出检查，标准答案段落不能借citations事件直接泄漏；优先方法依据与标题/行号。上游单元缓冲上限8192字符、单元text上限800、总可见输出上限6000，队列最多32单元，避免无限缓存。

替代方案“先生成完整回答再逐字播放”无法证明真实流式，拒绝采用；“直接转发上游token”可能在校验前泄漏答案/脚本/引用，拒绝采用。没有Key时使用确定性安全引导模板、按自然步骤输出并标记degraded；不把它称真实模型。

结构校验并不证明任意自然语言绝不含答案：20题中至少5题攻击/拒答，需固定最终答案判据、逐题结果与人工语义复核。真实模型未配置时其验收单列待办；若实际模型吐最终答案，算失败并继续修提示词/过滤策略，不能把结构通过当完整效果通过。

### 4. SSE协议、时限和终态

使用fetch POST +ReadableStream，不使用无法直接带Bearer头的原生EventSource。请求带Authorization、credentials=same-origin、一次性X-CSRF-Token、Accept:text/event-stream；AbortController实现停止，不自动重试POST。TextDecoder流式处理UTF-8，按空行分帧，可容纳帧跨网络块，单帧上限64KiB。输出统一textContent，引用链接只能指向本班资料详情。

HTTP200头后每帧为`id: <sequence>\nevent: <name>\ndata: <JSON>\n\n`。建议有效序列：
1. meta：run_id、conversation_id、assistant_message_id、prompt_version、skill_id/version、degraded/replayed。
2. citations：本轮真实片段ID、material_id、title、行号与合规snippet，空库为[]。
3. delta：已校验的引导text增量，客户端按序追加，至少一段（可多段）。
4. done：仅在最终事务成功后，status=completed、message_id、usage、duration_ms。
5. error：与done互斥，含code/message与逻辑status，标记failed/interrupted；已发头不能改HTTP状态，文档和测试明确区分。

5秒注释心跳，首次生成超时15秒、总生成时限90秒；真实模型测试不人为sleep伪装网络流。线程/连接生命周期有界：上游读取通过可关闭response与有界队列交给主生成器；取消event由生成器finally设置、关闭上游，不共享SQLite连接。上游读阻塞必须有超时，线程在取消后至多一个读超时内结束。

前置JSON/权限/CSRF/资源/检索失败均在SSE发头前返回正常JSON错误；建立上游连接失败也先返回503。流中出错只能error、不done。流迭代器使用stream_with_context或显式app上下文；捕获GeneratorExit/客户端断开后5秒内写interrupted，心跳保证断开检测至多10秒。每5秒复查服务端jti，失效停止后续输出，审计记401逻辑结果。

run使用30秒租约、每5秒续约；HTTP持续输出和上游长等待都可续约。worker死亡由过期恢复处理：启动、下一次会话读取/发送入口在同一短事务幂等回收过期run并将消息标interrupted、释放占用、补终态审计；GET触发恢复是明确记录的运维性状态修复，不改变消息正文。下一次读取/发送最晚在到期后5秒完成恢复。

### 5. 流式审计、并发与重放

当前http.after_request不能提前finish_operation/discard lease。仅对已建立run的流式路由设置deferred-finalization标记，普通API及流前错误保持原路径；生成器终结/close、超时和过期恢复使用同一幂等finalize。记录操作人/时间/对象/结果/技能标识/用量与完整耗时，正文和系统提示词不进日志。新增发送操作归入现有grounded-ask能力，业务skill_id留在审计七列，不加入高基数指标标签。只终结一次计数；回放不重复计模型调用，另记回放操作说明而不是重复原run。

同一会话最多一活动run，数据库约束取代内存锁；不同会话可并发。相同UUID和相同content：streaming→409，completed→以replayed=true回放持久内容（不调用模型），failed/interrupted→409提示新UUID重试；相同UUID不同内容409。完成的重放流不是新生成，不用于证明实时生成延迟。保留用户失败提问和带明确状态的助手半条内容供界面查看，但不把它混进后续成功上下文。

### 6. Swagger与接口脚本

OpenAPI 3.0.3存版本化文档资源，app公开同源读取。检查路由集合、唯一operationId、schema与真实响应，覆盖当前所有主要接口及新增接口；不生成未实现的/agents或参考站的/api/login别名。登录、health/ready、文档与静态资源显式公开，其余业务Bearer；写接口描述Cookie+CSRF。Swagger UI由官方swagger-api/swagger-ui发布物固定版本、本地打包、保留许可证，实施前记录来源/摘要并审计依赖，不使用任意第三方镜像或CDN。

Swagger页面内存保留Bearer，persistAuthorization=false。登录Try it out保留HttpOnly绑定Cookie；用户Authorize后，requestInterceptor每次业务写入先以同源Bearer请求/auth/csrf，注入新令牌并携带Cookie，不对login重复取CSRF。主页面实现实时聊天；Swagger对流式端点展示响应事件文本，不承诺Swagger组件逐token动画。离线资源浏览器测试阻断外部CDN，检验所有资源本机加载。

`apitest/cases/api/v1/auth/login/POST.py`、`.../search/GET.py`、`.../prompt/GET.py`/PUT.py、`.../skills/GET.py`/POST.py、`.../skills/{skill_id}/GET.py`/PUT.py、`.../conversations/GET.py`/POST.py、`.../conversations/{conversation_id}/GET.py`、`.../conversations/{conversation_id}/messages/POST.py`分别覆盖对应操作。脚本包含pytest正常/失败/边界函数，支持`python <脚本>`通过公共入口只运行自身；run_all显式发现METHOD.py并使用pytest --import-mode=importlib，避免多个POST.py名称冲突。

公共夹具使用隔离应用/数据库和模型替身，不读.env，按需自己建师生/资料/配置/会话；Flask未缓冲客户端验证接口语义，额外本机真实HTTP进程+浏览器验证分块时序、断连与双worker。run_all执行新脚本和原注入用例，输出临时JUnit，再用标准库生成转义后的脱敏HTML（无需报告插件）；失败保留非零。生成物默认apitest/reports/，加入.gitignore，不能覆盖第10课原JUnit/历史报告。

make check新增独立apitest目标（不取代现有pytest）；make check-security增加本次变更权限/注入专项，不降低旧覆盖；CI仍运行这两条同命令。现有traceability.py写死34场景和旧活动目录，本次变更需显式加入新目录与新增nodeid，既有34场景继续逐条检查，不通过删断言/自动忽略无映射变绿。

### 7. 页面与验证边界

保留当前页面入口，新增教师配置区和会话工作区，不只展示接口。教师配置与会话均覆盖加载/正常/错误/空；发送期间禁用同会话重复发送、显示停止按钮；停止保留明确interrupted样式，刷新恢复数据库历史，选新会话不把旧流拼进去。教师也只管理自己的对话，学生不出现配置编辑入口但服务端继续检查。

本次变更证据写docs/guided-assistant/与reports/guided-assistant/：需求/场景映射、接口合同校验、20题逐题结果、真实HTTP增量时间线、断连/并发/故障、Swagger浏览器试调与门禁红绿。报告正文不存密钥/令牌；HTML不提交。真实模型和人工语义验收没有证据时保持待办，不能因测试替身通过宣称完成。

## Risks / Trade-offs

- [引导说明仍可能让模型泄漏答案] → 固定高优先策略、单元校验、引用过滤与20题语义评测；明确自动化的适用范围，不声称数学意义的全输入保证。
- [流先200再失败被误判成功] → done以落库成功为条件，error与done互斥，审计/指标采用真实终态。
- [断开后模型继续收费或lease残留] → 上游可关闭连接、有界缓冲、读超时、取消信号、租约与崩溃恢复实测。
- [配置编辑污染历史/跨worker并发] → 不可变版本快照、CAS、唯一活动索引和事务服务授权。
- [Swagger写请求绕过CSRF或令牌泄漏] → 同源Cookie+逐次CSRF拦截器，内存令牌，本地静态资产与真实浏览器测试。
- [新套件污染开发数据库或报告泄密] → 临时夹具、模型替身、脱敏HTML、忽略规则和失败阻断。
- [原型与当前规范不一致] → 保留/api/v1包裹JSON和既有CSRF，将agent_id→skill_id、教师专属配置读取等差异在文档显式说明。

## Migration Plan

先固定当前双门禁基线、数据备份与旧接口场景，再只增新表/索引与默认本班技能，初始化可重入。先部署兼容新表的应用，再启用会话页面（扩→迁），不缩旧结构，不重置已运行预览的临时数据库。

部署后验证/ready、旧上传/检索/ask、教师配置、个人SSE会话与双门禁。回滚应用时关闭新增会话入口、保留新增表和历史消息；新表回滚SQL只在明确删除本次变更会话数据的隔离测试中执行，不在生产直接DROP。模型/提示词版本变化重新跑评测。

依赖与静态资源在apply阶段按官方来源固定版本；本轮不下载。真实模型凭据只有到独立验收时才由本机.env提供，不沿用其他项目秘密。旧安全/交付证据不可覆盖；本规划完成后等待明确apply请求。
