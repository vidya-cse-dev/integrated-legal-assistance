import useConsultationRequests from '../useConsultationRequests'

function Consultations() {
  const { requests, loading, updatingId, error, updateStatus } = useConsultationRequests()
  const consultations = requests.filter((request) => (
    request.status === 'Accepted' || request.status === 'Completed'
  ))

  return (
    <div className="lawyer-requests-page">
      <header className="lawyer-requests-header">
        <h1>My Consultations</h1>
        <p>Manage consultations accepted from your client requests.</p>
      </header>

      {error && <p className="lawyer-request-error" role="alert">{error}</p>}
      {loading ? (
        <p className="lawyer-requests-empty" role="status">Loading consultations...</p>
      ) : consultations.length === 0 ? (
        <p className="lawyer-requests-empty">Accepted consultations will appear here.</p>
      ) : (
        <div className="lawyer-request-grid">
          {consultations.map((consultation) => (
            <article className="lawyer-card lawyer-request-card" key={consultation.id}>
            <div className="lawyer-request-heading">
              <div>
                <h2>{consultation.client_name}</h2>
                <p className="lawyer-request-id">Request ID: {consultation.id}</p>
              </div>
              <span className={`lawyer-request-status status-${consultation.status.toLowerCase()}`}>
                {consultation.status}
              </span>
            </div>

            <dl className="lawyer-request-details">
              <div><dt>Consultation</dt><dd>{consultation.subject}</dd></div>
              <div><dt>Preferred date</dt><dd>{new Date(consultation.requested_date).toLocaleString()}</dd></div>
              <div><dt>Client email</dt><dd>{consultation.contact_email}</dd></div>
              <div><dt>Client phone</dt><dd>{consultation.contact_phone}</dd></div>
              <div className="lawyer-request-description"><dt>Details</dt><dd>{consultation.description}</dd></div>
            </dl>

            {consultation.status === 'Accepted' && (
              <div className="lawyer-request-actions">
                <button
                  className="lawyer-request-accept"
                  disabled={updatingId === consultation.id}
                  onClick={() => updateStatus(consultation.id, 'Completed')}
                >
                  {updatingId === consultation.id ? 'Updating...' : 'Mark completed'}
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