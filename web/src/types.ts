export type Role = 'user' | 'assistant'
export type ChatMode = 'chat' | 'study' | 'coach'
export type StudyDetail = 'detailed' | 'medium' | 'brief'

export interface Asset {
  id: string
  provider: string
  title: string
  caption: string
  source_page: string
  license: string
  attribution: string
  mime: string
  width?: number | null
  height?: number | null
  url: string
}

export interface Upload {
  id: string
  name: string
  mime: string
  size: number
  isImage: boolean
  textPreview: string
  url: string
}

export interface Message {
  id: string
  conversation_id?: string
  role: Role
  content: string
  status: string
  created_at?: string
  assets: Asset[]
  uploads?: Upload[]
  quiz?: Quiz | null
}

export interface Conversation {
  id: string
  title: string
  created_at: string
  updated_at: string
  message_count: number
}

export interface ProviderStatus {
  pubchem: boolean
  cactus: boolean
  wikimedia: boolean
  openverse: boolean
  pexels: boolean
  unsplash: boolean
  pixabay: boolean
}

export interface Settings {
  llm_base_url: string
  llm_model: string
  llm_api_key: string
  has_llm_key: boolean
  llm_local: boolean
  vision_base_url: string
  vision_model: string
  has_vision_api_key: boolean
  secret_backend: string
  images_enabled: boolean
  image_count: number
  context_chars: number
  server_port: number
  web_search_enabled: boolean
  searxng_url: string
  wikimedia_enabled: boolean
  openverse_enabled: boolean
  pexels_api_key: string
  has_pexels_api_key: boolean
  unsplash_access_key: string
  has_unsplash_access_key: boolean
  pixabay_api_key: string
  has_pixabay_api_key: boolean
  mock_llm: boolean
  providers: ProviderStatus
}

export interface ConversationDetail {
  conversation: Conversation
  messages: Message[]
  quizzes?: Quiz[]
}

export interface ChatPayload {
  conversation_id: string
  message: string
  mode: ChatMode
  study_detail?: StudyDetail
  regenerate?: boolean
  images_enabled: boolean
  image_count: number
  upload_ids: string[]
}

export interface StreamCallbacks {
  onEvent: (event: string, data: any) => void
}


export interface SymbolicCheck {
  equivalent: boolean | null
  result: string
  latex: string
  steps: Record<string, unknown>[]
  warnings: string[]
}

export interface ChartResult {
  asset: Asset
  chart_type: string
  font_family: string
}


export interface QuizQuestion {
  id: string
  type: 'mcq' | 'true_false' | 'short'
  stem: string
  options?: string[]
}

export interface Quiz {
  id: string
  conversation_id?: string | null
  message_id?: string | null
  topic: string
  created_at: string
  status: string
  score: number | null
  explanation_message_id?: string | null
  attempt?: QuizAttempt | null
  questions: QuizQuestion[]
}

export interface QuizAttempt {
  id: string
  score: number
  created_at: string
  results: QuizResultQuestion[]
}

export interface QuizResultQuestion extends QuizQuestion {
  student_answer: unknown
  score: number
  correct: boolean
  feedback: string
  correct_answer: unknown
  explanation: string
}

export interface QuizGradeResult {
  ok: boolean
  quiz_id: string
  topic: string
  score: number
  passed: boolean
  remediation_needed: boolean
  explanation_needed: boolean
  followup_queued: boolean
  has_short: boolean
  attempt_id: string
  results: QuizResultQuestion[]
  next_review: {
    topic: string
    due_at: string
    interval_days: number
    ease: number
    reps: number
  }
}

export interface SearchConversation extends Conversation {
  snippet?: string | null
}

export interface MistakeItem {
  quiz_id: string
  topic: string
  conversation_id: string
  conversation_title: string
  attempt_score: number
  created_at: string
  id: string
  type: 'mcq' | 'true_false' | 'short'
  stem: string
  options?: string[]
  student_answer: unknown
  correct_answer: unknown
  feedback: string
  explanation: string
}

export interface MistakeTopic {
  topic: string
  wrong_count: number
  last_wrong_at: string
}

export interface MistakesResponse {
  items: MistakeItem[]
  topics: MistakeTopic[]
  count: number
}

export interface EditLastTurnResult {
  message: Message
  upload_ids: string[]
  deleted_message_ids: string[]
}

export interface ReviewItem {
  id: string
  topic: string
  due_at: string
  interval_days: number
  ease: number
  reps: number
  lapses: number
  last_score: number | null
  updated_at: string
}


export interface CoachState {
  active: boolean
  hint_level?: number
  hint_count?: number
  attempts?: number
  revealed?: boolean
  problem?: string
}
