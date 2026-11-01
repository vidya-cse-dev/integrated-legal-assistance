import { useState } from 'react'

function CaseRequests() {
  const [requests, setRequests] = useState([
    {
      id: 'REQ001',
      clientName: 'Sample Client 1',
      caseType: 'Criminal Law',
      description: 'Request for assistance regarding a theft case.',
      status: 'Pending',
    },
    {
      id: 'REQ002',
      clientName: 'Sample Client 2',
      caseType: 'Property Law',
      description: 'Request for assistance regarding a property dispute.',
      status: 'Pending',
    },
    {
      id: 'REQ003',
      clientName: 'Sample Client 3',
      caseType: 'Family Law',
      description: 'Request for assistance regarding a family matter.',
      status: 'Pending',
    },
  ])

  const updateStatus = (id, status) => {
    setRequests((previousRequests) =>
      previousRequests.map((request) =>
        request.id === id ? { ...request, status } : request
      )
    )
  }

  return (
    <div className="lawyer-requests-page">
      <header className="lawyer-requests-header">
        <h1>Case Requests</h1>
        <p>Review incoming requests from clients.</p>
        <p className="lawyer-requests-note"><strong>Note:</strong> These are sample requests for demonstration.</p>
      </header>

      <div className="lawyer-request-grid">
        {requests.map((request) => (
          <article className="lawyer-card lawyer-request-card" key={request.id}>
            <div className="lawyer-request-heading">
              <div>
                <h2>{request.clientName}</h2>
                <p className="lawyer-request-id">Request ID: {request.id}</p>
              </div>
              <span className={`lawyer-request-status status-${request.status.toLowerCase()}`}>
                {request.status}
              </span>
            </div>

            <dl className="lawyer-request-details">
              <div>
                <dt>Case type</dt>
                <dd>{request.caseType}</dd>
              </div>
              <div>
                <dt>Description</dt>
                <dd>{request.description}</dd>
              </div>
            </dl>

            {request.status === 'Pending' && (
              <div className="lawyer-request-actions">
                <button className="lawyer-request-accept" onClick={() => updateStatus(request.id, 'Accepted')}>
                  Accept
                </button>
                <button className="lawyer-request-reject" onClick={() => updateStatus(request.id, 'Rejected')}>
                  Reject
                </button>
              </div>
            )}
          </article>
        ))}
      </div>
    </div>
  )
}

export default CaseRequests