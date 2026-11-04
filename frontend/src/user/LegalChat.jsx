import ReactMarkdown from 'react-markdown'
import { useEffect, useRef, useState } from 'react'
import './LegalChat.css'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000')

function LegalChat() {
  const [isOpen, setIsOpen] = useState(false)
  const [message, setMessage] = useState('')
  const [isLoading, setIsLoading] = useState(false)

  const [messages, setMessages] = useState([
    {
      sender: 'assistant',
      text: 'Hello! Welcome to NyayaMarga. How can I help you with your legal questions today?',
    },
  ])

  const messagesEndRef = useRef(null)

  // Automatically scroll to the latest message
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({
      behavior: 'smooth',
      block: 'end',
    })
  }, [messages, isLoading])

  const handleSend = async (event) => {
    event.preventDefault()

    const question = message.trim()

    if (!question || isLoading) return

    setMessages((previous) => [
      ...previous,
      { sender: 'user', text: question },
    ])

    setMessage('')
    setIsLoading(true)

    try {
      const response = await fetch(
        `${API_BASE}/api/v1/legal-chat`,
        {
          method: 'POST',
          headers: {
  'Content-Type': 'application/json',
  'Authorization': `Bearer ${sessionStorage.getItem('access_token')}`,
},
          body: JSON.stringify({ question }),
        }
      )

      const data = await response.json()

      if (!response.ok) {
        throw new Error(
          data.detail || 'Unable to process your question.'
        )
      }

      setMessages((previous) => [
        ...previous,
        {
          sender: 'assistant',
          text: data.answer || 'No response received.',
          retrievalStatus: data.retrieval_status,
          documents: Array.isArray(data.retrieved_documents)
            ? data.retrieved_documents.filter(
              document => document && typeof document === 'object'
            )
            : [],
        },
      ])
    } catch (error) {
      console.error('Legal chat error:', error)

      setMessages((previous) => [
        ...previous,
        {
          sender: 'assistant',
          text: 'Could not connect to the backend. Please check that the server is running and try again.',
        },
      ])
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <div className="legal-chat-widget">
      {isOpen && (
        <div className="legal-chat-panel">
          <div className="legal-chat-header">
            <div>
              <h3>NyayaMarga Assistant</h3>
              <span>Your Legal Companion</span>
            </div>

            <button
              type="button"
              className="chat-close"
              onClick={() => setIsOpen(false)}
              aria-label="Close chat"
            >
              ×
            </button>
          </div>

          <div
            className="legal-chat-messages"
            aria-live="polite"
            aria-label="Chat messages"
          >
            {messages.map((item, index) => (
              <div
  key={index}
  className={`chat-message ${item.sender}`}
>
  {item.sender === 'assistant' ? (
    <>
      <ReactMarkdown>{item.text}</ReactMarkdown>
      {item.documents?.length > 0 && (
        <div className="chat-retrieved-documents">
          <p>
            Retrieved dataset records (not verified official citations). The
            retrieval model is English-only, so non-English questions may
            retrieve poorly.
          </p>
          <ul>
            {item.documents.map((document, documentIndex) => (
              <li key={`${document.document_id || 'record'}-${documentIndex}`}>
                {document.document_title || 'Legal document'}
              </li>
            ))}
          </ul>
          <a
            href="https://huggingface.co/datasets/KanoonGPT/indian-legal-documents"
            target="_blank"
            rel="noreferrer"
          >
            Dataset provenance
          </a>
        </div>
      )}
      {item.retrievalStatus === 'insufficient_information' && (
        <p className="chat-retrieval-warning" role="status">
          The local dataset did not return relevant excerpts. Verify legal
          information with an official source or qualified lawyer.
        </p>
      )}
    </>
  ) : (
    item.text
  )}
</div>
            ))}

            {isLoading && (
              <div
                className="chat-message assistant chat-loading"
                role="status"
                aria-label="NyayaMarga is thinking"
              >
                <span className="thinking-dots">
                  <span>.</span>
                  <span>.</span>
                  <span>.</span>
                </span>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          <form
            className="legal-chat-form"
            onSubmit={handleSend}
          >
            <input
              type="text"
              value={message}
              onChange={(event) => setMessage(event.target.value)}
              placeholder="Ask a legal question..."
              aria-label="Type your legal question"
              disabled={isLoading}
            />

            <button
              type="submit"
              aria-label="Send message"
              disabled={isLoading || !message.trim()}
            >
              {isLoading ? '…' : '➤'}
            </button>
          </form>

          <p className="legal-chat-disclaimer">
            General information only. Consult a qualified
            lawyer for legal advice.
          </p>
        </div>
      )}

      <button
        type="button"
        className="legal-chat-toggle"
        onClick={() => setIsOpen((open) => !open)}
        aria-label={isOpen ? 'Close assistant' : 'Open assistant'}
        title="Ask NyayaMarga"
      >
        {isOpen ? '×' : '⚖'}
      </button>
    </div>
  )
}

export default LegalChat
