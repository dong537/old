import assert from 'node:assert/strict'
import test from 'node:test'
import sharp from 'sharp'
import { validateUpload } from '../src/features/uploads/validation.js'

import { pdf, pdfWithOpenAction, docx, docxMIME, zip, contentTypes } from './file-fixtures.js'

test('实际 JPEG/PNG/WebP 图片可以上传且文件名随机化', async () => {
  for (const format of ['jpeg', 'png', 'webp'] as const) {
    const data = await sharp({ create: { width: 4, height: 4, channels: 3, background: 'white' } }).toFormat(format).toBuffer()
    const result = await validateUpload('media', { data, name: `原名.${format}`, mimetype: `image/${format}`, size: data.length })
    assert.match(result.name, /^[a-f0-9-]{36}\.(jpg|png|webp)$/)
  }
})
test('PDF/DOCX 参考原件通过字节和结构验证', async () => {
  await assert.doesNotReject(validateUpload('references', { data: pdf, name: 'a.pdf', mimetype: 'application/pdf', size: pdf.length }))
  const data = docx()
  await assert.doesNotReject(validateUpload('references', { data, name: 'a.docx', mimetype: docxMIME, size: data.length }))
})

test('PDF 受限动作名称使用标准十六进制转义仍被拒绝', async () => {
  for (const [action, scriptKey] of [['JavaScript', 'JS'], ['J#61vaScript', 'J#53'], ['#4aavaScript', '#4a#53'], ['L#61unch', 'F'], ['Embed#64edFile', 'F'], ['RichM#65dia', 'F']] as const) {
    const data = pdfWithOpenAction(action, scriptKey)
    await assert.rejects(validateUpload('references', { data, name: 'a.pdf', mimetype: 'application/pdf', size: data.length }), /脚本|启动动作/)
  }
})

test('PDF 名称转义只解码一次，不将字面量 #HH 当作二次转义', async () => {
  const data = pdfWithOpenAction('J#2361vaScript', 'J#2353')
  await assert.doesNotReject(validateUpload('references', { data, name: 'a.pdf', mimetype: 'application/pdf', size: data.length }))
})
test('伪扩展名、MIME 不匹配、SVG 与损坏图片被拒绝', async () => {
  await assert.rejects(validateUpload('media', { data: pdf, name: 'a.jpg', mimetype: 'image/jpeg', size: pdf.length }), /格式|类型/)
  await assert.rejects(validateUpload('references', { data: pdf, name: 'a.pdf', mimetype: 'image/png', size: pdf.length }), /MIME|类型/)
  const svg = Buffer.from('<svg xmlns="http://www.w3.org/2000/svg"/>')
  await assert.rejects(validateUpload('media', { data: svg, name: 'a.svg', mimetype: 'image/svg+xml', size: svg.length }), /类型/)
  const damaged = Buffer.from([0xff, 0xd8, 0xff, 0xe0, 0, 16, 0x4a, 0x46, 0x49, 0x46])
  await assert.rejects(validateUpload('media', { data: damaged, name: 'a.jpg', mimetype: 'image/jpeg', size: damaged.length }), /图片|格式/)
})
test('超限上传在解析前拒绝', async () => {
  const data = Buffer.alloc(8 * 1024 * 1024 + 1)
  await assert.rejects(validateUpload('media', { data, name: 'a.png', mimetype: 'image/png', size: data.length }), /8 MiB/)
  await assert.rejects(validateUpload('references', { data: pdf, name: 'a.pdf', mimetype: 'application/pdf', size: 26 * 1024 * 1024 }), /25 MiB/)
})
test('DOCX 拒绝缺失正文、宏和加密标记', async () => {
  for (const data of [zip({ '[Content_Types].xml': contentTypes }), zip({ '[Content_Types].xml': contentTypes, 'word/document.xml': '<document/>', 'word/vbaProject.bin': 'macro' })]) {
    await assert.rejects(validateUpload('references', { data, name: 'a.docx', mimetype: docxMIME, size: data.length }), /DOCX|宏/)
  }
  const data = docx()
  data.writeUInt16LE(1, 6)
  const central = data.indexOf(Buffer.from([0x50, 0x4b, 0x01, 0x02]))
  data.writeUInt16LE(1, central + 8)
  await assert.rejects(validateUpload('references', { data, name: 'a.docx', mimetype: docxMIME, size: data.length }), /加密/)
})
