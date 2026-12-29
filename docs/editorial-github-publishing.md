# 同事直接上传文章

## 提交方式

同事需要由仓库所有者授予 `dong537/old` 仓库写入权限。登录 GitHub 后，直接将文章文件提交到 `main` 分支的 `content/editorial-inbox/` 目录，不需要开 Pull Request 或等待人工审核。提交后系统会自动归档并部署。

支持 `.md`、`.markdown`、`.txt` 和 `.json`。AI 可以在 JSON 中填写 `kind`。没有填写时，归档程序根据标题和正文关键词初步判断栏目：

- `product` 进入 `content/editorial-articles/merchant/`，用于商家或机构文章。
- `knowledge` 进入 `content/editorial-articles/science/`，用于科普文章。
- `news` 进入 `content/editorial-articles/consultation/`，用于咨询和行业资讯。

关键词无法明确判断时，文章归入咨询和行业资讯栏目。

JSON 可直接使用 `title`、`body`、`content`、`summary`、`kind`、`region`、`institutionId`、`sources` 等字段。字段不完整时，网站会从文件名和正文生成展示内容。Markdown 和纯文本会按标题和段落展示。上传到 `content/editorial-inbox/` 的文件由 Actions 自动移到栏目目录。

也可以直接提交到 `content/editorial-articles/merchant/`、`science/` 或 `consultation/`。这种方式由所在目录确定栏目。

## 文章展示

文章提交到 `main` 后会直接进入公开页面，状态字段不会阻止显示。来源信息不是发布条件，只有 HTTP/HTTPS 来源地址会显示为可点击链接。自动归档工作流在完成目录移动后会启动腾讯云部署。文章地址为 `/zixun/wenzhang/<文件名>/`。JSON 中带有 `institutionId` 时，文章会尝试出现在相同 ID 的机构详情页。

投稿前可以使用站内 `/zixun/tougao/` 按机构名称查找公开候选并复制 ID。系统不核验该 ID 是否正确，填写错误会导致机构关联链接无效。

## 访问凭证

同事使用自己的 GitHub 账号和仓库写入权限。不要把 GitHub token、服务器密钥、Actions 凭证或个人秘密信息写入文章、仓库文件和网页。部署密钥由仓库 Actions secret 管理。
