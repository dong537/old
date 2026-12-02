/**
 * 把全国民政平台逐名爬取主数据（mca-detail-candidate.v1.json）导出为 CSV。
 *
 * 口径（务必遵守）：
 * - 行 = 一个 mcaId 的逐名观察记录，共 recordCount 条；同一机构只一行。
 * - 字段取自 list（逐名列表）+ 131 条详情里的 platformDetail 增量。
 * - 未知一律留空，不推断、不补零、不拿相邻字段顶替。
 * - 电话是平台公开展示的机构联系电话（非工商个人字段）；state≠observed 留空。
 * - 该候选 publishable=false、nationalComplete=false：仅私有研究，不进公开构建。
 *
 * 用法： node scripts/export-mca-csv.mjs
 * 输出： data/private/generated/养老机构_全国民政逐名_2026-11-23.csv
 */
import { readFileSync, writeFileSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const IN = resolve(ROOT, "data/private/generated/mca-detail-candidate.v1.json");
const OUT = resolve(ROOT, "data/private/generated/养老机构_全国民政逐名_2026-11-23.csv");

const data = JSON.parse(readFileSync(IN, "utf8"));
const records = data.records || [];

/** 从 {state,value} 取值；仅 observed 才出值，其余留空 */
const obs = (node) => (node && node.state === "observed" && node.value != null && node.value !== "" ? node.value : "");
/** 数组转竖线分隔 */
const arr = (v) => (Array.isArray(v) ? v.join("|") : v == null ? "" : String(v));
/** 时间区间取 latest */
const latest = (node) => (node && node.latest ? node.latest : "");
/** CSV 转义 */
const cell = (v) => {
  const s = v == null ? "" : String(v);
  return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};
/** 来源快照 channelLabel 汇总 */
const channels = (d) => {
  const set = new Set();
  for (const f of d?.detail?.facts || []) if (f?.source?.channelLabel) set.add(f.source.channelLabel);
  return [...set].join("|");
};

const HEADERS = [
  "mca_id",
  "机构名称",
  "省", "市", "区县", "地区全称", "行政区划代码",
  "机构类型", "功能定位", "服务类别", "平台标签",
  "登记床位", "护理床位", "日间床位", "全托床位",
  "月费最低", "月费最高",
  "平台星级代码", "参评次数", "综合评分", "补贴代码",
  "机构电话", "电话状态",
  "联系人", "联系人电话", "经纬度", "面积平方米", "照片数", "机构简介",
  "有详情", "详情事实数", "数据冲突字段", "详情来源渠道",
  "列表观察时间_最早", "列表观察时间_最新", "详情观察时间_最新",
  "快照ID", "快照采集时间UTC", "可发布", "全国全量",
];

const rows = [HEADERS];
for (const r of records) {
  const l = r.list || {};
  const d = r.detail || {};
  const p = d.platformDetail || {};
  const rp = String(l.regionPath || "").split("/");
  const phone = l.listedContactPhone || {};
  rows.push([
    r.mcaId || "",
    l.name || "",
    rp[0] || "", rp[1] || "", rp[2] || "", l.regionLabel || "", l.areaCode || "",
    l.facilityTypeLabel || "", l.functionPositioningLabel || "", l.serviceCategoryLabel || "", arr(l.platformTagsRaw),
    l.listedBeds ?? "", l.nursingBeds ?? "", l.dayCareBeds ?? "", l.fullCareBeds ?? "",
    l.listedMonthlyFeeMin ?? "", l.listedMonthlyFeeMax ?? "",
    l.platformStarCode || "", l.evaluationCount ?? "", l.overallEvaluation ?? "", l.subsidyCode || "",
    phone.state === "observed" ? (phone.value || "") : "", phone.state || "",
    obs(p.contactName), obs(p.contactPhone), obs(p.pointRaw), obs(p.areaSqm), obs(p.photoCount), obs(p.introduction),
    r.hasDetail || l.hasDetail ? "是" : "否", (d.facts || []).length, arr(l.conflictFields), channels(d),
    l.listObservedAtUtc?.earliest || "", latest(l.listObservedAtUtc), latest(d.detailObservedAtUtc),
    data.snapshotId || "", data.snapshotCapturedAtUtc || "",
    data.publishable ? "是" : "否", data.nationalComplete ? "是" : "否",
  ].map(cell).join(","));
}

writeFileSync(OUT, "\uFEFF" + rows.join("\r\n"), "utf8");
console.log(`已导出：${OUT}`);
console.log(`记录数：${rows.length - 1}｜字段数：${HEADERS.length}`);
console.log(`口径：publishable=${data.publishable} nationalComplete=${data.nationalComplete}（私有候选，非全国全量）`);
