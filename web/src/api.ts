import type {
  Asset,
  ChatPayload,
  Conversation,
  ConversationDetail,
  CoachState,
  EditLastTurnResult,
  MistakesResponse,
  Quiz,
  QuizGradeResult,
  ReviewItem,
  SearchConversation,
  Settings,
  StreamCallbacks,
  SymbolicCheck,
  Upload,
} from './types'

const JSON_HEADERS = { 'Content-Type': 'application/json' }

async function parseError(response: Response): Promise<string> {
  try {
    const data = await response.json()
    if (typeof data?.detail === 'string') return data.detail
    if (typeof data?.message === 'string') return data.message
    return JSON.stringify(data)
  } catch {
    return (await response.text().catch(() => '')) || response.statusText
  }
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init)
  if (!response.ok) throw new Error(await parseError(response))
  return (await response.json()) as T
}

export async function getSettings(): Promise<Settings> {
  return request<Settings>('/api/settings')
}

export async function saveSettings(patch: Record<string, unknown>): Promise<Settings> {
  return request<Settings>('/api/settings', {
    method: 'PUT',
    headers: JSON_HEADERS,
    body: JSON.stringify(patch),
  })
}

export async function testSettings(payload: {
  llm_base_url?: string
  llm_model?: string
  llm_api_key?: string
}): Promise<{ ok: boolean; message: string }> {
  return request('/api/settings/test', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify(payload),
  })
}

export async function listConversations(): Promise<Conversation[]> {
  const data = await request<{ conversations: Conversation[] }>('/api/conversations')
  return data.conversations
}

export async function createConversation(title?: string): Promise<Conversation> {
  return request<Conversation>('/api/conversations', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({ title }),
  })
}

export async function getConversation(id: string): Promise<ConversationDetail> {
  return request<ConversationDetail>(`/api/conversations/${encodeURIComponent(id)}`)
}

export async function deleteConversation(id: string): Promise<{ ok: boolean }> {
  return request(`/api/conversations/${encodeURIComponent(id)}`, { method: 'DELETE' })
}

export async function renameConversation(id: string, title: string): Promise<Conversation> {
  return request<Conversation>(`/api/conversations/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    headers: JSON_HEADERS,
    body: JSON.stringify({ title }),
  })
}

export async function sendAssetFeedback(assetId: string, reason: string): Promise<{ ok: boolean }> {
  return request(`/api/assets/${encodeURIComponent(assetId)}/feedback`, {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({ reason }),
  })
}

function dispatchSseBlock(block: string, callbacks: StreamCallbacks): void {
  const lines = block.split('\n')
  let event = 'message'
  const dataLines: string[] = []
  for (const line of lines) {
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart())
  }
  if (!dataLines.length) return
  const raw = dataLines.join('\n')
  try {
    callbacks.onEvent(event, JSON.parse(raw))
  } catch {
    callbacks.onEvent(event, { text: raw })
  }
}

export async function streamChat(
  payload: ChatPayload,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch('/api/chat', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify(payload),
    signal,
  })
  if (!response.ok || !response.body) throw new Error(await parseError(response))

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
    let boundary = buffer.indexOf('\n\n')
    while (boundary >= 0) {
      const block = buffer.slice(0, boundary)
      buffer = buffer.slice(boundary + 2)
      if (block.trim()) dispatchSseBlock(block, callbacks)
      boundary = buffer.indexOf('\n\n')
    }
  }
  if (buffer.trim()) dispatchSseBlock(buffer, callbacks)
}


export async function symbolicCheck(payload: {
  expression: string
  expected: string
  variables?: Record<string, unknown>
}): Promise<{ ok: boolean; check: SymbolicCheck }> {
  return request('/api/tools/symbolic', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify(payload),
  })
}

export async function renderChart(payload: {
  csv: string
  options: Record<string, unknown>
}): Promise<{ ok: boolean; asset: Asset; chart_type: string; font_family: string }> {
  return request('/api/tools/chart', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify(payload),
  })
}


export async function generateQuiz(
  conversationId: string,
  topic?: string,
): Promise<{ ok: boolean; quiz: Quiz }> {
  return request('/api/quiz/generate', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({ conversation_id: conversationId, topic }),
  })
}

export async function gradeQuiz(
  quizId: string,
  answers: { question_id: string; answer: unknown }[],
): Promise<QuizGradeResult> {
  return request(`/api/quiz/${encodeURIComponent(quizId)}/grade`, {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({ answers }),
  })
}

export async function explainQuiz(
  quizId: string,
): Promise<{ ok: boolean; already: boolean; message: import('./types').Message | null }> {
  return request(`/api/quiz/${encodeURIComponent(quizId)}/explain`, {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({}),
  })
}

export async function getDueReviews(): Promise<{ items: ReviewItem[]; count: number }> {
  return request('/api/review/due')
}


export async function uploadFile(file: File): Promise<Upload> {
  const form = new FormData()
  form.append('file', file)
  const response = await fetch('/api/uploads', { method: 'POST', body: form })
  if (!response.ok) throw new Error(await parseError(response))
  const data = (await response.json()) as { upload: Upload }
  return data.upload
}


export async function renderFunctionPlot(payload: {
  expression: string
  x_min: number
  x_max: number
  title?: string
}): Promise<{ ok: boolean; asset: Asset }> {
  return request('/api/tools/function-plot', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify(payload),
  })
}


export async function getCoachState(conversationId: string): Promise<CoachState> {
  return request(`/api/coach/${encodeURIComponent(conversationId)}`)
}


export async function renderDiagram(payload: {
  kind: string
  spec: Record<string, unknown>
  title?: string
}): Promise<{ ok: boolean; asset: Asset }> {
  return request('/api/tools/diagram', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify(payload),
  })
}

export async function searchConversations(query: string): Promise<SearchConversation[]> {
  const q = query.trim()
  if (!q) return []
  const data = await request<{ conversations: SearchConversation[] }>(
    `/api/conversations/search?q=${encodeURIComponent(q)}`,
  )
  return data.conversations
}

export async function getMistakes(): Promise<MistakesResponse> {
  return request<MistakesResponse>('/api/mistakes')
}

export async function editLastTurn(conversationId: string): Promise<EditLastTurnResult> {
  return request<EditLastTurnResult>(
    `/api/conversations/${encodeURIComponent(conversationId)}/edit-last`,
    { method: 'POST', headers: JSON_HEADERS, body: '{}' },
  )
}

export async function streamQuizExplanation(
  quizId: string,
  callbacks: StreamCallbacks,
): Promise<void> {
  const response = await fetch(`/api/quiz/${encodeURIComponent(quizId)}/explain/stream`, {
    method: 'POST',
    headers: JSON_HEADERS,
    body: '{}',
  })
  if (!response.ok || !response.body) throw new Error(await parseError(response))
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
    let boundary = buffer.indexOf('\n\n')
    while (boundary >= 0) {
      const block = buffer.slice(0, boundary)
      buffer = buffer.slice(boundary + 2)
      if (block.trim()) dispatchSseBlock(block, callbacks)
      boundary = buffer.indexOf('\n\n')
    }
  }
  if (buffer.trim()) dispatchSseBlock(buffer, callbacks)
}

export async function restoreBackup(file: File): Promise<{ ok: boolean; restart_required: boolean }> {
  const form = new FormData()
  form.append('file', file)
  const response = await fetch('/api/backup/restore', { method: 'POST', body: form })
  if (!response.ok) throw new Error(await parseError(response))
  return (await response.json()) as { ok: boolean; restart_required: boolean }
}
