export function mayIndexRequest({ environment, host, origin }: { environment?: string; host: string | null; origin: string }): boolean {
  const site = new URL(origin)
  return environment === 'production' && site.protocol === 'https:' && !['localhost', '127.0.0.1', '[::1]'].includes(site.hostname) && host?.toLowerCase() === site.host.toLowerCase()
}
