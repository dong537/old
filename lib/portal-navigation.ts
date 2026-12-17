import { logicalPathname } from './site-path';

/** Explicit public paths; attachments, API paths, legacy redirects, and unknown destinations stay native. */
export const portalRoutes = [
  '/', '/anquan/', '/butie/', '/corrections/', '/guangdong/jigou/', '/guangdong/zhuti/',
  '/guangdong/zhuti/detail/', '/guangzhou/', '/guangzhou/changhuxian/', '/guangzhou/duibi/',
  '/guangzhou/jigou/', '/guangzhou/shangmen/', '/login/', '/quanguo/bangdan/',
  '/quanguo/banshi/', '/quanguo/cankao/', '/quanguo/cankao/detail/', '/quanguo/changhuxian/',
  '/quanguo/duibi/', '/quanguo/gongshang/', '/quanguo/gongshang/detail/', '/quanguo/jiage/',
  '/quanguo/laiyuan/', '/quanguo/laiyuan/detail/', '/quanguo/pingtai/', '/quanguo/shangmen/',
  '/quanguo/shequ/', '/quanguo/zhuti/', '/quanguo/zhuti/detail/', '/rencai/', '/rules/',
  '/xuanti/', '/zhengce/', '/lanmu/zixun/', '/lanmu/zhengce/', '/lanmu/kepu/', '/lanmu/jigou/',
  '/lanmu/baozhang/', '/lanmu/feiyong/',
] as const;

const known = new Set<string>(portalRoutes);
const dynamic = /^\/(?:quanguo\/(?:pingtai|laiyuan\/jigou)|guangzhou\/(?:jigou|shangmen)|guangdong\/jigou|zhengce)\/[a-z0-9_-]+\/$/i;
const province = /^\/quanguo\/cankao\/sheng\/[a-z0-9-]+(?:\/page\/[1-9]\d{0,5})?\/$/;
const slash = (pathname: string) => pathname.endsWith('/') ? pathname : pathname+'/';

export function portalNavigationHref(href: string, currentHref: string): string | null {
  let current:URL, next:URL;
  try { current = new URL(currentHref); next = new URL(href,current); } catch { return null; }
  if (!/^https?:$/.test(next.protocol) || next.origin!==current.origin || next.username || next.password) return null;
  const currentPath=slash(logicalPathname(current.pathname));
  const nextPath=slash(logicalPathname(next.pathname));
  if (currentPath===nextPath || (!known.has(nextPath) && !dynamic.test(nextPath) && !province.test(nextPath))) return null;
  return nextPath+next.search+next.hash;
}
