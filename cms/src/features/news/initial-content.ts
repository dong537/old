export type InitialContentKind = 'knowledge' | 'news' | 'product'
export type InitialCategory = 'service' | 'policy' | 'care' | 'site'
export type InitialDateKind = 'published' | 'effective' | 'observed' | 'unknown'

export type InitialArticle = {
  seedKey: string
  slug: string
  title: string
  summary: string
  category: InitialCategory
  contentKind: InitialContentKind
  region?: string
  tags: string[]
  sources: Array<{ name: string; type: 'original' | 'official' | 'reference'; dateKind: InitialDateKind; date?: string }>
  referenceSeedKey: string
  relatedKnowledgeKeys: string[]
  body: Record<string, unknown>
}

export type InitialInstitutionFact = {
  knowledgeKey: string
  institutionName: string
  institutionId: ''
  factKey: string
  factValue: string
  sourceName: string
  sourcePage: string
  sourceDateKind: 'observed'
  sourceDate: string
  verificationStatus: 'needs_review'
  verificationNote: string
  referenceSeedKey: string
}

export type InitialReference = {
  seedKey: string
  filename: string
  title: string
}

const reviewDate = '2026-12-10'
const reviewNote = '来源为用户提供的产品资料稿，未独立核验泰康之家官方页面或当前服务情况，也未进行实地测评。不得据此推断个体服务效果、当前费用或入住资格。当前机构目录暂无可确认的稳定 MCA 详情 ID。'

function textNode(text: string): Record<string, unknown> {
  return { type: 'text', version: 1, detail: 0, format: 0, mode: 'normal', style: '', text }
}

function articleBody(sections: Array<[string, string[]]>): Record<string, unknown> {
  const children = sections.flatMap(([heading, paragraphs]) => [
    { type: 'heading', tag: 'h2', format: '', indent: 0, version: 1, children: [textNode(heading)] },
    ...paragraphs.map(text => ({ type: 'paragraph', format: '', indent: 0, version: 1, children: [textNode(text)] })),
  ])
  return { root: { type: 'root', format: '', indent: 0, version: 1, children } }
}

export const initialReferences: InitialReference[] = [
  { seedKey: 'initial-care-guide-20261210', filename: '科普类_给父母选养老机构.pdf', title: '给父母选养老机构：科普资料稿' },
  { seedKey: 'initial-policy-pricing-20261210', filename: '资讯类_养老服务价格政策.pdf', title: '养老服务价格政策：资讯资料稿' },
  { seedKey: 'initial-taikang-yanyuan-20261210', filename: '产品类_泰康之家燕园.pdf', title: '泰康之家燕园：产品资料稿' },
]

export const initialArticles: InitialArticle[] = [
  {
    seedKey: 'initial-article-care-guide-20261210',
    slug: 'choose-eldercare-home-by-care-needs',
    title: '给父母选养老机构，先从照护需求开始',
    summary: '根据提供的科普资料整理。文章中的法规条文和比较建议仍需编辑复核，当前仅作为管理端草稿。',
    category: 'care',
    contentKind: 'knowledge',
    tags: ['机构选择', '照护需求', '家庭决策'],
    sources: [{ name: '给父母选养老机构：科普资料稿', type: 'reference', dateKind: 'unknown' }],
    referenceSeedKey: 'initial-care-guide-20261210',
    relatedKnowledgeKeys: [],
    body: articleBody([
      ['先梳理日常需要的帮助', [
        '比较房间、环境和报价之前，可以先记录老人日常在吃饭、穿衣、洗漱、如厕、夜间求助和外出方面需要哪些帮助，也要了解老人对作息、独处和社交的偏好。这样的记录用于向机构说明需求，不等同于自行评定护理等级。',
        '资料稿引用《养老机构管理办法》关于入院评估、照料护理等级及变更评估的条文。具体条款和现行有效状态需要编辑在发布前对照政府原文复核。',
      ]],
      ['把服务承诺问成具体安排', [
        '参观或咨询时，可以询问洗浴协助如何安排、夜间求助如何响应、照护情况如何向家属反馈，以及老人身体状况变化后由谁沟通。问题越具体，越容易把口头介绍与书面服务内容对应起来。',
        '生活照料、护理支持和医疗服务需要分别了解。机构周边有医院、与医院合作或设有医疗服务，并不自动说明所有医疗需求都能在院内解决，应继续核对实际流程和服务边界。',
      ]],
      ['比较书面服务与费用', [
        '房型、护理方案、用餐安排、可选服务和付款条件都可能影响最终支出。家庭可请机构提供与当前需求对应的书面报价，并核实哪些项目包含在费用中、哪些另行收费，以及需求变化、暂停服务或退住时如何处理。',
        '让老人参与参观，走一遍居室到餐厅和活动空间的路线，并了解探望、用餐与活动安排。最终选择还要结合老人自己的意愿、家庭探望便利和持续支付能力。',
      ]],
      ['给参观准备一张记录表', [
        '把“日常需要的帮助、不能妥协的条件、可承受的持续支出”分别记录下来。参观后将机构已明确回答的事项和仍需补充核实的事项分开整理，再比较服务是否匹配。',
      ]],
    ]),
  },
  {
    seedKey: 'initial-article-policy-pricing-20261210',
    slug: 'eldercare-service-price-policy-guide',
    title: '养老服务价格政策资料稿：分类管理与收费清单',
    summary: '由提供的政策资讯稿整理，文件名称、发文主体、日期和分类规则尚未与政府原文核对，保持为待审核草稿。',
    category: 'policy',
    contentKind: 'news',
    tags: ['养老服务价格', '收费目录', '政策待核验'],
    sources: [{ name: '养老服务价格政策：资讯资料稿（政府原文待核对）', type: 'reference', dateKind: 'observed', date: reviewDate }],
    referenceSeedKey: 'initial-policy-pricing-20261210',
    relatedKnowledgeKeys: [],
    body: articleBody([
      ['先核对政策原文与适用范围', [
        '所提供的资料稿称，国家发展改革委、民政部、国家卫生健康委于 2026 年 10 月 16 日公开发布《关于进一步完善价格形成机制 推动普惠养老服务提质扩面的指导意见》。上述标题、发文主体、发布日期和具体要求均需与政府原文及配套答记者问逐项核对，核对完成前不应作为已确认政策发布。',
        '资料稿将养老机构分为兜底保障型、普惠支持型和完全市场型，并分别概述基本服务费的价格管理方式。机构分类认定和当地执行安排也需要结合正式文件及所在地配套政策确认。',
      ]],
      ['区分费用项目', [
        '资料稿将费用分为床位费、护理费等基本服务费，餐费等其他费用，以及面向居家老人的上门服务费。家庭在比较报价时，应逐项确认服务内容、收费依据、适用条件和计费方式，不要把某一费用项目的规则直接套用到整张账单。',
      ]],
      ['查看收费目录与书面说明', [
        '资料稿称，机构应通过经营场所或门户网站公示收费目录，说明项目、标准、服务内容、依据及减免政策。该要求及“清单外不得收费”等表述需要对照政府原文确认后再发布。',
        '咨询时可索取机构当前收费目录及与意向服务对应的书面方案。具体收费数额、机构分类和参考区间应查看所在地主管部门及机构依法公开的信息。',
      ]],
      ['发布前复核清单', [
        '编辑需补核正式文件与答记者问的原文链接、发布日期、适用对象、术语定义和地方政策衔接，并确认政策没有被后续文件调整。完成复核后，再将已核实信息与家庭咨询建议分开呈现。',
      ]],
    ]),
  },
  {
    seedKey: 'initial-article-taikang-yanyuan-20261210',
    slug: 'taikang-yanyuan-community-profile-draft',
    title: '泰康之家·燕园资料稿：了解居住业态与照护安排',
    summary: '依据提供的品牌资料整理，未进行实地测评。开业时间、地址、服务和入住安排需向官方页面或社区当前书面材料核实。',
    category: 'service',
    contentKind: 'product',
    region: '北京市昌平区',
    tags: ['泰康之家燕园', '持续照料退休社区', '品牌资料待核验'],
    sources: [{ name: '泰康之家燕园：产品资料稿（品牌信息待核验）', type: 'reference', dateKind: 'observed', date: reviewDate }],
    referenceSeedKey: 'initial-taikang-yanyuan-20261210',
    relatedKnowledgeKeys: [
      'taikang-yanyuan-open-date',
      'taikang-yanyuan-address',
      'taikang-yanyuan-community-model',
      'taikang-yanyuan-living-options',
      'taikang-yanyuan-assessment',
      'taikang-yanyuan-lifestyle-services',
    ],
    body: articleBody([
      ['产品资料概况', [
        '用户提供的品牌资料将泰康之家·燕园介绍为位于北京市昌平区的持续照料退休社区，并列出独立生活、协助生活、专业护理和记忆照护等居住业态。本文依据品牌资料整理，没有进行实地测评，信息尚未独立核验。',
        '资料中还列有开业日期和具体地址。编辑发布前应逐项与泰康之家官方社区页面或社区当前书面材料核对，并确认名称、地址和服务状态是否发生变化。',
      ]],
      ['了解不同居住业态的衔接条件', [
        '拥有多种居住业态，并不代表居民可以不附带条件地转换。咨询时应了解各业态的接收范围、评估方式、房型选择、服务衔接和费用安排，并请社区针对老人的实际需要说明。',
      ]],
      ['把社区生活落实到日常安排', [
        '品牌资料介绍了课程、居民社团和生活支持服务。家庭可查看近期活动安排，询问用餐、清洁、维修、外出和家属探访的实际规则，并让老人判断这些生活方式是否合适。',
        '资料所述的入住评估和照护方案也需要结合个人情况确认。家庭应了解评估结论对应的具体服务项目、调整流程及相关医疗支持的边界，不能据此推断个体服务效果。',
      ]],
      ['索取针对个人情况的书面方案', [
        '本文不引用网络流传的起步价代表完整支出。咨询时可请社区针对意向业态、房型和服务提供书面方案，分别说明费用、付款、入住条件、服务调整和退出安排。最终决定应以当前正式材料及双方合同为准。',
      ]],
    ]),
  },
]

export const initialInstitutionFacts: InitialInstitutionFact[] = [
  {
    knowledgeKey: 'taikang-yanyuan-open-date', institutionName: '泰康之家·燕园', institutionId: '',
    factKey: '开业日期', factValue: '资料稿称社区于 2015 年 6 月 26 日开业，需对照泰康之家官方资料核验。',
    sourceName: '用户提供的《产品类_泰康之家燕园.pdf》', sourcePage: 'PDF 第1页', sourceDateKind: 'observed', sourceDate: reviewDate,
    verificationStatus: 'needs_review', verificationNote: reviewNote, referenceSeedKey: 'initial-taikang-yanyuan-20261210',
  },
  {
    knowledgeKey: 'taikang-yanyuan-address', institutionName: '泰康之家·燕园', institutionId: '',
    factKey: '地址', factValue: '资料稿列出的地址为北京市昌平区南邵镇景荣街88号院，需与官方页面或当前书面材料核验。',
    sourceName: '用户提供的《产品类_泰康之家燕园.pdf》', sourcePage: 'PDF 第1页', sourceDateKind: 'observed', sourceDate: reviewDate,
    verificationStatus: 'needs_review', verificationNote: reviewNote, referenceSeedKey: 'initial-taikang-yanyuan-20261210',
  },
  {
    knowledgeKey: 'taikang-yanyuan-community-model', institutionName: '泰康之家·燕园', institutionId: '',
    factKey: '社区定位', factValue: '品牌资料将燕园定位为持续照料退休社区；当前产品定位及实际服务范围需核实。',
    sourceName: '用户提供的《产品类_泰康之家燕园.pdf》', sourcePage: 'PDF 第1页', sourceDateKind: 'observed', sourceDate: reviewDate,
    verificationStatus: 'needs_review', verificationNote: reviewNote, referenceSeedKey: 'initial-taikang-yanyuan-20261210',
  },
  {
    knowledgeKey: 'taikang-yanyuan-living-options', institutionName: '泰康之家·燕园', institutionId: '',
    factKey: '居住业态', factValue: '品牌资料列出独立生活、协助生活、专业护理及记忆照护四类居住业态。实际接收范围和业态衔接条件需逐项确认。',
    sourceName: '用户提供的《产品类_泰康之家燕园.pdf》', sourcePage: 'PDF 第1页', sourceDateKind: 'observed', sourceDate: reviewDate,
    verificationStatus: 'needs_review', verificationNote: reviewNote, referenceSeedKey: 'initial-taikang-yanyuan-20261210',
  },
  {
    knowledgeKey: 'taikang-yanyuan-assessment', institutionName: '泰康之家·燕园', institutionId: '',
    factKey: '入住评估与照护方案', factValue: '品牌资料介绍入住前会评估老人身体状况，并由多学科团队制定个性化照护方案。需核实当前评估流程、服务项目和调整方式。',
    sourceName: '用户提供的《产品类_泰康之家燕园.pdf》', sourcePage: 'PDF 第2页', sourceDateKind: 'observed', sourceDate: reviewDate,
    verificationStatus: 'needs_review', verificationNote: reviewNote, referenceSeedKey: 'initial-taikang-yanyuan-20261210',
  },
  {
    knowledgeKey: 'taikang-yanyuan-lifestyle-services', institutionName: '泰康之家·燕园', institutionId: '',
    factKey: '社区生活与支持服务', factValue: '品牌资料介绍乐泰学院、居民社团，以及居室清洁、维修、班车、管家和社工等生活支持内容。具体项目和当前安排需向社区核实。',
    sourceName: '用户提供的《产品类_泰康之家燕园.pdf》', sourcePage: 'PDF 第1至2页', sourceDateKind: 'observed', sourceDate: reviewDate,
    verificationStatus: 'needs_review', verificationNote: reviewNote, referenceSeedKey: 'initial-taikang-yanyuan-20261210',
  },
]

export function validateInitialContent(): void {
  const referenceKeys = new Set<string>()
  for (const reference of initialReferences) {
    if (!reference.seedKey || referenceKeys.has(reference.seedKey) || !reference.filename.toLowerCase().endsWith('.pdf')) {
      throw new Error('初始原件清单包含重复标识或无效文件')
    }
    referenceKeys.add(reference.seedKey)
  }

  const articleKeys = new Set<string>()
  const slugs = new Set<string>()
  for (const article of initialArticles) {
    if (!article.seedKey || articleKeys.has(article.seedKey) || !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(article.slug) || slugs.has(article.slug)) {
      throw new Error('初始文章清单包含重复标识或无效 slug')
    }
    if (!article.title.trim() || article.title.length > 160 || !article.summary.trim() || article.summary.length > 500 || article.sources.length === 0) {
      throw new Error(`初始文章字段不完整：${article.seedKey}`)
    }
    if (!referenceKeys.has(article.referenceSeedKey)) throw new Error(`文章缺少原件映射：${article.seedKey}`)
    articleKeys.add(article.seedKey)
    slugs.add(article.slug)
  }

  const knowledgeKeys = new Set<string>()
  for (const fact of initialInstitutionFacts) {
    if (!fact.knowledgeKey || knowledgeKeys.has(fact.knowledgeKey) || !fact.factValue.trim() || fact.factValue.length > 2000) {
      throw new Error('初始知识库包含重复标识或无效事实')
    }
    if (!referenceKeys.has(fact.referenceSeedKey)) throw new Error(`知识事实缺少原件映射：${fact.knowledgeKey}`)
    knowledgeKeys.add(fact.knowledgeKey)
  }
  for (const article of initialArticles) {
    if (article.relatedKnowledgeKeys.some(key => !knowledgeKeys.has(key))) throw new Error(`文章引用了不存在的知识标识：${article.seedKey}`)
  }
}
