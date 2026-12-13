import { getPayload } from 'payload'
import config from '../src/payload.config.js'

async function main(): Promise<void> {
  const email = process.env.CMS_BOOTSTRAP_EMAIL
  const password = process.env.CMS_BOOTSTRAP_PASSWORD
  if (!email || !password || password.length < 16) throw new Error('请通过环境变量设置 CMS_BOOTSTRAP_EMAIL 和至少 16 字符的 CMS_BOOTSTRAP_PASSWORD')
  const payload = await getPayload({ config })
  try {
    const count = await payload.count({ collection: 'users', overrideAccess: true })
    if (count.totalDocs !== 0) throw new Error('已有账号，拒绝重复 bootstrap；请由现有所有者管理账号')
    await payload.create({ collection: 'users', overrideAccess: true, context: { bootstrapOwner: true },
      data: { name: process.env.CMS_BOOTSTRAP_NAME || '管理员', email, password, role: 'owner' } })
    process.stdout.write('初始所有者已创建；请登录后台管理其余账号。\n')
  } finally { await payload.destroy() }
}
main().catch(error => { process.stderr.write(`${error instanceof Error ? error.message : '创建失败'}\n`); process.exitCode = 1 })
