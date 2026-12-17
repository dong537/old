'use client';

import { useEffect, useLayoutEffect, useRef, useTransition } from 'react';
import { usePathname, useRouter } from 'next/navigation';
import { portalNavigationHref } from '@/lib/portal-navigation';
import { RouteWaitIndicator } from './RouteWaitIndicator';

function localPageAnchor(target:EventTarget|null):HTMLAnchorElement|null{
  if (!(target instanceof Element)) return null;
  const anchor=target.closest<HTMLAnchorElement>('main a[href]');
  if (!anchor || anchor.hasAttribute('download') || anchor.hasAttribute('data-native-navigation')
      || anchor.rel.split(/\s+/).includes('external')) return null;
  const windowTarget=anchor.target || document.querySelector<HTMLBaseElement>('base[target]')?.target;
  return !windowTarget || windowTarget.toLowerCase()==='_self' ? anchor : null;
}

/** Keep every public link crawlable and functional without JS, while using the App Router for normal desktop/mobile clicks. */
export function PortalNavigator() {
  const router=useRouter();
  const pathname=usePathname();
  const [pending,startTransition]=useTransition();
  const previousPath=useRef(pathname);

  // Animate only after a new route commits. Loading, scroll restoration and
  // the sticky header remain independent of this presentation-only effect.
  useLayoutEffect(()=>{
    if(previousPath.current===pathname)return;
    previousPath.current=pathname;
    if(window.matchMedia('(prefers-reduced-motion: reduce)').matches)return;
    const main=document.getElementById('main-content');
    const arrival=main?.animate?.([{opacity:0.74},{opacity:1}],{
      duration:180,easing:'cubic-bezier(0.2,0.65,0.3,1)',
    });
    return()=>arrival?.cancel();
  },[pathname]);


  useEffect(()=>{
    const warmed=new Set<string>();
    let timer=0;
    let hovered:HTMLAnchorElement|null=null;
    const go=(event:MouseEvent)=>{
      if(event.defaultPrevented || event.button!==0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const anchor=localPageAnchor(event.target);
      const href=anchor && portalNavigationHref(anchor.href,location.href);
      if(!href)return;
      event.preventDefault();
      startTransition(()=>router.push(href));
    };
    const warm=(event:PointerEvent)=>{
      if(event.pointerType!=='mouse'||(navigator as Navigator & {connection?:{saveData?:boolean}}).connection?.saveData)return;
      const anchor=localPageAnchor(event.target);
      if(!anchor?.hasAttribute('data-route-warm') || anchor===hovered)return;
      if(timer)window.clearTimeout(timer);
      hovered=anchor;
      const href=portalNavigationHref(anchor.href,location.href);
      if(!href || warmed.has(href) || warmed.size>=8)return;
      timer=window.setTimeout(()=>{warmed.add(href);router.prefetch(href);},130);
    };
    const leave=(event:PointerEvent)=>{
      if(!hovered || !(event.target instanceof Node) || !hovered.contains(event.target))return;
      if(event.relatedTarget instanceof Node && hovered.contains(event.relatedTarget))return;
      window.clearTimeout(timer);hovered=null;
    };
    document.addEventListener('click',go);
    document.addEventListener('pointerover',warm);
    document.addEventListener('pointerout',leave);
    return()=>{document.removeEventListener('click',go);document.removeEventListener('pointerover',warm);document.removeEventListener('pointerout',leave);window.clearTimeout(timer);};
  },[router]);

  useEffect(()=>{
    const openGuide=()=>{
      if(!location.hash.startsWith('#guide-'))return;
      const detail=document.getElementById(location.hash.slice(1));
      if(!(detail instanceof HTMLDetailsElement)||detail.open)return;
      detail.open=true;
      requestAnimationFrame(()=>detail.scrollIntoView({block:'start',behavior:'instant'}));
    };
    openGuide();
    window.addEventListener('hashchange',openGuide);
    return()=>window.removeEventListener('hashchange',openGuide);
  },[pathname]);
  useEffect(()=>{
    let watching:MutationObserver | undefined;
    let timeout=0, frame=0;
    let marked:HTMLElement | null=null;
    const syncCard=()=>{
      watching?.disconnect();
      window.clearTimeout(timeout);
      cancelAnimationFrame(frame);
      marked?.removeAttribute('data-returned-card');
      marked=null;
      const targetHash=location.hash;
      if(!/^#(?:ref|mca)-card-[a-z0-9_-]{1,120}$/i.test(targetHash))return;
      const main=document.getElementById('main-content');
      if(!main)return;
      const reveal=()=>{
        const card=document.getElementById(targetHash.slice(1));
        if(!card?.hasAttribute('data-return-card'))return false;
        frame=requestAnimationFrame(()=>{
          if(location.hash!==targetHash || !card.isConnected)return;
          marked=card;
          card.setAttribute('data-returned-card','');
          card.scrollIntoView({block:'start',behavior:'instant'});
          if (!card.querySelector('h3 a[href]')?.matches(':focus'))
            card.querySelector<HTMLAnchorElement>('h3 a[href]')?.focus({preventScroll:true});
        });
        return true;
      };
      if(reveal())return;
      watching=new MutationObserver(()=>{if(reveal()){watching?.disconnect();window.clearTimeout(timeout);}});
      watching.observe(main,{childList:true,subtree:true});
      timeout=window.setTimeout(()=>watching?.disconnect(),10000);
    };
    syncCard();
    window.addEventListener('hashchange',syncCard);
    return()=>{
      window.removeEventListener('hashchange',syncCard);
      watching?.disconnect();
      window.clearTimeout(timeout);
      cancelAnimationFrame(frame);
      marked?.removeAttribute('data-returned-card');
    };
  },[pathname]);
  return pending ? <RouteWaitIndicator /> : null;
}
