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
    <div>
      <h1>My Cases</h1>
      <p>View and manage your ongoing and pending cases.</p>
      <p><strong>Note:</strong> These are sample cases for demonstration.</p>

      {cases.map((caseItem) => (
        <div
          key={caseItem.id}
          style={{
            border: '1px solid #ddd',
            borderRadius: '8px',
            padding: '16px',
            marginBottom: '16px',
          }}
        >
          <h3>{caseItem.title}</h3>

          <p><strong>Case ID:</strong> {caseItem.id}</p>
          <p><strong>Client:</strong> {caseItem.clientName}</p>
          <p><strong>Status:</strong> {caseItem.status}</p>
          <p><strong>Next hearing:</strong> {caseItem.nextHearing}</p>

          {caseItem.status !== 'Completed' && (
            <button
              onClick={() => updateStatus(caseItem.id, 'Completed')}
            >
              Mark as Completed
            </button>
          )}
        </div>
      ))}
    </div>
  )
}

export default MyCases