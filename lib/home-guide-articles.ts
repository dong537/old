export interface HomeGuideArticle {
  id: string;
  topic: string;
  title: string;
  sections: { heading: string; body: string }[];
  links: { label: string; href: string }[];
}

export const homeGuideArticles: HomeGuideArticle[] = [
  {
    id: 'visit-an-institution',
    topic: '实地探访',
    title: '第一次去养老院，重点看什么？',
    sections: [
      {
        heading: '先看生活空间',
        body: '和长辈一起走过房间、餐厅、卫生间和活动区，留意扶手、照明、地面和呼叫设备是否适合长辈的实际需要。',
      },
      {
        heading: '再问日常安排',
        body: '请工作人员介绍日常作息、餐食和探视安排，把长辈需要协助的事项逐项问清楚，尤其要了解夜间如何响应。',
      },
      {
        heading: '离开前带走费用清单',
        body: '请机构列明基础月费、按次收费项目、押金和退费条件，再用同一份清单对照其他机构。',
      },
    ],
    links: [
      { label: '查看民政部机构资料', href: '/quanguo/pingtai/' },
      { label: '查看机构来源线索', href: '/quanguo/cankao/' },
    ],
  },
  {
    id: 'monthly-budget',
    topic: '收费与预算',
    title: '每月预算 5000 元，怎么筛选？',
    sections: [
      {
        heading: '先看区间上限',
        body: '可以先按月费上限筛选 5000 元以内的记录。筛选只纳入来源中月费区间完整、有效且没有费用冲突的机构，费用未提供或需核对的记录不会进入这组结果。',
      },
      {
        heading: '把固定费用算全',
        body: '请机构按具体房型和照护需求分别列出床位、护理和餐费，再确认耗材、洗衣、陪诊等服务是否另计。',
      },
      {
        heading: '单独问清首次付款',
        body: '确认入住押金、预付款、试住费和退费期限，不要把平台列示的参考月费当成首次入住总支出。',
      },
    ],
    links: [
      { label: '查看月费上限 5000 元内的记录', href: '/quanguo/pingtai/?budget=5000' },
      { label: '查看机构月费明细', href: '/quanguo/jiage/' },
    ],
  },
  {
    id: 'institution-operators',
    topic: '机构选择',
    title: '公办、民办和公建民营怎么选？',
    sections: [
      {
        heading: '先核对举办方和运营方',
        body: '记录机构名称、实际运营单位和合同中的收款主体，并核实三者之间的关系。机构性质只说明举办或运营方式的一部分。',
      },
      {
        heading: '再比较实际服务',
        body: '用同一套条件询问排队时间、房型、夜班人员安排、费用调整和退出办法，再结合家人探访的便利程度比较。',
      },
    ],
    links: [
      { label: '查看民政部机构资料', href: '/quanguo/pingtai/' },
      { label: '核对企业登记线索', href: '/quanguo/cankao/' },
    ],
  },
  {
    id: 'home-and-day-care',
    topic: '居家养老',
    title: '上门照护和日间照料有什么区别？',
    sections: [
      {
        heading: '服务地点不同',
        body: '上门服务由工作人员到家提供，可先核实服务范围、预约时间和服务时长。日间照料通常需要到服务场所，可先了解接送、餐食和开放时间。',
      },
      {
        heading: '对照家庭时间表',
        body: '列出家人不在家的时间段，再问清周末和节假日能否安排服务，以及临时取消和增加服务时长如何计费。',
      },
    ],
    links: [
      { label: '查找列有上门服务的机构', href: '/quanguo/pingtai/?service=home' },
      { label: '查找列有日托服务的机构', href: '/quanguo/pingtai/?service=day' },
      { label: '查看社区养老设施', href: '/quanguo/shequ/' },
    ],
  },
  {
    id: 'long-term-care-insurance',
    topic: '长护险',
    title: '如何核实长护险定点机构？',
    sections: [
      {
        heading: '查当地公开名单',
        body: '向参保地医保部门公开渠道核对最新名单、机构全称和服务地址。养老机构目录或历史公示标记不能证明当前定点资格。',
      },
      {
        heading: '向医保经办机构确认',
        body: '继续核对适用条件、对应服务方式和结算渠道。个人待遇资格以参保地审核结果为准。',
      },
    ],
    links: [
      { label: '查看长护险办理说明', href: '/quanguo/changhuxian/' },
      { label: '查看广州长护险公开记录', href: '/guangzhou/shangmen/' },
    ],
  },

  {
    id:'before-signing',
    topic:'入住准备',
    title:'入住前要把哪些事项问清？',
    sections:[
      {heading:'把承诺写进清单',body:'问清探视时段、夜间响应和外出陪同的安排。若有特殊饮食、行动辅助或协助洗漱的需求，逐项问清由谁提供、是否另外收费。'},
      {heading:'记录离院时怎么算',body:'把请假、短期离院、退住、结算与押金退还的条件记下来，签约时与合同逐条核对。'},
    ],
    links:[{label:'查月费并挑选机构',href:'/quanguo/jiage/'}],
  },
  {
    id:'home-service-questions',
    topic:'上门服务',
    title:'预约上门照护前，先确认什么？',
    sections:[
      {heading:'先确认要做什么',body:'写下需要协助的事项、地址范围和合适的时段，再向服务方确认上门范围、人员安排、最低服务时长和取消规则。'},
      {heading:'留好联系和改约方式',body:'确认服务人员迟到、请假或不能上门时由谁通知和替班，保存业务单据，便于核对与反馈。'},
    ],
    links:[{label:'查看上门服务目录',href:'/quanguo/shangmen/'}],
  },

];
