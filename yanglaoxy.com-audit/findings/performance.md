# 性能与图片

## 性能数据

- PageSpeed Insights mobile 请求在 120 秒后超时。没有得到 Lighthouse 版本、lab metrics 或 CrUX field metrics。
- 目录 index.v1.json 的 HEAD Content-Length 为 40,134,717 字节。
- 目录 search.v1.json 的 HEAD Content-Length 为 14,126,128 字节。
- 请求带 Accept-Encoding 时，两份 JSON 都返回 Content-Encoding: gzip。两者仍返回 Cache-Control: no-cache。
- 当前目录搜索代码按需读取 search.v1.json。不能把端点的未压缩大小当成首页首屏传输量。

## 图片

- 首页 hero WebP 为 126,406 字节，当前源码在页面加载时 preload。
- 首页解析发现一个 48×48 SVG logo，alt 为空，旁边有可见品牌文字，符合装饰性图形的使用方式。
- 桌面、笔记本、平板、手机全页截图生成成功。首页在手机视口下采用纵向布局。

## 建议验收

用浏览器网络面板或 Lighthouse 记录搜索交互的压缩传输量和重复访问行为。对带 snapshot 版本的静态对象确认缓存策略能复用对应版本。等待可用的 PSI 或本地 Lighthouse 运行后，再给 LCP、INP、CLS 数值。
