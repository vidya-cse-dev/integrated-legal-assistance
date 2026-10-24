function CaseRequests() {
  const requests = []

  return (
    <div>
      <h1>Case Requests</h1>
      <p>Review incoming requests from clients.</p>

      {requests.length === 0 ? (
        <p>No case requests available yet.</p>
      ) : (
        requests.map((request) => (
          <div key={request.id}>
            <h3>{request.clientName}</h3>
            <p>Case type: {request.caseType}</p>
            <p>Description: {request.description}</p>

            <button onClick={() => console.log('Accepted:', request.id)}>
              Accept
            </button>

            <button onClick={() => console.log('Rejected:', request.id)}>
              Reject
            </button>
          </div>
        ))
      )}
    </div>
  )
}

export default CaseRequests