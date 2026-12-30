# 内容质量与 AI 搜索准备度

## 内容证据

- 首页说明资料来源、快照日期和范围边界，明确表示目录并非全国全量，也不是实时在营、床位或收费数据。
- 抽查 5 篇文章，每篇有唯一标题和描述、一个 H1、约 626–637 个中文或数字 token、可见发布日期及来源链接。
- 抽查文章署名为“养老信源编辑整理”，未发现可核验的个人作者或审阅者简介。
- 未逐页检查完整的 44,178 个 sitemap URL，薄内容比例尚未量化。

## AI 抓取证据

- 初始 HTML 中有 743 个可见词，主要正文可在没有 JavaScript 的情况下读取。
- robots.txt 返回 404，当前不能核验 GPT、OAI Search、Claude Search 或 Perplexity 等 crawler 的细分策略。缺少 robots 文件并不能说明这些 crawler 被禁止。
- llms.txt 返回 404。该文件缺失属于可选发现材料，本身不证明 Google Search 排名问题。
- Accept: text/markdown 请求仍返回 HTML。没有可靠证据显示目标 agent 必须依赖 Markdown。
- agent_ux_check 的本地启发式分数为 100/100，837 个节点中未命名交互为 0。Lighthouse Agentic Browsing 比例未测。

## 结论与验收

内容来源和快照边界在首页呈现清楚。优先恢复 robots 访问并加入 sitemap 声明。署名信息只应在身份和资历真实可核验时补足。AI 工具截图和数据存储只按实际文件中已确认的设置介绍。
