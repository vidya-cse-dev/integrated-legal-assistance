import useConsultationRequests from '../useConsultationRequests'
import { useTranslation } from 'react-i18next'

function Consultations() {
  const { t } = useTranslation()
  const { requests, loading, updatingId, error, updateStatus } = useConsultationRequests()
  const consultations = requests.filter((request) => (
    request.status === 'Accepted' || request.status === 'Completed'
  ))

  return (
    <div className="lawyer-requests-page">
      <header className="lawyer-requests-header">
        <h1>{t('lawyerPages.myConsultations')}</h1>
        <p>{t('lawyerPages.manageConsultations')}</p>
      </header>

      {error && <p className="lawyer-request-error" role="alert">{error}</p>}
      {loading ? (
        <p className="lawyer-requests-empty" role="status">{t('lawyerPages.loadingConsultations')}</p>
      ) : consultations.length === 0 ? (
        <p className="lawyer-requests-empty">{t('lawyerPages.acceptedConsultationsEmpty')}</p>
      ) : (
        <div className="lawyer-request-grid">
          {consultations.map((consultation) => (
            <article className="lawyer-card lawyer-request-card" key={consultation.id}>
            <div className="lawyer-request-heading">
              <div>
                <h2>{consultation.client_name}</h2>
                <p className="lawyer-request-id">{t('lawyerPages.requestId', { id: consultation.id })}</p>
              </div>
              <span className={`lawyer-request-status status-${consultation.status.toLowerCase()}`}>
                {t(`lawyerPages.status.${consultation.status.toLowerCase()}`, { defaultValue: consultation.status })}
              </span>
            </div>

            <dl className="lawyer-request-details">
              <div><dt>{t('lawyerPages.consultation')}</dt><dd>{consultation.subject}</dd></div>
              <div><dt>{t('lawyerPages.preferredDate')}</dt><dd>{new Date(consultation.requested_date).toLocaleString()}</dd></div>
              <div><dt>{t('lawyerPages.clientEmail')}</dt><dd>{consultation.contact_email}</dd></div>
              <div><dt>{t('lawyerPages.clientPhone')}</dt><dd>{consultation.contact_phone}</dd></div>
              <div className="lawyer-request-description"><dt>{t('lawyerPages.details')}</dt><dd>{consultation.description}</dd></div>
            </dl>

            {consultation.status === 'Accepted' && (
              <div className="lawyer-request-actions">
                <button
                  className="lawyer-request-accept"
                  disabled={updatingId === consultation.id}
                  onClick={() => updateStatus(consultation.id, 'Completed')}
                >
                  {updatingId === consultation.id ? t('lawyerPages.updating') : t('lawyerPages.markCompleted')}
                </button>
              </div>
            )}
          </article>
          ))}
        </div>
      )}
    </div>
  )
}

export default Consultations