import React from 'react';
import { PortalRelated } from './PortalRelated';
import { portalCollectionSchema } from '@/lib/portal-seo';
import { serializeJsonLd } from '@/lib/site-structured-data';

type RelatedProps=Parameters<typeof PortalRelated>[0];

export function PortalCollection({path,name,description,links,breadcrumbs}:{path:string;name:string;description:string;links:RelatedProps['links'];breadcrumbs?:Array<{name:string;path:string}>}){
  return <>
    <script type="application/ld+json" dangerouslySetInnerHTML={{__html:serializeJsonLd(portalCollectionSchema(path,name,description,breadcrumbs))}} />
    <PortalRelated links={links} />
  </>;
}
