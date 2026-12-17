import Link from 'next/link';

const paths = {
  institutions:[
    {label:'查官方名单', href:'/quanguo/laiyuan/', detail:'地方名单有自己的发布时间和覆盖范围，先核对地区和日期。'},
    {label:'核对登记主体', href:'/quanguo/gongshang/', detail:'机构招牌和签约主体可能不同，签前请核对合同上的全称。'},
    {label:'带着清单实地看', href:'/lanmu/kepu/#guide-visit-an-institution', detail:'把照护、探视和费用问题记下来，按同一张清单问不同机构。'},
  ],
  benefits:[
    {label:'按办理地找政策', href:'/quanguo/banshi/#personal-items', detail:'先确认要在哪个地区办，再看当地现行通知和受理单位。'},
    {label:'核对对象与材料', href:'/quanguo/changhuxian/', detail:'参保、评估和申请条件要分开看。以当地受理单位给出的材料清单为准。'},
    {label:'提交前确认入口', href:'/quanguo/banshi/#org-items', detail:'家庭和机构走的入口可能不同；不要把身份证、病历或资质材料发到不明渠道。'},
  ],
  costs:[
    {label:'用同一个月费口径', href:'/lanmu/kepu/#guide-monthly-budget', detail:'床位、餐费、护理费分开问，再确认耗材、陪诊等项目是否另计。'},
    {label:'把一次性支出单列', href:'/quanguo/duibi/', detail:'押金、入住费和可退金额单独记，别拿首月应付额直接比较月费。'},
  ],
} as const;

export function HomeTopicChecklist({type,title}: {type:keyof typeof paths;title:string}) {
  return <div className="home-topic-block">
    <h3>{title}</h3>
    <ol className="home-topic-steps">{paths[type].map((item,i)=><li key={item.label}>
      <span aria-hidden="true">{i+1}</span><div><Link href={item.href}>{item.label} <span aria-hidden="true">→</span></Link><p>{item.detail}</p></div>
    </li>)}</ol>
  </div>;
}
