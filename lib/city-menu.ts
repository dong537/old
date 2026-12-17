import type { ReferenceProvince } from './institution-reference-types';

export interface MenuCity {
  name: string; province: string; provinceSlug: string; citySlug: string; initial: string;
}
const pinyin = new Intl.Collator('zh-u-co-pinyin');
// Lower bounds for each pinyin initial in ICU's Chinese collation.
const alpha = [['A','阿'],['B','八'],['C','擦'],['D','搭'],['E','蛾'],['F','发'],['G','旮'],['H','哈'],['J','击'],['K','喀'],['L','垃'],['M','妈'],['N','拿'],['O','哦'],['P','趴'],['Q','七'],['R','然'],['S','仨'],['T','他'],['W','挖'],['X','昔'],['Y','压'],['Z','匝']] as const;
// Place-name readings can differ from the default pronunciation of a character.
const overrides: Record<string,string> = {
  '重庆':'C','长春':'C','长沙':'C','长治':'C','长葛':'C','长垣':'C','长兴':'C','常州':'C',
  '厦门':'X','六安':'L','六盘水':'L','乐山':'L','乐东':'L','乐平':'L','乐清':'Y','朝阳':'C',
  '亳州':'B','蚌埠':'B','儋州':'D','单县':'S','番禺':'P','铅山':'Y',
};
function initialOf(name:string) {
  const override=Object.entries(overrides).find(([prefix])=>name.startsWith(prefix))?.[1];
  return override ?? alpha.findLast(([,start])=>pinyin.compare(name[0],start)>=0)?.[0] ?? 'A';
}
export function cityMenuItems(provinces: readonly ReferenceProvince[]): MenuCity[] {
  return provinces.flatMap(p => p.cities.filter(c => c.name !== '地市未标').map(c => ({
    name:c.name, province:p.name, provinceSlug:p.slug, citySlug:c.slug, initial:initialOf(c.name),
  }))).sort((a,b)=>a.initial.localeCompare(b.initial)||pinyin.compare(a.name,b.name)||pinyin.compare(a.province,b.province));
}
export function filterCityMenu(cities: readonly MenuCity[], input: string) {
  const query=input.trim().toLowerCase();
  if (!query) return cities;
  if (/^[a-z]$/.test(query)) return cities.filter(c=>c.initial.toLowerCase()===query);
  return cities.filter(c=>c.name.includes(query)||c.province.includes(query));
}
export function cityMenuHref(city: Pick<MenuCity,'provinceSlug'|'citySlug'>) {
  return '/quanguo/cankao/?' + new URLSearchParams({province:city.provinceSlug,city:city.citySlug});
}
