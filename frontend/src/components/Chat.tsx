import { useState, useRef, useEffect } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

interface Message {
  role: 'user' | 'assistant'
  content: string
}

function Chat() {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    scrollToBottom()
  }, [messages])

    const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()

    if (!input.trim() || isLoading) return

    const userMessage = input.trim()
    setInput('')

    setMessages(prev => [...prev, { role: 'user', content: userMessage }])
    setMessages(prev => [...prev, { role: 'assistant', content: '' }])
    setIsLoading(true)

    try {
        const response = await fetch('/api/query/stream', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'Accept': 'text/event-stream',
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
                setMessages(prev => {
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
                setMessages(prev => {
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
            } catch (e) {
            // Ignorar líneas que no sean JSON válido
            }
        }
        }
    } catch (error) {
        console.error('Error:', error)
        setMessages(prev => {
        const newMessages = [...prev]
        newMessages[newMessages.length - 1] = {
            role: 'assistant',
            content: 'Lo siento, hubo un error al procesar tu consulta. Por favor intenta de nuevo.',
        }
        return newMessages
        })
    } finally {
        setIsLoading(false)
    }
    }

  return (
    <div className="chat-container">
      <div className="messages">
        {messages.map((message, index) => {
          if (message.role === 'assistant' && message.content === '') {
            return null
          }

          return (
            <div key={index} className={`message ${message.role}`}>
              <div className="message-content">
                {message.role === 'assistant' ? (
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>
                    {message.content}
                  </ReactMarkdown>
                ) : (
                  <p>{message.content}</p>
                )}
              </div>
            </div>
          )
        })}
        <div ref={messagesEndRef} />
      </div>

      <form onSubmit={handleSubmit} className="input-form">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Escribe tu consulta sobre el presupuesto..."
          disabled={isLoading}
        />
        <button type="submit" disabled={isLoading || !input.trim()}>
          {isLoading ? <span className="loading"></span> : 'Enviar'}
        </button>
      </form>
    </div>
  )
}

export default Chat