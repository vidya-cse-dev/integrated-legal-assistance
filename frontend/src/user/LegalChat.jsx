import ReactMarkdown from 'react-markdown'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { submitLegalChat } from './publicLegalChat.js'
import './LegalChat.css'

function LegalChat() {
  const { t, i18n } = useTranslation()
  const [isOpen, setIsOpen] = useState(false)
  const [message, setMessage] = useState('')
  const [isLoading, setIsLoading] = useState(false)

  const [messages, setMessages] = useState([
    {
      sender: 'assistant',
      textKey: 'chat.welcome',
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
      const selectedLanguage = (i18n.resolvedLanguage || i18n.language)
        .split('-')[0]
        .toLowerCase()
      const answerLanguage = {
        en: 'English',
        kn: 'Kannada',
        hi: 'Hindi',
      }[selectedLanguage] || 'English'
      const history = messages
        .filter(item => (
          !item.isError &&
          typeof item.text === 'string' &&
          ['user', 'assistant'].includes(item.sender)
        ))
        .slice(-8)
        .map(item => ({ role: item.sender, content: item.text }))
      const response = await submitLegalChat(question, {
        language: answerLanguage,
        category: 'General',
        history,
      })

      const data = await response.json().catch(() => null)

      if (!response.ok) {
        throw new Error(
          data?.detail || t('chat.invalidResponse')
        )
      }
      if (typeof data?.answer !== 'string' || !data.answer.trim()) {
        throw new Error(t('chat.invalidResponse'))
      }

      setMessages((previous) => [
        ...previous,
        {
          sender: 'assistant',
          text: data.answer,
          retrievalStatus: data.retrieval_status,
          documents: Array.isArray(data.retrieved_documents)
            ? data.retrieved_documents.filter(
              document => document && typeof document === 'object'
            )
            : [],
        },
      ])
    } catch (error) {
      setMessages((previous) => [
        ...previous,
        {
          sender: 'assistant',
          text: error instanceof TypeError
            ? t('chat.connectionError')
            : error.message || t('chat.couldNotConnect'),
          isError: true,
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
              <h3>{t('chat.assistantTitle')}</h3>
              <span>{t('chat.assistantSubtitle')}</span>
            </div>

            <button
              type="button"
              className="chat-close"
              onClick={() => setIsOpen(false)}
              aria-label={t('chat.close')}
            >
              ×
            </button>
          </div>

          <div
            className="legal-chat-messages"
            aria-live="polite"
            aria-label={t('chat.messages')}
          >
            {messages.map((item, index) => (
              <div
  key={index}
  className={`chat-message ${item.sender}`}
>
  {item.sender === 'assistant' ? (
    <>
      <ReactMarkdown>{item.textKey ? t(item.textKey) : item.text}</ReactMarkdown>
      {item.documents?.length > 0 && (
        <div className="chat-retrieved-documents">
          <p>{t('chat.retrievedRecords')}</p>
          <ul>
            {item.documents.map((document, documentIndex) => (
              <li key={`${document.document_id || 'record'}-${documentIndex}`}>
                <strong>{document.document_title || 'Legal document'}</strong>
                {document.document_type && <span> · {document.document_type}</span>}
                {document.document_jurisdiction && (
                  <span> · {document.document_jurisdiction}</span>
                )}
                {document.issuing_authority && (
                  <span> · {document.issuing_authority}</span>
                )}
                {document.issue_date && <span> · {document.issue_date}</span>}
              </li>
            ))}
          </ul>
          <a
            href="https://huggingface.co/datasets/KanoonGPT/indian-legal-documents"
            target="_blank"
            rel="noreferrer"
          >
            {t('chat.datasetProvenance')}
          </a>
        </div>
      )}
      {item.retrievalStatus === 'insufficient_information' && (
        <p className="chat-retrieval-warning" role="status">
          {t('chat.insufficient')}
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
                aria-label={t('chat.thinking')}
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
              placeholder={t('chat.placeholder')}
              aria-label={t('chat.questionInput')}
              disabled={isLoading}
            />

            <button
              type="submit"
              aria-label={t('chat.send')}
              disabled={isLoading || !message.trim()}
            >
              {isLoading ? '…' : '➤'}
            </button>
          </form>

          <p className="legal-chat-disclaimer">
            {t('chat.disclaimer')}
          </p>
        </div>
      )}

      <button
        type="button"
        className="legal-chat-toggle"
        onClick={() => setIsOpen((open) => !open)}
        aria-label={isOpen ? t('chat.close') : t('chat.open')}
        title={t('chat.open')}
      >
        {isOpen ? '×' : '⚖'}
      </button>
    </div>
  )
}

export default LegalChat
