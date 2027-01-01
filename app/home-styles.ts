export const homeStyles = `
.home-page{
  --home-brand:#cf1322;
  --home-brand-hover:#a80f1c;
  --home-text:#30343b;
  --home-muted:#68707e;
  --home-border:#e6e8eb;
  --home-separator:#edf0f3;
  --home-canvas:#f5f6f8;
  --home-surface:#fff;
  --home-hero-surface:#fff1e1;
  --home-region-brand:var(--home-brand);
  --home-region-brand-hover:var(--home-brand-hover);
  --home-region-accent:#805b45;
  --home-region-border:#e4ddd6;
  --home-region-separator:#eee8e2;
  --home-region-text:#51483f;
  --home-region-muted:#786f68;
  --home-region-hover:#fbf0e4;
  --home-region-surface:var(--home-surface);
  --home-region-subtle:#fcfaf7;
  --home-region-focus:#a43624;
  --home-layout-gap:20px;
  background:var(--home-canvas);
  color:var(--home-text);
}
.home-shell{width:min(1200px,93%);margin-inline:auto}
.home-hero{position:relative;isolation:isolate;overflow:hidden;background-color:var(--home-hero-surface);background-position:center;background-size:cover;background-repeat:no-repeat}
.home-hero::before{position:absolute;inset:0;z-index:0;background:linear-gradient(90deg,var(--home-hero-surface) 0%,rgba(255,241,225,.96) 36%,rgba(255,241,225,.72) 58%,rgba(255,241,225,.18) 100%);content:''}
.home-hero-inner{position:relative;z-index:1;padding-block:38px 34px}
.home-hero-copy{width:min(650px,58%)}
.home-hero h1{margin:0;color:#6f321c;font-size:34px;font-weight:700;line-height:1.35}
.home-title-groups{display:flex;align-items:baseline;flex-wrap:wrap;column-gap:.55em;row-gap:.12em}
.home-title-groups>span{white-space:nowrap}
.home-hero-subtitle{margin:10px 0 0;color:#735c4d;font-size:16px;line-height:1.6}
.home-search-module{margin-top:22px}
.home-hero-search{display:flex;width:100%;height:52px;overflow:hidden;border:1px solid #d4a47e;background:var(--home-surface)}
.home-hero-search:focus-within{outline:2px solid var(--home-brand);outline-offset:3px}
.home-hero-search input{flex:1;min-width:0;border:0;outline:0;background:var(--home-surface);padding-inline:16px;font-size:16px}
.home-hero-search button{width:104px;flex-shrink:0;background:var(--home-brand);color:#fff;font-size:16px;font-weight:600}
.home-hero-search button:hover{background:var(--home-brand-hover)}
.home-popular-cities{display:flex;flex-wrap:wrap;align-items:baseline;gap:7px 12px;margin-top:14px;color:#634535;font-size:14px;line-height:1.45}
.home-popular-cities-label{display:inline-flex;align-items:center;gap:6px;color:#714934;font-weight:650;white-space:nowrap}
.home-popular-cities-label svg{color:#a1583c;flex:none}
.home-city-shortcuts{display:flex;flex-wrap:wrap;gap:6px;min-width:0}
.home-city-shortcuts a{display:inline-flex;min-height:36px;align-items:center;justify-content:center;white-space:nowrap;border:1px solid #e6c6b5;border-radius:999px;background:#fff8f1;padding:3px 11px;color:#673e2e;font-weight:550;text-decoration:none}
.home-city-shortcuts a:is(:hover,:focus-visible){border-color:#c57d6d;background:#fce9df;color:var(--home-brand-hover)}
.home-city-shortcuts a:active{background:#f6dbcd}
.home-city-shortcuts a:focus-visible,.home-shortcuts a:focus-visible{outline:2px solid var(--home-brand-hover);outline-offset:2px}
.home-city-shortcuts a,.home-shortcuts a,.home-section-heading>a,.home-province-choice,.home-city-choice,.home-region-pagination button,.home-guide-article summary,.home-transactions button,.home-news-list a,.home-hero-search button{
transition:color var(--portal-motion-quick),background-color var(--portal-motion-quick),border-color var(--portal-motion-quick),box-shadow var(--portal-motion-quick)}
.home-shortcuts a:hover{background:#fff9f5}
.home-shortcuts a:active{background:#fbece4}
.home-province-choice,.home-city-choice,.home-region-pagination button{border-radius:7px}
.home-guide-article summary:hover,.home-news-list a:hover{background:#fffbf8}
.home-shortcut-shell{position:relative;z-index:1;background:var(--home-surface);box-shadow:0 4px 18px rgba(44,38,32,.04)}
.home-shortcuts{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));margin:0;padding:20px 0;list-style:none}
.home-shortcuts li{position:relative;min-width:0}
.home-shortcuts li+li{border-left:1px solid var(--home-separator)}
.home-shortcuts a{display:flex;min-height:68px;align-items:center;justify-content:center;gap:12px;padding:10px 14px;color:var(--home-text);text-decoration:none}
.home-shortcuts a:hover{color:var(--home-brand)}
.home-shortcuts svg{width:38px;height:38px;flex:none;fill:none;stroke:var(--home-brand);stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
.home-shortcuts span{display:grid;min-width:0;gap:3px}
.home-shortcuts strong{font-size:16px;font-weight:650;line-height:1.4;overflow-wrap:anywhere}
.home-shortcuts small{color:var(--home-muted);font-size:12px;line-height:1.45}
.home-main-content{padding-block:20px 40px}
.home-service-layout{display:grid;grid-template-columns:minmax(0,2.15fr) minmax(300px,1fr);align-items:start;gap:var(--home-layout-gap)}
.home-regions,.home-guide,.home-transactions,.home-news{min-width:0;background:var(--home-surface)}
.home-regions{padding-inline:22px}
.home-section-heading{display:flex;min-height:62px;align-items:center;justify-content:space-between;gap:16px;border-bottom:1px solid var(--home-separator)}
.home-section-heading h2{margin:0;color:var(--home-text);font-size:22px;font-weight:650;line-height:1.4}
.home-section-heading>a{display:flex;min-height:44px;align-items:center;color:var(--home-muted);font-size:14px;text-decoration:none}
.home-section-heading>a:hover{color:var(--home-brand)}
.home-section-lead{margin:12px 0 4px;color:var(--home-muted);font-size:14px;line-height:1.65}
.home-region-content{margin-top:0;border:0;background:var(--home-region-surface)}
.home-region-row{display:grid;grid-template-columns:var(--home-region-label-width) minmax(0,1fr);gap:var(--home-space-3);padding:var(--home-space-3) var(--home-space-2)}
.home-region-row h3{margin:0;padding:var(--home-space-1) 0;color:var(--home-region-accent);font-size:var(--home-region-font-size-label);font-weight:600}
.home-province-options{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:var(--home-space-1)}
.home-province-choice,.home-city-choice{display:inline-flex;min-width:0;min-height:var(--home-region-touch-target);align-items:center;justify-content:center;border:0;background:transparent;padding:var(--home-space-1);color:var(--home-region-text);font-size:var(--home-region-font-size-control);line-height:1.35;text-align:center;overflow-wrap:anywhere;cursor:pointer}
.home-province-choice[aria-pressed=true],.home-city-choice[aria-pressed=true]{background:var(--home-region-brand);color:var(--home-region-on-brand)}
.home-city-choice:hover:not([aria-pressed=true]){background:var(--home-region-hover);color:var(--home-region-brand)}
.home-province-choice:focus-visible,.home-city-choice:focus-visible,.home-region-result h4 a:focus-visible,.home-region-pagination button:focus-visible,.home-region-error button:focus-visible{position:relative;z-index:1;outline:var(--home-region-focus-width) solid var(--home-region-focus);outline-offset:var(--home-region-focus-offset)}
.home-city-row{border-top:var(--home-region-line-width) solid var(--home-region-separator);background:var(--home-region-subtle)}
.home-city-options{display:flex;max-height:var(--home-region-city-list-max-height);flex-wrap:wrap;gap:var(--home-space-1) var(--home-space-2);overflow-y:auto}
.home-city-choice{min-width:var(--home-region-city-choice-min-width)}
.home-region-results{border-top:var(--home-region-line-width) solid var(--home-region-separator);padding:0 var(--home-space-2) var(--home-space-3)}
.home-region-results-heading{display:flex;align-items:baseline;justify-content:space-between;gap:var(--home-space-3);padding:var(--home-space-4) 0 var(--home-space-2)}
.home-region-results-heading h3{margin:0;color:var(--home-region-text);font-size:var(--home-region-font-size-heading);font-weight:600;line-height:1.45;overflow-wrap:anywhere}
.home-region-results-heading span{flex-shrink:0;color:var(--home-region-muted);font-size:var(--home-region-font-size-control)}
.home-region-state{margin:0;padding:var(--home-space-4) 0;color:var(--home-region-muted);font-size:var(--home-region-font-size-control)}
.home-region-error{display:flex;align-items:center;justify-content:space-between;gap:var(--home-space-3);border-top:var(--home-region-line-width) solid var(--home-region-separator);padding:var(--home-space-4) 0}
.home-region-error p{margin:0;color:var(--home-region-error);font-size:var(--home-region-font-size-control);overflow-wrap:anywhere}
.home-region-error button,.home-region-pagination button{min-height:44px;border:var(--home-region-line-width) solid var(--home-region-border);background:var(--home-region-surface);padding:var(--home-space-2) var(--home-space-4);color:var(--home-region-text);font-size:var(--home-region-font-size-control);cursor:pointer}
.home-region-error button:hover,.home-region-pagination button:hover:not(:disabled){border-color:var(--home-region-brand);color:var(--home-region-brand)}
.home-region-error button:active,.home-region-pagination button:active:not(:disabled){background:var(--home-region-hover)}
.home-region-result-list{margin:0;padding:0;list-style:none}
.home-region-result-list>li{border-top:var(--home-region-line-width) solid var(--home-region-separator)}
.home-region-result{padding:var(--home-space-3) 0}
.home-region-result h4{margin:0;font-size:var(--home-region-font-size-result);line-height:1.5;font-weight:600;overflow-wrap:anywhere}
.home-region-result h4 a{color:var(--home-region-text);text-decoration:none}
.home-region-result h4 a:hover{color:var(--home-region-brand);text-decoration:underline;text-underline-offset:3px}
.home-region-result dl{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:var(--home-space-3) var(--home-space-4);margin:var(--home-space-2) 0 0;color:var(--home-region-muted);font-size:var(--home-region-font-size-detail);line-height:1.5}
.home-region-result dl div{display:flex;min-width:0;gap:var(--home-space-2)}
.home-region-result dt{flex-shrink:0;color:var(--home-region-accent)}
.home-region-result dd{min-width:0;margin:0;color:var(--home-region-text);overflow-wrap:anywhere}
.home-region-pagination{display:flex;align-items:center;justify-content:center;gap:var(--home-space-2);border-top:var(--home-region-line-width) solid var(--home-region-separator);padding-top:var(--home-space-3)}
.home-region-pagination button:disabled{background:var(--home-region-disabled-surface);color:var(--home-region-disabled-text);cursor:not-allowed}
.home-region-pagination span{color:var(--home-region-muted);font-size:var(--home-region-font-size-control);font-variant-numeric:tabular-nums}
.home-transactions [role=tablist]{margin-top:0!important;padding-inline:22px}
.home-transactions [role=tabpanel]:not([hidden]){padding:4px 22px 18px}
.home-transactions [role=tabpanel] a{min-height:48px;padding:10px 0;border:0;border-bottom:1px solid var(--home-separator);color:var(--home-text);font-size:15px}
.home-transactions [role=tabpanel] a:hover{color:var(--home-brand)}
.home-transactions [role=tabpanel] a:focus-visible{outline:2px solid var(--home-brand);outline-offset:2px}
.home-guide{scroll-margin-top:8px}.home-guide>.home-section-heading{padding-inline:22px}.home-online-title{padding:14px 22px 0}
.home-guide-articles{margin:0;padding:0;list-style:none}
.home-guide-articles>li{border-bottom:1px solid var(--home-separator)}
.home-guide-article summary{display:flex;min-height:46px;align-items:baseline;gap:9px;padding:10px 22px;color:var(--home-text);font-size:14px;line-height:1.5;cursor:pointer}
.home-guide-article summary:hover,.home-guide-article[open]>summary{color:var(--home-brand)}
.home-guide-article summary:active{background:var(--home-region-hover)}
.home-guide-article summary:focus-visible{outline:2px solid var(--home-brand);outline-offset:-2px}
.home-guide-topic{flex:none;color:var(--home-muted);font-size:12px;line-height:1.6}
.home-guide-question{min-width:0;font-weight:550;overflow-wrap:anywhere}
.home-guide-article[open] .home-guide-topic{color:var(--home-brand)}
.home-guide-article-content{padding:0 22px 16px 40px;color:var(--home-text)}
.home-guide-article-content section+section{margin-top:10px;border-top:1px solid var(--home-separator);padding-top:10px}
.home-guide-article-content h3{margin:0;color:var(--home-text);font-size:14px;font-weight:600;line-height:1.5}
.home-guide-article-content p{margin:4px 0 0;color:var(--home-muted);font-size:13px;line-height:1.65;overflow-wrap:anywhere}
.home-guide-article-content nav{display:flex;flex-wrap:wrap;gap:8px 16px;margin-top:12px}
.home-guide-article-content nav a{color:var(--home-brand);font-size:13px;line-height:1.6;text-decoration:none}
.home-guide-article-content nav a:hover{text-decoration:underline;text-underline-offset:3px}
.home-guide-article-content nav a:focus-visible{outline:2px solid var(--home-brand);outline-offset:2px}
.home-transactions [role=tablist]{margin-top:12px!important}
.home-guidance-column{display:grid;min-width:0;gap:var(--home-layout-gap)}
.home-news{padding-inline:22px}
.home-news-list{margin:0;padding:0;list-style:none}
.home-news-list li{border-bottom:1px solid var(--home-separator)}
.home-news-list a{display:flex;min-height:56px;align-items:baseline;justify-content:space-between;gap:16px;padding:12px 0;color:var(--home-text);font-size:15px;line-height:1.6;text-decoration:none}
.home-news-list a:hover{color:var(--home-brand)}
.home-news-list a>div{display:grid;min-width:0;flex:1;gap:2px}
.home-news-list small{color:var(--home-muted);font-size:12px;line-height:1.35}
.home-news-list span{overflow-wrap:anywhere}
.home-news-list time{flex-shrink:0;color:var(--home-muted);font-size:12px;white-space:nowrap}
.home-news-note{margin-top:12px;color:var(--home-muted);font-size:12px}
.home-source-band{border-top:1px solid var(--home-border);background:var(--home-surface)}
.home-source-content{display:flex;align-items:center;justify-content:space-between;gap:32px;padding-block:24px 18px}
.home-source-content h2{margin:0;color:var(--home-text);font-size:21px;font-weight:600;line-height:1.4}
.home-source-content p{margin:8px 0 0;color:var(--home-muted);font-size:14px;line-height:1.6}
.home-source-stats{display:flex;flex-shrink:0;gap:36px}
.home-source-stats strong{color:var(--home-brand);font-size:26px;font-weight:600;line-height:1.3}
.home-source-stats small{display:block;margin-top:5px;color:var(--home-muted);font-size:12px;font-weight:400}
.home-source-foot{display:flex;justify-content:space-between;gap:12px;padding-block:12px 20px;border-top:1px solid var(--home-separator);color:var(--home-muted);font-size:12px;line-height:1.6}
.home-source-foot nav{display:flex;flex-wrap:wrap;gap:8px 22px}
.home-source-foot a{color:var(--home-brand)}
@media(max-width:1150px){
  .home-hero h1{font-size:32px}
  .home-province-options{grid-template-columns:repeat(5,minmax(0,1fr))}
}
@media(max-width:1000px){
  .home-service-layout{grid-template-columns:minmax(0,1fr)}
  .home-guidance-column{grid-template-columns:repeat(2,minmax(0,1fr));align-items:start}
  .home-province-options{grid-template-columns:repeat(7,minmax(0,1fr))}
  .home-source-stats{display:none}
}
@media(max-width:700px){
  .home-shell{width:94%}
  .home-hero-inner{padding-block:25px 24px}
  .home-hero-copy{width:100%;max-width:540px}
  .home-hero h1{font-size:26px}
  .home-hero-subtitle{max-width:34em;margin-top:7px;font-size:14px}
  .home-search-module{margin-top:15px}
  .home-hero-search{height:48px}
  .home-hero-search input{padding-inline:12px;font-size:14px}
  .home-hero-search button{width:76px;font-size:15px}
  .home-popular-cities{align-items:flex-start;gap:5px;font-size:14px}
  .home-city-shortcuts a{min-height:44px;padding-inline:10px}
  .home-popular-cities-label{width:100%}
  .home-shortcuts{padding-block:12px}
  .home-shortcuts li+li{border-left:1px solid var(--home-separator)}
  .home-shortcuts a{min-height:78px;flex-direction:column;gap:5px;padding:7px 3px;text-align:center}
  .home-shortcuts svg{width:29px;height:29px}
  .home-shortcuts span{display:block}
  .home-shortcuts strong{font-size:12px;line-height:1.35}
  .home-shortcuts small{display:none}
  .home-main-content{padding-block:14px 28px}
  .home-service-layout,.home-guidance-column{grid-template-columns:minmax(0,1fr);gap:14px}
  .home-regions{padding-inline:12px}
  .home-section-heading{min-height:54px}
  .home-section-heading h2{font-size:20px}
  .home-section-heading>a{font-size:13px}
  .home-province-options{grid-template-columns:repeat(4,minmax(0,1fr))}
  .home-region-row{grid-template-columns:var(--home-region-label-width-narrow) minmax(0,1fr);gap:var(--home-space-1);padding:var(--home-space-3) var(--home-space-2)}
  .home-region-results{padding-inline:var(--home-space-2)}
  .home-region-results-heading{gap:var(--home-space-2)}
  .home-region-results-heading h3{font-size:15px}
  .home-region-results-heading span{font-size:12px}
  .home-region-result dl{grid-template-columns:minmax(0,1fr);gap:var(--home-space-1)}
  .home-region-error{align-items:flex-start}
  .home-region-error p{min-width:0}
  .home-region-error button{flex-shrink:0}
  .home-region-pagination{gap:var(--home-space-2)}
  .home-region-pagination button{padding-inline:var(--home-space-2)}
  .home-transactions [role=tablist]{padding-inline:14px}
  .home-transactions [role=tabpanel]:not([hidden]){padding-inline:14px}
  .home-online-title{padding-inline:14px}
  .home-guide-article summary{padding-inline:14px}
  .home-guide-article-content{padding-inline:30px 14px}
  .home-news{padding-inline:14px}
  .home-news-list a{font-size:14px}
  .home-source-content{padding-block:20px 14px}
  .home-source-content h2{font-size:19px}
  .home-source-content p{font-size:13px}
  .home-source-foot{flex-wrap:wrap;padding-block:10px 16px}
  .home-source-foot nav{gap:6px 16px}
}
@media(max-width:360px){
  .home-shortcuts strong{font-size:11px}
  .home-region-pagination{gap:4px}
  .home-region-pagination button{padding-inline:6px}
}

.home-service-layout-wide{display:block}
.home-content-hub{margin-top:28px}
.home-content-intro{margin-bottom:14px;padding:14px 0 12px;border-bottom:1px solid #e5ddd6}
.home-content-intro h2{margin:0;color:#302b27;font-size:clamp(23px,2vw,29px);line-height:1.4}
.home-content-intro p{margin:4px 0 0;color:#67574d;font-size:15px}
.home-content-grid{display:grid;grid-template-columns:minmax(150px,188px) minmax(0,1fr);gap:18px;align-items:start}
.home-content-rail{position:sticky;top:calc(var(--site-header-h) + 14px);z-index:5;padding:8px;border:1px solid #eadfd7;border-radius:12px;background:#fff}
.home-content-rail p{padding:6px 9px;margin:0;color:#755b4d;font-size:13px;font-weight:650}
.home-content-rail ol{display:grid;gap:3px;margin:0;padding:0;list-style:none}
.home-content-rail a{position:relative;display:flex;min-height:44px;gap:9px;align-items:center;padding:6px 9px;border-radius:7px;white-space:nowrap;color:#4a3a31;font-size:14px;font-weight:550;text-decoration:none;transition:background-color var(--portal-motion-quick),color var(--portal-motion-quick)}
.home-content-rail a span{color:#856252;font-variant-numeric:tabular-nums;font-size:11px}
.home-content-rail a:is(:hover,[aria-current="true"]){color:#a80f1c;background:#fff1ea}
.home-content-rail a[aria-current="true"]{font-weight:700}
.home-content-rail a[aria-current="true"]::after{position:absolute;left:0;top:10px;bottom:10px;width:2px;border-radius:5px;background:#cf1322;content:''}
.home-content-rail a:focus-visible,.home-hub-section a:focus-visible{outline:2px solid #a80f1c;outline-offset:-2px}
.home-content-column{grid-template-columns:minmax(0,1fr);gap:16px}
.home-hub-section{min-width:0;scroll-margin-top:8px;border:1px solid #eee5de;border-radius:12px;background:#fff}
.home-hub-lead{margin:10px 22px 12px;color:#67574d;font-size:13px;line-height:1.65}
.home-hub-section.home-news>.home-hub-lead,.home-hub-institutions>.home-hub-lead{margin-inline:0}
.home-hub-more{margin:4px 0 10px}
.home-hub-more a{display:inline-flex;min-height:44px;gap:6px;align-items:center;color:#a80f1c;font-size:14px;text-decoration:none}
.home-hub-more a:hover{text-decoration:underline;text-underline-offset:3px}
.home-hub-tags{display:flex;flex-wrap:wrap;gap:8px;padding:12px 0 0}
.home-hub-tags a{flex:none;display:inline-flex;align-items:center;min-height:44px;padding:4px 12px;border-radius:8px;background:#fff4ed;color:#884234;text-decoration:none;font-size:14px}
.home-hub-tags a:hover{background:#fae5dc;color:#a80f1c}
.home-hub-institutions{padding-inline:22px}
.home-hub-cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;padding:14px 0}
.home-hub-cards a{display:grid;gap:4px;align-content:center;min-height:82px;padding:12px;border:1px solid #eee1d7;border-radius:9px;color:#49362e;background:#fffaf6;text-decoration:none;transition:background-color var(--portal-motion-quick),border-color var(--portal-motion-quick),color var(--portal-motion-quick)}
.home-hub-cards a:hover{background:#fff0e7;border-color:#e5b8a9;color:#a80f1c}
.home-hub-cards strong{font-size:15px}
.home-hub-cards span{font-size:13px;color:#6a574a}
.home-hub-institutions .home-transactions{border-top:1px solid #eee5de;padding-top:3px}
.home-hub-institutions .home-online-title,.home-hub-institutions .home-transactions [role=tablist],.home-hub-institutions .home-transactions [role=tabpanel]:not([hidden]){padding-inline:0}
@media (max-width:767px){
 .home-content-hub{margin-top:16px}
 .home-content-grid{grid-template-columns:minmax(0,1fr);gap:10px}
 .home-content-rail{top:var(--site-header-h);padding:4px;box-shadow:0 3px 10px rgba(77,43,24,.06);border-radius:8px}
 .home-content-rail p,.home-content-rail a span{display:none}
 .home-content-rail ol{display:flex;gap:2px}
 .home-content-rail li{flex:1 1 auto;min-width:0}
 .home-content-rail a{justify-content:center;text-align:center;gap:0;padding:3px;font-size:12px;line-height:1.3;white-space:normal}
 .home-hub-section{scroll-margin-top:47px}
 .home-hub-lead{margin-inline:14px}
 .home-hub-institutions{padding-inline:14px}
}
@media (max-width:480px){
 .home-hub-cards{grid-template-columns:minmax(0,1fr);gap:6px}
 .home-hub-cards a{min-height:62px;padding:8px 12px}
 .home-hub-section.home-news{padding-inline:14px}
 .home-hub-section .home-news-list a{flex-wrap:wrap;gap:5px 12px}
 .home-hub-section .home-news-list a>div{flex-basis:76%}
}


.home-content-hub{scroll-margin-top:14px}
.home-content-grid{overflow-anchor:none}
.home-content-rail a strong{font:inherit}
.home-content-rail a b{display:none}
.home-channel-toolbar{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:0 12px;border:1px solid #eddfd6;border-radius:10px;background:#fffaf7;color:#684e43;font-size:13px}
.home-channel-toolbar a{display:inline-flex;gap:5px;align-items:center;min-height:44px;white-space:nowrap;color:#991923;font-weight:700;text-decoration:none}
.home-channel-toolbar a:hover{text-decoration:underline}
.home-channel-toolbar a:focus-visible{outline:2px solid #a81826;outline-offset:2px}
.home-content-column{display:grid;gap:8px;min-width:0}
.home-channel-view{min-width:0;animation:home-channel-in 170ms ease-out both}
@keyframes home-channel-in{from{opacity:.72;transform:translateY(4px)}to{opacity:1;transform:none}}
.home-channel-resource-cards{grid-template-columns:repeat(2,minmax(0,1fr))}
.home-channel-inner{width:min(900px,calc(100% - 32px));padding-block:24px 36px}
.home-channel-inner>nav{display:flex;gap:8px;align-items:center;color:#634a3f;font-size:14px}
.home-channel-inner>nav a{display:inline-grid;place-items:center;min-height:44px;color:#981723}
.home-channel-inner>h1{margin:8px 0;font-size:clamp(24px,4vw,36px);color:#352620}
.home-channel-inner>p{margin:0 0 18px;color:#644b40}
@media(max-width:767px){
 .home-content-rail a strong{display:none}
 .home-content-rail a b{display:block;font:inherit;white-space:nowrap}
}
@media(max-width:480px){.home-channel-resource-cards{grid-template-columns:minmax(0,1fr)}}
@media(prefers-reduced-motion:reduce){.home-channel-view{animation:none}}


.home-region-selector .home-province-choice,.home-region-selector .home-city-choice{display:inline-flex;align-items:center;justify-content:center;text-decoration:none}
.home-region-selector .home-city-choice[aria-current=location]{background:var(--home-region-brand);border-color:var(--home-region-brand);color:var(--home-region-on-brand);font-weight:650}
.home-region-selector .home-city-choice[aria-current=location]:hover{background:var(--home-region-brand-hover)}
.home-region-selector .home-province-choice[data-previewed=true]{background:var(--home-region-brand);color:var(--home-region-on-brand)}
@media(hover:hover){
  .home-region-selector .home-province-choice:hover:not([data-previewed=true]){background:var(--home-region-hover)}
  .home-region-selector .home-province-choice:active{background:var(--home-region-brand-hover);color:var(--home-region-on-brand)}
}
@media(prefers-reduced-motion:no-preference){
  .home-region-selector .home-city-options{animation:home-city-list-enter 150ms ease-out both}
}
@keyframes home-city-list-enter{from{opacity:.75}to{opacity:1}}
.home-content-primary{display:contents}
.home-editorial-rail{display:grid;gap:11px;min-width:0;align-content:start}
.home-side-card{min-width:0;padding:12px 13px 10px;border:1px solid #eadfd7;border-radius:12px;background:#fff;box-shadow:0 1px 2px #49281706}
.home-side-heading{display:flex;min-height:36px;justify-content:space-between;align-items:center;gap:8px;padding:0 0 5px;border-bottom:1px solid #f0e7e0}
.home-side-heading h3{display:flex;align-items:center;gap:7px;margin:0;color:#352820;font-size:16px;line-height:1.4}
.home-side-heading h3 svg{flex:none;color:#a9222b}
.home-side-heading>a{display:flex;align-items:center;gap:3px;min-height:32px;flex:none;color:#82544a;font-size:12px;font-weight:650;text-decoration:none}
.home-side-heading>a:hover{color:#9a1721;text-decoration:underline}
.home-side-destinations,.home-side-links{margin:0;padding:0;list-style:none}
.home-side-destinations{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px;margin-top:8px}
.home-side-destinations a{display:flex;align-items:center;justify-content:flex-start;gap:6px;min-height:55px;min-width:0;padding:5px 7px;border:1px solid #f1e4da;border-radius:8px;background:#fcf7f3;text-decoration:none;color:#574037;transition:border-color var(--portal-motion-quick),background-color var(--portal-motion-quick),color var(--portal-motion-quick)}
.home-side-destinations svg{color:#a9222b;flex:none}
.home-side-destinations strong,.home-side-destinations small{display:block;line-height:1.42}
.home-side-destinations strong{font-size:13px;color:#4a3028}
.home-side-destinations small{font-size:11px;color:#6f574d}
.home-side-links li+li{border-top:1px solid #f1e8e2}
.home-side-links a{display:flex;align-items:center;gap:6px;min-height:43px;padding:5px;border-radius:6px;text-decoration:none;color:#44372f;transition:background-color var(--portal-motion-quick),color var(--portal-motion-quick)}
.home-side-links a>span{min-width:0;font-size:13px;line-height:1.45;overflow-wrap:anywhere}
.home-side-links a :is(time,small){flex:none;color:#765447;font-size:11px;font-weight:550}
.home-side-links a small{padding:2px 4px;border-radius:4px;background:#f9eee7}
.home-side-recent a time{margin-inline-start:auto;white-space:nowrap}
.home-side-destinations a:hover,.home-side-links a:hover{background:#fff0e8;border-color:#ebc9bd;color:#9b1723}
.home-editorial-rail a:focus-visible,.home-channel-scroll:focus-visible{outline:2px solid #a81826;outline-offset:2px}
.home-content-column-shell{min-width:0}
.home-channel-scroll{min-width:0;border:1px solid #eadfd7;border-radius:12px;background:white}
.home-channel-scroll .home-hub-section{border:0;box-shadow:none}
.home-channel-scroll .home-channel-view{display:grid}
.home-channel-scroll .home-hub-section>ul{margin-bottom:4px}
@media(min-width:960px){
 .home-content-grid{grid-template-columns:minmax(140px,165px) minmax(0,1fr) minmax(275px,30%);gap:14px}
 .home-content-column-shell{position:relative;align-self:stretch}
 .home-content-column-shell .home-content-column{position:absolute;inset:0;display:grid;grid-template-rows:max-content minmax(0,1fr);align-items:stretch}
 .home-channel-scroll{overflow:auto;scrollbar-width:thin;scrollbar-color:#d6bbae transparent;min-height:0}
 .home-channel-scroll .home-channel-view{min-height:100%}
 .home-channel-scroll .home-hub-section{height:100%}.home-channel-scroll .home-hub-section.home-news{display:flex;flex-direction:column}.home-channel-scroll .home-news-list{display:grid;flex:1;align-content:space-evenly}
}
@media(max-width:959px){
 .home-editorial-rail{grid-column:2/-1;grid-template-columns:repeat(2,minmax(0,1fr))}
}
@media(max-width:767px){
 .home-editorial-rail{grid-column:auto}
 .home-content-primary{display:grid;gap:10px;min-width:0}
}
@media(max-width:560px){
 .home-editorial-rail{grid-template-columns:minmax(0,1fr)}
 .home-side-heading>a{min-height:44px}
 .home-side-links a{min-height:44px}
}

.home-channel-scroll:has(.home-channel-view:is([data-channel=kepu],[data-channel=jigou],[data-channel=baozhang],[data-channel=feiyong])){background:transparent;border:0}
.home-channel-scroll .home-channel-view:is([data-channel=kepu],[data-channel=jigou],[data-channel=baozhang],[data-channel=feiyong])>.home-hub-section{align-self:start;height:auto;border:1px solid #eadfd7;padding-bottom:13px}
.home-topic-block{margin:14px 0 0;padding:12px;border:1px solid #eee3da;border-radius:10px;background:#fdf9f6;color:#49382e}
.home-topic-block h3{margin:0 0 6px;color:#3c2c24;font-size:16px;line-height:1.4}
.home-topic-block p{margin:0;font-size:13px;line-height:1.6;color:#675044}
.home-topic-steps{list-style:none;margin:0;padding:0;display:grid;gap:0}
.home-topic-steps li{display:grid;grid-template-columns:24px minmax(0,1fr);align-items:start;gap:7px;padding:6px 0}
.home-topic-steps li+li{border-top:1px solid #efe4dc}
.home-topic-steps li>span{display:grid;place-items:center;width:22px;height:22px;margin-top:2px;background:#f4e1d8;border-radius:6px;color:#921d28;font-size:11px;font-weight:750}
.home-topic-steps li a{display:inline-flex;align-items:center;gap:5px;min-height:28px;color:#8a1822;font-size:14px;font-weight:700;text-decoration:none}
.home-topic-steps li a:hover{text-decoration:underline}
.home-budget-fields{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin-top:9px}
.home-budget-fields label{display:block;color:#523d34;font-size:13px;font-weight:700}
.home-budget-fields label small{font-size:11px;font-weight:500}
.home-budget-fields input{width:100%;min-width:0;min-height:42px;margin-top:4px;padding:5px 8px;border:1px solid #e2cfc1;border-radius:7px;background:white;color:#382921;font-size:14px}
.home-budget-actions{display:flex;gap:7px;margin-top:8px}
.home-budget-actions button{min-height:38px;border:1px solid #e5cbbb;border-radius:7px;padding:4px 13px;color:#8a1822;background:white;font-weight:650}
.home-budget-actions button[type=submit]{border-color:#a81826;background:#a81826;color:white}
.home-budget-actions button:hover{filter:brightness(.96)}
.home-budget button:focus-visible,.home-budget input:focus-visible{outline:2px solid #a81826;outline-offset:1px}
.home-budget-result{display:flex;flex-wrap:wrap;gap:8px 16px;margin-top:9px;font-size:13px;color:#674b40}
.home-budget-result strong{color:#921d28}
@media(max-width:520px){.home-budget-fields{grid-template-columns:minmax(0,1fr)}.home-budget-actions button,.home-budget-fields input,.home-topic-steps li a{min-height:44px}}

`;

export const homeRegionInteractionStyles = `
.home-page{--home-region-on-brand:#fff;--home-region-error:#9b1c1c;--home-region-disabled-text:#8d8882;--home-region-disabled-surface:#f4f1ed;--home-region-pressed:#f4dfcc;--home-region-line-width:1px;--home-region-focus-width:2px;--home-region-focus-offset:2px;--home-region-touch-target:44px;--home-region-label-width:70px;--home-region-label-width-narrow:34px;--home-region-city-list-max-height:144px;--home-region-city-choice-min-width:3.5em;--home-region-font-size-label:15px;--home-region-font-size-control:14px;--home-region-font-size-heading:17px;--home-region-font-size-detail:13px;--home-region-font-size-result:16px;--home-space-1:4px;--home-space-2:8px;--home-space-3:12px;--home-space-4:16px}
.home-province-choice:active:not([aria-pressed=true]),.home-city-choice:active:not([aria-pressed=true]){background:var(--home-region-pressed);color:var(--home-region-brand)}
.home-province-choice:active[aria-pressed=true],.home-city-choice:active[aria-pressed=true]{background:var(--home-region-brand-hover)}
.home-province-choice:disabled,.home-city-choice:disabled,.home-region-error button:disabled,.home-region-pagination button:disabled{color:var(--home-region-disabled-text);background:var(--home-region-disabled-surface);cursor:not-allowed}
.home-region-result h4 a:active{color:var(--home-region-brand-hover)}
.home-region-error p{color:var(--home-region-error)}
`;
