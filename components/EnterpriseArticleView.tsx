'use client';

import { useEffect, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import type { EnterpriseArticle, EnterpriseArticleManifest } from '@/lib/enterprise-article-types';
import {
  enterpriseArticleHref, enterpriseArticleListHref, findEnterpriseArticleCity, loadEnterpriseArticle,
  loadEnterpriseArticleIndex, loadEnterpriseArticleManifest, safeEnterpriseArticleReturnPath,
} from '@/lib/enterprise-article-search';
import { sitePath } from '@/lib/site-path';
import { isQccStatusCaution } from '@/lib/qcc-search';
import { InstitutionCitationPanel } from '@/components/InstitutionCitationPanel';
import { correctionFormHref } from '@/lib/correction-channel';

type ArticleState =
  | { status: 'loading' }
  | { status: 'invalid' }
  | { status: 'notfound' }
  | { status: 'error'; message: string }
  | { status: 'ready'; manifest: EnterpriseArticleManifest; article: EnterpriseArticle; lookupKey: string };

export function EnterpriseArticleContent({ manifest, article, provinceSlug, citySlug, from }: {
  manifest: EnterpriseArticleManifest; article: EnterpriseArticle; provinceSlug: string; citySlug: string; from: string | null;
}) {
  const backHref = safeEnterpriseArticleReturnPath(from) === '/quanguo/zhuti/wenzhang/'
    ? enterpriseArticleListHref({ province: provinceSlug, city: citySlug }) : safeEnterpriseArticleReturnPath(from);
  const archiveHref = '/quanguo/zhuti/detail/?' + new URLSearchParams({ province: provinceSlug, city: citySlug, id: article.id });
  const toc = <ol className="mb-0 mt-3 space-y-2 pl-5 text-sm leading-6">{article.sections.map((section, index) =>
    <li key={index}><a href={'#enterprise-section-' + index} className="break-words font-medium text-brand underline-offset-4 hover:underline">{section.heading}</a></li>)}</ol>;
  return <div className="min-w-0">
    <nav aria-label="面包屑" className="mb-5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] text-sub">
      <a href={sitePath('/quanguo/zhuti/')} className="text-brand">全国登记主体候选</a><span aria-hidden="true">/</span>
      <a href={sitePath(backHref)} className="text-brand">企业登记资料说明</a><span aria-hidden="true">/</span>
      <span aria-current="page" className="min-w-0 break-words">{article.name}</span>
    </nav>
    <div className="grid min-w-0 gap-5 lg:grid-cols-[minmax(0,1fr)_280px] lg:items-start">
      <article id="enterprise-article" className="min-w-0 border border-line bg-white p-5 sm:p-7 lg:p-8">
        <header className="border-b border-hair pb-5 text-center">
          <p className="m-0 text-[13px] font-semibold text-brand">企业登记资料说明</p>
          <h1 className="mx-auto mb-0 mt-3 max-w-[720px] break-words text-[25px] font-bold leading-[1.4] text-ink sm:text-[30px]">{article.title}</h1>
          <div className="mt-5 flex flex-wrap justify-center gap-x-5 gap-y-1 text-[12px] leading-6 text-sub">
            <span>整理：{article.authorLabel}</span>
            <span>发布：<time dateTime={article.publishedAt}>{article.publishedAt}</time></span>
            {article.updatedAt !== article.publishedAt && <span>更新：<time dateTime={article.updatedAt}>{article.updatedAt}</time></span>}
            <span>来源快照：<time dateTime={article.evidenceAsOf}>{article.evidenceAsOf}</time></span>
          </div>
        </header>
        <p className="mb-0 mt-5 bg-page px-4 py-4 text-[15px] leading-7 text-body sm:px-5">{article.summary}</p>
        <p className="mb-0 mt-4 border-l-[3px] border-caution-line bg-caution-bg px-4 py-3 text-sm leading-6 text-caution">本站资料整理，不代表专家审核、服务评级或实地探访。登记主体不等于备案养老机构；登记快照不能确认当前在营、服务能力或具体场所的运营关系。</p>
        {isQccStatusCaution(article.registrationStatus) && <p className="mb-0 mt-3 border border-caution-line bg-caution-bg px-4 py-3 text-sm leading-6 text-caution" role="status">来源快照的登记状态为“{article.registrationStatus}”。请先核对最新登记信息及实际服务主体，勿据此判断当前可提供服务。</p>}
        <details className="mt-5 border border-line bg-page px-4 py-3 lg:hidden">
          <summary className="min-h-11 cursor-pointer py-2 font-semibold text-brand">本文目录</summary>
          <nav aria-label="文章目录" className="pb-2">{toc}</nav>
        </details>
        <div className="mt-7 space-y-8">{article.sections.map((section, sectionIndex) =>
          <section key={sectionIndex} aria-labelledby={'enterprise-section-' + sectionIndex}>
            <h2 id={'enterprise-section-' + sectionIndex} tabIndex={-1} className="mb-0 scroll-mt-24 break-words border-l-4 border-brand pl-3 text-xl font-semibold leading-8 text-ink">{section.heading}</h2>
            <div className="mt-3 space-y-4">{section.paragraphs.map((paragraph, paragraphIndex) =>
              <p key={paragraphIndex} className="mb-0 whitespace-pre-wrap break-words text-[15px] leading-7 text-body">{paragraph}{' '}<a href="#enterprise-source" aria-label="查看来源：企查查导出快照" className="ml-1 whitespace-nowrap text-sm text-brand underline-offset-4 hover:underline">[1]</a></p>)}</div>
          </section>)}</div>
        <section id="enterprise-source" tabIndex={-1} aria-labelledby="enterprise-source-heading" className="mt-10 min-w-0 scroll-mt-24 border-t border-line pt-6">
          <h2 id="enterprise-source-heading" className="m-0 text-xl font-semibold">资料来源</h2>
          <InstitutionCitationPanel citation={{ name: article.name, sourceName: '企查查高级搜索导出快照', sourceDate: article.evidenceAsOf, detailPath: sitePath(enterpriseArticleHref(provinceSlug, citySlug, article.id)) }} />
          <p className="mb-0 mt-3 break-words text-sm leading-6 text-body">真实资料来源：企查查高级搜索导出快照。资料日期：<time dateTime={article.evidenceAsOf}>{article.evidenceAsOf}</time>。该日期不代表当前登记状态。</p>
          <p className="mb-0 mt-3 text-sm text-sub">原始资料没有提供可公开访问的逐条链接；可通过下方登记档案核对本站展示的来源信息。</p>
          <div className="mt-4 flex flex-wrap gap-x-5 gap-y-2 text-sm font-semibold"><a href={sitePath(archiveHref)} className="inline-flex min-h-11 items-center text-brand underline-offset-4 hover:underline">核对完整登记档案 →</a><a href={correctionFormHref({ institutionName: article.name, recordId: article.id, pageUrl: sitePath(enterpriseArticleHref(provinceSlug, citySlug, article.id)) })} className="inline-flex min-h-11 items-center text-brand underline-offset-4 hover:underline">填写资料纠错表单 →</a></div>
        </section>
        <a href={sitePath(backHref)} className="mt-6 inline-flex min-h-11 max-w-full items-center break-words border-t border-line pt-4 font-semibold text-brand underline-offset-4 hover:underline">← 返回企业资料文章列表</a>
      </article>
      <aside aria-label="文章辅助信息" className="min-w-0 space-y-5">
        <section className="min-w-0 border border-line bg-white p-5" aria-labelledby="enterprise-identity-heading">
          <h2 id="enterprise-identity-heading" className="m-0 border-b border-hair pb-3 text-lg font-semibold">登记主体</h2>
          <p className="mb-0 mt-4 break-words font-semibold leading-7 text-ink">{article.name}</p>
          <p className="mb-0 mt-1 break-words text-sm leading-6 text-sub">{article.province} · {article.city}{article.district ? ' · ' + article.district : ''}</p>
          <dl className="mb-0 mt-3 text-sm leading-6"><dt className="text-sub">统一社会信用代码</dt><dd className="m-0 break-all font-mono">{article.creditCode}</dd><dt className="mt-2 text-sub">快照登记状态</dt><dd className="m-0 break-words">{article.registrationStatus || '导出未提供'}</dd></dl>
          <a href={sitePath(archiveHref)} className="mt-4 inline-flex min-h-11 max-w-full items-center break-words border border-brand px-4 py-2 text-sm font-semibold text-brand underline-offset-4 hover:bg-brand-tint hover:underline">查看完整登记档案 →</a>
        </section>
        <nav aria-label="文章目录" className="hidden border border-line bg-white p-5 lg:block"><h2 className="m-0 border-b border-hair pb-3 text-lg font-semibold">本文目录</h2>{toc}</nav>
      </aside>
    </div>
  </div>;
}

export function EnterpriseArticleView() {
  const params = useSearchParams();
  const provinceSlug = params.get('province') ?? '';
  const citySlug = params.get('city') ?? '';
  const id = params.get('id') ?? '';
  const lookupKey = provinceSlug + ':' + citySlug + ':' + id;
  const [state, setState] = useState<ArticleState>({ status: 'loading' });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!/^[a-z0-9-]{1,80}$/.test(provinceSlug) || !/^[a-z0-9-]{1,80}$/.test(citySlug) || !/^qcc-n-[a-f0-9]{20}$/.test(id)) {
      setState({ status: 'invalid' });
      return;
    }
    const controller = new AbortController();
    setState({ status: 'loading' });
    const load = async () => {
      const manifest = await loadEnterpriseArticleManifest(controller.signal);
      if (!findEnterpriseArticleCity(manifest, provinceSlug, citySlug)) {
        if (!controller.signal.aborted) setState({ status: 'invalid' });
        return;
      }
      const index = await loadEnterpriseArticleIndex(manifest, provinceSlug, citySlug, controller.signal);
      const article = await loadEnterpriseArticle(manifest, index, id, controller.signal);
      if (!controller.signal.aborted) setState(article ? { status: 'ready', manifest, article, lookupKey } : { status: 'notfound' });
    };
    void load().catch(error => {
      if (!controller.signal.aborted) setState({ status: 'error', message: error instanceof Error ? error.message : '企业资料文章读取失败。' });
    });
    return () => controller.abort();
  }, [provinceSlug, citySlug, id, lookupKey, attempt]);
  if (state.status === 'loading' || (state.status === 'ready' && state.lookupKey !== lookupKey)) return <div className="notice" role="status">正在加载企业登记资料说明…</div>;
  if (state.status === 'invalid' || state.status === 'notfound') return <div className="notice" role="alert"><h1 className="m-0 text-xl font-semibold">{state.status === 'invalid' ? '地区或主体 ID 无效' : '未找到企业资料文章'}</h1><p className="mt-2 text-body">请从企业资料文章列表重新选择记录。</p><a href={sitePath('/quanguo/zhuti/wenzhang/')} className="inline-flex min-h-11 items-center font-semibold">返回文章列表 →</a></div>;
  if (state.status === 'error') return <div className="notice" role="alert"><p className="m-0">{state.message}</p><button type="button" className="btn-outline mt-3" onClick={() => setAttempt(value => value + 1)}>重试读取</button><a href={sitePath('/quanguo/zhuti/wenzhang/')} className="underlink ml-4">返回文章列表</a></div>;
  return <EnterpriseArticleContent manifest={state.manifest} article={state.article} provinceSlug={provinceSlug} citySlug={citySlug} from={params.get('from')} />;
}
