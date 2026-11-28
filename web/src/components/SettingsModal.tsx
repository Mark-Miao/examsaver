import {
  CheckCircle2,
  Database,
  Eye,
  Globe,
  Image,
  Info,
  KeyRound,
  Loader2,
  ShieldCheck,
  X,
  XCircle,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { restoreBackup, saveSettings, testSettings } from '../api'
import type { Settings } from '../types'

interface Props {
  open: boolean
  settings: Settings | null
  onClose: () => void
  onSaved: (settings: Settings) => void
}

export function SettingsModal({ open, settings, onClose, onSaved }: Props) {
  const [baseUrl, setBaseUrl] = useState('')
  const [model, setModel] = useState('')
  const [apiKey, setApiKey] = useState('')
  const [visionBaseUrl, setVisionBaseUrl] = useState('')
  const [visionModel, setVisionModel] = useState('')
  const [visionApiKey, setVisionApiKey] = useState('')
  const [imagesEnabled, setImagesEnabled] = useState(true)
  const [imageCount, setImageCount] = useState(4)
  const [contextChars, setContextChars] = useState(48000)
  const [serverPort, setServerPort] = useState(5000)
  const [webSearchEnabled, setWebSearchEnabled] = useState(false)
  const [searxngUrl, setSearxngUrl] = useState('')
  const [wikimedia, setWikimedia] = useState(true)
  const [openverse, setOpenverse] = useState(true)
  const [pexelsKey, setPexelsKey] = useState('')
  const [unsplashKey, setUnsplashKey] = useState('')
  const [pixabayKey, setPixabayKey] = useState('')
  const [mock, setMock] = useState(false)
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [restoring, setRestoring] = useState(false)
  const [notice, setNotice] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null)

  useEffect(() => {
    if (!open || !settings) return
    setBaseUrl(settings.llm_base_url)
    setModel(settings.llm_model)
    setApiKey('')
    setVisionBaseUrl(settings.vision_base_url || '')
    setVisionModel(settings.vision_model || '')
    setVisionApiKey('')
    setImagesEnabled(settings.images_enabled)
    setImageCount(settings.image_count)
    setContextChars(settings.context_chars || 48000)
    setServerPort(settings.server_port || 5000)
    setWebSearchEnabled(settings.web_search_enabled)
    setSearxngUrl(settings.searxng_url || '')
    setWikimedia(settings.wikimedia_enabled)
    setOpenverse(settings.openverse_enabled)
    setPexelsKey('')
    setUnsplashKey('')
    setPixabayKey('')
    setMock(settings.mock_llm)
    setNotice(null)
  }, [open, settings])

  if (!open || !settings) return null

  const handleSave = async (event: React.FormEvent) => {
    event.preventDefault()
    setSaving(true)
    setNotice(null)
    try {
      const patch: Record<string, unknown> = {
        llm_base_url: baseUrl.trim(),
        llm_model: model.trim(),
        vision_base_url: visionBaseUrl.trim(),
        vision_model: visionModel.trim(),
        images_enabled: imagesEnabled,
        image_count: imageCount,
        context_chars: contextChars,
        server_port: serverPort,
        web_search_enabled: webSearchEnabled,
        searxng_url: searxngUrl.trim(),
        wikimedia_enabled: wikimedia,
        openverse_enabled: openverse,
        mock_llm: mock,
      }
      if (apiKey.trim()) patch.llm_api_key = apiKey.trim()
      if (visionApiKey.trim()) patch.vision_api_key = visionApiKey.trim()
      if (pexelsKey.trim()) patch.pexels_api_key = pexelsKey.trim()
      if (unsplashKey.trim()) patch.unsplash_access_key = unsplashKey.trim()
      if (pixabayKey.trim()) patch.pixabay_api_key = pixabayKey.trim()
      const next = await saveSettings(patch)
      onSaved(next)
      setNotice({ kind: 'ok', text: '设置已保存' })
      setTimeout(onClose, 350)
    } catch (error) {
      setNotice({ kind: 'error', text: error instanceof Error ? error.message : '保存失败' })
    } finally {
      setSaving(false)
    }
  }

  const handleRestore = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    if (!window.confirm('恢复备份会覆盖当前本地会话、上传文件和图片缓存。确定继续吗？')) return
    setRestoring(true)
    setNotice(null)
    try {
      await restoreBackup(file)
      setNotice({ kind: 'ok', text: '备份已恢复，正在重新加载…' })
      window.setTimeout(() => window.location.reload(), 700)
    } catch (restoreError) {
      setNotice({
        kind: 'error',
        text: restoreError instanceof Error ? restoreError.message : '恢复备份失败',
      })
    } finally {
      setRestoring(false)
    }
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
      setNotice({ kind: 'ok', text: result.message })
    } catch (error) {
      setNotice({ kind: 'error', text: error instanceof Error ? error.message : '连接失败' })
    } finally {
      setTesting(false)
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="settings-modal" onClick={(event) => event.stopPropagation()}>
        <div className="settings-header">
          <div>
            <h2>设置</h2>
            <p>密钥只保存在本机，不会上传到 Examsaver 的服务器。</p>
          </div>
          <button type="button" className="icon-button" onClick={onClose} aria-label="关闭">
            <X size={19} />
          </button>
        </div>

        <form onSubmit={handleSave} className="settings-body">
          <section className="settings-section">
            <div className="section-heading">
              <KeyRound size={16} />
              <h3>模型</h3>
            </div>
            <p className="section-help">
              使用你自己的 OpenAI 兼容 API。DeepSeek 默认地址为 https://api.deepseek.com/v1。
            </p>
            <div className="field-grid">
              <label className="field">
                <span>Base URL</span>
                <input
                  value={baseUrl}
                  onChange={(event) => setBaseUrl(event.target.value)}
                  placeholder="https://api.deepseek.com/v1"
                  autoComplete="off"
                />
              </label>
              <label className="field">
                <span>模型名称</span>
                <input
                  value={model}
                  onChange={(event) => setModel(event.target.value)}
                  placeholder="deepseek-chat"
                  autoComplete="off"
                />
              </label>
            </div>
            <label className="field">
              <span>API Key</span>
              <input
                type="password"
                value={apiKey}
                onChange={(event) => setApiKey(event.target.value)}
                placeholder={settings.has_llm_key ? '已保存，留空不修改' : 'sk-...'}
                autoComplete="off"
              />
            </label>
            <label className="field compact">
              <span>上下文预算（字符）</span>
              <input
                type="number"
                min={4000}
                max={200000}
                step={4000}
                value={contextChars}
                onChange={(event) => setContextChars(Number(event.target.value))}
              />
            </label>
            <p className="field-note">
              每次请求最多带入的近期对话字符数。默认 48000，适合 DeepSeek 等长上下文模型；本地小模型可降到 8000–16000 以节省内存和费用。
            </p>
            <div className="inline-actions">
              <button type="button" className="secondary-button" onClick={handleTest} disabled={testing}>
                {testing ? <Loader2 size={14} className="spin" /> : <CheckCircle2 size={14} />}
                测试连接
              </button>
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={mock}
                  onChange={(event) => setMock(event.target.checked)}
                />
                无 Key 演示模式
              </label>
            </div>
            {settings.has_llm_key && !apiKey && (
              <p className="field-note">已保存一个 API Key。留空不会覆盖它。</p>
            )}
            {/localhost|127\.0\.0\.1|::1/.test(baseUrl) && (
              <p className="field-note">本地模型（localhost）可以留空 API Key。</p>
            )}
          </section>

          <section className="settings-section">
            <div className="section-heading">
              <Eye size={16} />
              <h3>视觉模型（可选）</h3>
            </div>
            <p className="section-help">
              配置后，粘贴或上传的题目截图会先交给视觉模型读取，文字模型会拿到图片中的题目、公式和图表信息。留空模型名则不启用。
            </p>
            <div className="field-grid">
              <label className="field">
                <span>Base URL（留空复用主模型）</span>
                <input
                  value={visionBaseUrl}
                  onChange={(event) => setVisionBaseUrl(event.target.value)}
                  placeholder={baseUrl || 'https://api.openai.com/v1'}
                  autoComplete="off"
                />
              </label>
              <label className="field">
                <span>视觉模型名称</span>
                <input
                  value={visionModel}
                  onChange={(event) => setVisionModel(event.target.value)}
                  placeholder="gpt-4o-mini / qwen-vl-max"
                  autoComplete="off"
                />
              </label>
            </div>
            <label className="field">
              <span>视觉模型 API Key（留空复用主 Key）</span>
              <input
                type="password"
                value={visionApiKey}
                onChange={(event) => setVisionApiKey(event.target.value)}
                placeholder={settings.has_vision_api_key ? '已保存，留空不修改' : '留空复用主 Key'}
                autoComplete="off"
              />
            </label>
            {settings.has_vision_api_key && !visionApiKey && (
              <p className="field-note">已保存一个视觉模型 Key。留空不会覆盖它。</p>
            )}
          </section>

          <section className="settings-section">
            <div className="section-heading">
              <Image size={16} />
              <h3>图片</h3>
            </div>
            <p className="section-help">
              只检索许可清晰的来源：PubChem、NCI CACTUS、Wikimedia Commons、Openverse、Pexels、Unsplash、Pixabay。
              不接入全网无许可图片搜索。
            </p>
            <div className="inline-actions wrap">
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={imagesEnabled}
                  onChange={(event) => setImagesEnabled(event.target.checked)}
                />
                自动配图
              </label>
              <label className="field compact">
                <span>每次图片数</span>
                <select
                  value={imageCount}
                  onChange={(event) => setImageCount(Number(event.target.value))}
                >
                  {[3, 4, 5, 6].map((count) => (
                    <option key={count} value={count}>
                      {count} 张
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <div className="provider-grid">
              <label className="checkbox-row provider-item">
                <input type="checkbox" checked={wikimedia} onChange={(event) => setWikimedia(event.target.checked)} />
                Wikimedia Commons
              </label>
              <label className="checkbox-row provider-item">
                <input type="checkbox" checked={openverse} onChange={(event) => setOpenverse(event.target.checked)} />
                Openverse
              </label>
              <span className="provider-pill always">PubChem / NCI CACTUS · 无需 Key</span>
            </div>
            <p className="field-note">
              Wikimedia/Openverse 在中国大陆可能无法直连；如果失败，会自动跳过，不影响回答。
            </p>
            <div className="field-grid">
              <label className="field">
                <span>Pexels API Key</span>
                <input
                  type="password"
                  value={pexelsKey}
                  onChange={(event) => setPexelsKey(event.target.value)}
                  placeholder={settings.has_pexels_api_key ? '已保存，留空不修改' : '可选'}
                  autoComplete="off"
                />
              </label>
              <label className="field">
                <span>Unsplash Access Key</span>
                <input
                  type="password"
                  value={unsplashKey}
                  onChange={(event) => setUnsplashKey(event.target.value)}
                  placeholder={settings.has_unsplash_access_key ? '已保存，留空不修改' : '可选'}
                  autoComplete="off"
                />
              </label>
              <label className="field">
                <span>Pixabay API Key</span>
                <input
                  type="password"
                  value={pixabayKey}
                  onChange={(event) => setPixabayKey(event.target.value)}
                  placeholder={settings.has_pixabay_api_key ? '已保存，留空不修改' : '可选'}
                  autoComplete="off"
                />
              </label>
            </div>
          </section>

          <section className="settings-section">
            <div className="section-heading">
              <Globe size={16} />
              <h3>网页搜索</h3>
            </div>
            <p className="section-help">
              接入自建 SearXNG 后，问答可以引用网页来源。SearXNG 需要开启 JSON 输出格式。
              不配置时只使用模型知识和本地工具。
            </p>
            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={webSearchEnabled}
                onChange={(event) => setWebSearchEnabled(event.target.checked)}
              />
              启用网页搜索
            </label>
            <label className="field">
              <span>SearXNG URL</span>
              <input
                value={searxngUrl}
                onChange={(event) => setSearxngUrl(event.target.value)}
                placeholder="http://127.0.0.1:8888"
              />
            </label>
            <p className="field-note">
              只适用于你自行部署或明确允许 API 访问的 SearXNG；不支持商业搜索 API。
            </p>
          </section>

          <section className="settings-section about-section">
            <div className="section-heading">
              <ShieldCheck size={16} />
              <h3>本地与安全</h3>
            </div>
            <label className="field compact">
              <span>本地端口（下次启动生效）</span>
              <input
                type="number"
                min={1024}
                max={65535}
                value={serverPort}
                onChange={(event) => setServerPort(Number(event.target.value))}
              />
            </label>
            <ul>
              <li>会话、图片缓存和 API Key 都保存在本机；密钥优先进入系统钥匙串，否则回退到本地加密文件。</li>
              <li>
                密钥存储：
                {settings.secret_backend === 'keychain'
                  ? '系统钥匙串'
                  : settings.secret_backend === 'encrypted_file'
                    ? '本地加密文件（系统钥匙串不可用）'
                    : '不可用'}
                。
              </li>
              <li>图片在运行时下载，卡片会显示来源与许可；安装包里不打包图片。许可信息来自图源元数据，请以原始页面为准。</li>
              <li>回答会遵守安全策略；危险化学合成、暴力、色情、自伤等内容会被拒绝或转向安全支持。</li>
              <li>本项目以 AGPL-3.0 发布，不提供任何准确性担保。</li>
            </ul>
          </section>

          <section className="settings-section">
            <div className="section-heading">
              <Database size={16} />
              <h3>数据备份</h3>
            </div>
            <p className="section-help">
              备份会话、消息、自测、上传文件和图片缓存。API Key 不进入备份；恢复时会保留当前钥匙串或加密文件中的密钥。
            </p>
            <div className="inline-actions wrap">
              <a className="secondary-button" href="/api/backup" download>
                下载备份
              </a>
              <label className={`secondary-button ${restoring ? 'is-disabled' : ''}`}>
                {restoring ? '恢复中…' : '恢复备份'}
                <input
                  type="file"
                  accept=".zip,application/zip"
                  hidden
                  disabled={restoring}
                  onChange={(event) => void handleRestore(event)}
                />
              </label>
            </div>
            <p className="field-note">恢复会立即覆盖当前本地数据，API Key 不会被覆盖。建议先下载当前备份。</p>
          </section>

          {notice && (
            <div className={`notice ${notice.kind}`}>
              {notice.kind === 'ok' ? <CheckCircle2 size={15} /> : <XCircle size={15} />}
              {notice.text}
            </div>
          )}

          <div className="settings-footer">
            <span className="footer-note">
              <Info size={13} /> API Key 保存在系统钥匙串或本地加密文件，不写入 SQLite。
            </span>
            <div className="footer-actions">
              <button type="button" className="ghost-button" onClick={onClose}>
                取消
              </button>
              <button type="submit" className="primary-button" disabled={saving}>
                {saving ? <Loader2 size={15} className="spin" /> : null}
                保存设置
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  )
}
