# 文章直接上传入口

同事在 GitHub 上直接把文章文件提交到 `main` 分支的本目录，无需创建 Pull Request，也无需填写固定 JSON 字段。支持 `.md`、`.markdown`、`.txt` 和 `.json` 文件。

如果 AI 已判断文章栏目，可在 JSON 中填写 `kind`。没有 `kind` 时，GitHub Actions 会根据标题和正文关键词初步判断栏目，然后归档：

- 商家或机构文章到 `content/editorial-articles/merchant/`
- 科普文章到 `content/editorial-articles/science/`
- 咨询和行业资讯到 `content/editorial-articles/consultation/`

归档后会自动触发网站部署。文件名可用文章标题或简短主题。JSON 可以直接写 `title`、`body`、`content`、`summary`、`kind`、`institutionId` 等常用字段，Markdown 和纯文本也可以直接上传。系统会尽量读取已有字段，缺少字段时使用文件名或正文生成展示内容。关键词无法明确判断时会归入咨询和行业资讯栏目。

文章上传后会直接公开显示。机构 ID 和来源链接都按文章原值展示或关联，不做审核。不要在文章文件中填写 GitHub token、服务器密钥或其他凭证。
