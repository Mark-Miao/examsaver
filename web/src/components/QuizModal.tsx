import {
  ArrowRight,
  CheckCircle2,
  ClipboardCheck,
  Loader2,
  RefreshCw,
  X,
  XCircle,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { generateQuiz, gradeQuiz } from '../api'
import type { Quiz, QuizGradeResult, QuizResultQuestion } from '../types'

interface Props {
  open: boolean
  conversationId: string | null
  topic?: string
  title: string
  onClose: () => void
  onRemediate: (prompt: string) => void
  onGraded: () => void
}

function displayAnswer(question: QuizResultQuestion, value: unknown): string {
  if (value === null || value === undefined || value === '') return '未作答'
  if (question.type === 'mcq') {
    const index = typeof value === 'number' ? value : Number(value)
    if (Number.isInteger(index) && question.options?.[index] !== undefined) {
      return `${String.fromCharCode(65 + index)}. ${question.options[index]}`
    }
    return String(value)
  }
  if (question.type === 'true_false') {
    if (value === true || value === 'true') return '正确'
    if (value === false || value === 'false') return '错误'
  }
  return String(value)
}

function displayCorrect(question: QuizResultQuestion): string {
  if (question.type === 'mcq') return String(question.correct_answer)
  if (question.type === 'true_false') return String(question.correct_answer)
  return String(question.correct_answer)
}

export function QuizModal({
  open,
  conversationId,
  topic,
  title,
  onClose,
  onRemediate,
  onGraded,
}: Props) {
  const [quiz, setQuiz] = useState<Quiz | null>(null)
  const [answers, setAnswers] = useState<Record<string, unknown>>({})
  const [result, setResult] = useState<QuizGradeResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [grading, setGrading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const lastKeyRef = useRef('')

  const loadQuiz = async () => {
    if (!conversationId) {
      setError('先开始一个会话，再生成自测题。')
      return
    }
    setLoading(true)
    setError(null)
    setQuiz(null)
    setResult(null)
    setAnswers({})
    try {
      const response = await generateQuiz(conversationId, topic || undefined)
      setQuiz(response.quiz)
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : '生成测验失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (!open) {
      lastKeyRef.current = ''
      return
    }
    if (!conversationId) {
      setError('先开始一个会话，再生成自测题。')
      return
    }
    const key = `${conversationId}:${topic || ''}`
    if (lastKeyRef.current === key) return
    lastKeyRef.current = key
    void loadQuiz()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, conversationId, topic])

  if (!open) return null

  const handleSubmit = async () => {
    if (!quiz) return
    setGrading(true)
    setError(null)
    try {
      const response = await gradeQuiz(
        quiz.id,
        quiz.questions.map((question) => ({
          question_id: question.id,
          answer: answers[question.id] ?? null,
        })),
      )
      setResult(response)
      onGraded()
    } catch (gradeError) {
      setError(gradeError instanceof Error ? gradeError.message : '判分失败')
    } finally {
      setGrading(false)
    }
  }

  const handleRemediate = () => {
    if (!result) return
    const weak = result.results
      .filter((item) => !item.correct)
      .map((item) => item.stem)
      .slice(0, 4)
    const prompt = `我刚刚做了「${result.topic}」的测验，得分 ${result.score}。薄弱点：${
      weak.join('；') || '部分概念还不够稳'
    }。请用更慢的节奏重新讲解：先补前置概念，再给一个更简单的例子，然后问我一个检查问题；不要一上来给最终答案，最后再出 2 道更简单的题。`
    onRemediate(prompt)
  }

  const answeredCount = quiz
    ? quiz.questions.filter((question) => answers[question.id] !== undefined).length
    : 0

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="settings-modal quiz-modal" onClick={(event) => event.stopPropagation()}>
        <div className="settings-header">
          <div>
            <h2>
              <ClipboardCheck size={18} /> 自测
            </h2>
            <p>{quiz?.topic || topic || title} · 根据最近的学习内容出题</p>
          </div>
          <button type="button" className="icon-button" onClick={onClose} aria-label="关闭">
            <X size={19} />
          </button>
        </div>

        <div className="settings-body quiz-body">
          {loading && (
            <div className="quiz-loading">
              <Loader2 size={22} className="spin" />
              <p>正在根据最近的学习内容出题…</p>
            </div>
          )}

          {error && (
            <div className="notice error">
              <XCircle size={15} /> {error}
            </div>
          )}

          {!loading && !quiz && !result && (
            <div className="quiz-empty">
              <p>{error || '还没有生成题目。'}</p>
              <button type="button" className="secondary-button" onClick={loadQuiz}>
                <RefreshCw size={14} /> 重试
              </button>
            </div>
          )}

          {quiz && !result && (
            <>
              <p className="quiz-progress">
                已作答 {answeredCount} / {quiz.questions.length} 题
              </p>
              {quiz.questions.map((question, index) => (
                <section className="quiz-question" key={question.id}>
                  <div className="quiz-question-head">
                    <span className="quiz-index">{index + 1}</span>
                    <span className="quiz-type">
                      {question.type === 'mcq'
                        ? '单选'
                        : question.type === 'true_false'
                          ? '判断'
                          : '简答'}
                    </span>
                  </div>
                  <p className="quiz-stem">{question.stem}</p>
                  {question.type === 'mcq' && (
                    <div className="quiz-options">
                      {question.options?.map((option, optionIndex) => (
                        <label
                          className={`quiz-option ${answers[question.id] === optionIndex ? 'selected' : ''}`}
                          key={option}
                        >
                          <input
                            type="radio"
                            name={question.id}
                            checked={answers[question.id] === optionIndex}
                            onChange={() =>
                              setAnswers((previous) => ({
                                ...previous,
                                [question.id]: optionIndex,
                              }))
                            }
                          />
                          <span>
                            {String.fromCharCode(65 + optionIndex)}. {option}
                          </span>
                        </label>
                      ))}
                    </div>
                  )}
                  {question.type === 'true_false' && (
                    <div className="quiz-options quiz-tf">
                      {[true, false].map((value) => (
                        <button
                          type="button"
                          key={String(value)}
                          className={`quiz-option ${answers[question.id] === value ? 'selected' : ''}`}
                          onClick={() =>
                            setAnswers((previous) => ({ ...previous, [question.id]: value }))
                          }
                        >
                          {value ? '正确' : '错误'}
                        </button>
                      ))}
                    </div>
                  )}
                  {question.type === 'short' && (
                    <textarea
                      className="tool-textarea quiz-short"
                      rows={4}
                      value={String(answers[question.id] ?? '')}
                      onChange={(event) =>
                        setAnswers((previous) => ({
                          ...previous,
                          [question.id]: event.target.value,
                        }))
                      }
                      placeholder="用自己的话写答案；写不出完整答案也可以写第一步思路。"
                    />
                  )}
                </section>
              ))}
              <div className="quiz-submit-row">
                <button
                  type="button"
                  className="primary-button"
                  onClick={handleSubmit}
                  disabled={grading}
                >
                  {grading ? <Loader2 size={15} className="spin" /> : <CheckCircle2 size={15} />}
                  提交并判分
                </button>
              </div>
            </>
          )}

          {result && (
            <>
              <div className={`quiz-score-card ${result.passed ? 'passed' : 'needs-work'}`}>
                <div className="quiz-score-value">{result.score}</div>
                <div>
                  <strong>{result.passed ? '掌握得不错' : '需要再巩固一下'}</strong>
                  <p>
                    {result.passed
                      ? `已加入复习计划，下次复习约在 ${new Date(result.next_review.due_at).toLocaleDateString('zh-CN')}。`
                      : '建议放慢节奏，把错题涉及的概念和条件重新讲一遍。'}
                  </p>
                </div>
              </div>

              {result.results.map((question, index) => (
                <section className={`quiz-result-item ${question.correct ? 'correct' : 'wrong'}`} key={question.id}>
                  <div className="quiz-result-head">
                    <span className="quiz-index">{index + 1}</span>
                    <strong>{question.correct ? '答对了' : '需要再看'}</strong>
                    <span className="quiz-result-score">{Math.round(question.score * 100)}%</span>
                  </div>
                  <p className="quiz-stem">{question.stem}</p>
                  <p className="quiz-answer-line">
                    你的答案：<span>{displayAnswer(question, question.student_answer)}</span>
                  </p>
                  {!question.correct && (
                    <p className="quiz-answer-line">
                      参考答案：<span>{displayCorrect(question)}</span>
                    </p>
                  )}
                  <p className="quiz-feedback">{question.feedback}</p>
                  {question.explanation && (
                    <p className="quiz-explanation">解析：{question.explanation}</p>
                  )}
                </section>
              ))}

              {result.remediation_needed && (
                <div className="quiz-remediation">
                  <div>
                    <strong>先别急着做下一组</strong>
                    <p>让 AI 放慢速度，针对错题重新讲一遍，再出两道更简单的题。</p>
                  </div>
                  <button type="button" className="primary-button" onClick={handleRemediate}>
                    放慢节奏再讲一遍 <ArrowRight size={14} />
                  </button>
                </div>
              )}

              <div className="quiz-submit-row">
                <button type="button" className="secondary-button" onClick={loadQuiz}>
                  <RefreshCw size={14} /> 再测一组
                </button>
                <button type="button" className="ghost-button" onClick={onClose}>
                  完成
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
