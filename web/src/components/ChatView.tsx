import {
  Atom,
  BookOpen,
  FlaskConical,
  Image as ImageIcon,
  Pencil,
  PencilRuler,
  RefreshCw,
  ShieldCheck,
  X,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { Asset, Message, Settings } from '../types'
import { MessageBubble } from './MessageBubble'

interface Props {
  messages: Message[]
  loading: boolean
  stage: string
  settings: Settings
  onOpenSettings: () => void
  onSuggestion: (text: string) => void
  onQuizGraded: () => void
  onQuizExplanationStart: (messageId: string) => void
  onQuizExplanationDelta: (messageId: string, text: string) => void
  onQuizExplanation: (message: Message) => void
  onRegenerate: () => void
  onEditLast: () => void
}

const GREETINGS = [
  '今天想弄懂什么？',
  '今天想从哪里开始？',
  '有什么想一起弄明白的？',
  '今天想探索什么？',
  '想先聊哪个知识点？',
  '今天有什么想搞清楚的？',
  '从一个好问题开始吧。',
  '你想先弄懂哪一件事？',
  '今天想学点什么？',
  '有什么卡住的地方吗？',
]

function pickGreeting(previous?: string): string {
  const options = previous ? GREETINGS.filter((greeting) => greeting !== previous) : GREETINGS
  return options[Math.floor(Math.random() * options.length)]
}

const SUGGESTIONS = [
  {
    icon: Atom,
    title: '动物细胞结构',
    text: '用图示讲解动物细胞的结构，并说明各部分的功能',
  },
  {
    icon: FlaskConical,
    title: '乙醇的结构式',
    text: '乙醇的结构式长什么样？顺便讲讲它为什么能和水互溶',
  },
  {
    icon: BookOpen,
    title: '牛顿第二定律',
    text: '解释牛顿第二定律，配图，并出 3 道自测题',
  },
  {
    icon: PencilRuler,
    title: '引导我解题',
    text: '我想自己做出这道题，请一步一步引导我，不要直接给答案：',
  },
]

export function ChatView({
  messages,
  loading,
  stage,
  settings,
  onOpenSettings,
  onSuggestion,
  onQuizGraded,
  onQuizExplanationStart,
  onQuizExplanationDelta,
  onQuizExplanation,
  onRegenerate,
  onEditLast,
}: Props) {
  const bottomRef = useRef<HTMLDivElement>(null)
  const scrollRef = useRef<HTMLDivElement>(null)
  const lastQuizIdRef = useRef<string | null>(null)
  const hadMessagesRef = useRef(false)
  const [greeting, setGreeting] = useState(() => pickGreeting())
  const [lightbox, setLightbox] = useState<Asset | null>(null)

  useEffect(() => {
    if (messages.length > 0) {
      hadMessagesRef.current = true
      return
    }
    if (!hadMessagesRef.current) return
    hadMessagesRef.current = false
    setGreeting((previous) => pickGreeting(previous))
  }, [messages.length])

  useEffect(() => {
    const latestQuiz = [...messages].reverse().find((message) => message.quiz)?.quiz
    const quizJustArrived = Boolean(latestQuiz && latestQuiz.id !== lastQuizIdRef.current)
    if (latestQuiz) lastQuizIdRef.current = latestQuiz.id
    const frame = requestAnimationFrame(() => {
      const scroller = scrollRef.current
      if (!scroller) return
      if (messages.length === 0) {
        scroller.scrollTop = 0
        return
      }
      if (quizJustArrived && latestQuiz && !latestQuiz.attempt) {
        const paper = scroller.querySelector(`[data-quiz-id="${latestQuiz.id}"]`)
        if (paper) {
          paper.scrollIntoView({ block: 'start' })
          return
        }
      }
      scroller.scrollTop = scroller.scrollHeight
    })
    return () => cancelAnimationFrame(frame)
  }, [messages, loading, stage])

  useEffect(() => {
    if (!lightbox) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setLightbox(null)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [lightbox])

  if (messages.length === 0) {
    const configured = settings.has_llm_key || settings.mock_llm || settings.llm_local
    return (
      <div className="chat-scroll empty-scroll" ref={scrollRef}>
        <div className="empty-state">
          <h2 key={greeting}>{greeting}</h2>
          <p className="empty-lead">
            从一道题、一个概念，或一份附件开始。Examsaver 会把思路拆开、配上图示，
            再陪你练到真的会。
          </p>

          {!configured && (
            <div className="config-callout">
              <div>
                <strong>还差一步：配置模型</strong>
                <p>填入你自己的 API Key 后即可开始。密钥只保存在本机。</p>
              </div>
              <button type="button" className="primary-button small" onClick={onOpenSettings}>
                打开设置
              </button>
            </div>
          )}

          <div className="suggestion-grid">
            {SUGGESTIONS.map((suggestion) => {
              const Icon = suggestion.icon
              return (
                <button
                  type="button"
                  className="suggestion-card"
                  key={suggestion.title}
                  onClick={() => onSuggestion(suggestion.text)}
                >
                  <span className="suggestion-icon">
                    <Icon size={18} />
                  </span>
                  <span>
                    <strong>{suggestion.title}</strong>
                    <small>{suggestion.text}</small>
                  </span>
                </button>
              )
            })}
          </div>

          <div className="feature-strip">
            <span>
              <ShieldCheck size={14} /> 只检索许可清晰的图片
            </span>
            <span>
              <ImageIcon size={14} /> 自动配 3–4 张（可用时）
            </span>
            <span>
              <BookOpen size={14} /> 学习模式自动出题
            </span>
          </div>
        </div>
        <div ref={bottomRef} />
      </div>
    )
  }

  return (
    <div className="chat-scroll" ref={scrollRef}>
      <div className="message-list">
        {messages.map((message, index) => (
          <div className="message-block" key={message.id}>
            <MessageBubble
              message={message}
              stage={
                loading && index === messages.length - 1 && message.role === 'assistant'
                  ? stage
                  : undefined
              }
              onImageOpen={setLightbox}
              onQuizGraded={onQuizGraded}
              onQuizExplanationStart={onQuizExplanationStart}
              onQuizExplanationDelta={onQuizExplanationDelta}
              onQuizExplanation={onQuizExplanation}
            />
            {!loading &&
              index === messages.length - 1 &&
              message.role === 'assistant' &&
              message.status !== 'streaming' && (
                <div className="message-actions">
                  <button type="button" onClick={onRegenerate}>
                    <RefreshCw size={13} /> 重新生成
                  </button>
                  <button type="button" onClick={onEditLast}>
                    <Pencil size={13} /> 编辑上一条
                  </button>
                </div>
              )}
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {lightbox && (
        <div className="lightbox" onClick={() => setLightbox(null)}>
          <div className="lightbox-panel" onClick={(event) => event.stopPropagation()}>
            <button
              type="button"
              className="lightbox-close"
              onClick={() => setLightbox(null)}
              aria-label="关闭大图"
            >
              <X size={20} />
            </button>
            <img src={lightbox.url} alt={lightbox.caption || lightbox.title || '图示'} />
            <div className="lightbox-meta">
              <p>{lightbox.caption || lightbox.title}</p>
              <span>
                {lightbox.provider} · {lightbox.license}
              </span>
              {lightbox.source_page && (
                <a href={lightbox.source_page} target="_blank" rel="noreferrer">
                  查看原始来源
                </a>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
