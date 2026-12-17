import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'

const configPath = 'deploy/nginx-zixun-public.conf'

function locationBlock(source: string, location: string): string {
  const start = source.indexOf(location)
  assert.notEqual(start, -1, `missing Nginx location: ${location}`)
  const nextLocation = source.indexOf('\nlocation ', start + location.length)
  return source.slice(start, nextLocation === -1 ? source.length : nextLocation)
}

test('same-origin Payload routes preserve management authentication and writes', async () => {
  const config = await readFile(configPath, 'utf8')
  const siteConfig = await readFile('deploy/nginx-yanglaoxy.conf', 'utf8')
  const admin = locationBlock(config, 'location ~ ^/zixun/(?:admin|api|preview)(?:/|$)')

  assert.match(admin, /proxy_pass http:\/\/127\.0\.0\.1:3100;/)
  assert.match(admin, /proxy_set_header Cookie \$http_cookie;/)
  assert.match(admin, /proxy_set_header Authorization \$http_authorization;/)
  assert.match(admin, /client_max_body_size 27m;/)
  assert.match(admin, /proxy_hide_header Cache-Control;/)
  assert.match(admin, /Cache-Control "private, no-store"/)
  assert.doesNotMatch(admin, /proxy_pass_request_(?:body|headers)\s+off;/)
  assert.doesNotMatch(admin, /proxy_set_header (?:Content-Type|Content-Length) "";/)
  assert.doesNotMatch(admin, /proxy_hide_header Set-Cookie;/)
  assert.match(siteConfig, /include snippets\/zixun-public\.conf;/)
  assert.match(siteConfig, /Sitemap: https:\/\/yanglaoxy\.com\/zixun\/sitemap\.xml/)
})

test('public content remains anonymous, read-only, and restricted to known routes', async () => {
  const config = await readFile(configPath, 'utf8')
  const publicRoutes = locationBlock(config, 'location ~ "^/zixun/')
  const adminRouteStart = config.indexOf('location ~ ^/zixun/(?:admin|api|preview)(?:/|$)')
  const publicRouteStart = config.indexOf('location ~ "^/zixun/')
  const publicPattern = publicRoutes.match(/^location ~ "([^"]+)" \{/m)?.[1]

  assert.ok(publicPattern, 'the anonymous route must keep an explicit path whitelist')
  const matchesPublicRoute = new RegExp(publicPattern)

  assert.match(publicRoutes, /if \(\$request_method !~ \^\(GET\|HEAD\)\$\) \{ return 405; \}/)
  assert.match(publicRoutes, /proxy_set_header Cookie "";/)
  assert.match(publicRoutes, /proxy_set_header Authorization "";/)
  assert.match(publicRoutes, /proxy_hide_header Set-Cookie;/)
  assert.match(publicRoutes, /proxy_pass http:\/\/127\.0\.0\.1:3100;/)
  assert.ok(adminRouteStart >= 0 && adminRouteStart < publicRouteStart, 'authenticated CMS location must take regex priority over anonymous routes')
  assert.equal(matchesPublicRoute.test('/zixun/'), true)
  assert.equal(matchesPublicRoute.test('/zixun/sitemap.xml'), true)
  assert.equal(matchesPublicRoute.test('/zixun/knowledge-page/'), true)
  assert.equal(matchesPublicRoute.test('/zixun/media/123e4567-e89b-12d3-a456-426614174000/'), true)
  assert.equal(matchesPublicRoute.test('/zixun/_next/static/chunks/app.js'), true)
  assert.equal(matchesPublicRoute.test('/zixun/admin/'), false)
  assert.equal(matchesPublicRoute.test('/zixun/api/users/'), false)
  assert.equal(matchesPublicRoute.test('/zixun/preview/123/'), false)
  assert.equal(matchesPublicRoute.test('/zixun/arbitrary/nested/path/'), false)
  assert.match(config, /location \/zixun\/\s*\{\s*return 404;/)
})
