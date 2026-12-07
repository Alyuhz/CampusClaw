# 高风险三查：并发

## 手段与检查对象

AI对照db/search_cache/telemetry实现；并发脚本、双worker真实HTTP、SQLite备份恢复及缓存两个实例回归。

## 判据

业务数据版本、审计与上传原子；跨worker写后下一请求可见；缓存不越班且结果不可被调用者修改；计数只增加一次，重启不丢；活跃请求续约、异常worker不永远占用inflight。

## 实际结果

- tests/test_delivery.py 已覆盖缓存跨班/另实例写后失效/吊销、LRU/TTL/复制；修复后核心测试通过。
- [真实双worker](lesson10/workers.json)：三能力各增10、重启不变；重复event_id的单元回归不重计。
- [lease崩溃检查](lesson10/lease-crash.json) 记录真实续约/进程退出过期；文件只有实际验证成功后生成。
- 当前压测使用双worker各4线程和独立连接，前后相同配置；并发1/4/8/16/32结果见bench.md，不把执行中请求称为异步队列。

## 判定与边界

上述具体场景以实际输出为准；SQLite写事务仍串行，水平容量不能由本机结果外推。每请求数据连接使用Flask上下文，不跨线程共享连接；观测lease续约用独立上下文。不是分布式数据库或异步消费者压力认证。

## 2026-12-07 当前工作区复测

- **手段**：脚本`make check-risk PYTHON=<测试虚拟环境>/bin/python`；每组实际nodeid见Makefile的check-risk目标。
- **查了什么**：CSRF并发消费、并行初始化、学习生成并发和相同成绩请求并发重试。
- **判据**：并发成绩返回201与200，库中考试1份、成绩2条、回执1份；CSRF只成功一次；生成互斥。
- **实际结果**：本组JUnit见`quality/risk-concurrency.xml`；可复跑命令和退出码登记在`quality/verification.json`。本轮结果独立于上文历史实验，不表示旧实机/崩溃实验全部重跑。

SQL计划只检查会话列表、个人成绩历史、FTS检索与LIKE回退；FTS虚拟索引和SQLite内部配置表不是业务表全扫，LIKE仍需扫描本班候选，不宣称全库所有查询无扫描。

## CI修复补充：读写竞争

手段：新增tests/test_sqlite_concurrency.py固定保持一个读快照，同时让另一连接提交；旧实现锁超时为红，WAL下成功并保持读快照隔离与FULL同步。命令`python -m pytest tests/test_sqlite_concurrency.py`，已接入`make check-risk`。原始红绿及Linux同参数对比见`ci-performance-fix/README.md`。本轮并发组新增读快照及启动锁重试2项；不覆盖之前的4项历史记录。
