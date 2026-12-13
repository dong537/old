import { S3Client, type S3ClientConfig } from '@aws-sdk/client-s3'

function required(name: string): string {
  const value = process.env[name]
  if (!value) throw new Error(`缺少环境变量 ${name}`)
  return value
}
export function storageBucket(): string { return required('S3_BUCKET') }
export function storageConfig(): S3ClientConfig {
  return {
    endpoint: required('S3_ENDPOINT'), region: required('S3_REGION'),
    forcePathStyle: process.env.S3_FORCE_PATH_STYLE === 'true',
    credentials: { accessKeyId: required('S3_ACCESS_KEY_ID'), secretAccessKey: required('S3_SECRET_ACCESS_KEY') },
  }
}
let client: S3Client | undefined
export function getStorageClient(): S3Client { return client ??= new S3Client(storageConfig()) }
export function storageKey(collection: 'media' | 'references', filename: string): string {
  if (!/^[a-f0-9-]{36}\.(?:jpg|png|webp|pdf|docx)$/.test(filename)) throw new Error('存储文件名无效')
  return `${collection}/${filename}`
}
