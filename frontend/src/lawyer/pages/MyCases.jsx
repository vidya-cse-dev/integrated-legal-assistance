function MyCases() {
  const cases = []

  return (
    <div>
      <h1>My Cases</h1>
      <p>View and manage your ongoing and pending cases.</p>

      {cases.length === 0 ? (
        <p>No cases available yet.</p>
      ) : (
        <div>
          {cases.map((caseItem) => (
            <div key={caseItem.id}>
              <h3>{caseItem.title}</h3>
              <p>Case ID: {caseItem.id}</p>
              <p>Client: {caseItem.clientName}</p>
              <p>Status: {caseItem.status}</p>
              <p>Next hearing: {caseItem.nextHearing || 'Not scheduled'}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default MyCases