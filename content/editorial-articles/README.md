# 文章文件目录

文章按栏目存放在 `merchant/`、`science/` 和 `consultation/` 子目录。AI 或同事可以直接将文章文件提交到 `../editorial-inbox/` 的 `main` 分支，GitHub Actions 会自动归档并部署。也可以直接在目标子目录提交文章文件到 `main`。

上传和自动归档流程见 [`docs/editorial-github-publishing.md`](../../docs/editorial-github-publishing.md)。

支持 Markdown、纯文本和 JSON。文章文件无需符合固定 schema。JSON 中填写 `institutionId` 时，系统会尝试在对应机构详情页展示文章。
