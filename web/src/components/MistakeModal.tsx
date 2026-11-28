import { BookOpen, Download, Loader2, RefreshCw, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { getMistakes } from '../api'
import type { MistakeItem, MistakeTopic } from '../types'

interface Props {
  open: boolean
  onClose: () => void
  onStart: (topic: string) => void
  onOpenConversation: (id: string) => void
}

function answerText(item: MistakeItem, value: unknown): string {
  if (value === null || value === undefined || value === '') return '未作答'
  if (item.type === 'mcq') {
    const index = typeof value === 'number' ? value : Number(value)
    if (Number.isInteger(index) && item.options?.[index] !== undefined) {
      return `${String.fromCharCode(65 + index)}. ${item.options[index]}`
    }
    const matched = item.options?.indexOf(String(value)) ?? -1
    if (matched >= 0) return `${String.fromCharCode(65 + matched)}. ${item.options?.[matched]}`
  }
  if (item.type === 'true_false') {
    if (value === true || value === 'true') return '正确'
    if (value === false || value === 'false') return '错误'
  }
  return String(value)
}

function downloadMarkdown(items: MistakeItem[]) {
  const lines = ['# Examsaver 错题本', '']
  for (const item of items) {
    lines.push(`## ${item.topic} · ${item.stem}`)
    lines.push(`- 你的答案：${answerText(item, item.student_answer)}`)
    lines.push(`- 正确答案：${answerText(item, item.correct_answer)}`)
    if (item.feedback) lines.push(`- 问题：${item.feedback}`)
    if (item.explanation) lines.push(`- 解析：${item.explanation}`)
    lines.push(`- 来源会话：${item.conversation_title}`)
    lines.push('')
  }
  const blob = new Blob([lines.join('\n')], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = 'Examsaver-错题本.md'
  anchor.click()
  URL.revokeObjectURL(url)
}

export function MistakeModal({ open, onClose, onStart, onOpenConversation }: Props) {
  const [items, setItems] = useState<MistakeItem[]>([])
  const [topics, setTopics] = useState<MistakeTopic[]>([])
  const [filter, setFilter] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await getMistakes()
      setItems(data.items)
      setTopics(data.topics)
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : '加载错题失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (open) void load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  if (!open) return null
  const visible = filter ? items.filter((item) => item.topic === filter) : items

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="settings-modal mistake-modal" onClick={(event) => event.stopPropagation()}>
        <div className="settings-header">
          <div>
            <h2>
              <BookOpen size={18} /> 错题本
            </h2>
            <p>最近一次自测中的错题和薄弱知识点。</p>
          </div>
          <button type="button" className="icon-button" onClick={onClose} aria-label="关闭">
            <X size={19} />
          </button>
        </div>
        <div className="settings-body">
          {loading && (
            <div className="quiz-loading">
              <Loader2 size={20} className="spin" />
              <p>正在整理错题…</p>
            </div>
          )}
          {error && <div className="notice error">{error}</div>}
          {!loading && !error && items.length === 0 && (
            <div className="quiz-empty">
              <p>还没有错题。先在学习模式完成一次小测吧。</p>
              <button type="button" className="secondary-button" onClick={onClose}>
                继续学习
              </button>
            </div>
          )}
          {!loading && items.length > 0 && (
            <>
              <div className="mistake-toolbar">
                <div className="mistake-topics">
                  <button type="button" className={!filter ? 'active' : ''} onClick={() => setFilter('')}>
                    全部 {items.length}
                  </button>
                  {topics.map((topic) => (
                    <button
                      type="button"
                      key={topic.topic}
                      className={filter === topic.topic ? 'active' : ''}
                      onClick={() => setFilter(topic.topic)}
                    >
                      {topic.topic} {topic.wrong_count}
                    </button>
                  ))}
                </div>
                <button type="button" className="secondary-button" onClick={() => downloadMarkdown(visible)}>
                  <Download size={14} /> 导出
                </button>
              </div>
              <div className="mistake-list">
                {visible.map((item, index) => (
                  <article className="mistake-item" key={`${item.quiz_id}-${item.id}-${index}`}>
                    <div className="mistake-item-head">
                      <span>{item.topic}</span>
                      <small>{item.conversation_title}</small>
                    </div>
                    <p className="mistake-stem">{item.stem}</p>
                    <p>你的答案：<strong>{answerText(item, item.student_answer)}</strong></p>
                    <p>正确答案：<strong>{answerText(item, item.correct_answer)}</strong></p>
                    {item.feedback && <p className="mistake-feedback">{item.feedback}</p>}
                    {item.explanation && <p className="mistake-explanation">{item.explanation}</p>}
                    <div className="mistake-actions">
                      <button type="button" className="secondary-button" onClick={() => onOpenConversation(item.conversation_id)}>
                        查看原对话
                      </button>
                      <button type="button" className="primary-button small" onClick={() => onStart(item.topic)}>
                        <RefreshCw size={13} /> 再测这个知识点
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
