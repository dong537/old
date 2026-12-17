export const homeChannels = [
  { slug:'zixun', id:'home-advice', label:'资讯与咨询', mobile:'资讯', brief:'官方动态与办事入口' },
  { slug:'zhengce', id:'home-government', label:'政府文件与政策', mobile:'政策', brief:'政策文件、法规和标准' },
  { slug:'kepu', id:'home-guide', label:'生活科普', mobile:'科普', brief:'日常照护与养老准备' },
  { slug:'jigou', id:'home-institutions', label:'机构与服务', mobile:'机构', brief:'养老机构、社区与上门服务' },
  { slug:'baozhang', id:'home-benefits', label:'办事与保障', mobile:'保障', brief:'办事、补贴与长期护理保险' },
  { slug:'feiyong', id:'home-costs', label:'费用与对比', mobile:'费用', brief:'价格参考与机构对比' },
] as const;
export type HomeChannel = typeof homeChannels[number]['slug'];
export const homeChannelHref = (slug: HomeChannel) => '/lanmu/' + slug + '/';
export function homeChannelFromLocation(search: string, hash: string) {
  const slug = new URLSearchParams(search).get('channel');
  return (homeChannels.find(item => item.slug === slug || (!slug && '#' + item.id === hash)) ?? homeChannels[0]).slug;
}
