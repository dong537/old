import { randomUUID } from 'node:crypto'
import path from 'node:path'
import { fileTypeFromBuffer } from 'file-type'
import sharp from 'sharp'
import yauzl from 'yauzl'

type Upload = { data: Buffer; name: string; mimetype: string; size: number }
const docxMIME = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'

function inspectDOCX(data: Buffer): Promise<void> {
  return new Promise((resolve, reject) => {
    yauzl.fromBuffer(data, { lazyEntries: true, validateEntrySizes: true, strictFileNames: true }, (error, zip) => {
      if (error || !zip) { reject(new Error('DOCX ZIP 结构无效')); return }
      let count = 0, total = 0, settled = false
      const found = new Set<string>()
      const fail = (message: string) => { if (!settled) { settled = true; zip.close(); reject(new Error(message)) } }
      zip.on('error', () => fail('DOCX ZIP 结构无效或数据损坏'))
      zip.on('entry', entry => {
        if (++count > 2000 || (total += entry.uncompressedSize) > 100 * 1024 * 1024 || entry.uncompressedSize > 25 * 1024 * 1024) { fail('DOCX 解压内容超限'); return }
        if (entry.generalPurposeBitFlag & 1) { fail('不能上传加密 DOCX'); return }
        if (/(?:^|\/)vbaProject\.bin$/i.test(entry.fileName) || /(?:^|\/)activeX\//i.test(entry.fileName) || /\.(?:exe|dll|com|bat|cmd|ps1|vbs|js)$/i.test(entry.fileName)) { fail('DOCX 不允许包含宏或可执行内容'); return }
        if (entry.fileName === '[Content_Types].xml' || entry.fileName === 'word/document.xml') {
          if (found.has(entry.fileName)) { fail('DOCX 包含重复结构文件'); return }
          found.add(entry.fileName)
          zip.openReadStream(entry, (streamError, stream) => {
            if (streamError || !stream) { fail('DOCX 结构无法读取'); return }
            const chunks: Buffer[] = []
            stream.on('error', () => fail('DOCX 数据损坏'))
            stream.on('data', (chunk: Buffer) => chunks.push(chunk))
            stream.on('end', () => {
              if (settled) return
              const xml = Buffer.concat(chunks).toString('utf8')
              if (/<!DOCTYPE|<!ENTITY|macroEnabled|vbaProject/i.test(xml)) { fail('DOCX 不允许包含宏或外部实体'); return }
              if (entry.fileName === '[Content_Types].xml' && !xml.includes('application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml')) { fail('DOCX 文档类型无效'); return }
              if (entry.fileName === 'word/document.xml' && !/<(?:\w+:)?document\b/.test(xml)) { fail('DOCX 正文结构无效'); return }
              zip.readEntry()
            })
          })
        } else zip.readEntry()
      })
      zip.on('end', () => {
        if (settled) return
        if (!found.has('[Content_Types].xml') || !found.has('word/document.xml')) { fail('DOCX 缺少文档结构或正文'); return }
        settled = true; resolve()
      })
      zip.readEntry()
    })
  })
}

export async function validateUpload(collection: 'media' | 'references', file: Upload): Promise<Upload> {
  const limit = (collection === 'media' ? 8 : 25) * 1024 * 1024
  if (file.size > limit || file.data.length > limit) throw new Error(`文件不能超过 ${collection === 'media' ? 8 : 25} MiB`)
  if (!Buffer.isBuffer(file.data) || !file.data.length || file.size !== file.data.length) throw new Error('上传数据为空或大小不匹配')
  const extension = path.extname(file.name).slice(1).toLowerCase()
  const allowed = collection === 'media' ? ['jpg', 'jpeg', 'png', 'webp'] : ['pdf', 'docx']
  if (!allowed.includes(extension)) throw new Error('不支持的文件类型')
  const expectedMIME = extension === 'jpg' || extension === 'jpeg' ? 'image/jpeg' : extension === 'pdf' ? 'application/pdf' : extension === 'docx' ? docxMIME : `image/${extension}`
  if (file.mimetype !== expectedMIME) throw new Error('文件 MIME 类型与扩展名不匹配')
  let detected: Awaited<ReturnType<typeof fileTypeFromBuffer>>
  try { detected = await fileTypeFromBuffer(file.data) } catch { throw new Error('文件格式损坏') }
  if (extension === 'docx') {
    if (!file.data.subarray(0, 4).equals(Buffer.from([0x50, 0x4b, 0x03, 0x04]))) throw new Error('DOCX 文件格式无效')
    if (file.data.readUInt16LE(6) & 1) throw new Error('不能上传加密 DOCX')
    await inspectDOCX(file.data)
  } else if (detected?.mime !== expectedMIME) throw new Error('文件格式与声明类型不匹配')
  if (collection === 'media') {
    try {
      const image = sharp(file.data, { limitInputPixels: 40_000_000, failOn: 'error' })
      const metadata = await image.metadata()
      if ((metadata.pages ?? 1) > 1) throw new Error('不支持动态图片')
      await image.raw().toBuffer()
    } catch { throw new Error('图片格式损坏、为动态图片或像素超限（最多 4000 万像素）') }
  } else if (extension === 'pdf') {
    if (!/^%PDF-\d\.\d/.test(file.data.subarray(0, 8).toString('ascii')) || !file.data.subarray(-1024).includes(Buffer.from('%%EOF'))) throw new Error('PDF 文件格式损坏')
    // Decode PDF name escapes once; this check does not inspect compressed object streams.
    const names = file.data.toString('latin1').replace(/\/[^\x00\t\n\f\r ()<>\[\]{}\/%]+/g,
      name => name.replace(/#([a-f\d]{2})/gi, (_, hex: string) => String.fromCharCode(Number.parseInt(hex, 16))))
    if (/\/(?:JavaScript|JS|Launch|EmbeddedFile|RichMedia)\b/.test(names)) throw new Error('PDF 不允许包含脚本、嵌入文件或启动动作')
  }
  return { ...file, name: `${randomUUID()}.${extension === 'jpeg' ? 'jpg' : extension}`, mimetype: expectedMIME }
}
