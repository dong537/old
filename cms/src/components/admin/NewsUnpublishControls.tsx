'use client'

import { Button, toast, useConfig, useDocumentInfo, useForm, useFormBackgroundProcessing, useFormModified, useFormProcessing, useTranslation } from '@payloadcms/ui'
import { formatAdminURL } from 'payload/shared'
import { useEffect, useId, useRef, useState } from 'react'

// Replace only the confirmation surface. Payload remains the authority for
// permissions, the request, the saved document and the document/form state.
export function NewsUnpublishControls() {
  const { config } = useConfig()
  const { i18n } = useTranslation()
  const { collectionSlug, data, disableActions, docConfig, hasPublishedDoc, hasPublishPermission, id, isInitializing, isTrashed, setData, setHasPublishedDoc, setLastUpdateTime, setMostRecentVersionIsAutosaved, setUnpublishedVersionCount } = useDocumentInfo()
  const { disabled, reset, setProcessing } = useForm()
  const processing = useFormProcessing()
  const backgroundProcessing = useFormBackgroundProcessing()
  const modified = useFormModified()
  const dialog = useRef<HTMLDialogElement>(null)
  const cancelButton = useRef<HTMLButtonElement | null>(null)
  const opener = useRef<HTMLElement | null>(null)
  const noticeTarget = useRef<HTMLParagraphElement>(null)
  const requestPending = useRef(false)
  const [pending, setPending] = useState(false)
  const [dialogOpen, setDialogOpen] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const headingId = useId()
  const descriptionId = useId()
  const drafts = docConfig?.versions?.drafts
  const canUnpublish = Boolean(collectionSlug === 'news' && id && typeof drafts === 'object' && hasPublishPermission && hasPublishedDoc && !isTrashed && !disableActions && !disabled)
  const busy = pending || processing || backgroundProcessing || isInitializing
  const articleTitle = typeof data?.title === 'string' && data.title.trim() ? data.title : `资讯 #${id}`

  useEffect(() => {
    if (notice) noticeTarget.current?.focus()
  }, [notice])

  useEffect(() => {
    if (hasPublishedDoc) setNotice('')
  }, [hasPublishedDoc])

  useEffect(() => {
    setNotice('')
    setError('')
  }, [id])

  function openDialog() {
    if (busy || requestPending.current || !canUnpublish) return
    if (modified) {
      setError('还有未保存的修改，请先保存草稿，再撤回资讯。')
      return
    }
    setError('')
    opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
    dialog.current?.showModal()
    setDialogOpen(true)
    cancelButton.current?.focus()
  }

  async function unpublish() {
    if (busy || requestPending.current || !canUnpublish) return
    if (modified) {
      setError('还有未保存的修改，请取消并先保存草稿。')
      return
    }
    requestPending.current = true
    setPending(true)
    setProcessing(true)
    setError('')
    try {
      const query = new URLSearchParams({ depth: '0', 'fallback-locale': 'null', unpublishAllLocales: 'true' })
      const response = await fetch(formatAdminURL({
        apiRoute: config.routes.api,
        path: `/news/${encodeURIComponent(String(id))}?${query}`,
        serverURL: config.serverURL,
      }), {
        method: 'PATCH',
        credentials: 'include',
        headers: { 'Accept-Language': i18n.language, 'Content-Type': 'application/json' },
        body: JSON.stringify({ _status: 'draft' }),
      })
      let result: { doc?: Record<string, unknown>; errors?: { message?: string }[]; error?: string }
      try {
        result = await response.json() as typeof result
      } catch {
        throw new Error(response.ok
          ? '服务器返回了无法识别的撤回结果，请刷新页面核对发布状态。'
          : `撤回失败（${response.status}），服务器未返回有效错误信息，请稍后重试。`)
      }
      if (!response.ok) throw new Error(result.errors?.[0]?.message || result.error || `撤回失败（${response.status}），请重试。`)
      if (!result.doc || String(result.doc.id) !== String(id) || result.doc._status !== 'draft') throw new Error('服务器未确认撤回结果，请刷新页面核对发布状态。')

      // Mirror Payload's native UnpublishButton provider updates, using the
      // returned document so neither saved fields nor timestamps become stale.
      const savedDocument = result.doc
      setData(savedDocument)
      setHasPublishedDoc(false)
      setUnpublishedVersionCount(1)
      setMostRecentVersionIsAutosaved(false)
      if (typeof savedDocument.updatedAt === 'string') setLastUpdateTime(new Date(savedDocument.updatedAt).getTime())
      try {
        await reset(savedDocument)
        setNotice('资讯已撤回，公开页面不再展示；草稿和历史版本已保留。')
        toast.success('资讯已撤回')
      } catch {
        setNotice('资讯已撤回，但编辑页未能同步。请刷新页面后继续编辑。')
        toast.error('资讯已撤回，请刷新页面同步编辑状态。')
      }
      dialog.current?.close()
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : '撤回失败，请检查网络后重试。'
      setError(message)
      toast.error(message)
    } finally {
      requestPending.current = false
      setPending(false)
      setProcessing(false)
    }
  }

  if (!canUnpublish && !notice && !pending) return null
  return <div className="news-unpublish-controls">
    {canUnpublish && <Button buttonStyle="secondary" margin={false} size="small" type="button" extraButtonProps={{ 'aria-disabled': busy, 'aria-haspopup': 'dialog' }} onClick={openDialog}>撤回发布</Button>}
    {notice && <p className="news-unpublish-controls__notice" role="status" tabIndex={-1} ref={noticeTarget}>{notice}</p>}
    {error && !dialogOpen && <p className="news-unpublish-controls__error" role="alert">{error}</p>}
    <dialog className="news-unpublish-dialog" ref={dialog} aria-labelledby={headingId} aria-describedby={descriptionId} aria-busy={pending} onCancel={(event) => {
      if (pending || requestPending.current) event.preventDefault()
    }} onClose={() => {
      setDialogOpen(false)
      if (opener.current?.isConnected) opener.current.focus()
      opener.current = null
    }}>
      <h2 id={headingId}>撤回资讯</h2>
      <p id={descriptionId}>确定撤回《{articleTitle}》吗？撤回后，公开资讯目录和文章页面将不再展示这篇资讯；草稿和历史版本会保留。</p>
      {pending && <p role="status">正在撤回，请等待…</p>}
      {error && <p className="news-unpublish-controls__error" role="alert">{error} 可以重试，或取消后处理。</p>}
      <div className="news-unpublish-dialog__actions">
        <Button buttonStyle="secondary" margin={false} ref={cancelButton} type="button" disabled={pending} onClick={() => {
          if (pending || requestPending.current) return
          dialog.current?.close()
        }}>取消</Button>
        <Button margin={false} type="button" disabled={pending} onClick={() => { void unpublish() }}>{pending ? '正在撤回…' : '确认撤回'}</Button>
      </div>
    </dialog>
  </div>
}

export function NoUnpublishMenuItem() {
  return null
}
