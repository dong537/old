# 管理账号最后所有者与并发权限独立审查

- 日期：2026-12-11
- 审查角色：`query_changes_review`，独立只读源码审查。
- 范围：正式 `users` collection 的 create/update、最后 owner 降权、等待锁期间的过期 actor、批量修改绕过；未修改源码，未连接或写入数据库，未启动服务或浏览器。
- 结论：当前源码未发现上述范围内的阻塞问题。真实数据库测试由后端 Agent 执行、主 Agent 独立复跑；执行结果与本次源码审查分开记录。

## 关键保证与源码依据

1. `cms/src/collections/Users.ts:17` 在 create/update 的 `beforeOperation` 取得当前 PostgreSQL 事务对象；事务缺失时返回 503，避免在无事务状态继续修改账号。随后在同一事务执行 `pg_advisory_xact_lock(1868849523, 1)`，串行化账号写入。
2. 锁放在 actor 和目标文档读取之前。锁获得后，`Users.ts:26` 使用同一 `req` 调用 `payload.findByID`，再覆盖 `req.user`；后续 access、角色写入检查及 `beforeChange` 因而使用数据库中的当前角色。仅靠请求开始时的 JWT 验证不能替代这一重读，因为并发请求在等待锁期间可能已被降权。
3. `Users.ts:45` 使用同一 `req` 统计 owner；不足两人时拒绝降权。统计和随后写入都处于持有事务锁的同一事务，直到成功提交或异常回滚后释放锁。
4. `Users.ts:7` 在 CollectionConfig 顶层设置 `disableBulkEdit: true`；`Users.ts:31` 另在 hook 拒绝无 id 的 update，覆盖 trusted Local API 的 `overrideAccess: true` 路径。普通 API 由 Payload 返回 403，override 路径由 hook 返回 400。
5. 删除账号的公开访问为 false；当前结论不涵盖绕过 collection 的 raw SQL、外部数据库操作或 trusted Local API 的 override delete。

## 固定依赖实现核查

本次核对的是安装版本 Payload / `@payloadcms/db-postgres` 3.96.0 的真实依赖源码，并非仅依据文档猜测：

- `payload/dist/collections/operations/create.js:30` 与 `updateByID.js:24` 均先初始化写事务，再执行 `beforeOperation`，之后才执行 access 和目标读取；成功提交、异常回滚也在同一操作中完成。
- `payload/dist/collections/operations/findByID.js:150` 直接调用数据库 adapter。Postgres 的 findOne → findMany 和 count/updateOne 均透传 `req`。
- `@payloadcms/drizzle/dist/utilities/getTransaction.js:17` 通过 `req.transactionID` 取得相同 session DB，因此 actor 重读、owner 计数与更新没有退回独立连接。
- `cms/src/payload.config.ts` 未覆盖 transactionOptions；当前保证依赖 PostgreSQL 默认 READ COMMITTED 隔离级别，使等待锁后的新语句能读到先前事务提交的角色及数量。将来若改事务隔离或 adapter，需重跑并发测试并复核这一边界。

## 审查中发现并修复的 bulk 边界

只给单文档 `beforeChange` 加锁或计数不足以保护批量更新。安装版本的 bulk update 默认通过 `Promise.all` 执行多个文档 hook，同一事务的 advisory lock 可重入；多个 owner 降权可能同时看到旧 owner 数量。因此审查建议同时禁用批量账号编辑并在操作 hook 中拒绝 bulk，后端已落实。已核实 `disableBulkEdit` 位于安装版类型和运行时实际读取的集合顶层。

## 行为测试核对与执行归属

已只读核对 `cms/tests/users.integration.ts`：测试显式要求本机 test 数据库，创建随机独立数据库，复用正式 collection 与 migration；测试后只删除该随机库。测试没有用内存数据库替代真实逻辑，75ms hook 延迟仅扩大真实 count/write 竞争窗口。

目前测试内容包括：

- 两名 owner 时，普通与 override Local API 的批量修改均拒绝，人数保持两名。
- 两个独立请求并发互相降权，只允许一次成功，数据库最终保留一名 owner。
- 已被降权账号携带旧 user 对象时，创建账号及提升角色均返回 403。
- 最后一名 owner 的单条降权返回 400，批量修改仍拒绝，人数保持一名。

后端 Agent 完成最终真实 PostgreSQL 回归后，主 Agent 在新增顶层 bulk 配置及两名 owner bulk 用例的最终源码上独立复跑 `tests/users.integration.ts`：5/5通过、0 skip、退出0。测试使用随机隔离库并应用正式迁移，覆盖本节所列并发、过期角色、最后 owner 和两名 owner 时的 bulk 拒绝。实际命令与结果另见 [运行时报告](2026-12-11-cms-runtime-report.md#实际命令与结果)。本审查 Agent 未运行这些测试，不将其列为亲自执行证据。

## 限制

- 没有另测两个 owner 各自降权的独立并发用例；当前互相降权测试同时触及锁与 stale actor。串行锁和锁内 count 的源码可支持各自降权场景，但不声称已实际测试。
- 未验证跨进程或多实例压测、生产数据库、数据库隔离级别变更、raw SQL 或运维操作。
- 本审查不扩展为整个 CMS 的权限、附件或发布流程验收；相关功能由对应 owner 验证。
