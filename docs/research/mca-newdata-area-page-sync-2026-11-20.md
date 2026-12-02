# MCA 地区列表页原件的独立离线镜像

日期：2026-11-20。地区列表页新入口把原件存于 data/private/mca-institutions-2026-11-18/national-area-page-observations-v1/runs/。本同步器仅把**已封存**批次的原始 JSON 字节镜像到 C:/Users/Lenovo/Desktop/search/newdata/mca-private-raw-20261119/area-page-observations/；不发官网请求、不修改采集源和既有 newdata 根目录的 latest.json。

## 来源、接口与数据流

- 权威原件仍是采集目录。同步前调用地区列表入口的只读 check，其 scan_runs 逐批核对来源树、原始响应、计划、状态及收据；只有 finished 或 yielded 且有收据的批次进入镜像。running、blocked、缺收据、额外 JSON 或来源漂移会阻断此轮同步，不能把未完成页当作已验证记录。
- python -B scripts/sync-mca-newdata.py --area-pages 读取已封存批次的 plan.json、status.json、receipt.json 和逐页原始 wrapper，存入独立 sidecar 的 SHA-256 寻址对象；拷贝后重新校验采集侧状态与逐字节源/对象一致，最后原子更新该 sidecar 的 latest.json。相同数据再次同步返回 unchanged=true。
- python -B scripts/sync-mca-newdata.py --verify-area-pages 只读核验快照哈希、对象路径与类别、源文件和镜像字节。历史快照与对象不因后续批次被覆盖；新增批次需再次执行同步。命令支持显式 --source、--target，生产源不允许注入伪检查器。
- 快照只含私有原件、文件计数、批次数、页数和发布标志 false。页数不是去重机构数；已观察页不证明全国全量、机构当前在营或可公开展示。新列表页的 ID 接入详情队列另需静默 handoff 验收。

## 失败与回滚

源或对象损坏、半写、路径越界、共享来源变化都会退出非零，不推进 sidecar 指针。若在对象写入后失败，未引用的不可变对象保留供下次复用；不删除原件或旧快照。回滚仅停止下一次同步并保留旧指针与快照，不能把 sidecar 当成公开数据源。

## 验证入口

python -m unittest tests.test_mca_newdata_area_pages tests.test_mca_newdata_committed_sync tests.test_mca_newdata_sync -q 覆盖断网、逐字节、重复同步、运行/阻断批次、收据漂移、中途来源漂移和对象损坏。另运行 python -m py_compile scripts/sync-mca-newdata.py 与 git diff --check。
