'use client';

import React, { useEffect, useRef, useState } from 'react';

type RegionOption = {value:string; label:string};

export function RegionPicker({id,label,value,options,onChange,placeholder}:{
  id:string;label:string;value:string;options:readonly RegionOption[];onChange:(value:string)=>void;placeholder:string;
}) {
  const [open,setOpen]=useState(false);
  const [query,setQuery]=useState('');
  const root=useRef<HTMLDivElement>(null);
  const trigger=useRef<HTMLButtonElement>(null);
  const input=useRef<HTMLInputElement>(null);
  const visible=options.filter(option=>option.label.includes(query.trim()));
  useEffect(()=>{
    if(!open)return;
    const frame=window.requestAnimationFrame(()=>input.current?.focus({preventScroll:true}));
    const outside=(event:PointerEvent)=>{if(event.target instanceof Node && !root.current?.contains(event.target))setOpen(false);};
    document.addEventListener('pointerdown',outside);
    return()=>{window.cancelAnimationFrame(frame);document.removeEventListener('pointerdown',outside);};
  },[open]);
  const choose=(next:string)=>{onChange(next);setOpen(false);trigger.current?.focus();};
  return <div className="region-picker" ref={root}
    onBlur={event=>{if(event.relatedTarget instanceof Node && !event.currentTarget.contains(event.relatedTarget))setOpen(false);}}
    onKeyDown={event=>{if(open && event.key==='Escape'){event.preventDefault();event.stopPropagation();setOpen(false);trigger.current?.focus();}}}>
    <span className="region-picker-label" id={id+'-label'}>{label}</span>
    <button type="button" ref={trigger} id={id} className="region-picker-trigger"
      aria-labelledby={id+'-label '+id+'-value'} aria-expanded={open} aria-controls={id+'-menu'} onClick={()=>{setQuery('');setOpen(!open);}}>
      <span id={id+'-value'}>{options.find(item=>item.value===value)?.label ?? (value || placeholder)}</span><i aria-hidden="true"/>
    </button>
    <div className="region-picker-menu" id={id+'-menu'} data-open={open} inert={!open} aria-hidden={!open}>
      <label className="sr-only" htmlFor={id+'-query'}>搜索{label}</label>
      <input id={id+'-query'} type="search" ref={input} value={query} onChange={event=>setQuery(event.target.value)} placeholder={'输入'+label+'名称'}
        onKeyDown={event=>{if(event.key==='Enter'&&!event.nativeEvent.isComposing){event.preventDefault();if(visible[0])choose(visible[0].value);}}} />
      {visible.length>0 ? <ul aria-label={label+'选项'}>{visible.map(option=><li key={option.value}>
        <button type="button" data-region-value={option.value} aria-current={option.value===value?'true':undefined} onClick={()=>choose(option.value)}>{option.label}</button>
      </li>)}</ul> : <p role="status">没有匹配的地区</p>}
    </div>
  </div>;
}
