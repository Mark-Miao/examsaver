import { ArrowRight, Loader2, Sparkles, X } from 'lucide-react'
import { useState } from 'react'
import { saveSettings, testSettings } from '../api'
import type { Settings } from '../types'
import { LogoMark } from './LogoMark'

interface Props {
  open: boolean
  onClose: () => void
  onSaved: (settings: Settings) => void
}

export function OnboardingModal({ open, onClose, onSaved }: Props) {
  const [baseUrl, setBaseUrl] = useState('https://api.deepseek.com/v1')
  const [model, setModel] = useState('deepseek-chat')
  const [apiKey, setApiKey] = useState('')
  const [testing, setTesting] = useState(false)
  const [saving, setSaving] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)

  if (!open) return null

  const dismiss = () => {
    localStorage.setItem('examsaver-onboarded', '1')
    onClose()
  }

  const useDeepSeek = () => {
    setBaseUrl('https://api.deepseek.com/v1')
    setModel('deepseek-chat')
    setNotice(null)
  }

  const useOllama = () => {
    setBaseUrl('http://127.0.0.1:11434/v1')
    setModel('qwen2.5:7b')
    setApiKey('')
    setNotice('本地模型可以留空 API Key。')
  }

  const handleTest = async () => {
    setTesting(true)
    setNotice(null)
    try {
      const result = await testSettings({
        llm_base_url: baseUrl.trim(),
        llm_model: model.trim(),
        llm_api_key: apiKey.trim() || undefined,
      })
      setNotice(result.message)
    } catch (error) {
      setNotice(error instanceof Error ? error.message : '连接失败')
    } finally {
      setTesting(false)
    }
  }

  const handleSave = async (event: React.FormEvent) => {
    event.preventDefault()
    setSaving(true)
    setNotice(null)
    try {
      const patch: Record<string, unknown> = {
        llm_base_url: baseUrl.trim(),
        llm_model: model.trim(),
      }
      if (apiKey.trim()) patch.llm_api_key = apiKey.trim()
      const next = await saveSettings(patch)
      onSaved(next)
      dismiss()
    } catch (error) {
      setNotice(error instanceof Error ? error.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="modal-backdrop onboarding-backdrop">
      <div className="onboarding-modal">
        <button type="button" className="icon-button onboarding-close" onClick={dismiss} aria-label="关闭">
          <X size={18} />
        </button>
        <LogoMark className="onboarding-mark" />
        <p className="onboarding-kicker">
          <Sparkles size={13} /> 欢迎使用
        </p>
        <h1>先接上你的模型，再开始学习。</h1>
        <p className="onboarding-lead">
          Examsaver 使用你自己的 OpenAI 兼容 API。会话、图片和学习记录只保存在本机。
        </p>
        <div className="onboarding-presets">
          <button type="button" onClick={useDeepSeek}>
            DeepSeek
          </button>
          <button type="button" onClick={useOllama}>
            本地 Ollama
          </button>
        </div>
        <form onSubmit={handleSave}>
          <label className="field">
            <span>Base URL</span>
            <input value={baseUrl} onChange={(event) => setBaseUrl(event.target.value)} autoComplete="off" />
          </label>
          <label className="field">
            <span>模型名称</span>
            <input value={model} onChange={(event) => setModel(event.target.value)} autoComplete="off" />
          </label>
          <label className="field">
            <span>API Key</span>
            <input
              type="password"
              value={apiKey}
              onChange={(event) => setApiKey(event.target.value)}
              placeholder="sk-...（本地模型可留空）"
              autoComplete="off"
            />
          </label>
          {notice && <p className="onboarding-notice">{notice}</p>}
          <div className="onboarding-actions">
            <button type="button" className="secondary-button" onClick={() => void handleTest()} disabled={testing}>
              {testing ? <Loader2 size={14} className="spin" /> : null}
              测试连接
            </button>
            <button type="submit" className="primary-button" disabled={saving}>
              {saving ? <Loader2 size={14} className="spin" /> : <ArrowRight size={14} />}
              保存并开始
            </button>
          </div>
        </form>
        <button type="button" className="onboarding-skip" onClick={dismiss}>
          稍后配置
        </button>
      </div>
    </div>
  )
}
