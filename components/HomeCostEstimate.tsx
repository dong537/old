'use client';

import { useId, useState } from 'react';
import { estimateCareBudget } from '@/lib/care-budget';

export function HomeCostEstimate() {
  const id=useId();
  const [estimate, setEstimate]=useState<ReturnType<typeof estimateCareBudget>>(null);
  const [invalid, setInvalid]=useState(false);
  const yuan = (cents:number)=>new Intl.NumberFormat('zh-CN',{style:'currency',currency:'CNY',maximumFractionDigits:2}).format(cents/100);
  return <div className="home-topic-block home-budget">
    <h3>自己算一笔</h3>
    <p>填入机构给出的报价，把固定月支出和首月支出分开看。不填的选填项不会计入。</p>
    <form onSubmit={event=>{
      event.preventDefault();
      const values=new FormData(event.currentTarget);
      const next = estimateCareBudget(String(values.get('base')??''),String(values.get('extras')??''),String(values.get('once')??''));
      setEstimate(next);
      setInvalid(next === null);
    }} onInput={()=>{setEstimate(null);setInvalid(false);}} onReset={()=>{setEstimate(null);setInvalid(false);}} aria-label="养老费用试算">
      <div className="home-budget-fields">
        {[
          {name:'base',label:'基础月费',required:true},
          {name:'extras',label:'每月额外费用',required:false},
          {name:'once',label:'首月一次性支出',required:false},
        ].map(field=><div key={field.name}>
          <label htmlFor={id + field.name}>{field.label}<small> · 元{field.required?'':'，选填'}</small></label>
          <input id={id+field.name} name={field.name} type="number" inputMode="decimal" min="0" max="9999999" step="0.01" required={field.required} placeholder={field.required?'按报价填写':'未确定可留空'}/>
        </div>)}
      </div>
      <div className="home-budget-actions"><button type="submit">计算</button><button type="reset">清空</button></div>
    </form>
    <output className="home-budget-result" aria-live="polite">{estimate ? <>
      <span>已填月支出 <strong>{yuan(estimate.monthly)}</strong></span>
      <span>已填首月支出 <strong>{yuan(estimate.firstMonth)}</strong></span>
    </> : invalid ? '请填写非负金额，最多保留两位小数。' : '结果仅在本页计算，不会保存或上传，也不是机构报价。'}</output>
  </div>;
}
