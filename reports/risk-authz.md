# 高风险三查：授权

## 手段与检查对象

AI对照认证入口、指标抓取、缓存键与持久层；接口矩阵、缓存跨班/吊销、metrics独立凭据和错误输入反例。

## 判据

班级与角色来自服务端记录；缓存前逐次鉴权；指标不接受学生Bearer代替抓取凭据；日志/标签不暴露个人、班级、问题或秘密；无效凭据应拒绝而非抛500。

## 实际结果

- 第九课身份四矩阵、底层401/403/404与同体404继续保留；缓存 B 空、A 写后可见，吊销会话即401。
- 指标无/错凭据401、学生身份401，固定标签只有capability/status/le，不包含user/class/question。
- AI自审新增非ASCII凭据反例，首次返回500并留 [红证据](lesson10/metrics-header-red.txt)；已改为UTF-8字节恒时比较，返回401；[复绿](lesson10/final-fixes-green.txt)。
- Grafana可选服务缺少密码时实际退出64：[验证](lesson10/grafana-password-guard.json)。

## 判定与边界

隔离路径与非ASCII分支已复测通过。公开/ready仅提供必要就绪状态，真实负责人通知和生产网络暴露不由本地测试代替。

## 2026-12-07 当前工作区复测

- **手段**：脚本`make check-risk PYTHON=<测试虚拟环境>/bin/python`；每组实际nodeid见Makefile的check-risk目标。
- **查了什么**：身份四矩阵、双检索路径班级过滤、教师写权限与底层身份归属、账号成绩读写隔离。
- **判据**：未登录401、角色越权403、跨班不可见；非法写入不落库。
- **实际结果**：本组JUnit见`quality/risk-authz.xml`；可复跑命令和退出码登记在`quality/verification.json`。本轮结果独立于上文历史实验，不表示旧实机/崩溃实验全部重跑。

SQL计划只检查会话列表、个人成绩历史、FTS检索与LIKE回退；FTS虚拟索引和SQLite内部配置表不是业务表全扫，LIKE仍需扫描本班候选，不宣称全库所有查询无扫描。
