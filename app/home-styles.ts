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
.home-hero-subtitle{margin:10px 0 0;color:#735c4d;font-size:16px;line-height:1.6}
.home-search-module{margin-top:22px}
.home-hero-search{display:flex;width:100%;height:52px;overflow:hidden;border:1px solid #d4a47e;background:var(--home-surface)}
.home-hero-search:focus-within{outline:2px solid var(--home-brand);outline-offset:3px}
.home-hero-search input{flex:1;min-width:0;border:0;outline:0;background:var(--home-surface);padding-inline:16px;font-size:16px}
.home-hero-search button{width:104px;flex-shrink:0;background:var(--home-brand);color:#fff;font-size:16px;font-weight:600}
.home-hero-search button:hover{background:var(--home-brand-hover)}
.home-popular-cities{display:flex;flex-wrap:wrap;align-items:center;gap:4px 15px;margin-top:12px;color:#735c4d;font-size:14px;line-height:1.6}
.home-popular-cities span{color:#8c6b56}
.home-popular-cities a{color:#6d4a36;text-decoration:none}
.home-popular-cities a:hover{text-decoration:underline;text-underline-offset:3px}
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
.home-regions,.home-guide,.home-news{min-width:0;background:var(--home-surface)}
.home-regions{padding-inline:22px}
.home-section-heading{display:flex;min-height:62px;align-items:center;justify-content:space-between;gap:16px;border-bottom:1px solid var(--home-separator)}
.home-section-heading h2{margin:0;color:var(--home-text);font-size:22px;font-weight:650;line-height:1.4}
.home-section-heading>a{display:flex;min-height:44px;align-items:center;color:var(--home-muted);font-size:14px;text-decoration:none}
.home-section-heading>a:hover{color:var(--home-brand)}
.home-region-content{margin-top:0;border:0;background:var(--home-region-surface)}
.home-region-row{display:grid;grid-template-columns:var(--home-region-label-width) minmax(0,1fr);gap:var(--home-space-3);padding:var(--home-space-3) var(--home-space-2)}
.home-region-row h3{margin:0;padding:var(--home-space-1) 0;color:var(--home-region-accent);font-size:var(--home-region-font-size-label);font-weight:600}
.home-province-options{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:var(--home-space-1)}
.home-province-choice,.home-city-choice{display:inline-flex;min-width:0;min-height:var(--home-region-touch-target);align-items:center;justify-content:center;border:0;background:transparent;padding:var(--home-space-1);color:var(--home-region-text);font-size:var(--home-region-font-size-control);line-height:1.35;text-align:center;overflow-wrap:anywhere;cursor:pointer}
.home-province-choice[aria-pressed=true],.home-city-choice[aria-pressed=true]{background:var(--home-region-brand);color:var(--home-region-on-brand)}
.home-province-choice:hover:not([aria-pressed=true]),.home-city-choice:hover:not([aria-pressed=true]){background:var(--home-region-hover);color:var(--home-region-brand)}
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
.home-guide [role=tablist]{margin-top:0!important;padding-inline:22px}
.home-guide [role=tabpanel]:not([hidden]){padding:4px 22px 18px}
.home-guide [role=tabpanel] a{min-height:48px;padding:10px 0;border:0;border-bottom:1px solid var(--home-separator);color:var(--home-text);font-size:15px}
.home-guide [role=tabpanel] a:hover{color:var(--home-brand)}
.home-guide [role=tabpanel] a:focus-visible{outline:2px solid var(--home-brand);outline-offset:2px}
.home-online-title{padding:14px 22px 0}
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
.home-guide [role=tablist]{margin-top:12px!important}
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
  .home-popular-cities{gap:3px 10px;font-size:13px}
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
  .home-guide [role=tablist]{padding-inline:14px}
  .home-guide [role=tabpanel]:not([hidden]){padding-inline:14px}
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
`;

export const homeRegionInteractionStyles = `
.home-page{--home-region-on-brand:#fff;--home-region-error:#9b1c1c;--home-region-disabled-text:#8d8882;--home-region-disabled-surface:#f4f1ed;--home-region-pressed:#f4dfcc;--home-region-line-width:1px;--home-region-focus-width:2px;--home-region-focus-offset:2px;--home-region-touch-target:44px;--home-region-label-width:70px;--home-region-label-width-narrow:34px;--home-region-city-list-max-height:144px;--home-region-city-choice-min-width:3.5em;--home-region-font-size-label:15px;--home-region-font-size-control:14px;--home-region-font-size-heading:17px;--home-region-font-size-detail:13px;--home-region-font-size-result:16px;--home-space-1:4px;--home-space-2:8px;--home-space-3:12px;--home-space-4:16px}
.home-province-choice:active:not([aria-pressed=true]),.home-city-choice:active:not([aria-pressed=true]){background:var(--home-region-pressed);color:var(--home-region-brand)}
.home-province-choice:active[aria-pressed=true],.home-city-choice:active[aria-pressed=true]{background:var(--home-region-brand-hover)}
.home-province-choice:disabled,.home-city-choice:disabled,.home-region-error button:disabled,.home-region-pagination button:disabled{color:var(--home-region-disabled-text);background:var(--home-region-disabled-surface);cursor:not-allowed}
.home-region-result h4 a:active{color:var(--home-region-brand-hover)}
.home-region-error p{color:var(--home-region-error)}
`;
