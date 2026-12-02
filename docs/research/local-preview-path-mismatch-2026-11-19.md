# 本机 /eldercare/ 预览空白排查（2026-11-19）

## 现象与根因

本机 3105 端口起初没有监听。恢复静态预览后，/eldercare/quanguo/laiyuan/ 的 HTML 返回 200，但旧 out/ 是未设置 NEXT_PUBLIC_ELDERCARE_BASE_PATH 的根路径构建，页面引用 /_next/static/。预览器只在 /eldercare/ 下提供文件，浏览器的 9 个 CSS/JS/icon 请求返回 404，客户端目录停在“正在载入”。这一现象不能用于判断 MCA 官网接口或私有采集数据丢失。

## 处理与验证

使用 NEXT_PUBLIC_ELDERCARE_BASE_PATH=/eldercare 重新运行 npm run build，公开隔离扫描通过 10,733 个文件；以 ELDERCARE_PREVIEW_BASE_PATH=/eldercare、端口 3105 重新启动仅监听本机的静态预览。scripts/preview.mjs 新增启动校验：构建 HTML 的 Next 资源前缀与预览前缀不一致时立即报错，避免静默显示空白。

新测试 tests/preview-base-path.test.ts 先在旧实现上得到 RED（错误构建被启动，2 秒后超时），再在修复后 GREEN。npm test 为 269/269 通过，npm run typecheck:directory 与前缀构建通过。真实浏览器在本机选择山东省→济南，显示 135 条历史官方来源记录，进入“济南市社会福利院”详情，列表与详情页面控制台均为 0 error。

## 数据边界

该页面读取的是此前公开的全国官方来源索引，山东济南的 135 条是历史来源行，不是新抓取的 MCA 机构详情。MCA 原始观察仍在 data/private/，其公开投影的覆盖和字段门禁尚未通过；修复预览不改变 MCA 数据发布状态，也不更新公网部署。
