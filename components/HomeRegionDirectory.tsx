import { HomeRegionChoices } from './HomeRegionChoices';
import type { ReferenceManifest } from '@/lib/institution-reference-types';

export function homeRegionHref(province: string, city?: string) {
  const filters = new URLSearchParams({ province });
  if (city) filters.set('city', city);
  return '/quanguo/cankao/?' + filters.toString();
}

export function HomeRegionDirectory({ manifest, initialProvinceSlug }: {
  manifest: ReferenceManifest;
  initialProvinceSlug: string;
}) {
  const provinces = manifest.provinces.map(province => ({
    slug: province.slug,
    name: province.name,
    href: homeRegionHref(province.slug, province.cities[0]?.slug),
    cities: province.cities.map(city => ({
      slug: city.slug,
      name: city.name,
      href: homeRegionHref(province.slug, city.slug),
    })),
  }));
  return <HomeRegionChoices provinces={provinces} initialProvinceSlug={initialProvinceSlug} />;
}
