import {
  Check,
  CheckCircle2,
  Download,
  FileImage,
  FileText,
  Loader2,
  X,
  XCircle,
} from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { Message } from '../types'
import { Markdown } from './Markdown'

interface Props {
  open: boolean
  title: string
  messages: Message[]
  onClose: () => void
}

function cleanContent(content: string): string {
  return (content || '').replace(/\[\[IMG:[^\]]+\]\]/g, '').trim()
}

function preview(content: string): string {
  const text = cleanContent(content).replace(/\s+/g, ' ')
  return text.length > 90 ? `${text.slice(0, 90)}…` : text || '（图片消息）'
}

function safeFilename(title: string, extension: string): string {
  const base = (title || 'examsaver')
    .replace(/[\\/:*?"<>|]+/g, '-')
    .replace(/\s+/g, '-')
    .slice(0, 48)
  return `${base || 'examsaver'}-${new Date().toISOString().slice(0, 10)}.${extension}`
}

export function ExportModal({ open, title, messages, onClose }: Props) {
  const [scope, setScope] = useState<'all' | 'selected'>('all')
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [format, setFormat] = useState<'png' | 'pdf'>('png')
  const [includeImages, setIncludeImages] = useState(true)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null)
  const exportRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    setScope('all')
    setSelected(new Set(messages.map((message) => message.id)))
    setIncludeImages(true)
    setBusy(false)
    setNotice(null)
  }, [open])

  const selectedMessages = useMemo(() => {
    if (scope === 'all') return messages
    return messages.filter((message) => selected.has(message.id))
  }, [messages, scope, selected])

  if (!open) return null

  const toggle = (id: string) => {
    setSelected((previous) => {
      const next = new Set(previous)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const handleExport = async () => {
    if (!selectedMessages.length) {
      setNotice({ kind: 'error', text: '至少选择一条消息。' })
      return
    }
    setBusy(true)
    setNotice(null)
    try {
      await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
      const element = exportRef.current
      if (!element) throw new Error('导出区域尚未准备好')
      const images = Array.from(element.querySelectorAll('img')) as HTMLImageElement[]
      await Promise.all(
        images.map(
          (image) =>
            new Promise<void>((resolve) => {
              if (image.complete) {
                resolve()
                return
              }
              image.onload = () => resolve()
              image.onerror = () => resolve()
            }),
        ),
      )
      await document.fonts.ready

      const html2canvas = (await import('html2canvas')).default
      const scale = format === 'png' ? 2 : 1.8
      const canvas = await html2canvas(element, {
        scale,
        useCORS: true,
        backgroundColor: '#fbf8f1',
        logging: false,
        width: element.scrollWidth,
        height: element.scrollHeight,
        windowWidth: 1000,
        windowHeight: element.scrollHeight,
      })
      if (!canvas.width || !canvas.height) throw new Error('导出画布为空，请重试。')

      if (format === 'png') {
        if (canvas.height > 32000) {
          throw new Error('记录太长，长图可能超出浏览器画布上限。请改用 PDF，或减少选中消息。')
        }
        const link = document.createElement('a')
        link.href = canvas.toDataURL('image/png')
        link.download = safeFilename(title || 'examsaver', 'png')
        link.click()
        setNotice({ kind: 'ok', text: '长图已生成并开始下载。' })
      } else {
        const { jsPDF } = await import('jspdf')
        const pdf = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4' })
        const pageWidth = 210
        const pageHeight = 297
        const margin = 10
        const contentWidth = pageWidth - margin * 2
        const contentHeight = pageHeight - margin * 2
        const mmPerPx = contentWidth / canvas.width
        const sliceHeight = Math.max(1, Math.floor(contentHeight / mmPerPx))
        let offset = 0
        let pageIndex = 0
        while (offset < canvas.height) {
          const height = Math.min(sliceHeight, canvas.height - offset)
          const slice = document.createElement('canvas')
          slice.width = canvas.width
          slice.height = height
          const context = slice.getContext('2d')
          if (!context) throw new Error('无法创建 PDF 页面')
          context.fillStyle = '#fbf8f1'
          context.fillRect(0, 0, slice.width, slice.height)
          context.drawImage(canvas, 0, offset, canvas.width, height, 0, 0, canvas.width, height)
          if (pageIndex > 0) pdf.addPage()
          pdf.addImage(
            slice.toDataURL('image/jpeg', 0.92),
            'JPEG',
            margin,
            margin,
            contentWidth,
            height * mmPerPx,
          )
          offset += height
          pageIndex += 1
          await new Promise((resolve) => setTimeout(resolve, 0))
        }
        const blob = pdf.output('blob')
        const url = URL.createObjectURL(blob)
        const link = document.createElement('a')
        link.href = url
        link.download = safeFilename(title || 'examsaver', 'pdf')
        link.click()
        window.setTimeout(() => URL.revokeObjectURL(url), 10000)
        setNotice({ kind: 'ok', text: `PDF 已生成（${pageIndex} 页）并开始下载。` })
      }
    } catch (error) {
      setNotice({
        kind: 'error',
        text: error instanceof Error ? error.message : '导出失败，请重试。',
      })
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
    <div className="modal-backdrop" onClick={onClose}>
      <div className="settings-modal export-modal" onClick={(event) => event.stopPropagation()}>
        <div className="settings-header">
          <div>
            <h2>
              <Download size={18} /> 导出聊天记录
            </h2>
            <p>在浏览器本地生成，不上传服务器。可导出全部或选中的消息。</p>
          </div>
          <button type="button" className="icon-button" onClick={onClose} aria-label="关闭">
            <X size={19} />
          </button>
        </div>

        <div className="settings-body">
          <section className="settings-section">
            <div className="section-heading">
              <FileText size={16} />
              <h3>范围</h3>
            </div>
            <div className="mode-switch export-scope">
              <button
                type="button"
                className={scope === 'all' ? 'active' : ''}
                onClick={() => setScope('all')}
              >
                全部消息
              </button>
              <button
                type="button"
                className={scope === 'selected' ? 'active' : ''}
                onClick={() => setScope('selected')}
              >
                选择消息
              </button>
            </div>

            {scope === 'selected' && (
              <>
                <div className="export-select-actions">
                  <button
                    type="button"
                    className="text-button"
                    onClick={() => setSelected(new Set(messages.map((message) => message.id)))}
                  >
                    全选
                  </button>
                  <button
                    type="button"
                    className="text-button"
                    onClick={() => setSelected(new Set())}
                  >
                    清空
                  </button>
                  <span>{selected.size} / {messages.length} 条</span>
                </div>
                <div className="export-message-list">
                  {messages.map((message) => (
                    <label className="export-select-item" key={message.id}>
                      <input
                        type="checkbox"
                        checked={selected.has(message.id)}
                        onChange={() => toggle(message.id)}
                      />
                      <span className={`export-select-role ${message.role}`}>
                        {message.role === 'user' ? '我' : 'AI'}
                      </span>
                      <span className="export-select-preview">{preview(message.content)}</span>
                    </label>
                  ))}
                </div>
              </>
            )}
          </section>

          <section className="settings-section">
            <div className="section-heading">
              <FileImage size={16} />
              <h3>格式</h3>
            </div>
            <div className="export-format-grid">
              <button
                type="button"
                className={`export-format-card ${format === 'png' ? 'active' : ''}`}
                data-format="png"
                onClick={() => setFormat('png')}
              >
                <FileImage size={20} />
                <strong>长图 PNG</strong>
                <span>适合分享和阅读；记录过长时建议用 PDF。</span>
              </button>
              <button
                type="button"
                className={`export-format-card ${format === 'pdf' ? 'active' : ''}`}
                data-format="pdf"
                onClick={() => setFormat('pdf')}
              >
                <FileText size={20} />
                <strong>PDF</strong>
                <span>自动分页，适合打印和归档。</span>
              </button>
            </div>
            <label className="checkbox-row export-images-toggle">
              <input
                type="checkbox"
                checked={includeImages}
                onChange={(event) => setIncludeImages(event.target.checked)}
              />
              包含图片和来源信息
            </label>
          </section>

          <div className="export-summary">
            将导出 <strong>{selectedMessages.length}</strong> 条消息
            {includeImages ? '，包含图片' : '，不包含图片'}。
          </div>

          {notice && (
            <div className={`notice ${notice.kind}`}>
              {notice.kind === 'ok' ? <CheckCircle2 size={15} /> : <XCircle size={15} />}
              {notice.text}
            </div>
          )}

          <div className="settings-footer">
            <span className="footer-note">
              <Check size={13} /> 全部在本地浏览器完成
            </span>
            <div className="footer-actions">
              <button type="button" className="ghost-button" onClick={onClose}>
                取消
              </button>
              <button
                type="button"
                className="primary-button"
                onClick={handleExport}
                disabled={busy || !selectedMessages.length}
              >
                {busy ? <Loader2 size={15} className="spin" /> : <Download size={15} />}
                {busy ? '正在生成…' : `导出${format === 'png' ? '长图' : ' PDF'}`}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>

        <div className="export-stage" aria-hidden="true">
          <div ref={exportRef} className="export-document">
            <header className="export-header">
              <p className="export-brand">Examsaver · 学习记录</p>
              <h1>{title || '学习记录'}</h1>
              <p className="export-meta">
                {new Date().toLocaleString('zh-CN')} · 共 {selectedMessages.length} 条消息
              </p>
            </header>
            {selectedMessages.map((message) => (
              <section className={`export-message ${message.role}`} key={message.id}>
                <div className="export-role">{message.role === 'user' ? '我' : 'Examsaver'}</div>
                <Markdown content={cleanContent(message.content)} />
                {message.uploads && message.uploads.length > 0 && (
                  <div className="export-uploads">
                    {message.uploads.map((upload) =>
                      includeImages && upload.isImage ? (
                        <figure className="export-figure" key={upload.id}>
                          <img src={upload.url} alt={upload.name} />
                          <figcaption>
                            <strong>{upload.name}</strong>
                            <span>用户上传的图片</span>
                          </figcaption>
                        </figure>
                      ) : (
                        <span className="export-upload-chip" key={upload.id}>
                          附件：{upload.name}
                        </span>
                      ),
                    )}
                  </div>
                )}
                {includeImages && message.assets.length > 0 && (
                  <div className={`export-images ${message.assets.length === 1 ? 'one' : ''}`}>
                    {message.assets.map((asset) => (
                      <figure className="export-figure" key={asset.id}>
                        <img src={asset.url} alt={asset.caption || asset.title || '图示'} />
                        <figcaption>
                          <strong>{asset.caption || asset.title || '相关图示'}</strong>
                          <span>
                            {asset.provider} · {asset.license}
                          </span>
                        </figcaption>
                      </figure>
                    ))}
                  </div>
                )}
                {message.quiz && (
                  <div className="export-quiz">
                    <div className="export-quiz-head">
                      <strong>随堂小测 · {message.quiz.topic}</strong>
                      {message.quiz.attempt && (
                        <span>{message.quiz.attempt.score} 分</span>
                      )}
                    </div>
                    {message.quiz.questions.map((question, index) => {
                      const outcome = message.quiz?.attempt?.results.find(
                        (item) => item.id === question.id,
                      )
                      return (
                        <div className="export-quiz-question" key={question.id}>
                          <p>
                            {index + 1}. {question.stem}
                          </p>
                          {question.options?.map((option, optionIndex) => (
                            <span className="export-quiz-option" key={option}>
                              {String.fromCharCode(65 + optionIndex)}. {option}
                            </span>
                          ))}
                          {outcome && (
                            <p className={outcome.correct ? 'export-quiz-ok' : 'export-quiz-bad'}>
                              {outcome.correct ? '回答正确' : '需要订正'}
                              {!outcome.correct && ` · 正确答案：${String(outcome.correct_answer)}`}
                              {outcome.feedback ? ` · ${outcome.feedback}` : ''}
                            </p>
                          )}
                        </div>
                      )
                    })}
                  </div>
                )}
              </section>
            ))}
            <footer className="export-footer">
              由 Examsaver 导出 · AI 可能出错，请核对重要信息 · 图片许可以原始来源为准
            </footer>
          </div>
        </div>
  </>
  )
}
