import { BookOpen, Eye, FileText, Image, Lightbulb, Loader2, MessageCircle, Paperclip, Send, Square, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { StudyDetail, Upload } from '../types'

interface Props {
  value: string
  onChange: (value: string) => void
  onSend: () => void
  onStop: () => void
  loading: boolean
  mode: 'chat' | 'study' | 'coach'
  onModeChange: (mode: 'chat' | 'study' | 'coach') => void
  studyDetail: StudyDetail
  onStudyDetailChange: (detail: StudyDetail) => void
  imagesEnabled: boolean
  onImagesEnabledChange: (enabled: boolean) => void
  uploads: Upload[]
  uploading: boolean
  onFiles: (files: FileList | File[]) => void
  onRemoveUpload: (id: string) => void
  coachActions: boolean
  coachHintLevel: number
  onCoachHint: () => void
  onCoachReveal: () => void
}

const MIME_EXTENSIONS: Record<string, string> = {
  'image/png': '.png',
  'image/jpeg': '.jpg',
  'image/webp': '.webp',
  'image/gif': '.gif',
  'image/bmp': '.bmp',
  'application/pdf': '.pdf',
  'text/plain': '.txt',
  'text/markdown': '.md',
  'text/csv': '.csv',
  'application/json': '.json',
}

function clipboardFiles(data: DataTransfer | null): File[] {
  if (!data) return []
  const candidates: File[] = []
  for (const file of Array.from(data.files || [])) candidates.push(file)
  for (const item of Array.from(data.items || [])) {
    if (item.kind !== 'file') continue
    const file = item.getAsFile()
    if (file) candidates.push(file)
  }

  const seen = new Set<string>()
  const files: File[] = []
  for (const file of candidates) {
    const key = `${file.name}\u0000${file.size}\u0000${file.lastModified}\u0000${file.type}`
    if (seen.has(key)) continue
    seen.add(key)
    const hasExtension = /\.[a-z0-9]{1,8}$/i.test(file.name)
    const extension = MIME_EXTENSIONS[file.type.toLowerCase()] || ''
    if (!hasExtension && extension) {
      const base = file.name || `pasted-${Date.now()}-${files.length + 1}`
      files.push(
        new File([file], `${base}${extension}`, {
          type: file.type,
          lastModified: file.lastModified,
        }),
      )
    } else {
      files.push(file)
    }
  }
  return files
}

function formatBytes(size: number): string {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(0)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

export function Composer({
  value,
  onChange,
  onSend,
  onStop,
  loading,
  mode,
  onModeChange,
  studyDetail,
  onStudyDetailChange,
  imagesEnabled,
  onImagesEnabledChange,
  uploads,
  uploading,
  onFiles,
  onRemoveUpload,
  coachActions,
  coachHintLevel,
  onCoachHint,
  onCoachReveal,
}: Props) {
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)

  useEffect(() => {
    const element = textareaRef.current
    if (!element) return
    element.style.height = 'auto'
    element.style.height = `${Math.min(element.scrollHeight, 180)}px`
  }, [value])

  const canSend = !loading && !uploading && (value.trim().length > 0 || uploads.length > 0)

  const handlePaste = (event: React.ClipboardEvent<HTMLTextAreaElement>) => {
    if (loading || uploading) return
    const files = clipboardFiles(event.clipboardData)
    if (!files.length) return
    event.preventDefault()
    onFiles(files)
  }

  const handleKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      if (canSend) onSend()
    }
  }

  return (
    <div
      className={`composer-wrap ${dragging ? 'dragging' : ''}`}
      onDragEnter={(event) => {
        event.preventDefault()
        setDragging(true)
      }}
      onDragOver={(event) => {
        event.preventDefault()
        setDragging(true)
      }}
      onDragLeave={(event) => {
        if (event.currentTarget.contains(event.relatedTarget as Node)) return
        setDragging(false)
      }}
      onDrop={(event) => {
        event.preventDefault()
        setDragging(false)
        if (event.dataTransfer.files?.length) onFiles(event.dataTransfer.files)
      }}
    >
      {dragging && <div className="drop-overlay">松开上传文件</div>}
      <div className="composer">
        {uploads.length > 0 && (
          <div className="composer-attachments">
            {uploads.map((upload) => (
              <div className={`attachment-chip ${upload.isImage ? 'image' : ''}`} key={upload.id}>
                {upload.isImage ? (
                  <img src={upload.url} alt={upload.name} />
                ) : (
                  <FileText size={14} />
                )}
                <span className="attachment-name">{upload.name}</span>
                <span className="attachment-size">{formatBytes(upload.size)}</span>
                <button
                  type="button"
                  className="attachment-remove"
                  onClick={() => onRemoveUpload(upload.id)}
                  aria-label={`移除 ${upload.name}`}
                >
                  <X size={12} />
                </button>
              </div>
            ))}
            {uploading && (
              <span className="attachment-uploading">
                <Loader2 size={13} className="spin" /> 上传中…
              </span>
            )}
          </div>
        )}
        <textarea
          id="composer-textarea"
          ref={textareaRef}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={handleKeyDown}
          onPaste={handlePaste}
          placeholder="输入知识点、题目，或直接粘贴图片 / 文件……"
          rows={1}
          disabled={loading}
        />
        {coachActions && (
          <div className="coach-action-row">
            <span className="coach-status">辅导中 · 提示 L{coachHintLevel}</span>
            <button type="button" onClick={onCoachHint} disabled={loading}>
              <Lightbulb size={13} /> 求提示
            </button>
            <button type="button" onClick={onCoachReveal} disabled={loading}>
              <Eye size={13} /> 看答案
            </button>
          </div>
        )}
        <div className="composer-bar">
          <div className="composer-left">
            <button
              type="button"
              className="image-toggle"
              onClick={() => fileInputRef.current?.click()}
              disabled={loading || uploading}
              aria-label="上传文件"
            >
              <Paperclip size={14} /> 附件
            </button>
            <input
              ref={fileInputRef}
              type="file"
              hidden
              multiple
              accept=".png,.jpg,.jpeg,.webp,.gif,.bmp,.pdf,.docx,.txt,.md,.markdown,.csv,.tsv,.json,.jsonl,.py,.js,.jsx,.ts,.tsx,.tex,.log,.yaml,.yml,.html,.htm,.xml,.ini,.toml"
              onChange={(event) => {
                if (event.target.files?.length) onFiles(event.target.files)
                event.target.value = ''
              }}
            />
            <div className="mode-switch" role="group" aria-label="回答模式">
              <button
                type="button"
                className={mode === 'chat' ? 'active' : ''}
                onClick={() => onModeChange('chat')}
                disabled={loading}
              >
                <MessageCircle size={14} /> 问答
              </button>
              <button
                type="button"
                className={mode === 'study' ? 'active' : ''}
                onClick={() => onModeChange('study')}
                disabled={loading}
              >
                <BookOpen size={14} /> 学习
              </button>
              <button
                type="button"
                className={mode === 'coach' ? 'active' : ''}
                onClick={() => onModeChange('coach')}
                disabled={loading}
              >
                <Lightbulb size={14} /> 辅导
              </button>
            </div>
            <button
              type="button"
              className={`image-toggle ${imagesEnabled ? 'on' : ''}`}
              onClick={() => onImagesEnabledChange(!imagesEnabled)}
              disabled={loading}
              aria-pressed={imagesEnabled}
            >
              <Image size={14} /> 自动配图
            </button>
            {mode === 'study' && (
              <label className="study-detail-control" title="调整讲解深度和大范围内容的拆分粒度">
                <span>讲解</span>
                <select
                  value={studyDetail}
                  onChange={(event) => onStudyDetailChange(event.target.value as StudyDetail)}
                  disabled={loading}
                  aria-label="讲解详细程度"
                >
                  <option value="detailed">详细</option>
                  <option value="medium">中等</option>
                  <option value="brief">粗略</option>
                </select>
              </label>
            )}
          </div>
          <div className="composer-right">
            <span className="composer-hint">Enter 发送 · Shift+Enter 换行</span>
            {loading ? (
              <button
                type="button"
                className="send-button stop-button"
                onClick={onStop}
                aria-label="停止生成"
                title="停止生成"
              >
                <Square size={14} fill="currentColor" />
              </button>
            ) : (
              <button
                type="button"
                className="send-button"
                onClick={onSend}
                disabled={!canSend}
                aria-label="发送"
              >
                <Send size={18} />
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
