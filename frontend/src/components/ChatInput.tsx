import { ArrowUp, Loader2 } from 'lucide-react'
import { Textarea } from './ui/Textarea'

interface ChatInputProps {
  question: string
  setQuestion: (question: string) => void
  onSubmit: () => void
  isLoading: boolean
}

export function ChatInput({
  question,
  setQuestion,
  onSubmit,
  isLoading,
}: ChatInputProps) {
  const canSubmit = question.trim().length > 0 && !isLoading

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        if (canSubmit) onSubmit()
      }}
      className="relative w-full"
    >
      <Textarea
        placeholder="Escribe tu consulta sobre el presupuesto..."
        aria-label="Escribe tu consulta sobre el presupuesto"
        className="min-h-[52px] max-h-[calc(75dvh)] resize-none rounded-2xl border-border bg-muted/60 py-3 pl-4 pr-14 text-base leading-6 focus-visible:border-ring focus-visible:bg-background focus-visible:ring-1 focus-visible:ring-ring focus-visible:ring-offset-0"
        value={question}
        onChange={(event) => setQuestion(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === 'Enter' && !event.shiftKey) {
            event.preventDefault()
            if (canSubmit) onSubmit()
          }
        }}
        rows={3}
        disabled={isLoading}
      />
      <button
        type="submit"
        disabled={!canSubmit}
        aria-label={isLoading ? 'Esperando respuesta' : 'Enviar consulta'}
        title={isLoading ? 'Esperando respuesta' : 'Enviar consulta'}
        className="absolute bottom-2.5 right-2.5 inline-flex h-8 w-8 items-center justify-center rounded-full border border-border bg-background text-foreground shadow-sm transition-colors hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:pointer-events-none disabled:opacity-40"
      >
        {isLoading ? (
          <Loader2 className="h-4 w-4 animate-spin" />
        ) : (
          <ArrowUp className="h-4 w-4" />
        )}
      </button>
    </form>
  )
}
