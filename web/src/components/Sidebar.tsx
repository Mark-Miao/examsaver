import {
  BookOpen,
  CalendarClock,
  Loader2,
  MessageSquarePlus,
  Pencil,
  Search,
  Settings,
  Trash2,
  X,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { searchConversations } from '../api'
import type { Conversation, SearchConversation, Settings as SettingsType } from '../types'
import { LogoMark } from './LogoMark'

interface Props {
  open: boolean
  conversations: Conversation[]
  activeId: string | null
  settings: SettingsType
  dueCount: number
  onClose: () => void
  onNew: () => void
  onSelect: (id: string) => void
  onDelete: (id: string) => void
  onRename: (id: string, currentTitle: string) => void
  onOpenSettings: () => void
  onOpenReviews: () => void
  onOpenMistakes: () => void
  mistakesCount: number
}

function formatTime(value: string): string {
  try {
    const date = new Date(value)
    const now = new Date()
    const sameDay = date.toDateString() === now.toDateString()
    if (sameDay) {
      return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
    }
    return date.toLocaleDateString('zh-CN', { month: '2-digit', day: '2-digit' })
  } catch {
    return ''
  }
}

export function Sidebar({
  open,
  conversations,
  activeId,
  settings,
  dueCount,
  onClose,
  onNew,
  onSelect,
  onDelete,
  onRename,
  onOpenSettings,
  onOpenReviews,
  onOpenMistakes,
  mistakesCount,
}: Props) {
  const [search, setSearch] = useState('')
  const [searchResults, setSearchResults] = useState<SearchConversation[]>([])
  const [searching, setSearching] = useState(false)

  useEffect(() => {
    const query = search.trim()
    if (!query) {
      setSearchResults([])
      setSearching(false)
      return
    }
    let cancelled = false
    setSearching(true)
    const timer = window.setTimeout(() => {
      void searchConversations(query)
        .then((results) => {
          if (!cancelled) setSearchResults(results)
        })
        .catch(() => {
          if (!cancelled) setSearchResults([])
        })
        .finally(() => {
          if (!cancelled) setSearching(false)
        })
    }, 250)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [search])

  const showingSearch = search.trim().length > 0
  const list = showingSearch ? searchResults : conversations

  return (
    <aside className={`sidebar ${open ? 'open' : ''}`}>
      <div className="sidebar-top">
        <div className="brand">
          <LogoMark className="brand-logo" />
          <div>
            <h1>Examsaver</h1>
            <p>本地学习空间</p>
          </div>
        </div>
        <button type="button" className="icon-button mobile-only" onClick={onClose} aria-label="关闭侧栏">
          <X size={18} />
        </button>
      </div>

      <button type="button" className="new-chat-button" onClick={onNew}>
        <MessageSquarePlus size={17} />
        新对话
      </button>

      <div className="conversation-search">
        <Search size={14} />
        <input
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="搜索会话或消息"
          aria-label="搜索会话或消息"
        />
        {searching && <Loader2 size={14} className="spin" />}
        {search && !searching && (
          <button type="button" className="icon-button tiny" onClick={() => setSearch('')} aria-label="清除搜索">
            <X size={12} />
          </button>
        )}
      </div>

      <div className="conversation-section">
        <p className="section-label">{showingSearch ? '搜索结果' : '最近会话'}</p>
        <div className="conversation-list">
          {!showingSearch && conversations.length === 0 && (
            <p className="empty-list">还没有会话。问一个知识点开始吧。</p>
          )}
          {showingSearch && !searching && searchResults.length === 0 && (
            <p className="empty-list">没有匹配的会话或消息。</p>
          )}
          {list.map((conversation) => (
            <div
              key={conversation.id}
              className={`conversation-item ${conversation.id === activeId ? 'active' : ''}`}
              onClick={() => onSelect(conversation.id)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' || event.key === ' ') onSelect(conversation.id)
              }}
              role="button"
              tabIndex={0}
            >
              <div className="conversation-main">
                <p className="conversation-title">{conversation.title}</p>
                <p className="conversation-meta">
                  {(conversation as SearchConversation).snippet ||
                    `${conversation.message_count} 条消息 · ${formatTime(conversation.updated_at)}`}
                </p>
              </div>
              {!showingSearch && (
                <div className="conversation-actions">
                  <button
                    type="button"
                    className="icon-button tiny"
                    aria-label="重命名"
                    onClick={(event) => {
                      event.stopPropagation()
                      onRename(conversation.id, conversation.title)
                    }}
                  >
                    <Pencil size={13} />
                  </button>
                  <button
                    type="button"
                    className="icon-button tiny danger"
                    aria-label="删除"
                    onClick={(event) => {
                      event.stopPropagation()
                      onDelete(conversation.id)
                    }}
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      <div className="sidebar-footer">
        <button type="button" className="settings-button" onClick={onOpenReviews}>
          <CalendarClock size={16} />
          <span>复习计划</span>
          {dueCount > 0 && <span className="review-badge">{dueCount}</span>}
        </button>
        <button type="button" className="settings-button" onClick={onOpenMistakes}>
          <BookOpen size={16} />
          <span>错题本</span>
          {mistakesCount > 0 && <span className="review-badge">{mistakesCount}</span>}
        </button>
        <button type="button" className="settings-button" onClick={onOpenSettings}>
          <Settings size={16} />
          <span>设置</span>
        </button>
        <div className="sidebar-status">
          <span className={`status-dot ${settings.has_llm_key || settings.mock_llm || settings.llm_local ? 'ok' : ''}`} />
          <span>
            {settings.mock_llm
              ? '演示模式'
              : settings.has_llm_key || settings.llm_local
                ? settings.llm_model
                : '未配置模型'}
          </span>
        </div>
        <p className="sidebar-version">v3.0 · 本地保存</p>
      </div>
    </aside>
  )
}
