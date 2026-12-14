# 石家庄与泰安解析字段恢复

日期为 2026-12-14。本轮按共享方案 `docs/superpowers/plans/2026-12-14-other-provinces-field-rendering.md` 和共享委派记录 `other-province-python-fields-task.md` 恢复两份解析器丢失的业务字段。

## 原件与接口

石家庄冻结 PDF 的 268 个物理行均有“等级及有效期限”列。`ShijiazhuangOfficialRow.grade_validity` 保存该列文字，沿用解析器现有空白归一规则。显式“无”保留为原文，空白变为 `None`。无序号院区各自读取本行等级，避免继承主院区的星级与期限。

泰安冻结 2025 CSV 的 93 行均有“所属区划名称”“所属区划代码”“开办时间”。解析结果新增 `district`、`administrative_code`、`established_at`，保存去除首尾空白后的原文，空白为 `None`。区划代码是原表的 32 位源系统代码。开办日期保留包括 `2024-12-1` 在内的原文格式，交由统一展示层标注其语义。

新增公开字段通过现有联系方式识别规则。冻结文件的字节数、SHA-256、表头、行数、PDF 配对及无序号院区约束、CSV 版本严格子集约束仍由原入口校验。两份原件均只读。

## 验证

先补真实字段遗漏、空值、无序号院区及联系方式回归，再运行 RED。石家庄 6 项测试中 3 项失败，泰安 6 项测试中 4 个方法失败，其中联系方式分为 3 个子场景。失败来自缺少新增字段及未检查这些列的联系方式。

实现后使用既有 Python 3.11 运行下列离线命令，退出码均为 0。石家庄与泰安各 6 项测试通过。

```powershell
rtk py -3.11 -m unittest discover -s tests -p test_shijiazhuang_official_rows.py -v
rtk py -3.11 -m unittest discover -s tests -p test_shandong_taian_official_rows.py -v
rtk git diff --check -- scripts/shijiazhuang_official_rows.py scripts/shandong_taian_official_rows.py tests/test_shijiazhuang_official_rows.py tests/test_shandong_taian_official_rows.py
```

默认 `python` 缺少 pdfplumber。Python 3.13 有 pdfplumber，缺少 lxml。Python 3.11 同时提供 pdfplumber 0.11.9 与 lxml 6.0.2，使用 unittest discover 避开已安装的同名 tests 包干扰。未安装额外依赖。

本轮使用 systematic-debugging、test-driven-development 和 verification-before-completion。fast-context 的既有鉴权缺口见主方案，本轮用已知文件与 rg 跟踪。未启用 Trellis，证据写入本文件。视觉 Skill 为 N/A，因为本轮改动在离线解析边界。

全国 builder 的 facts 映射、公开投影重新生成及前端验证由主代理整合。解析器验证不代表页面展示完成。稳定物理行标识及事实字段可由后续知识库导入沿用。
