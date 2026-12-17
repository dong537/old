import { SITE_ORIGIN, sitePath } from './site-path';
import { SITE_NAME } from './site-brand';

export function portalCanonical(path: string) { return new URL(sitePath(path),SITE_ORIGIN).href; }

export function portalPageSchema({path,title,description,section,source}:{
  path:string;title:string;description:string;section?:{path:string;title:string};source?:string;
}) {
  const url=portalCanonical(path);
  const home=portalCanonical('/');
  const stages=[{title:'首页',path:'/'},...(section?[section]:[]),{title,path}];
  return {
    '@context':'https://schema.org',
    '@graph':[
      {
        '@type': section?'WebPage':'CollectionPage',
        '@id':url+'#webpage',
        url,name:title,description,inLanguage:'zh-CN',
        isPartOf:{'@id':home+'#website'},
        breadcrumb:{'@id':url+'#breadcrumb'},
        ...(source?{isBasedOn:source}:{}),
      },
      {
        '@type':'BreadcrumbList','@id':url+'#breadcrumb',
        itemListElement:stages.map((step,i)=>({'@type':'ListItem',position:i+1,name:step.title,item:portalCanonical(step.path)})),
      },
    ],
  };
}

export function portalWebsiteSchema(){
  const home=portalCanonical('/');
  return {'@context':'https://schema.org','@type':'WebSite','@id':home+'#website',name:SITE_NAME,url:home,inLanguage:'zh-CN',publisher:{'@id':home+'#organization'}};
}

export function portalCollectionSchema(path: string,name: string,description: string) {
  const url=portalCanonical(path);
  return {'@context':'https://schema.org','@type':'CollectionPage','@id':url+'#webpage',url,name,description,inLanguage:'zh-CN',isPartOf:{'@id':portalCanonical('/')+'#website'}};
}