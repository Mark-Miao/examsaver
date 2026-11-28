import { Check, ExternalLink, ImageOff } from 'lucide-react'
import { useState } from 'react'
import { sendAssetFeedback } from '../api'
import type { Asset } from '../types'

interface Props {
  asset: Asset
  onOpen?: (asset: Asset) => void
}

export function ImageCard({ asset, onOpen }: Props) {
  const [failed, setFailed] = useState(false)
  const [feedback, setFeedback] = useState<'idle' | 'sent'>('idle')

  const handleFeedback = async () => {
    if (feedback === 'sent') return
    setFeedback('sent')
    try {
      await sendAssetFeedback(asset.id, 'not_relevant')
    } catch {
      // Feedback is best effort; keep the UI quiet.
    }
  }

  return (
    <figure className="image-card">
      <button
        type="button"
        className="image-frame"
        onClick={() => onOpen?.(asset)}
        aria-label={asset.caption || asset.title || '查看大图'}
      >
        {failed ? (
          <span className="image-failed">
            <ImageOff size={22} />
            图片加载失败
          </span>
        ) : (
          <img
            src={asset.url}
            alt={asset.caption || asset.title || '相关图示'}
            loading="lazy"
            decoding="async"
            onError={() => setFailed(true)}
          />
        )}
      </button>
      <figcaption>
        <p className="image-caption">{asset.caption || asset.title || '相关图示'}</p>
        <div className="image-meta">
          <span className="image-provider">{asset.provider}</span>
          {asset.license && <span className="license-badge">{asset.license}</span>}
          {asset.source_page && (
            <a href={asset.source_page} target="_blank" rel="noreferrer" className="source-link">
              来源 <ExternalLink size={12} />
            </a>
          )}
          <button type="button" className="feedback-link" onClick={handleFeedback}>
            {feedback === 'sent' ? (
              <>
                <Check size={12} /> 已反馈
              </>
            ) : (
              '不相关'
            )}
          </button>
        </div>
        {asset.attribution && <p className="image-attribution">{asset.attribution}</p>}
      </figcaption>
    </figure>
  )
}
