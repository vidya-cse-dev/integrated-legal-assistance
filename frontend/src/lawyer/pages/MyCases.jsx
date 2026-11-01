import { useState } from 'react'

function MyCases() {
  const [cases, setCases] = useState([
    {
      id: 'CASE001',
      title: 'Theft Case',
      clientName: 'Sample Client 1',
      status: 'Ongoing',
      nextHearing: '15 Nov 2026',
    },
    {
      id: 'CASE002',
      title: 'Property Dispute',
      clientName: 'Sample Client 2',
      status: 'Pending',
      nextHearing: 'Not scheduled',
    },
    {
      id: 'CASE003',
      title: 'Family Dispute',
      clientName: 'Sample Client 3',
      status: 'Ongoing',
      nextHearing: '22 Nov 2026',
    },
  ])

  const updateStatus = (id, status) => {
    setCases((previousCases) =>
      previousCases.map((caseItem) =>
        caseItem.id === id ? { ...caseItem, status } : caseItem
      )
    )
  }

  return (
    <div className="lawyer-requests-page">
      <header className="lawyer-requests-header">
        <h1>My Cases</h1>
        <p>View and manage your ongoing and pending cases.</p>
        <p className="lawyer-requests-note"><strong>Note:</strong> These are sample cases for demonstration.</p>
      </header>

      <div className="lawyer-request-grid">
        {cases.map((caseItem) => (
          <article className="lawyer-card lawyer-request-card" key={caseItem.id}>
            <div className="lawyer-request-heading">
              <div>
                <h2>{caseItem.title}</h2>
                <p className="lawyer-request-id">Case ID: {caseItem.id}</p>
              </div>
              <span className={`lawyer-request-status status-${caseItem.status.toLowerCase()}`}>
                {caseItem.status}
              </span>
            </div>

            <dl className="lawyer-request-details">
              <div><dt>Client</dt><dd>{caseItem.clientName}</dd></div>
              <div><dt>Next hearing</dt><dd>{caseItem.nextHearing}</dd></div>
            </dl>

            {caseItem.status !== 'Completed' && (
              <div className="lawyer-request-actions">
                <button
                  className="lawyer-request-accept"
                  onClick={() => updateStatus(caseItem.id, 'Completed')}
                >
                  Mark as Completed
                </button>
              </div>
            )}
          </article>
        ))}
      </div>
    </div>
  )
}

export default MyCases