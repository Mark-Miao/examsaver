import {
  AlertCircle,
  CalendarClock,
  ClipboardCheck,
  Download,
  Menu,
  Moon,
  Settings as SettingsIcon,
  Sun,
  Wrench,
  X,
} from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  createConversation,
  deleteConversation,
  editLastTurn,
  getCoachState,
  getConversation,
  getDueReviews,
  getMistakes,
  getSettings,
  listConversations,
  renameConversation,
  streamChat,
  uploadFile,
} from './api'
import { ChatView } from './components/ChatView'
import { Composer } from './components/Composer'
import { ExportModal } from './components/ExportModal'
import { LogoMark } from './components/LogoMark'
import { MistakeModal } from './components/MistakeModal'
import { OnboardingModal } from './components/OnboardingModal'
import { QuizModal } from './components/QuizModal'
import { ReviewModal } from './components/ReviewModal'
import { SettingsModal } from './components/SettingsModal'
import { Sidebar } from './components/Sidebar'
import { ToolsModal } from './components/ToolsModal'
import type {
  Asset,
  ChatMode,
  CoachState,
  Conversation,
  Message,
  Quiz,
  ReviewItem,
  Settings,
  StudyDetail,
  Upload,
} from './types'

function mergeQuizzes(messages: Message[], quizzes: Quiz[] = []): Message[] {
  const byMessage = new Map(
    quizzes
      .filter((quiz) => Boolean(quiz.message_id))
      .map((quiz) => [String(quiz.message_id), quiz]),
  )
  if (!byMessage.size) return messages
  return messages.map((message) =>
    byMessage.has(message.id) ? { ...message, quiz: byMessage.get(message.id) } : message,
  )
}

export default function App() {
  const [settings, setSettings] = useState<Settings | null>(null)
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [activeId, setActiveId] = useState<string | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [mode, setMode] = useState<ChatMode>('chat')
  const [studyDetail, setStudyDetail] = useState<StudyDetail>(() => {
    try {
      const saved = localStorage.getItem('examsaver-study-detail')
      if (saved === 'detailed' || saved === 'medium' || saved === 'brief') return saved
    } catch {
      // Private browsing can block storage; use the default.
    }
    return 'medium'
  })
  const [imagesEnabled, setImagesEnabled] = useState(true)
  const [loading, setLoading] = useState(false)
  const [stage, setStage] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [toolsOpen, setToolsOpen] = useState(false)
  const [exportOpen, setExportOpen] = useState(false)
  const [quizOpen, setQuizOpen] = useState(false)
  const [quizTopic, setQuizTopic] = useState<string | undefined>(undefined)
  const [reviewOpen, setReviewOpen] = useState(false)
  const [mistakeOpen, setMistakeOpen] = useState(false)
  const [mistakeCount, setMistakeCount] = useState(0)
  const [onboardingOpen, setOnboardingOpen] = useState(false)
  const [dueReviews, setDueReviews] = useState<ReviewItem[]>([])
  const [reminderHidden, setReminderHidden] = useState(false)
  const [uploads, setUploads] = useState<Upload[]>([])
  const [uploading, setUploading] = useState(false)
  const [coachState, setCoachState] = useState<CoachState | null>(null)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [booting, setBooting] = useState(true)
  const [bootError, setBootError] = useState<string | null>(null)
  const [theme, setTheme] = useState<'light' | 'dark'>(() =>
    document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light',
  )

  const activeIdRef = useRef<string | null>(null)
  const assistantIdRef = useRef<string | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  useEffect(() => {
    try {
      localStorage.setItem('examsaver-study-detail', studyDetail)
    } catch {
      // The preference is still applied for this tab.
    }
  }, [studyDetail])

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    try {
      localStorage.setItem('examsaver-theme', theme)
    } catch {
      // Private browsing can block storage; the selected theme still applies for this tab.
    }
    document
      .querySelector('meta[name="theme-color"]')
      ?.setAttribute('content', theme === 'dark' ? '#1a1916' : '#f7f4ed')
  }, [theme])

  const selectActive = useCallback((id: string | null) => {
    activeIdRef.current = id
    setActiveId(id)
  }, [])

  const refreshConversations = useCallback(async () => {
    const list = await listConversations()
    setConversations(list)
    return list
  }, [])

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const [loadedSettings, list, reviews, mistakes] = await Promise.all([
          getSettings(),
          listConversations(),
          getDueReviews().catch(() => ({ items: [], count: 0 })),
          getMistakes().catch(() => ({ items: [], topics: [], count: 0 })),
        ])
        if (cancelled) return
        setSettings(loadedSettings)
        setImagesEnabled(loadedSettings.images_enabled)
        setConversations(list)
        setDueReviews(reviews.items)
        setMistakeCount(mistakes.count)
        try {
          if (
            !loadedSettings.has_llm_key &&
            !loadedSettings.llm_local &&
            !loadedSettings.mock_llm &&
            !localStorage.getItem('examsaver-onboarded')
          ) {
            setOnboardingOpen(true)
          }
        } catch {
          // Private browsing can block storage; skip onboarding instead of failing boot.
        }
        if (list.length > 0) {
          selectActive(list[0].id)
          try {
            const detail = await getConversation(list[0].id)
            if (!cancelled) setMessages(mergeQuizzes(detail.messages, detail.quizzes))
          } catch {
            // Keep the empty state if the first conversation cannot be loaded.
          }
        }
      } catch (loadError) {
        if (!cancelled) {
          setBootError(loadError instanceof Error ? loadError.message : '无法连接本地服务')
        }
      } finally {
        if (!cancelled) setBooting(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [selectActive])

  const refreshReviews = useCallback(async () => {
    try {
      const reviews = await getDueReviews()
      setDueReviews(reviews.items)
    } catch {
      // Review scheduling is optional; avoid interrupting the chat.
    }
  }, [])

  const refreshMistakes = useCallback(async () => {
    try {
      const data = await getMistakes()
      setMistakeCount(data.count)
    } catch {
      // The notebook is optional; never block chat on it.
    }
  }, [])

  const handleQuizGraded = useCallback(() => {
    void refreshReviews()
    void refreshMistakes()
  }, [refreshReviews, refreshMistakes])

  useEffect(() => {
    if (!dueReviews.length || !('Notification' in window)) return
    if (Notification.permission !== 'granted') return
    const today = new Date().toISOString().slice(0, 10)
    try {
      if (localStorage.getItem('examsaver-review-notified') === today) return
      new Notification('Examsaver 复习提醒', {
        body: `今天有 ${dueReviews.length} 个知识点待复习。`,
        icon: '/logo.svg',
      })
      localStorage.setItem('examsaver-review-notified', today)
    } catch {
      // Notifications can be blocked by the browser.
    }
  }, [dueReviews.length])

  const enableReviewNotifications = async () => {
    if (!('Notification' in window)) {
      setError('当前浏览器不支持系统通知。')
      return
    }
    try {
      const permission = await Notification.requestPermission()
      if (permission === 'granted') {
        new Notification('Examsaver 复习提醒已开启', {
          body: '有到期知识点时，我会在打开应用时提醒你。',
          icon: '/logo.svg',
        })
      } else {
        setError('浏览器未允许通知。')
      }
    } catch {
      setError('无法开启浏览器通知。')
    }
  }

  const handleQuizExplanationStart = useCallback((messageId: string) => {
    setMessages((previous) =>
      previous.some((message) => message.id === messageId)
        ? previous
        : [
            ...previous,
            {
              id: messageId,
              role: 'assistant',
              content: '',
              status: 'streaming',
              assets: [],
            },
          ],
    )
  }, [])

  const handleQuizExplanationDelta = useCallback((messageId: string, text: string) => {
    setMessages((previous) =>
      previous.map((message) =>
        message.id === messageId
          ? { ...message, content: message.content + text }
          : message,
      ),
    )
  }, [])

  const handleQuizExplanation = useCallback(
    (message: Message) => {
      setMessages((previous) =>
        previous.some((item) => item.id === message.id)
          ? previous.map((item) => (item.id === message.id ? message : item))
          : [...previous, message],
      )
      void refreshConversations()
    },
    [refreshConversations],
  )

  const handleStreamEvent = useCallback((event: string, data: any) => {
    if (event === 'stage') {
      setStage(String(data?.label || '正在处理'))
    } else if (event === 'assets') {
      const assets = (data?.assets || []) as Asset[]
      setMessages((previous) =>
        previous.map((message) =>
          message.id === assistantIdRef.current ? { ...message, assets } : message,
        ),
      )
    } else if (event === 'message_start') {
      const oldId = assistantIdRef.current
      const newId = String(data?.message_id || oldId)
      assistantIdRef.current = newId
      const assets = (data?.assets || []) as Asset[]
      setMessages((previous) =>
        previous.map((message) =>
          message.id === oldId
            ? { ...message, id: newId, assets: assets.length ? assets : message.assets }
            : message,
        ),
      )
    } else if (event === 'quiz') {
      const quiz = data?.quiz as Quiz | undefined
      const messageId = String(data?.message_id || assistantIdRef.current || '')
      if (quiz && messageId) {
        setMessages((previous) =>
          previous.map((message) =>
            message.id === messageId ? { ...message, quiz } : message,
          ),
        )
      }
    } else if (event === 'delta') {
      const chunk = String(data?.text || '')
      if (!chunk) return
      setMessages((previous) =>
        previous.map((message) =>
          message.id === assistantIdRef.current
            ? { ...message, content: message.content + chunk }
            : message,
        ),
      )
    } else if (event === 'error') {
      setError(String(data?.message || '生成失败'))
      setStage('生成失败')
    }
  }, [])

  const refreshCoachState = useCallback(async (conversationId: string | null) => {
    if (!conversationId) {
      setCoachState(null)
      return
    }
    try {
      setCoachState(await getCoachState(conversationId))
    } catch {
      setCoachState(null)
    }
  }, [])

  useEffect(() => {
    if (mode === 'coach' && activeId) {
      void refreshCoachState(activeId)
    } else {
      setCoachState(null)
    }
  }, [mode, activeId, refreshCoachState])

  const handleNewChat = () => {
    if (loading) return
    selectActive(null)
    setMessages([])
    setInput('')
    setError(null)
    setStage('')
    setQuizOpen(false)
    setQuizTopic(undefined)
    setReviewOpen(false)
    setUploads([])
    setCoachState(null)
    setSidebarOpen(false)
  }

  const handleSelect = async (id: string) => {
    if (loading) {
      setError('当前回答还在生成，完成后再切换会话。')
      return
    }
    try {
      selectActive(id)
      setSidebarOpen(false)
      setError(null)
      setQuizOpen(false)
      setQuizTopic(undefined)
      setUploads([])
      setCoachState(null)
      const detail = await getConversation(id)
      setMessages(mergeQuizzes(detail.messages, detail.quizzes))
    } catch (selectionError) {
      setError(selectionError instanceof Error ? selectionError.message : '加载会话失败')
    }
  }

  const handleDelete = async (id: string) => {
    if (!window.confirm('删除这个会话及其本地记录？')) return
    try {
      await deleteConversation(id)
      await refreshConversations()
      if (activeIdRef.current === id) handleNewChat()
    } catch (deleteError) {
      setError(deleteError instanceof Error ? deleteError.message : '删除失败')
    }
  }

  const handleRename = async (id: string, currentTitle: string) => {
    const next = window.prompt('重命名会话', currentTitle)
    if (!next || next.trim() === currentTitle) return
    try {
      await renameConversation(id, next.trim())
      await refreshConversations()
    } catch (renameError) {
      setError(renameError instanceof Error ? renameError.message : '重命名失败')
    }
  }

  const handleSend = async (override?: string, overrideMode?: ChatMode) => {
    const sendUploads = uploads
    const text = (override ?? input).trim() || (sendUploads.length ? '请根据附件内容帮我讲解。' : '')
    if (!text || loading || !settings) return
    if (!settings.has_llm_key && !settings.mock_llm && !settings.llm_local) {
      setError('请先在设置中填写模型 API Key。')
      setSettingsOpen(true)
      return
    }

    setInput('')
    setUploads([])
    setError(null)
    setLoading(true)
    setStage('正在准备')
    let conversationId = activeIdRef.current
    let tempAssistantId = ''

    try {
      if (!conversationId) {
        const conversation = await createConversation()
        conversationId = conversation.id
        selectActive(conversation.id)
        setConversations((previous) => [conversation, ...previous])
      }

      const tempUserId = `temp-user-${Date.now()}`
      tempAssistantId = `temp-assistant-${Date.now()}`
      assistantIdRef.current = tempAssistantId
      setMessages((previous) => [
        ...previous,
        {
          id: tempUserId,
          role: 'user',
          content: text,
          status: 'complete',
          assets: [],
          uploads: sendUploads,
        },
        {
          id: tempAssistantId,
          role: 'assistant',
          content: '',
          status: 'streaming',
          assets: [],
        },
      ])

      const sendMode = overrideMode ?? mode
      const controller = new AbortController()
      abortRef.current = controller
      try {
        await streamChat(
          {
            conversation_id: conversationId,
            message: text,
            mode: sendMode,
            study_detail: studyDetail,
            images_enabled: imagesEnabled,
            image_count: settings.image_count,
            upload_ids: sendUploads.map((upload) => upload.id),
          },
          { onEvent: handleStreamEvent },
          controller.signal,
        )
      } catch (sendError) {
        if ((sendError as Error)?.name !== 'AbortError') throw sendError
      } finally {
        abortRef.current = null
      }

      setLoading(false)
      setStage('')
      await refreshConversations()
      if (sendMode === 'coach') await refreshCoachState(conversationId)
      const detail = await getConversation(conversationId)
      if (activeIdRef.current === conversationId) setMessages(mergeQuizzes(detail.messages, detail.quizzes))
    } catch (sendError) {
      setLoading(false)
      setStage('')
      setError(sendError instanceof Error ? sendError.message : '发送失败')
      if (conversationId) {
        try {
          const detail = await getConversation(conversationId)
          if (activeIdRef.current === conversationId) setMessages(mergeQuizzes(detail.messages, detail.quizzes))
        } catch {
          // Keep the optimistic messages if the conversation cannot be reloaded.
        }
      } else if (tempAssistantId) {
        setMessages((previous) => previous.filter((message) => message.id !== tempAssistantId))
      }
    }
  }

  const handleStop = useCallback(() => {
    abortRef.current?.abort()
  }, [])

  const handleRegenerate = async () => {
    if (!activeIdRef.current || loading || !settings) return
    const lastUserIndex = messages.map((message) => message.role).lastIndexOf('user')
    if (lastUserIndex < 0) return
    const conversationId = activeIdRef.current
    const lastUser = messages[lastUserIndex]
    const tempAssistantId = `temp-assistant-${Date.now()}`
    assistantIdRef.current = tempAssistantId
    setMessages((previous) => [
      ...previous.slice(0, lastUserIndex + 1),
      {
        id: tempAssistantId,
        role: 'assistant',
        content: '',
        status: 'streaming',
        assets: [],
      },
    ])
    setError(null)
    setStage('正在重新生成')
    setLoading(true)
    const controller = new AbortController()
    abortRef.current = controller
    try {
      await streamChat(
        {
          conversation_id: conversationId,
          message: lastUser.content,
          mode,
          study_detail: studyDetail,
          regenerate: true,
          images_enabled: imagesEnabled,
          image_count: settings.image_count,
          upload_ids: [],
        },
        { onEvent: handleStreamEvent },
        controller.signal,
      )
    } catch (sendError) {
      if ((sendError as Error)?.name !== 'AbortError') {
        setError(sendError instanceof Error ? sendError.message : '重新生成失败')
      }
    } finally {
      abortRef.current = null
      setLoading(false)
      setStage('')
    }
    try {
      await refreshConversations()
      const detail = await getConversation(conversationId)
      if (activeIdRef.current === conversationId) {
        setMessages(mergeQuizzes(detail.messages, detail.quizzes))
      }
    } catch {
      // Keep the optimistic answer if the conversation cannot be reloaded.
    }
  }

  const handleEditLast = async () => {
    const conversationId = activeIdRef.current
    if (!conversationId || loading) return
    if (!window.confirm('编辑上一条消息？当前回答会被删除。')) return
    try {
      const result = await editLastTurn(conversationId)
      setMessages((previous) =>
        previous.filter((message) => !result.deleted_message_ids.includes(message.id)),
      )
      setInput(result.message.content)
      setUploads(result.message.uploads || [])
      setError(null)
      setStage('')
      await refreshConversations()
      window.setTimeout(
        () => document.getElementById('composer-textarea')?.focus(),
        0,
      )
    } catch (editError) {
      setError(editError instanceof Error ? editError.message : '编辑失败')
    }
  }

  const handleFiles = async (files: FileList | File[]) => {
    const incoming = Array.from(files)
    if (!incoming.length) return
    const remaining = 5 - uploads.length
    if (remaining <= 0) {
      setError('一次最多上传 5 个附件。')
      return
    }
    setUploading(true)
    setError(null)
    const failures: string[] = []
    if (incoming.length > remaining) {
      failures.push(`一次最多上传 5 个附件，已忽略多出的 ${incoming.length - remaining} 个。`)
    }
    for (const file of incoming.slice(0, remaining)) {
      try {
        const uploaded = await uploadFile(file)
        setUploads((previous) =>
          previous.some((item) => item.id === uploaded.id) ? previous : [...previous, uploaded],
        )
      } catch (uploadError) {
        const reason = uploadError instanceof Error ? uploadError.message : '上传失败'
        failures.push(`${file.name || '文件'}：${reason}`)
      }
    }
    if (failures.length) setError(failures.join('；'))
    setUploading(false)
  }

  const handleRemoveUpload = (id: string) => {
    setUploads((previous) => previous.filter((upload) => upload.id !== id))
  }

  const handleOpenQuiz = () => {
    setQuizTopic(undefined)
    setQuizOpen(true)
  }

  const handleStartReview = async (topic: string) => {
    setReviewOpen(false)
    setQuizTopic(topic)
    let conversationId = activeIdRef.current
    if (!conversationId) {
      try {
        const conversation = await createConversation(`复习：${topic}`)
        conversationId = conversation.id
        selectActive(conversation.id)
        setConversations((previous) => [conversation, ...previous])
        setMessages([])
      } catch (reviewError) {
        setError(reviewError instanceof Error ? reviewError.message : '创建复习会话失败')
        return
      }
    }
    setQuizOpen(true)
  }

  const handleRemediate = (prompt: string) => {
    setQuizOpen(false)
    setQuizTopic(undefined)
    setMode('study')
    void handleSend(prompt, 'study')
  }

  const handleCoachHint = () => {
    if (loading) return
    void handleSend('给我一个提示，先不要给最终答案。', 'coach')
  }

  const handleCoachReveal = () => {
    if (loading) return
    if (!window.confirm('确定要看完整答案吗？这会把本次辅导标记为已揭晓。')) return
    void handleSend('我已经尝试过了，请给我完整解答。', 'coach')
  }

  const handleSuggestion = (text: string) => {
    setInput(text)
    setSidebarOpen(false)
    window.setTimeout(() => document.getElementById('composer-textarea')?.focus(), 0)
  }

  const handleSettingsSaved = (next: Settings) => {
    setSettings(next)
    setImagesEnabled(next.images_enabled)
    setError(null)
  }

  if (booting) {
    return (
      <div className="boot-screen">
        <LogoMark className="boot-mark" />
        <p>正在启动本地学习空间…</p>
      </div>
    )
  }

  if (bootError || !settings) {
    return (
      <div className="boot-screen boot-error">
        <AlertCircle size={26} />
        <h2>本地服务连接失败</h2>
        <p>{bootError || '未知错误'}</p>
        <button type="button" className="primary-button" onClick={() => window.location.reload()}>
          重试
        </button>
      </div>
    )
  }

  const activeConversation = conversations.find((conversation) => conversation.id === activeId)
  const activeTitle = activeConversation?.title || '新对话'
  const detailLabel =
    studyDetail === 'detailed' ? '详细' : studyDetail === 'brief' ? '粗略' : '中等'
  const modeLabel =
    mode === 'study'
      ? `学习模式 · ${detailLabel}讲解`
      : mode === 'coach'
        ? '辅导模式'
        : '自由问答'
  const modelLabel = settings.mock_llm ? '演示模式' : settings.llm_model

  return (
    <div className="app-shell">
      <Sidebar
        open={sidebarOpen}
        conversations={conversations}
        activeId={activeId}
        settings={settings}
        dueCount={dueReviews.length}
        onClose={() => setSidebarOpen(false)}
        onNew={handleNewChat}
        onSelect={handleSelect}
        onDelete={handleDelete}
        onRename={handleRename}
        onOpenSettings={() => setSettingsOpen(true)}
        onOpenReviews={() => setReviewOpen(true)}
        onOpenMistakes={() => setMistakeOpen(true)}
        mistakesCount={mistakeCount}
      />

      {sidebarOpen && <div className="mobile-overlay" onClick={() => setSidebarOpen(false)} />}

      <main className="main-panel">
        <header className="topbar">
          <button
            type="button"
            className="icon-button mobile-only"
            onClick={() => setSidebarOpen(true)}
            aria-label="打开侧栏"
          >
            <Menu size={20} />
          </button>
          <div className="topbar-title">
            <h2>{activeTitle}</h2>
            <p>
              {modeLabel} · {modelLabel}
            </p>
          </div>
          <div className="topbar-actions">
            {settings.mock_llm && <span className="demo-chip">演示</span>}
            <button
              type="button"
              className="icon-button theme-toggle"
              onClick={() => setTheme((current) => (current === 'dark' ? 'light' : 'dark'))}
              aria-label={theme === 'dark' ? '切换到浅色模式' : '切换到深色模式'}
              title={theme === 'dark' ? '切换到浅色模式' : '切换到深色模式'}
            >
              {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
            </button>
            <button
              type="button"
              className="icon-button"
              onClick={handleOpenQuiz}
              aria-label="生成自测"
              disabled={!activeId || messages.length === 0}
            >
              <ClipboardCheck size={18} />
            </button>
            <button
              type="button"
              className="icon-button"
              onClick={() => setExportOpen(true)}
              aria-label="导出聊天记录"
              disabled={messages.length === 0}
            >
              <Download size={18} />
            </button>
            <button
              type="button"
              className="icon-button"
              onClick={() => setToolsOpen(true)}
              aria-label="打开本地工具"
            >
              <Wrench size={18} />
            </button>
            <button
              type="button"
              className="icon-button"
              onClick={() => setSettingsOpen(true)}
              aria-label="打开设置"
            >
              <SettingsIcon size={19} />
            </button>
          </div>
        </header>

        {error && (
          <div className="error-banner">
            <AlertCircle size={17} />
            <span>{error}</span>
            {error.includes('API Key') && (
              <button type="button" className="text-button" onClick={() => setSettingsOpen(true)}>
                去设置
              </button>
            )}
            <button type="button" className="icon-button tiny" onClick={() => setError(null)} aria-label="关闭">
              <X size={15} />
            </button>
          </div>
        )}

        {dueReviews.length > 0 && !reminderHidden && (
          <div className="review-reminder">
            <CalendarClock size={16} />
            <span>今天有 {dueReviews.length} 个知识点待复习。</span>
            <button type="button" className="text-button" onClick={() => setReviewOpen(true)}>
              开始复习
            </button>
            {'Notification' in window && Notification.permission !== 'granted' && (
              <button type="button" className="text-button" onClick={() => void enableReviewNotifications()}>
                开启通知
              </button>
            )}
            <button
              type="button"
              className="icon-button tiny"
              onClick={() => setReminderHidden(true)}
              aria-label="关闭复习提醒"
            >
              <X size={14} />
            </button>
          </div>
        )}

        <ChatView
          messages={messages}
          loading={loading}
          stage={stage}
          settings={settings}
          onOpenSettings={() => setSettingsOpen(true)}
          onSuggestion={handleSuggestion}
          onQuizGraded={handleQuizGraded}
          onQuizExplanationStart={handleQuizExplanationStart}
          onQuizExplanationDelta={handleQuizExplanationDelta}
          onQuizExplanation={handleQuizExplanation}
          onRegenerate={() => void handleRegenerate()}
          onEditLast={() => void handleEditLast()}
        />

        <Composer
          value={input}
          onChange={setInput}
          onSend={() => handleSend()}
          onStop={handleStop}
          loading={loading}
          mode={mode}
          onModeChange={setMode}
          studyDetail={studyDetail}
          onStudyDetailChange={setStudyDetail}
          imagesEnabled={imagesEnabled}
          onImagesEnabledChange={setImagesEnabled}
          uploads={uploads}
          uploading={uploading}
          onFiles={handleFiles}
          onRemoveUpload={handleRemoveUpload}
          coachActions={mode === 'coach' && Boolean(coachState?.active)}
          coachHintLevel={coachState?.hint_level ?? 0}
          onCoachHint={handleCoachHint}
          onCoachReveal={handleCoachReveal}
        />
      </main>

      <OnboardingModal
        open={onboardingOpen}
        onClose={() => setOnboardingOpen(false)}
        onSaved={handleSettingsSaved}
      />

      <SettingsModal
        open={settingsOpen}
        settings={settings}
        onClose={() => setSettingsOpen(false)}
        onSaved={handleSettingsSaved}
      />

      <ToolsModal open={toolsOpen} onClose={() => setToolsOpen(false)} />

      <ExportModal
        open={exportOpen}
        title={activeTitle}
        messages={messages}
        onClose={() => setExportOpen(false)}
      />

      <QuizModal
        open={quizOpen}
        conversationId={activeId}
        topic={quizTopic}
        title={activeTitle}
        onClose={() => {
          setQuizOpen(false)
          setQuizTopic(undefined)
        }}
        onRemediate={handleRemediate}
        onGraded={refreshReviews}
      />

      <ReviewModal
        open={reviewOpen}
        items={dueReviews}
        onClose={() => setReviewOpen(false)}
        onStart={handleStartReview}
      />

      <MistakeModal
        open={mistakeOpen}
        onClose={() => setMistakeOpen(false)}
        onStart={(topic) => {
          setMistakeOpen(false)
          void handleStartReview(topic)
        }}
        onOpenConversation={(id) => {
          setMistakeOpen(false)
          void handleSelect(id)
        }}
      />
    </div>
  )
}
