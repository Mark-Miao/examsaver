import { CalendarClock, Play, X } from 'lucide-react'
import type { ReviewItem } from '../types'

interface Props {
  open: boolean
  items: ReviewItem[]
  onClose: () => void
  onStart: (topic: string) => void
}

function formatInterval(days: number): string {
  if (days < 1 / 24) return `${Math.max(1, Math.round(days * 24 * 60))} 分钟`
  if (days < 1) return `${(days * 24).toFixed(1)} 小时`
  return `${days.toFixed(1)} 天`
}

function formatDate(value: string): string {
  try {
    return new Date(value).toLocaleString('zh-CN', {
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
    })
  } catch {
    return value
  }
}

export function ReviewModal({ open, items, onClose, onStart }: Props) {
  if (!open) return null
  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="settings-modal review-modal" onClick={(event) => event.stopPropagation()}>
        <div className="settings-header">
          <div>
            <h2>
              <CalendarClock size={18} /> 复习计划
            </h2>
            <p>到期的知识点会自动出现在这里；完成自测后更新下次复习时间。</p>
          </div>
          <button type="button" className="icon-button" onClick={onClose} aria-label="关闭">
            <X size={19} />
          </button>
        </div>
        <div className="settings-body">
          {items.length === 0 ? (
            <div className="quiz-empty">
              <p>今天没有到期的复习。完成一次自测后，系统会自动安排下一次复习。</p>
            </div>
          ) : (
            <div className="review-list">
              {items.map((item) => (
                <div className="review-item" key={item.id}>
                  <div>
                    <strong>{item.topic}</strong>
                    <p>
                      到期 {formatDate(item.due_at)} · 间隔 {formatInterval(item.interval_days)}
                      {item.last_score !== null ? ` · 上次 ${item.last_score} 分` : ''}
                    </p>
                  </div>
                  <button
                    type="button"
                    className="secondary-button"
                    onClick={() => onStart(item.topic)}
                  >
                    <Play size={13} /> 开始复习
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
