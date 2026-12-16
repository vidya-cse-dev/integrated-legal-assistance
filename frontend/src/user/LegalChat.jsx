import ReactMarkdown from 'react-markdown'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  chooseRecommendedLawyer,
  fetchAssistantLawyerRecommendations,
  viewRecommendedLawyer,
} from './lawyerRecommendations.js'
import {
  getLegalChatStorageKey,
  readLegalChatHistory,
  writeLegalChatHistory,
} from './legalChatHistory.js'
import { submitLegalChat } from './publicLegalChat.js'
import './LegalChat.css'
import { cleanDisplayText } from '../displayText'

const quickQuestionGroups = [
  {
    titleKey: 'chat.faqGroups.gettingStarted',
    questions: [
      { textKey: 'chat.faqQuestions.whatIsNyayaMarga', popular: true },
      { textKey: 'chat.faqQuestions.howItWorks' },
      { textKey: 'chat.faqQuestions.services' },
      { textKey: 'chat.faqQuestions.createAccount' },
    ],
  },
  {
    titleKey: 'chat.faqGroups.legalAssistance',
    questions: [
      { textKey: 'chat.faqQuestions.askLegalQuestion', popular: true },
      { textKey: 'chat.faqQuestions.findLawyer', popular: true },
      { textKey: 'chat.faqQuestions.bookConsultation', popular: true },
      { textKey: 'chat.faqQuestions.checkRights' },
    ],
  },
  {
    titleKey: 'chat.faqGroups.accountSupport',
    questions: [
      { textKey: 'chat.faqQuestions.previousQuestions', popular: true },
      { textKey: 'chat.faqQuestions.updateProfile' },
      { textKey: 'chat.faqQuestions.personalDataSecurity' },
      { textKey: 'chat.faqQuestions.freeUse' },
    ],
  },
]

function LegalChat() {
  const { t, i18n } = useTranslation()
  const [isOpen, setIsOpen] = useState(false)
  const [message, setMessage] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [storageKey] = useState(() => getLegalChatStorageKey(
    sessionStorage.getItem('access_token'),
    sessionStorage
  ))
  const welcomeMessage = { sender: 'assistant', textKey: 'chat.welcome' }
  const initialHistory = useRef(null)
  if (initialHistory.current === null) {
    initialHistory.current = readLegalChatHistory(
      window.localStorage,
      storageKey,
      welcomeMessage
    )
  }
  const [messages, setMessages] = useState(initialHistory.current.messages)
  const [showQuickQuestionList, setShowQuickQuestionList] = useState(
    () => !initialHistory.current.messages.some(item => item.sender === 'user')
  )
  const [showAllQuickQuestions, setShowAllQuickQuestions] = useState(false)
  const [historyWarning, setHistoryWarning] = useState(
    initialHistory.current.failed ? t('chat.historyLoadError') : ''
  )
  const initialLoadFailed = useRef(initialHistory.current.failed)

  const messagesEndRef = useRef(null)

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({
      behavior: 'smooth',
      block: 'end',
    })
  }, [messages, isLoading])

  useEffect(() => {
    try {
      writeLegalChatHistory(window.localStorage, storageKey, messages)
      if (!initialLoadFailed.current) setHistoryWarning('')
    } catch {
      setHistoryWarning(t('chat.historySaveError'))
    }
  }, [messages, storageKey, t])

  const clearChat = () => {
    try {
      window.localStorage.removeItem(storageKey)
      initialLoadFailed.current = false
      setHistoryWarning('')
      setMessages([welcomeMessage])
      setShowQuickQuestionList(true)
      setShowAllQuickQuestions(false)
    } catch {
      setHistoryWarning(t('chat.historySaveError'))
    }
  }

  const handleSend = async (event, submittedQuestion = message) => {
    event?.preventDefault()

    const question = submittedQuestion.trim()

    if (!question || isLoading) return

    setShowQuickQuestionList(false)
    setShowAllQuickQuestions(false)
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
        applicationAssistant: true,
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

      const assistantMessage = {
        sender: 'assistant',
        text: data.answer,
        retrievalStatus: data.retrieval_status,
        documents: Array.isArray(data.retrieved_documents)
          ? data.retrieved_documents.filter(
            document => document && typeof document === 'object'
          )
          : [],
      }
      if (
        data.application_action?.type === 'lawyer_recommendation' &&
        typeof data.application_action.category === 'string'
      ) {
        try {
          const recommendations = await fetchAssistantLawyerRecommendations(
            data.application_action.category,
            { question, language: answerLanguage }
          )
          assistantMessage.lawyers = recommendations.lawyers
          assistantMessage.recommendationMessage = recommendations.message
        } catch (recommendationError) {
          assistantMessage.recommendationError =
            recommendationError.message ||
            'Unable to load current lawyer profiles.'
        }
      }

      setMessages((previous) => [
        ...previous,
        assistantMessage,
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

            <div className="chat-header-actions">
              <button
                type="button"
                className="chat-clear"
                onClick={clearChat}
              >
                {t('chat.clear')}
              </button>
              <button
                type="button"
                className="chat-close"
                onClick={() => setIsOpen(false)}
                aria-label={t('chat.close')}
              >
                ×
              </button>
            </div>
          </div>

          {historyWarning && (
            <p className="chat-history-warning" role="status">
              {historyWarning}
            </p>
          )}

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
            {item.documents.map((document, documentIndex) => {
              const hasVerifiedSource = document.source_verified === true &&
                typeof document.source_url === 'string' &&
                /^https?:\/\//i.test(document.source_url)
              return (
                <li key={`${document.document_id || 'record'}-${documentIndex}`}>
                  <strong>{document.act_name || document.document_title || 'Legal document'}</strong>
                  {document.section_reference && (
                    <span>
                      {' · '}
                      {hasVerifiedSource
                        ? t('chat.section')
                          : t('chat.unverifiedSectionReference')}
                      : {document.section_reference}
                    </span>
                  )}
                  <span>
                    {' · '}
                    {hasVerifiedSource
                      ? t('chat.verifiedOfficialSource')
                      : t('chat.unverifiedDatasetRecord')}
                  </span>
                  {hasVerifiedSource && (
                    <a href={document.source_url} target="_blank" rel="noreferrer">
                      {' '}{t('chat.viewVerifiedSource')}
                    </a>
                  )}
                </li>
              )
            })}
          </ul>
        </div>
      )}
      {item.lawyers?.length > 0 && (
        <div className="chat-lawyer-recommendations">
          <p>{t('chat.matchingLawyers')}</p>
          {item.lawyers.map((lawyer) => (
            <article key={lawyer.id} className="chat-lawyer-profile">
              <strong>{lawyer.name}</strong>
              <span>{lawyer.specialization}</span>
              {lawyer.is_sample_data && (
                <span className="junior-profile-notice" role="note">
                  {t('directory.sampleProfileNotice')}
                </span>
              )}
              {lawyer.requires_supervision && (
                <>
                  <span className="junior-profile-notice">{t('directory.juniorProfile')}</span>
                  <span className="junior-profile-notice">
                    {t('directory.supervisedJuniorNotice', {
                      supervisor: lawyer.supervisor_name || t('legalQueryPage.notListed'),
                    })}
                  </span>
                </>
              )}
              {lawyer.experience !== null &&
                lawyer.experience !== undefined && (
                  <span>{t('directory.yearsExperience', { count: lawyer.experience })}</span>
                )}
              {(lawyer.city || lawyer.location) && (
                <span>{lawyer.city || lawyer.location}</span>
              )}
              {lawyer.languages && <span>{lawyer.languages}</span>}
              {lawyer.availability && <span>{lawyer.availability}</span>}
              {typeof lawyer.priority_score === 'number' && (
                <span>{t('chat.priorityMatch', { score: lawyer.priority_score })}</span>
              )}
              {Array.isArray(lawyer.matching_reasons) &&
                lawyer.matching_reasons.length > 0 && (
                  <span>{lawyer.matching_reasons.join('; ')}</span>
                )}
              {sessionStorage.getItem('access_token') ? (
                <>
                  <button
                    type="button"
                    onClick={() => viewRecommendedLawyer(lawyer)}
                  >
                    {t('directory.viewProfile')}
                  </button>
                  <button
                    type="button"
                    disabled={lawyer.is_sample_data}
                    onClick={() => chooseRecommendedLawyer(lawyer)}
                  >
                    {lawyer.is_sample_data
                      ? t('directory.sampleConsultationDisabled')
                      : t('directory.requestConsultation')}
                  </button>
                </>
              ) : lawyer.is_sample_data ? (
                <span className="junior-profile-notice" role="note">
                  {t('directory.sampleConsultationDisabled')}
                </span>
              ) : (
                <a href="/auth.html">{t('chat.signInToConsult')}</a>
              )}
            </article>
          ))}
          <a href="/lawyers.html">{t('chat.browseLawyers')}</a>
        </div>
      )}
      {item.recommendationMessage && (
        <p className="chat-recommendation-status" role="status">
          {cleanDisplayText(item.recommendationMessage)}
        </p>
      )}
      {item.recommendationError && (
        <p className="chat-recommendation-status" role="status">
          {cleanDisplayText(item.recommendationError)}
        </p>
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

          <section
            className={`legal-chat-quick-questions${showAllQuickQuestions ? ' expanded' : ''}${showQuickQuestionList ? '' : ' collapsed'}`}
            aria-label={t('chat.faq')}
          >
            <div className="quick-questions-header">
              <h4>{t('chat.faq')}</h4>
              <button
                type="button"
                onClick={() => {
                  if (!showQuickQuestionList) {
                    setShowQuickQuestionList(true)
                    return
                  }
                  setShowAllQuickQuestions((expanded) => !expanded)
                }}
                aria-expanded={showQuickQuestionList}
              >
                {!showQuickQuestionList
                  ? t('chat.showQuestions')
                  : showAllQuickQuestions
                    ? t('chat.showFewer')
                    : t('chat.viewAllQuestions')}
              </button>
            </div>
            {showQuickQuestionList && (
              <div className="quick-questions-list">
                {(showAllQuickQuestions
                  ? quickQuestionGroups
                  : quickQuestionGroups.map(group => ({
                    ...group,
                    questions: group.questions.filter(question => question.popular),
                  })).filter(group => group.questions.length > 0)
                ).map((group) => (
                  <div className="quick-question-group" key={group.titleKey}>
                    <h5>{t(group.titleKey)}</h5>
                    <div className="quick-question-cards">
                      {group.questions.map(({ textKey }) => {
                        const text = t(textKey)
                        return (<button
                          type="button"
                          key={textKey}
                          className="quick-question-card"
                          disabled={isLoading}
                          onClick={() => handleSend(null, text)}
                        >
                          {text}
                        </button>)
                      })}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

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
