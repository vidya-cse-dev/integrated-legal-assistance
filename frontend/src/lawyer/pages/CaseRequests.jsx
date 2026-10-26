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
    <div>
      <h1>Case Requests</h1>
      <p>Review incoming requests from clients.</p>
      <p><strong>Note:</strong> These are sample requests for demonstration.</p>

      {requests.map((request) => (
        <div
          key={request.id}
          style={{
            border: '1px solid #ddd',
            borderRadius: '8px',
            padding: '16px',
            marginBottom: '16px',
          }}
        >
          <h3>{request.clientName}</h3>

          <p><strong>Request ID:</strong> {request.id}</p>
          <p><strong>Case type:</strong> {request.caseType}</p>
          <p><strong>Description:</strong> {request.description}</p>
          <p><strong>Status:</strong> {request.status}</p>

          {request.status === 'Pending' && (
            <div>
              <button onClick={() => updateStatus(request.id, 'Accepted')}>
                Accept
              </button>

              {' '}

              <button onClick={() => updateStatus(request.id, 'Rejected')}>
                Reject
              </button>
            </div>
          )}
        </div>
      ))}
    </div>
  )
}

export default CaseRequests