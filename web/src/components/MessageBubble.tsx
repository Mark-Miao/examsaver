import { FileText, Loader2 } from 'lucide-react'
import type { Asset, Message } from '../types'
import { ImageCard } from './ImageCard'
import { Markdown } from './Markdown'
import { QuizPaper } from './QuizPaper'

function formatBytes(size: number): string {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(0)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

interface Props {
  message: Message
  stage?: string
  onImageOpen: (asset: Asset) => void
  onQuizGraded: () => void
  onQuizExplanationStart: (messageId: string) => void
  onQuizExplanationDelta: (messageId: string, text: string) => void
  onQuizExplanation: (message: Message) => void
}

function ImageGrid({ assets, onOpen }: { assets: Asset[]; onOpen: (asset: Asset) => void }) {
  if (!assets.length) return null
  return (
    <div className={`image-grid ${assets.length === 1 ? 'one' : ''}`}>
      {assets.map((asset) => (
        <ImageCard key={asset.id} asset={asset} onOpen={onOpen} />
      ))}
    </div>
  )
}

function MessageContent({ message, onImageOpen }: { message: Message; onImageOpen: (asset: Asset) => void }) {
  let content = message.content
  if (message.status === 'streaming') {
    // Do not flash a partially streamed [[IMG:...]] marker.
    content = content.replace(/\[\[IMG:[^\]]*$/, '')
  }
  const markerRegex = /\[\[IMG:([a-zA-Z0-9_-]+)\]\]/g
  const hasMarkers = markerRegex.test(content)

  if (!hasMarkers) {
    return (
      <>
        {content && <Markdown content={content} />}
        <ImageGrid assets={message.assets} onOpen={onImageOpen} />
      </>
    )
  }

  const parts: React.ReactNode[] = []
  const referenced = new Set<string>()
  const splitRegex = /\[\[IMG:([a-zA-Z0-9_-]+)\]\]/g
  let lastIndex = 0
  let match: RegExpExecArray | null

  while ((match = splitRegex.exec(content)) !== null) {
    if (match.index > lastIndex) {
      parts.push(
        <Markdown key={`text-${lastIndex}`} content={content.slice(lastIndex, match.index)} />,
      )
    }
    const asset = message.assets.find((item) => item.id === match![1])
    if (asset) {
      referenced.add(asset.id)
      parts.push(
        <div className="inline-image" key={`img-${asset.id}-${match.index}`}>
          <ImageCard asset={asset} onOpen={onImageOpen} />
        </div>,
      )
    }
    lastIndex = match.index + match[0].length
  }
  if (lastIndex < content.length) {
    parts.push(<Markdown key={`text-tail-${lastIndex}`} content={content.slice(lastIndex)} />)
  }

  const remaining = message.assets.filter((asset) => !referenced.has(asset.id))
  return (
    <>
      {parts}
      {remaining.length > 0 && (
        <div className="more-images">
          <p className="more-images-title">更多图示</p>
          <ImageGrid assets={remaining} onOpen={onImageOpen} />
        </div>
      )}
    </>
  )
}

export function MessageBubble({
  message,
  stage,
  onImageOpen,
  onQuizGraded,
  onQuizExplanationStart,
  onQuizExplanationDelta,
  onQuizExplanation,
}: Props) {
  if (message.role === 'user') {
    return (
      <div className="message-row user">
        <div className="user-bubble">
          <Markdown content={message.content} />
          {message.uploads && message.uploads.length > 0 && (
            <div className="message-uploads">
              {message.uploads.map((upload) =>
                upload.isImage ? (
                  <a
                    href={upload.url}
                    target="_blank"
                    rel="noreferrer"
                    className="message-upload-image"
                    key={upload.id}
                    title={upload.name}
                  >
                    <img src={upload.url} alt={upload.name} />
                  </a>
                ) : (
                  <a
                    href={upload.url}
                    target="_blank"
                    rel="noreferrer"
                    className="message-file"
                    key={upload.id}
                  >
                    <FileText size={14} />
                    <span>{upload.name}</span>
                    <small>{formatBytes(upload.size)}</small>
                  </a>
                ),
              )}
            </div>
          )}
        </div>
      </div>
    )
  }

  const showTyping = message.status === 'streaming' && !message.content && !message.assets.length

  return (
    <div className="message-row assistant">
      <div className="assistant-avatar" aria-hidden="true" />
      <div className="assistant-body">
        <div className="assistant-label">
          Examsaver
          {message.status === 'streaming' && stage && (
            <span className="inline-stage">
              <Loader2 size={12} className="spin" /> {stage}
            </span>
          )}
          {message.status === 'error' && <span className="status-error">未完成</span>}
          {message.status === 'incomplete' && <span className="status-error">已停止</span>}
        </div>
        {showTyping ? (
          <div className="typing">
            <span />
            <span />
            <span />
          </div>
        ) : (
          <>
            <MessageContent message={message} onImageOpen={onImageOpen} />
            {message.status === 'streaming' && stage && (
              <div className="stream-foot">
                <Loader2 size={12} className="spin" /> {stage}
              </div>
            )}
            {message.quiz && (
              <QuizPaper
                quiz={message.quiz}
                onGraded={onQuizGraded}
                onExplanationStart={onQuizExplanationStart}
                onExplanationDelta={onQuizExplanationDelta}
                onExplanation={onQuizExplanation}
              />
            )}
            {message.status !== 'streaming' && (message.content || message.quiz) && (
              <p className="assistant-disclaimer">Examsaver是AI，可能会出错</p>
            )}
          </>
        )}
      </div>
    </div>
  )
}
