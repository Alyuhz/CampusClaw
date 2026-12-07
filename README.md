
# CampusClaw

> 面向班级教学场景的智能知识库与学习助手

CampusClaw 是一个基于 Flask 和 RAG（检索增强生成）技术开发的 Web 应用，面向教师与学生提供课程资料管理、班级知识检索和智能问答服务。

系统以班级课程资料为知识来源，结合全文检索与大语言模型生成回答，并提供引用来源，帮助学生快速查找和理解课程知识，同时支持班级级别的数据隔离与权限管理。

## 当前完成状态

仓库已从“只有项目说明”补齐为可运行骨架：

- 登录、退出与令牌吊销；
- 教师上传 Markdown/TXT、自动切片与本班范围 FTS5 索引；
- 本班资料列表、详情和关键词检索；
- 带真实切片的问答；无依据时拒绝生成引用；
- 可选智谱 GLM 调用，未配置 Key 时使用确定性抽取式回答并标记降级；
- 免认证 `/health`、统一错误结构、请求标识与单行 JSON 日志；
- Pytest 接口/单元测试、Ruff、布局检查、密钥扫描和变更规约校验；
- Dockerfile、Compose、健康检查、CI 与 Git 提交前钩子。

2026-11-11 已完成本地容器构建、健康与非 root/镜像层检查；真实 GLM 调用仍需测试凭证。

## 一、核心功能

### 1. 用户与班级管理

- 支持教师、学生两类用户登录
- 根据用户身份和所属班级控制访问权限
- 不同班级的资料、检索结果和问答依据相互隔离

### 2. 课程资料管理

- 支持教师上传和查看课程资料
- 支持 Markdown、TXT 等文本格式
- 自动提取文本、切分知识片段并建立检索索引

### 3. 班级知识检索

- 基于 SQLite FTS5 实现全文检索
- 支持关键词查询课程资料
- 返回相关原文片段、资料来源及行号
- 检索结果按相关度排序

### 4. 智能知识问答

- 基于 RAG 技术实现课程知识问答
- 使用课程资料作为大语言模型的参考内容
- 回答附带引用来源，便于核验
- 当知识库缺少相关内容时给出提示，减少无依据的回答

## 二、技术栈

| 模块 | 技术 |
|------|------|
| 后端 | Python、Flask |
| 前端 | HTML、CSS、JavaScript |
| 数据库 | SQLite |
| 全文检索 | SQLite FTS5 |
| 智能问答 | RAG、智谱 GLM API |
| 身份认证 | JWT、Bearer Token |
| 自动化测试 | Pytest |
| 部署 | Docker Compose |

## 三、本地运行

### 1. 准备配置

```bash
cp .env.example .env
```

编辑 `.env`，至少填写：

- `FLASK_SECRET_KEY`、`JWT_SECRET_KEY`：两段不同的随机长字符串；
- `SEED_TEACHER_PASSWORD`、`SEED_STUDENT_PASSWORD`：本地演示账号口令；
- `DATABASE_PATH=instance/campusclaw.sqlite3`；
- `GLM_API_KEY`：可留空，应用将使用抽取式回答。

缺少必需配置时应用会直接启动失败，不会使用默认密钥。

### 2. 安装依赖

```bash
make setup
```

`make setup` 使用 `uv` 创建 `.venv`、安装开发依赖并尝试启用仓库钩子。也可在支持
`ensurepip` 的环境中自行执行：

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.lock
```

### 3. 启动

```bash
make run
```

访问 <http://127.0.0.1:5000/>，健康检查为 <http://127.0.0.1:5000/health>。

开发演示账号：

- `teacher-a`、`student-a`：属于 `class-a`；
- `teacher-b`、`student-b`：属于 `class-b`；
- 口令分别取自 `SEED_TEACHER_PASSWORD` 与 `SEED_STUDENT_PASSWORD`。

### 4. 容器启动

安装 Docker 后执行：

```bash
docker compose up --build -d
curl --fail http://127.0.0.1:5000/health
```

若修改了 `WEB_PORT`，请同步替换访问端口。

## 四、系统工作流程

1. 教师登录系统并上传课程资料。
2. 系统提取资料正文，切分知识片段并建立全文检索索引。
3. 学生登录后输入课程相关问题。
4. 系统根据用户所属班级检索相关知识片段。
5. 配置模型 Key 时由大语言模型结合检索结果生成回答；否则使用确定性抽取式回答。
6. 系统返回回答及引用来源，供学生查看和核验。

## 五、后续扩展计划

### 1. 多格式资料处理

- 增加 PDF、Word 文档的文本提取与索引
- 支持课程主题、章节等分类信息
- 支持资料预览、更新及索引同步重建

### 2. 检索与问答体验优化

- 支持按资料名称、章节和上传时间组合筛选
- 支持查看引用片段上下文及原文定位
- 增加答案反馈功能

### 3. 学习辅助功能

- 根据课程资料生成知识点摘要和复习提纲
- 自动生成自测题
- 支持收藏重点资料和问答结果
- 记录自测结果与错题

### 4. 教学统计与管理

- 统计热门检索词和常见问题
- 分析课程资料访问情况
- 通过图表展示班级知识点关注度
- 仅展示班级范围内的汇总数据

以上功能将根据项目开发进度逐步实现。

## 六、测试与部署

一条命令执行全部门禁：

```bash
make check
```

门禁依次检查 Ruff 格式与静态规则、Python 编译、Pytest、SQL 分层、密钥扫描与归档变更
规约。任一子项非零退出即失败。

接口测试覆盖登录、退出、角色限制、跨班访问、伪造班级参数、检索隔离、带出处回答、
无依据拒绝和上传格式；跨班与不存在资料的 404 响应体逐字节比较。

部署使用多阶段 Dockerfile 与 Compose，并提供 `/health` 健康检查。发布前必须记录版本、
验证结论与回滚步骤；具体规则见 `.cursor/rules/ops.mdc` 和 `docs/operations.md`。

## 七、接口与工程资产

主要 API：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 健康检查，无需认证 |
| POST | `/api/v1/auth/login` | 登录并获取 Bearer token |
| POST | `/api/v1/auth/logout` | 吊销当前会话 |
| GET | `/api/v1/me` | 当前用户与班级 |
| GET | `/api/v1/materials` | 本班资料列表 |
| POST | `/api/v1/materials` | 教师上传本班资料 |
| GET | `/api/v1/materials/{id}` | 本班资料详情与切片 |
| GET | `/api/v1/search?q=` | 本班资料检索 |
| POST | `/api/v1/ask` | 带真实出处回答 |

工程资产：

- `AGENTS.md`：常驻工程约束与完成定义；
- `.cursor/rules/`：产品、后端、安全、测试、运维、AI、数据与评审规范；
- `openspec/changes/archive/`：已归档的四份变更规约与场景；
- `skills/`：按场景执行的 Codex 技能；
- `docs/`：API、数据字典、运行维护与验证记录；
- `tests/`：自动化回归用例；
- `Makefile`、`Dockerfile`、`compose.yaml`：本地与容器入口。

## 八、项目说明

本项目为课程小组实践项目，基于已有班级知识库原型进行功能完善与扩展。

项目重点在于将课程资料管理、全文检索和大语言模型问答相结合，实现具有来源追溯能力和班级数据隔离机制的智能学习辅助系统。

当前未选择开源许可证；对外发布或复用前需由项目组明确许可方式。


## 第 9 课安全验证

[交付索引与前后对照](docs/changes/2026-11-11-lesson09-security-red-to-green.md) 汇总实现、回归与外部待办。

.env.example 只列键名空值；本地至少填写 APP_VERSION、DATABASE_PATH、FLASK_SECRET_KEY、JWT_SECRET_KEY（至少32字节）和两类种子口令。HTTP 开发另填 COOKIE_SECURE=false；HTTPS 生产默认 true。可选模型及数值配置空值使用已声明默认值。

依赖安装后，浏览器测试优先使用本机 Google Chrome；其他位置可设 CHROME_EXECUTABLE。没有 Chrome 时执行 `python -m playwright install chromium` 安装 Playwright 官方浏览器。CI 安装 Chromium 及系统依赖。

```bash
make check
make check-security
```

make check 已包含 apitest/cases/ 的 SQL、真实 DOM XSS 与跨站 CSRF 回归。make check-security 对当前工作树/本地可见 Git 历史做秘密格式扫描，并审计运行与开发锁文件；任何未登记漏洞、无效例外或审计不可达非零退出。漏洞例外格式见 reports/security-baseline.md，当前 security-exceptions.json 为空。

认证写请求新增一次性 CSRF 令牌和绑定 Cookie；现有页面已适配，命令行客户端须保留 Cookie 并在每次写前取令牌，详见 docs/api.md。只读教师审计查询限定本班。

具备 Docker 时可重跑镜像验证（临时随机配置与容器会自动清理）：

```bash
docker build -t campusclaw:lesson09-security .
.venv/bin/python scripts/verify_image.py
```

第九课验证时工作区尚未提交；现已提交并推送到开发分支codex/lesson09-security，见[提交索引](reports/submission-commits.md)；真实模型实验与另一组员独立复核仍需外部条件，缺失的异步/评分/技能/向量功能未被计为课程通过。

## 第十课交付与验证

本次变更采用 SQLite/FTS5 与同步上传、检索、问答方案。原课堂异步四步与批改技能的差异见 [盘点](reports/commands.md)；完整结论与证据从 [report.md](report.md) 打开。

前置条件：Docker Engine 与 Compose v2（支持 environment secrets），本机 Python 3.12 用于门禁及验证脚本，官方依赖见锁文件。浏览器测试使用本机 Chrome 或 Playwright 官方 Chromium。首次运行先按上文复制并填写 `.env`，其中 `DATABASE_PATH=instance/campusclaw.sqlite3`、本地 HTTP 的 `COOKIE_SECURE=false`；容器卷对应此数据库位置。随后一条命令构建并启动：

```bash
docker compose up --build -d --wait
```

`/health` 保留原健康合同，`/ready` 检查数据库必要表及迁移，故障返回503，容器据此接流量。应用以非root、双worker运行；最终镜像保留业务字节码与资源，不含业务 `.py`，第三方运行库可能含Python源码。配置、凭证和数据库不进镜像。数据在命名卷中，普通 `docker compose down` 保留，`down -v` 会删除。

检索缓存默认关闭，填写 `SEARCH_CACHE_ENABLED=true` 启用256项/30秒缓存；键含班级与数据库版本，教师上传与版本递增同事务，其他worker下一请求读取新版本。

可选观测：在 `.env` 配置 `TELEMETRY_ENABLED=true`、至少32字节的独立 `METRICS_TOKEN`、非空 `GRAFANA_ADMIN_PASSWORD`。执行：

```bash
docker compose --env-file .env --profile telemetry up --build -d --wait
```

Grafana `http://127.0.0.1:3000`，账号admin、口令取自配置；Prometheus为9090，Alertmanager为9093。全部默认绑定回环地址，端口冲突可设置 `WEB_PORT`、`GRAFANA_PORT`、`PROMETHEUS_PORT`、`ALERTMANAGER_PORT`。三个capability分别为materials-upload、knowledge-search、grounded-ask。面板三组为调用量、计数计算的错误率、P95与执行中请求。执行中请求lease不代表任务队列。告警接收器为本地实验渠道，外部通知需另行配置。

```bash
make check
make check-security
make image
.venv/bin/python -m scripts.verify_delivery --alerts
.venv/bin/python -m scripts.verify_workers
.venv/bin/python -m scripts.verify_lease_crash
.venv/bin/python -m scripts.verify_mobile
.venv/bin/python -m scripts.bench
.venv/bin/python -m scripts.analyze_bench
```

双门禁任一非零均失败。安全门禁会访问官方漏洞数据库，网络不可达也失败。容器验证脚本使用干净临时目录、随机配置与独立卷，完成后只清理自己的资源；移动脚本需本机Chrome。压测固定种子0，两班各200资料×20片段，2 worker×4线程，并发1/4/8/16/32，预热5秒、测量20秒、3次重复、缓存关/开共90组合，约40分钟，使用合成数据和本地模型替身；详细参数见 `python -m scripts.bench --help`。压测结果归档后请先备份再重跑，脚本会更新本次变更结果文件。

`make image` 对未提交源码生成工作区摘要标签与 `reports/lesson10/build.json`，不能将脏工作区标成已有提交。CI依次运行同样的双门禁与构建，产物含来源元数据及镜像tar；实际远端运行编号、主干保护和真实提交对应关系仍待维护者执行。

手机同源访问需部署可信HTTPS并配置窄范围网络入口；本地移动视口自动化不是实机证据。当前不开放跨域，不应通过宽泛CORS或关闭CSRF实现手机访问。

## 解题助手

教师登录后可管理本班提示词和解题技能。学生选择技能新建私人会话，逐段收到来自本班教材的解题提示和引用。单次问答仍在原入口。未配置模型密钥时显示本地引导模式。

打开应用的 `/swagger/` 试调接口，查看 `/openapi.json` 获取合同。使用项目虚拟环境执行 `.venv/bin/python apitest/run_all.py` 生成本机 HTML 报告。操作与验收详见 [使用说明](docs/guided-assistant/README.md)。

### 解题助手的 MCP 工具服务

在本机 `.env` 将 `MCP_AUTH_TOKEN` 设为团队自己生成的随机值。现有
`docker compose up -d --build` 同时启动内部工具服务 `mcp-demo`，应用与工具服务共用
运行时注入的令牌。此服务没有宿主机端口映射。默认允许登记的地址为
`http://mcp-demo:8090`。自定义环境可以通过 `MCP_BASE_URL` 设置唯一允许的服务地址。

用教师账号进入「解题助手 → 教师配置 → 工具服务」，登记 `campus-tools` 后点击「连接」。
看到 `formula_hint` 与 `unit_convert` 后，在解题技能中勾选需要的工具并保存。
无本班资料命中时，解题助手仍可回应问候和提供通用解题引导，引用为空。
启用模型且本班检索命中时，模型可在声明范围内选择工具。工具结果会显示在本轮回复状态中，
教师可刷新调用记录。断开后，已绑定的工具会被拒绝，已有资料仍可以用于引导。

`MCP_MAX_ROUNDS` 默认为 2，可调为 1。 `MCP_MAX_CALLS` 默认为 3，可调为 1 或 2。
工具管理 API 可在 `/swagger/` 查看。独立测试使用本机临时 HTTP 服务和模型替身，
运行 `make check` 或 `python apitest/run_all.py` 可查看脱敏报告。

### 成绩与考情

教师进入「成绩 → 导入成绩」，默认选择账号成绩表。
第一列填写学生登录账号，后续列填写语文、数学、英语等科目的成绩；不需要学号、姓名或手动绑定。
填写考试名称、年份和学期，点击「导入并保存成绩」，显示保存人数和条数后即已持久保存。
支持 UTF-8 CSV 与 Excel .xlsx，Excel读取首个可见工作表，公式单元格不能导入。
仅匹配本班已有学生账号；未知、跨班、教师或重复账号、非法成绩会显示具体行号，整批不入库。
单次上限5 MiB、5000行；同班同学期同名考试不能重复导入。

学生登录后可查自己的历史。教师可切换班级总体和本班学生个人。
选择学期和科目可看单科原始分或全科得分率，图表按考试导入顺序排列。
悬停、用键盘聚焦或点按数据点可看原始成绩及满分。语数英满分 150，其余六科 100。
班级统计只计入已录入成绩，零分正常统计。接口见 /swagger/ 的「成绩」分组。

账号模板可直接下载CSV或Excel，一行一个账号。空白科目按未录入处理，零分照实保存。
旧学号宽表、长表保留兼容入口，需要时手动切换；旧宽表仍沿用预览和确认，不影响已有成绩。

### 学习建议、错题本和针对性练习

学生在「成绩」选择学期和单科或全科，点击「生成学习建议」。
系统计算成绩变化和得分率，按最新得分率、近期变化及固定科目顺序列出最多三门优先科目。
图表与趋势沿用考试导入顺序。一次成绩不会判定上升或下降，未录入成绩不计为零分。
生成的七天计划可展开考试和错题依据，也可点击「带着分析继续问」进入私人会话。
成绩更新后，旧建议保留原快照，并提示可以重新生成。

「错题本」用于保存题目、自己的解答、错因及可选知识点标签。
按科目和「待复习／已掌握」筛选，掌握状态由学生自己更改。
选择一道错题可生成原创练习，提交解答后获取 AI 反馈，点「查看参考解析」才加载解答。
AI 反馈和练习可向老师核对，反馈不会修改成绩。

生成操作会将所选学期的成绩摘要及最多十条同科错题，或者当前错题及解答，
发送到本机配置的智谱服务。不发送账号姓名、学号和凭据。
建议及错题只对本人开放，教师保留原成绩查询权限。
删除错题会同时删除关联练习和反馈，使引用它的建议失效并移除关联会话的建议上下文。
已进入普通聊天的内容作为会话历史保留，需要时可另行删除该会话。

### 工作区界面

桌面通过左侧导航进入解题助手、班级资料、成绩和学生错题本，账号及退出在侧栏底部。
手机点击左上角菜单展开导航，选择页面后自动收起，也可按 Escape 或点击遮罩关闭。
助手中的最近会话直接显示为列表，教师配置仍在助手页内折叠。
学生在成绩筛选下方查看学习建议入口；没有成绩时说明禁用原因。
下拉菜单使用统一选项面板：方向键或 Home/End 移动，Enter 确认，Escape 取消，
Tab 关闭并继续移动焦点；支持按选项首字符定位。文件上传、表单错误及禁用状态保持可辨认。

会话列表右侧的铅笔按钮可修改名称（1–80个字符），Enter保存、Escape取消。
名称仅本人可改，多个窗口同时修改发生冲突时会提示刷新，不覆盖另一窗口的改动。
配置、证据折叠区和下拉菜单使用短时展开动画；系统设置减少动态效果时直接显示。

MCP工具不依赖上传资料：在绑定工具的技能下，普通提问和解题引导均可由模型选择工具。
例如“请实际调用单位换算工具，把100厘米换算成米”。验证时同时查看对话的工具状态与教师调用记录，
不能只凭模型回答了“1米”判定调用成功。班级特定事实仍需本班资料依据。

全科成绩图的纵轴按当前得分率自动缩放，并在图表说明中标注范围；实际零分和满分不会被截掉。
单科图仍从0显示到该科满分，悬停可核对真实分数。

## 验收门禁与证据

配置测试虚拟环境并安装`requirements-dev.lock`后运行：

```sh
make check
make check-security
make check-performance
make check-risk
```

使用其他虚拟环境时，每条命令加`PYTHON=/绝对路径/bin/python`。
`make check`含五个公共模块逐文件80%行覆盖率检查，JSON/XML在`reports/quality/`。
`check-performance`复用bench.py，临时SQLite、2 worker×4线程、并发1/4、预热1秒、测量2秒、重复1次；缓存开关各跑三接口，共12项。
每项P95≤500ms、吞吐≥10请求/秒、错误率0且至少20样本才通过，缺项也失败。
这里的提交接口为资料同步上传（201），不是异步作业接收（202）；不测模型延迟或消费者吞吐。
本地短测不能代表生产容量；原90组合及缓存收益实验仍保留在`reports/bench.md`。
`check-risk`生成三份JUnit和`sql-plans.json`。七类核查问题、手段和判据见`reports/quality/checklist.md`，最终正文见`report.md`。
CI按相同三条门禁后构建镜像；工作流文件更新不等于已远端通过或已开启主干保护。

### SQLite并发读写

应用启动时启用WAL，保持FULL同步，避免资料检索阻塞审计提交。数据库必须在本机文件系统/本地Docker卷，不能放不支持WAL共享内存锁的网络盘。在线备份使用SQLite backup API；运行中不要仅复制主库或删除-wal/-shm。CI修复的同环境对比和先红后绿测试见`reports/ci-performance-fix/README.md`，复跑原`make check-performance`，阈值未放宽。
