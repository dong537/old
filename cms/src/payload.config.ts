import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { postgresAdapter } from '@payloadcms/db-postgres'
import { lexicalEditor, ParagraphFeature, HeadingFeature, BoldFeature, ItalicFeature, UnderlineFeature, BlockquoteFeature, OrderedListFeature, UnorderedListFeature, LinkFeature, UploadFeature, FixedToolbarFeature, InlineToolbarFeature } from '@payloadcms/richtext-lexical'
import { s3Storage } from '@payloadcms/storage-s3'
import { zh } from '@payloadcms/translations/languages/zh'
import { buildConfig } from 'payload'
import sharp from 'sharp'
import { Users } from './collections/Users'
import { News } from './collections/News'
import { Media } from './collections/Media'
import { References } from './collections/References'
import { InstitutionKnowledge } from './collections/InstitutionKnowledge'
import { storageBucket, storageConfig } from './features/uploads/storage'

const dirname = path.dirname(fileURLToPath(import.meta.url))
function required(name: string): string {
  const value = process.env[name]
  if (!value) throw new Error(`缺少环境变量 ${name}`)
  return value
}
const serverURL = new URL(required('CMS_SERVER_URL')).origin

export default buildConfig({
  secret: required('PAYLOAD_SECRET'), serverURL,
  i18n: { supportedLanguages: { zh }, fallbackLanguage: 'zh', translations: {
    zh: { ...zh.translations, version: { ...zh.translations.version,
      unpublish: '撤回发布',
      confirmUnpublish: '确认撤回发布',
      aboutToUnpublish: '撤回后，网站的资讯列表和文章页面将不再显示这篇资讯。正文和历史版本会保留，您可以继续编辑草稿并重新发布。确认撤回发布？',
      unpublishing: '正在撤回发布',
      unpublishedSuccessfully: '已撤回发布',
    } },
  } },
  admin: { user: 'users', avatar: 'default', importMap: { baseDir: dirname, importMapFile: path.resolve(dirname, 'app/(payload)/admin/importMap.ts') }, meta: { titleSuffix: ' · 养老资讯管理' } },
  collections: [Users, News, InstitutionKnowledge, Media, References],
  db: postgresAdapter({ pool: { connectionString: required('DATABASE_URL') }, idType: 'uuid', migrationDir: path.resolve(dirname, 'migrations'), push: process.env.NODE_ENV !== 'production' }),
  editor: lexicalEditor({ features: [ParagraphFeature(), HeadingFeature({ enabledHeadingSizes: ['h2', 'h3', 'h4'] }), BoldFeature(), ItalicFeature(), UnderlineFeature(), BlockquoteFeature(), OrderedListFeature(), UnorderedListFeature(), LinkFeature({ enabledCollections: [], disableAutoLinks: true }), UploadFeature({ enabledCollections: ['media'], collections: { media: { fields: [{ name: 'alt', type: 'text', label: '图片说明', required: true, maxLength: 300 }] } } }), FixedToolbarFeature(), InlineToolbarFeature()] }),
  plugins: [s3Storage({ acl: 'private', bucket: storageBucket(), config: storageConfig(), disableLocalStorage: true,
    collections: { media: { prefix: 'media' }, references: { prefix: 'references' } } })],
  upload: { useTempFiles: false, abortOnLimit: true, limits: { fileSize: 25 * 1024 * 1024, files: 1 }, requestSizeLimit: 27 * 1024 * 1024 },
  graphQL: { disable: true }, cors: [serverURL], csrf: [serverURL], sharp,
  typescript: { outputFile: path.resolve(dirname, 'payload-types.ts') },
})
