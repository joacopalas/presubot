import { useEffect, useRef, useState } from 'react'
import type { ChatMessage } from '../types'
import { ChatInput } from './ChatInput'
import { PreviewMessage, ThinkingMessage } from './Message'
import { Overview } from './Overview'

interface ChatProps {
  isActive?: boolean
}

function Chat({ isActive = true }: ChatProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!isActive) return
    messagesEndRef.current?.scrollIntoView({
      behavior: 'smooth',
      block: 'end',
    })
  }, [messages, isLoading, isActive])

  const handleSubmit = async () => {
    if (!input.trim() || isLoading) return

    const userMessage = input.trim()
    setInput('')

    setMessages((prev) => [...prev, { role: 'user', content: userMessage }])
    setMessages((prev) => [...prev, { role: 'assistant', content: '' }])
    setIsLoading(true)

    try {
      const response = await fetch('/api/query/stream', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'text/event-stream',
        },
        body: JSON.stringify({ question: userMessage }),
      })

      if (!response.ok) {
        throw new Error(`Error: ${response.statusText}`)
      }

      const reader = response.body?.getReader()
      const decoder = new TextDecoder()

      if (!reader) {
        throw new Error('No response body')
      }

      let assistantMessage = ''
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()

        if (done) break

        buffer += decoder.decode(value, { stream: true })

        // Procesar líneas SSE completas
        const lines = buffer.split('\n')
        buffer = lines.pop() || '' // Guardar la última línea incompleta

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue

          try {
            const data = JSON.parse(line.slice(6))

            if (data.type === 'token' && data.content) {
              assistantMessage += data.content
              setMessages((prev) => {
                const newMessages = [...prev]
                newMessages[newMessages.length - 1] = {
                  role: 'assistant',
                  content: assistantMessage,
                }
                return newMessages
              })
            }

            if (data.type === 'error') {
              assistantMessage += `\n\n⚠️ Error: ${data.message}`
              setMessages((prev) => {
                const newMessages = [...prev]
                newMessages[newMessages.length - 1] = {
                  role: 'assistant',
                  content: assistantMessage,
                }
                return newMessages
              })
            }

            if (data.type === 'done') {
              // Acá podrías mostrar metadata como total, items, etc.
              console.log('Stream completado:', data)
            }
          } catch {
            // Ignorar líneas que no sean JSON válido
          }
        }
      }
    } catch (error) {
      console.error('Error:', error)
      setMessages((prev) => {
        const newMessages = [...prev]
        newMessages[newMessages.length - 1] = {
          role: 'assistant',
          content:
            'Lo siento, hubo un error al procesar tu consulta. Por favor intenta de nuevo.',
        }
        return newMessages
      })
    } finally {
      setIsLoading(false)
    }
  }

  const lastMessage = messages[messages.length - 1]
  const showThinking =
    isLoading &&
    lastMessage?.role === 'assistant' &&
    lastMessage.content === ''

  return (
    <div className="flex min-h-0 flex-1 flex-col bg-background">
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto flex min-h-full w-full flex-col gap-6 py-6">
          {messages.length === 0 && <Overview />}
          {messages.map((message, index) => (
            <PreviewMessage key={index} message={message} />
          ))}
          {showThinking && <ThinkingMessage />}
          <div ref={messagesEndRef} className="min-h-px shrink-0" />
        </div>
      </div>

      <div className="shrink-0 bg-background">
        <div className="mx-auto w-full max-w-3xl px-4 pb-4 md:pb-6">
          <ChatInput
            question={input}
            setQuestion={setInput}
            onSubmit={handleSubmit}
            isLoading={isLoading}
          />
        </div>
      </div>
    </div>
  )
}

export default Chat
