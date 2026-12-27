# 直接提交文章到 GitHub

同事直接编辑 content/editorial-articles/ 下的 JSON 文件。不要通过 Issue 投稿。

## 提交流程

1. 从机构详情页地址中复制稳定机构 ID。机构地址形如 /quanguo/pingtai/<institutionId/>。
2. 新建或修改一个文件 content/editorial-articles/<slug>.json。slug 只使用小写英文、数字和短横线，并且文件中的 id 和 slug 必须唯一。
3. 关联机构时填写机构详情页中的 institutionId。系统只接受真实存在且有公开详情页的机构 ID，不根据重名机构猜测绑定关系。
4. 初次提交保留 status: draft，完成来源核验、正文和日期填写后改为 status: published。
5. 直接在 GitHub 编辑器提交分支并创建 Pull Request 到 main。校验工作流会检查 JSON 结构、来源链接、日期、正文引用、重复路由和机构关联。
6. Pull Request 合并到 main 后，deploy-preview.yml 自动构建静态站点，把构建产物传到腾讯云，并在服务器完成校验后切换版本。

## 文章字段要求

- kind 使用 knowledge、news 或 product。
- published 文章必须填写 authorLabel、publishedAt、updatedAt 和 evidenceAsOf，日期格式为 YYYY-MM-DD。
- published 文章的每个段落都要通过 sourceIds 引用来源，来源必须有 HTTPS 地址和不晚于 updatedAt 的 observedAt。
- product 文章发布时必须填写 institutionId。其他类型的文章可以不绑定机构。
- 草稿可以暂缺公开日期和链接，但不会生成公开文章地址，也不会出现在机构详情页。

## 发布后的地址

- 文章地址是 /zixun/wenzhang/<slug/>。
- 绑定机构的文章会自动出现在对应机构详情页的“相关文章”区域。
- 站点只展示 status: published 且通过全部校验的内容。

同事只需要 GitHub 仓库的内容写入权限。该流程不授予服务器 SSH、部署密钥、对象存储凭证或 GitHub Actions 管理权限。
