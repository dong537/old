import { withPayload } from '@payloadcms/next/withPayload'
import { fileURLToPath } from 'node:url'

const cmsRoot = fileURLToPath(new URL('.', import.meta.url))

/** @type {import('next').NextConfig} */
const nextConfig = {
  basePath: '/zixun',
  trailingSlash: true,
  poweredByHeader: false,
  output: 'standalone',
  turbopack: { root: cmsRoot },
  outputFileTracingRoot: cmsRoot,
  // Windows Sharp packages load libvips DLLs beside the native addon at runtime.
  outputFileTracingIncludes: {
    '/*': [
      'node_modules/@img/sharp-win32-x64/lib/*.dll',
      'node_modules/next/node_modules/@img/sharp-win32-x64/lib/*.dll',
    ],
  },
  async headers() {
    return [{
      source: '/:path*',
      headers: [
        { key: 'X-Content-Type-Options', value: 'nosniff' },
        { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
      ],
    }]
  },
}

export default withPayload(nextConfig)
