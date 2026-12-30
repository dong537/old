# 页面元数据与结构化数据

## 线上页面

- 首页返回 200，包含 title、description、index, follow 和 self-canonical。
- 首页和抽样机构平台页缺少 Open Graph 与 Twitter metadata。
- 首页有可解析的 Organization 和 WebSite JSON-LD。
- 抽样文章没有输出 Article JSON-LD。当前分支的文章页面源码包含 Article、datePublished、Open Graph 和 Twitter metadata。GitHub main 比当前分支少一个提交，线上页面与本地最新分支不一致。

## Dataset 缺陷

lib/site-structured-data.ts 将 manifest distributions 的 item.path 直接拼到 DataDownload.contentUrl。两个模板路径被编码成 %7Bpage%7D 和 %7Bregion%7D，线上均返回 404。

当前 tests/site-structured-data.test.ts 断言了这些 URL 字符串，测试通过不会验证目标地址是否有效。本轮运行该测试文件，结果为 2 通过、0 失败。

## 验收方法

让每个 contentUrl 指向已发布的实际对象或有效清单。测试应检查生成的 JSON-LD 不含未展开模板，并对实际 URL 做导出文件存在性验证。部署后确认文章包含 Article block 和日期字段。
