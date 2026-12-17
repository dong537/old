type NavigationOptions = {
  target?: string;
  defaultPrevented?: boolean;
};

type LinkOptions = NavigationOptions & {
  download?: boolean;
  button?: number;
  altKey?: boolean;
  ctrlKey?: boolean;
  metaKey?: boolean;
  shiftKey?: boolean;
};

function sameDirectoryUrl(href: string, currentHref: string): URL | null {
  const current = new URL(currentHref);
  let next: URL;
  try { next = new URL(href, current); } catch { return null; }
  const normalized = (path:string)=>path.endsWith('/') ? path : path+'/';
  if (next.origin !== current.origin || next.username || next.password || normalized(next.pathname) !== normalized(current.pathname)) return null;
  // Do not request a different export document merely because a legacy URL omits its final slash.
  next.pathname = current.pathname;
  return next;
}

function sameWindow(options: NavigationOptions): boolean {
  return !options.defaultPrevented && (!options.target || options.target.toLowerCase() === '_self');
}

/** Resolve only query navigation inside the mounted directory; leave other browser actions native. */
export function directoryLinkHref(href: string, currentHref: string, options: LinkOptions = {}): string | null {
  if (!sameWindow(options) || options.download || (options.button ?? 0) !== 0 ||
      options.altKey || options.ctrlKey || options.metaKey || options.shiftKey) return null;
  const next = sameDirectoryUrl(href, currentHref);
  if (!next) return null;
  if (next.hash && next.search === new URL(currentHref).search) return null;
  return next.pathname + next.search + next.hash;
}

/** GET forms replace the action query using successful controls, including the actual submitter. */
export function directoryGetFormHref(
  action: string,
  entries: Iterable<readonly [string, string | { name: string }]>,
  currentHref: string,
  options: NavigationOptions & { method?: string } = {},
): string | null {
  if (!sameWindow(options) || (options.method ?? 'get').toLowerCase() !== 'get') return null;
  const next = sameDirectoryUrl(action, currentHref);
  if (!next) return null;
  const query = new URLSearchParams();
  for (const [key, value] of entries) query.append(key, typeof value === 'string' ? value : value.name);
  next.search = query.toString();
  return next.pathname + next.search + next.hash;
}
