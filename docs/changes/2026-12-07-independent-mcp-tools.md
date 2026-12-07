# 无资料 MCP 真实调用验证

日期：2026-12-07。使用本机已配置的 glm-4-flash 和正在运行的自建 mcp-demo 服务，临时独立数据库、合成账号、未上传资料。不是模型替身，不写入用户演示库。

## 前置条件 / 操作 / 可观测结果

- 前置条件：临时环境登记并连接campus-tools，技能绑定unit_convert@campus-tools，知识库为空。
- 操作：学生在该技能会话中提问“请实际调用单位换算工具，把100厘米换算成米，并根据工具结果回答。”
- 当前实际：HTTP 200；知识库引用items为空；正文前收到success工具事件；正文为“100厘米等于1米。”；随后收到done，教师记录接口查到同会话第1轮success记录。
- 判定：通过。成功标准为真实工具事件加持久化记录，不是仅回答数值正确。

## 实际响应摘录

```json
{"event":"citations","items":[]}
{"event":"meta","tools":[{"tool":"unit_convert@campus-tools","status":"success"}]}
{"event":"delta","text":"100厘米等于1米。"}
{"event":"done","status":"completed","duration_ms":3027.23}
```

记录接口实际条目（临时数据库编号）：

```json
{"actor_id":2,"conversation_id":1,"round":1,"run_id":1,"status":"success","tool_ref":"unit_convert@campus-tools","created_at":"2026-12-07T09:58:12+00:00"}
```

## 缺陷和修复

旧实现同时要求guided模式和资料命中；真实模型工具选择还复用了教学JSON提示，因此直接输出教学回答，没有tool_calls。修复为独立工具选择提示，direct/guided均允许已绑定工具，普通回答也保留标准tool消息。班级事实路径及逐次权限、参数校验、预算与结果过滤不放宽。

自动化回归位置：apitest/cases/test_mcp_conversation.py::test_tool_call_without_material_or_guided_mode。真实实测与自动化替身回归分别记录，不混为一谈。

## 演示方式

在已绑定工具的技能会话重新发送上述问题；观察正文前的工具成功状态，再由教师刷新调用记录。旧消息不会补写调用记录。本记录的临时数据库已删除，演示库需要重新发起请求才会产生自己的记录。


## 最终回归与另一工具

- make check通过：180条测试、45条接口测试，退出码0。
- make check-security通过：53条安全测试、36条安全接口测试，密钥扫描通过，依赖审计unhandled=0/exceptions=0。
- strict规约校验及git diff --check通过。
- 两项工具同时绑定时，另用真实模型提问三角形面积公式，formula_hint@campus-tools第1轮success，回复“三角形面积公式是 S = 1/2 * 底 * 高。”，耗时4308.98ms。依旧是临时数据库、零资料，没有替身。
- 5051本地预览已重建，登记、技能、资料和已有会话保留；需要用户重新发送问题产生演示库记录。
