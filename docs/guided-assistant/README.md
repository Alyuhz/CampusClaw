# 可配置解题助手与流式会话

本班教师维护提示词和解题技能，学生在个人会话里选择技能、提问、逐步阅读引导与引用。每轮重新检索本班知识库。已有资料上传、检索和单次问答仍可独立操作。页面提供桌面和窄屏布局。

| 课堂要求 | 操作与判据 |
| --- | --- |
| 教师提示词和技能 | 教师登录，在「本班解题配置」读写提示词并创建或编辑一条启用技能。保存后显示新版本。学生只有启用技能的选择入口。 |
| 本班资料和流式消息 | 教师上传包含解题方法的 Markdown 或 TXT。学生新建会话，问含资料关键词的问题，看到逐段提示与资料标题、行号。继续追问，在刷新和重新登录后打开同一会话查看历史。 |
| 停止与失败 | 输出中点「停止」。刷新后检查实际持久状态。仅 done 表示回答已完成落库。 |
| 隔离与认证 | 匿名访问受保护 API 返回 401，学生写教师配置返回 403，其他用户的会话与不存在的会话返回同体 404。 |
| Swagger | 打开 `/swagger/`，在登录接口执行 Try it out。复制响应的 token，在 Authorize 粘贴，页面为写入自动获取一次性 CSRF。使用同一个浏览器页保留绑定 Cookie。会话接口展示事件响应，实时互动在首页。 |
| 接口套件 | 执行 `python apitest/run_all.py`。退出 0 为通过。默认报告为 `apitest/reports/index.html`，本地生成、Git 忽略。也可直接运行单个 URL 下的 `GET.py`、`POST.py` 或 `PUT.py`。 |

## 模型与验收

解题会话使用现有智谱配置。无模型密钥时用本地引导模板并显示提示。有模型时逐步读取上游响应，验证每段引导及引用后再发送。评测文件为 `evals/problem-guidance-v1.json`。替身与本地引导模式已有[逐题结果](../evals/problem-guidance-v1.md)，真实模型仍需提供本机凭据并逐题评估提示质量、最终答案和引用。真实组员的独立复核也记录在 OpenSpec 任务清单中。

参考原型的 `agent_id` 对应本项目直接选取的 `skill_id`。API 使用已有的 `/api/v1/`、统一 JSON 响应与一次性 CSRF。提示词和完整技能配置由本班教师读取。

## 开发验证

```sh
make check
make check-security
.venv/bin/python apitest/run_all.py
openspec validate 2026-12-01-guided-streaming-assistant --strict
```

新增机验输出见 [验证记录](../../reports/guided-assistant/)。Swagger UI 来自官方的固定发布包，可查 [版本与摘要](../../campusclaw/static/swagger/origin.json)。运行时资源由同一应用提供。
