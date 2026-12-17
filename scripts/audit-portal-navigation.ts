import { writeFile } from 'node:fs/promises';
import { portalRoutes } from '../lib/portal-navigation';

const raw=process.argv[2]??'http://127.0.0.1:4327/eldercare/';
const base=new URL(raw);
if (!['127.0.0.1','localhost'].includes(base.hostname) || base.protocol!=='http:' || base.search || base.hash || !base.pathname.endsWith('/')) {
  throw new Error('Audit only runs against the local preview origin.');
}
const paths=[...portalRoutes,'/quanguo/fuwu/','/quanguo/shangmen/?view=records'];
const baseName=base.pathname.slice(0,-1);
function extract(html:string){
  const body=(html.match(/<main\b[^>]*>([\s\S]*?)<\/main>/i)?.[1]??'').replace(/<(?:script|style|template)\b[^>]*>[\s\S]*?<\/(?:script|style|template)>/gi,'');
  return {
    titles:[...body.matchAll(/<h1\b[^>]*>/gi)].length,
    links:[...body.matchAll(/<a\b[^>]*?\bhref=(?:"([^"]*)"|'([^']*)')/gi)].map(m=>(m[1]??m[2]).replaceAll('&amp;','&')),
    canonical:html.match(/<link\b[^>]*rel="canonical"[^>]*href="([^"]+)"/i)?.[1]??null,
    structured:html.includes('application/ld+json'),
  };
}
async function inspect(path:string) {
  const url=new URL(path.slice(1),base);
  const start=performance.now();
  try{
    const response=await fetch(url,{redirect:'manual',signal:AbortSignal.timeout(90000)});
    const html=await response.text();
    const info=extract(html);
    const direct=info.links.filter(link=>link.startsWith('/')&&!link.startsWith('//'));
    const wrongBase=baseName?direct.filter(link=>!link.startsWith(baseName+'/') || link.startsWith(baseName+baseName+'/')):[];
    return {path,status:response.status,ms:Math.round(performance.now()-start),location:response.headers.get('location'),h1:info.titles,links:direct.length,wrongBase:[...new Set(wrongBase)],canonical:info.canonical,structured:info.structured};
  }catch(error){
    return {path,status:0,ms:Math.round(performance.now()-start),error:String(error)};
  }
}

const result: Awaited<ReturnType<typeof inspect>>[]=[];
const run=async()=>{
 for(let i=0;i<paths.length;i+=2){
   const rows=await Promise.all(paths.slice(i,i+2).map(inspect));
   result.push(...rows);
   for(const row of rows)console.log(JSON.stringify(row));
 }
 if(process.argv[3])await writeFile(process.argv[3],JSON.stringify(result,null,2),'utf8');
 const problems=result.filter(row=>row.path==='/quanguo/fuwu/'?(row.status<300||row.status>=400):row.status!==200 || (row.wrongBase?.length??0)>0);
 console.log(JSON.stringify({total:result.length,problems:problems.map(row=>({path:row.path,status:row.status,wrongBase:row.wrongBase}))}));
 if(problems.length)process.exitCode=1;
};
run().catch(error=>{console.error(error);process.exitCode=1;});
