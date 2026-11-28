import { CheckCircle2, ClipboardCheck, Loader2, RotateCcw, XCircle } from 'lucide-react'
import { useMemo, useState } from 'react'
import { gradeQuiz, streamQuizExplanation } from '../api'
import type { Message, Quiz, QuizGradeResult, QuizResultQuestion } from '../types'

interface Props {
  quiz: Quiz
  onGraded: () => void
  onExplanationStart: (messageId: string) => void
  onExplanationDelta: (messageId: string, text: string) => void
  onExplanation: (message: Message) => void
}

interface PaperResult {
  score: number
  results: QuizResultQuestion[]
}

function formatAnswer(
  question: { type: string; options?: string[] },
  value: unknown,
): string {
  if (value === null || value === undefined || value === '') return '未作答'
  if (question.type === 'mcq') {
    const index = typeof value === 'number' ? value : Number(value)
    if (Number.isInteger(index) && question.options?.[index] !== undefined) {
      return `${String.fromCharCode(65 + index)}. ${question.options[index]}`
    }
    const matched = question.options?.indexOf(String(value)) ?? -1
    if (matched >= 0) {
      return `${String.fromCharCode(65 + matched)}. ${question.options?.[matched]}`
    }
  }
  if (question.type === 'true_false') {
    if (value === true || value === 'true') return '正确'
    if (value === false || value === 'false') return '错误'
  }
  return String(value)
}

function questionKind(type: Quiz['questions'][number]['type']): string {
  if (type === 'short') return '简答题'
  if (type === 'true_false') return '判断题'
  return '单选题'
}

function resultFromAttempt(quiz: Quiz): PaperResult | null {
  if (!quiz.attempt) return null
  return {
    score: quiz.attempt.score,
    results: quiz.attempt.results,
  }
}

function answersFromAttempt(quiz: Quiz): Record<string, unknown> {
  return Object.fromEntries(
    (quiz.attempt?.results || []).map((item) => [item.id, item.student_answer]),
  )
}

export function QuizPaper({
  quiz,
  onGraded,
  onExplanationStart,
  onExplanationDelta,
  onExplanation,
}: Props) {
  const [answers, setAnswers] = useState<Record<string, unknown>>(() =>
    answersFromAttempt(quiz),
  )
  const [result, setResult] = useState<PaperResult | null>(() => resultFromAttempt(quiz))
  const [grading, setGrading] = useState(false)
  const [explaining, setExplaining] = useState(false)
  const [explained, setExplained] = useState(Boolean(quiz.explanation_message_id))
  const [followupQueued, setFollowupQueued] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const resultMap = useMemo(
    () => new Map((result?.results || []).map((item) => [item.id, item])),
    [result],
  )
  const answeredCount = quiz.questions.filter((question) => {
    const value = answers[question.id]
    return value !== undefined && String(value).trim() !== ''
  }).length
  const objectiveOnly = quiz.questions.every((question) => question.type !== 'short')
  const allCorrect =
    Boolean(result) &&
    result!.results.length > 0 &&
    result!.results.every((item) => item.correct)

  const requestExplanation = async () => {
    if (explaining || explained) return
    setExplaining(true)
    setError(null)
    let streamMessageId = ''
    try {
      await streamQuizExplanation(quiz.id, {
        onEvent: (event, data) => {
          if (event === 'message_start') {
            streamMessageId = String(data?.message_id || '')
            if (streamMessageId) onExplanationStart(streamMessageId)
          } else if (event === 'delta') {
            const messageId = String(data?.message_id || streamMessageId)
            const text = String(data?.text || '')
            if (messageId && text) onExplanationDelta(messageId, text)
          } else if (event === 'done') {
            setExplained(true)
            if (data?.message) onExplanation(data.message as Message)
          } else if (event === 'error') {
            setError(String(data?.message || '讲解生成失败'))
          }
        },
      })
    } catch (explanationError) {
      setError(
        explanationError instanceof Error
          ? `讲解生成失败：${explanationError.message}`
          : '讲解生成失败',
      )
    } finally {
      setExplaining(false)
    }
  }

  const handleSubmit = async () => {
    if (grading || result) return
    const unanswered = quiz.questions.filter((question) => {
      const value = answers[question.id]
      return value === undefined || String(value).trim() === ''
    })
    if (unanswered.length) {
      setError(`还有 ${unanswered.length} 题没有作答，请先完成整份小测。`)
      return
    }
    setGrading(true)
    setError(null)
    try {
      const response: QuizGradeResult = await gradeQuiz(
        quiz.id,
        quiz.questions.map((question) => ({
          question_id: question.id,
          answer: answers[question.id] ?? null,
        })),
      )
      setResult({ score: response.score, results: response.results })
      setFollowupQueued(response.followup_queued)
      onGraded()
      if (response.explanation_needed) {
        await requestExplanation()
      }
    } catch (gradeError) {
      setError(gradeError instanceof Error ? gradeError.message : '交卷失败')
    } finally {
      setGrading(false)
    }
  }

  return (
    <section
      className="quiz-paper"
      data-quiz-id={quiz.id}
      aria-label={`${quiz.topic} 随堂小测`}
    >
      <header className="quiz-paper-head">
        <div className="quiz-paper-title-row">
          <span className="quiz-paper-mark">
            <ClipboardCheck size={16} /> 随堂小测
          </span>
          {result && (
            <span className="quiz-paper-score">
              {result.score}
              <small>分</small>
            </span>
          )}
        </div>
        <h3>{quiz.topic}</h3>
        <p>
          共 {quiz.questions.length} 题 · 以选择题为主 · 交卷后自动批改
        </p>
      </header>

      <div className="quiz-paper-rule" />

      <div className="quiz-paper-questions">
        {quiz.questions.map((question, index) => {
          const outcome = resultMap.get(question.id)
          return (
            <div
              className={`paper-question ${outcome ? (outcome.correct ? 'is-correct' : 'is-wrong') : ''}`}
              key={question.id}
            >
              <div className="paper-question-head">
                <span className="paper-number">{String(index + 1).padStart(2, '0')}</span>
                <span className="paper-kind">{questionKind(question.type)}</span>
                {outcome && (
                  <span className={`paper-verdict ${outcome.correct ? 'ok' : 'bad'}`}>
                    {outcome.correct ? (
                      <>
                        <CheckCircle2 size={13} /> 正确
                      </>
                    ) : (
                      <>
                        <XCircle size={13} /> 需订正
                      </>
                    )}
                  </span>
                )}
              </div>
              <p className="paper-stem">{question.stem}</p>

              {question.type === 'mcq' && (
                <div className="paper-options">
                  {(question.options || []).map((option, optionIndex) => {
                    const selected = answers[question.id] === optionIndex
                    const optionState = selected && outcome
                      ? outcome.correct
                        ? 'is-correct-choice'
                        : 'is-wrong-choice'
                      : ''
                    return (
                      <label
                        className={`paper-option ${selected ? 'selected' : ''} ${optionState}`}
                        key={`${question.id}-${option}`}
                      >
                        <input
                          type="radio"
                          name={`paper-${quiz.id}-${question.id}`}
                          checked={selected}
                          disabled={Boolean(result) || grading}
                          onChange={() =>
                            setAnswers((previous) => ({
                              ...previous,
                              [question.id]: optionIndex,
                            }))
                          }
                        />
                        <span className="paper-option-letter">
                          {String.fromCharCode(65 + optionIndex)}
                        </span>
                        <span>{option}</span>
                      </label>
                    )
                  })}
                </div>
              )}

              {question.type === 'true_false' && (
                <div className="paper-options paper-options-tf">
                  {[true, false].map((value) => (
                    <button
                      type="button"
                      key={String(value)}
                      className={`paper-option ${answers[question.id] === value ? 'selected' : ''}`}
                      disabled={Boolean(result) || grading}
                      onClick={() =>
                        setAnswers((previous) => ({
                          ...previous,
                          [question.id]: value,
                        }))
                      }
                    >
                      <span>{value ? '正确' : '错误'}</span>
                    </button>
                  ))}
                </div>
              )}

              {question.type === 'short' && (
                <textarea
                  className="paper-short"
                  rows={3}
                  value={String(answers[question.id] ?? '')}
                  disabled={Boolean(result) || grading}
                  onChange={(event) =>
                    setAnswers((previous) => ({
                      ...previous,
                      [question.id]: event.target.value,
                    }))
                  }
                  placeholder="写出关键步骤或结论，不用写成长篇作文。"
                />
              )}

              {outcome && (
                <div className="paper-outcome">
                  <p>
                    你的答案：
                    <strong>{formatAnswer(question, outcome.student_answer)}</strong>
                  </p>
                  {!outcome.correct && (
                    <p>
                      正确答案：
                      <strong>{formatAnswer(question, outcome.correct_answer)}</strong>
                    </p>
                  )}
                  {outcome.feedback && <p>{outcome.feedback}</p>}
                  {outcome.explanation && (
                    <p className="paper-explanation">解析：{outcome.explanation}</p>
                  )}
                </div>
              )}
            </div>
          )
        })}
      </div>

      {error && (
        <p className="paper-error">
          <XCircle size={14} /> {error}
        </p>
      )}

      {result ? (
        <footer className="quiz-paper-footer results">
          <div className="paper-result-summary">
            <strong>{allCorrect ? '全部答对' : '先订正错题，再继续'}</strong>
            <span>
              {allCorrect
                ? objectiveOnly
                  ? '结果已记录，下次对话时会一并交给 AI。'
                  : '这次没有错题，可以继续学习。'
                : explaining
                  ? '正在把错题交给 AI 讲解…'
                  : explained
                    ? '错题讲解已发送到对话。'
                    : followupQueued
                      ? '结果已记录，下次对话时会一并交给 AI。'
                      : '可以继续让 AI 针对错题讲解。'}
            </span>
          </div>
          {!allCorrect && !explained && (
            <button
              type="button"
              className="secondary-button"
              onClick={() => void requestExplanation()}
              disabled={explaining}
            >
              {explaining ? <Loader2 size={14} className="spin" /> : <RotateCcw size={14} />}
              {explaining ? '讲解中…' : '讲解错题'}
            </button>
          )}
        </footer>
      ) : (
        <footer className="quiz-paper-footer">
          <span>
            已作答 {answeredCount} / {quiz.questions.length}
          </span>
          <button
            type="button"
            className="primary-button paper-submit"
            onClick={() => void handleSubmit()}
            disabled={grading}
          >
            {grading ? <Loader2 size={14} className="spin" /> : <CheckCircle2 size={14} />}
            {grading ? '批改中…' : '交卷'}
          </button>
        </footer>
      )}
    </section>
  )
}
