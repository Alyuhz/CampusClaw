# CI性能门禁修复

## 失败事实
GitHub运行47846856482、提交2abc742，功能与安全已通过，只有关闭缓存并发4检索P95=595.04ms超过500ms。原始失败指标来自用户复制的CI日志，见github-failure.json；不能与本机数字混作同环境前后对比。

## 原因与修复
默认SQLite DELETE日志下，检索读事务与审计提交争锁。新增test_reader_snapshot_does_not_block_writer_commit在旧实现稳定报database is locked（reader-writer-red.txt，退出1）。启动时在迁移事务前启用WAL，保留FULL同步与全部鉴权/审计/排序逻辑；不放宽500ms、不删无缓存场景、不关指标。原用例及迁移/备份/回滚等23项复测通过（reader-writer-green.txt，退出0）。这说明读写竞争是一个已复现瓶颈，不宣称CI每毫秒延迟都来自这一处。

## 同环境对比
已有官方Python应用镜像，Linux ARM64，2核CPU限制、4GiB内存，2worker各4线程；同bench.py、两班各200资料×20切片、并发1/4、预热1秒测量2秒重复1次。两个缓存状态的12场景全量执行。源码只读挂载，临时SQLite，不使用演示数据。镜像没有git，source_snapshot由宿主计算后只读传入；不将ARM64本地复现冒充GitHub x86环境。

| 关闭缓存、并发4检索 | 修复前 | 修复后 |
|---|---:|---:|
| 吞吐（请求/秒） | 41.00 | 87.50 |
| P95（ms） | 178.90 | 74.72 |
| 错误率 | 0.00% | 0.00% |

修复前本地Linux未超过门槛，不能声称本机复现了595ms；确定性锁竞争测试先红后绿，Linux同环境对比与真实GitHub红屏分别归档。完整样本见linux-before/与linux-after/。最新本地全量验证另记verification.json，真正远端结果以GitHub Actions运行为准。

## 运维边界
WAL需要同机本地文件系统，禁止使用不支持共享内存锁的网络盘。保持SQLite和发行版补丁更新。在线备份用SQLite backup API，不在服务运行时仅复制主数据库或删除-wal/-shm。自动checkpoint使用默认值，写事务仍串行。

参考：SQLite官方 https://www.sqlite.org/wal.html 。

## 首次并行启动边界
初版WAL切换被原有test_parallel_initial_migration_is_safe拦下（startup-race-red.txt）。补为只对SQLITE_BUSY/LOCKED等待最多5秒后重试，其他存储错误立即抛出，超时仍失败；新增用例覆盖一次锁冲突、真实错误及到期失败。每个应用连接显式设置synchronous=FULL。最终全量结果见verification.json，未删除或放宽原并行初始化断言。

## 最终启动修复版Linux复测
包含5秒有界重试和显式FULL同步的最终版再次执行原12场景，全部通过。关闭缓存并发4检索P95=75.37ms、吞吐=81.50/s、错误率=0.00%，见linux-after-final/与linux-after-final.txt。上文linux-after/保留初版WAL测量，不用它冒充最终源码快照。

文本失败日志仅规范行尾空白以符合仓库检查；原始字节完整保存在对应.raw.txt.gz，SHA256见raw-log-hashes.json，断言与结果未更改。
