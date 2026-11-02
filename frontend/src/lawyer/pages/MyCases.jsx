import useConsultationRequests from '../useConsultationRequests'

function MyCases() {
  const { requests, loading, updatingId, error, updateStatus } = useConsultationRequests()
  const cases = requests.filter((request) => (
    request.status === 'Accepted' || request.status === 'Completed'
  ))

  return (
    <div className="lawyer-requests-page">
      <header className="lawyer-requests-header">
        <h1>My Cases</h1>
        <p>Track matters from your accepted consultation requests.</p>
      </header>

      {error && <p className="lawyer-request-error" role="alert">{error}</p>}
      {loading ? (
        <p className="lawyer-requests-empty" role="status">Loading cases...</p>
      ) : cases.length === 0 ? (
        <p className="lawyer-requests-empty">Cases appear here after you accept a consultation request.</p>
      ) : (
        <div className="lawyer-request-grid">
          {cases.map((caseItem) => (
            <article className="lawyer-card lawyer-request-card" key={caseItem.id}>
            <div className="lawyer-request-heading">
              <div>
                <h2>{caseItem.subject}</h2>
                <p className="lawyer-request-id">Case ID: {caseItem.id}</p>
              </div>
              <span className={`lawyer-request-status status-${caseItem.status.toLowerCase()}`}>
                {caseItem.status === 'Accepted' ? 'Ongoing' : 'Completed'}
              </span>
            </div>

            <dl className="lawyer-request-details">
              <div><dt>Client</dt><dd>{caseItem.client_name}</dd></div>
              <div><dt>Preferred date</dt><dd>{new Date(caseItem.requested_date).toLocaleString()}</dd></div>
              <div><dt>Details</dt><dd>{caseItem.description}</dd></div>
            </dl>

            {caseItem.status === 'Accepted' && (
              <div className="lawyer-request-actions">
                <button
                  className="lawyer-request-accept"
                  disabled={updatingId === caseItem.id}
                  onClick={() => updateStatus(caseItem.id, 'Completed')}
                >
                  {updatingId === caseItem.id ? 'Updating...' : 'Mark completed'}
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

export default MyCases