# Observed -0005 派生阻断的有界离线恢复（2026-11-19）

状态：已实现离线恢复工具和测试；尚未在生产数据上执行恢复。目标是在主采集自然结束为干净 waiting 后，解除精确历史 Observed 交接阻断，使后续正常定时 tick 继续等待首屏全量完成。不修改冻结的采集脚本，不发官网请求，不改账本/冷却/采集数据，不处理其他失败。

## 证据与 Source of Truth

唯一可处理的 Observed 原字节 SHA 是 `8c4c699fa047a37e8894d562b478925ccc5706e068e1c7d69dfb70e3612afdf7`，时间 `2026-11-19T08:44:50.359789+00:00`、原因 `RuntimeError: first-page handoff failed or disagrees`。上游 -0005 失败原件、其已审恢复凭证、旧 Stage blocked 原件都必须验证；不能复用更早的 race 凭证。当前主 Stage 必须是 first-page-controller/waiting，enable、当前实现哈希、不可变 checkpoint 链、树和种子均重新调用已有只读 verifier 验证。所有路径先 resolve 成绝对路径。

## 接口与读写流

新增 `scripts/attest-mca-observed-0005-recovery.py`，默认只做瞬时只读检查；只有显式 `--apply` 才尝试迁移。默认检查不创建锁文件，因此结果明确为“读取时满足条件，写入前仍须持锁复审”。应用按 Observed 单例锁 → Stage 单例锁 → Controller 锁 → 站点锁的顺序非阻塞取得四把既有锁。锁冲突立即拒绝，不删除锁，不停止采集。

持锁后再验证：Observed 精确原件及 schema、上游有效 clean waiting、已审 -0005 失败链、无任何 Observed 下游目录或子批次日志、无 stop 文件、小时账本和冷却通过既有只读检查。生成不可覆盖的原字节备份和新一次性凭证，凭证绑定旧状态、上游失败/恢复、enable、checkpoint、树/种子、账本/冷却原件 SHA 及恢复工具 SHA。复审未漂移后，原子替换 Observed 为 waiting/first-pages，附凭证路径/SHA。迁移只改变本地 Observed 状态，不启动子进程或网络请求。

## 失败与回滚

任意字节/来源漂移、running/blocked 上游、出现下游痕迹、现存凭证、锁冲突、文件落盘失败都拒绝；不自动重试。备份和凭证使用 O_EXCL、fsync。原子替换前失败可能留下准备凭证，凭证存在本身不能证明恢复成功；必须核对目标状态及凭证引用。此时停止并人工审计，禁止覆盖或重放。原 Observed 原件始终留在 task-backups；不得为“回滚”覆盖任何后续真实运行状态。

## 验证与范围

严格先 RED 后 GREEN，在临时目录测试只读无写、精确应用、证据篡改、非目标失败、running/blocked、下游目录/日志、四把锁冲突、旧凭证重放与零网络/零子进程。真实上游来源 verifier 是既有审计 Adapter，测试可隔离其历史证据校验，但 checkpoint、字节哈希、状态读写和 OS 文件锁使用真实核心逻辑。

生产使用前由主 Agent 在自然 clean waiting 边界复核；当前正在执行的批次不得为本工具中断。恢复只解除历史派生阻断，不等于首屏、分页、详情或全国覆盖完成。正式详情提升审计基线是另一任务，不在此工具内实现。

## 已执行的离线验证

- 新增 `scripts/attest-mca-observed-0005-recovery.py` 与 `tests/test_mca_observed_0005_recovery.py`。先运行新增测试为缺少工具失败（RED），随后实现工具；新增 10 项测试通过。
- 连同原有 Observed、-0005 凭证、checkpoint 和交替 Stage 测试，定向回归共 65 项通过（82.732 秒）；脚本 py_compile 与 `git diff --check` 退出 0。
- 在真实项目只运行了默认只读检查，因主 Stage 当时处于 running/incremental-detail-controller 而拒绝：`upstream Stage is not a clean waiting boundary`，请求数为 0，符合边界。没有执行 `--apply`。
- 正式应用须等当前交替周期完成且 Stage 为 clean waiting，由主 Agent 再次复核任务进程和状态。
