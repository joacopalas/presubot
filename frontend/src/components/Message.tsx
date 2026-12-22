import { useState } from 'react'
import { Check, Copy, Sparkles, ThumbsDown, ThumbsUp } from 'lucide-react'
import type { ChatMessage } from '../types'
import { Markdown } from './Markdown'
import { Button } from './ui/Button'
import { cn } from '../lib/utils'

function MessageActions({ message }: { message: ChatMessage }) {
  const [copied, setCopied] = useState(false)
  const [liked, setLiked] = useState(false)
  const [disliked, setDisliked] = useState(false)

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(message.content)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      // El portapapeles puede no estar disponible en contextos no seguros.
    }
  }

  return (
    <div className="flex items-center gap-0.5 pt-1">
      <Button
        variant="ghost"
        size="icon"
        onClick={handleCopy}
        aria-label={copied ? 'Respuesta copiada' : 'Copiar respuesta'}
        title={copied ? 'Respuesta copiada' : 'Copiar respuesta'}
        className="h-7 w-7 text-muted-foreground"
      >
        {copied ? (
          <Check className="h-3.5 w-3.5 text-foreground" />
        ) : (
          <Copy className="h-3.5 w-3.5" />
        )}
      </Button>
      <Button
        variant="ghost"
        size="icon"
        onClick={() => {
          setLiked((prev) => !prev)
          setDisliked(false)
        }}
        aria-label="Me gusta"
        aria-pressed={liked}
        title="Me gusta"
        className="h-7 w-7 text-muted-foreground"
      >
        <ThumbsUp
          className={cn('h-3.5 w-3.5', liked && 'text-foreground')}
        />
      </Button>
      <Button
        variant="ghost"
        size="icon"
        onClick={() => {
          setDisliked((prev) => !prev)
          setLiked(false)
        }}
        aria-label="No me gusta"
        aria-pressed={disliked}
        title="No me gusta"
        className="h-7 w-7 text-muted-foreground"
      >
        <ThumbsDown
          className={cn('h-3.5 w-3.5', disliked && 'text-foreground')}
        />
      </Button>
    </div>
  )
}

export function PreviewMessage({ message }: { message: ChatMessage }) {
  if (message.role === 'assistant' && message.content === '') {
    return null
  }

  const isUser = message.role === 'user'

  return (
    <div className="mx-auto w-full max-w-3xl animate-fade-up px-4">
      {isUser ? (
        <div className="flex justify-end">
          <div className="max-w-[85%] rounded-xl bg-zinc-700 px-3.5 py-2.5 text-left text-[15px] leading-relaxed text-white sm:max-w-2xl dark:bg-muted dark:text-foreground">
            <p className="whitespace-pre-wrap">{message.content}</p>
          </div>
        </div>
      ) : (
        <div className="flex gap-4">
          <div className="flex size-8 shrink-0 items-center justify-center rounded-full ring-1 ring-border">
            <Sparkles className="h-3.5 w-3.5" />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-col gap-1 text-left text-[15px]">
              <Markdown>{message.content}</Markdown>
              <MessageActions message={message} />
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export function ThinkingMessage() {
  return (
    <div className="mx-auto w-full max-w-3xl animate-fade-up px-4">
      <div className="flex items-center gap-4">
        <div className="flex size-8 shrink-0 items-center justify-center rounded-full ring-1 ring-border">
          <Sparkles className="h-3.5 w-3.5" />
        </div>
        <div
          className="flex items-center gap-1"
          role="status"
          aria-label="Generando respuesta"
        >
          {[0, 1, 2].map((index) => (
            <span
              key={index}
              className="h-1.5 w-1.5 animate-thinking-dot rounded-full bg-muted-foreground"
              style={{ animationDelay: `${index * 160}ms` }}
            />
          ))}
        </div>
      </div>
    </div>
  )
}
