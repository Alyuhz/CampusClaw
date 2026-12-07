## ADDED Requirements

### Requirement: Concurrent readers and audit writers
The system SHALL enable WAL during startup before migration transactions and retain FULL synchronous durability. Read snapshots MUST NOT block a separate writer from committing.

#### Scenario: Read snapshot with concurrent commit
- **GIVEN** 一个连接开启读事务并读取teacher-a，另一个连接准备更新该行。
- **WHEN** 第二连接提交，第一连接继续读原快照，随后结束快照再读。
- **THEN** 提交成功，旧快照读旧值，新事务读新值，synchronous=2、journal_mode=wal。

### Requirement: Preserve performance acceptance
The system SHALL retain the existing 12-case benchmark and 500ms P95, 10 requests per second, zero errors and minimum 20 samples limits.

#### Scenario: Uncached concurrent search
- **GIVEN** 固定200资料每班、20切片每资料、2worker各4线程和并发1/4。
- **WHEN** 缓存开关两状态各执行提交、查询和检索。
- **THEN** 全部12项由原检查器判定；失败仍阻断构建，原始输出有来源与环境说明。

#### Scenario: Simultaneous first startup
- **GIVEN** 两个worker首次切换同一个库的日志模式。
- **WHEN** SQLite临时返回BUSY或LOCKED。
- **THEN** 最多等待5秒后重试；其他错误立即失败，超时仍失败，不忽略数据库不可用。
