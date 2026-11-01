import { useState } from 'react'

function Consultations() {
  const [consultations, setConsultations] = useState([
    {
      id: 'CON001',
      clientName: 'Sample Client 1',
      date: '28 Oct 2026',
      time: '10:00 AM',
      type: 'Online',
      status: 'Scheduled',
    },
    {
      id: 'CON002',
      clientName: 'Sample Client 2',
      date: '29 Oct 2026',
      time: '2:00 PM',
      type: 'In-person',
      status: 'Pending',
    },
    {
      id: 'CON003',
      clientName: 'Sample Client 3',
      date: '30 Oct 2026',
      time: '11:30 AM',
      type: 'Online',
      status: 'Scheduled',
    },
  ])

  const updateStatus = (id, status) => {
    setConsultations((previousConsultations) =>
      previousConsultations.map((consultation) =>
        consultation.id === id ? { ...consultation, status } : consultation
      )
    )
  }

  return (
    <div className="lawyer-requests-page">
      <header className="lawyer-requests-header">
        <h1>My Consultations</h1>
        <p>View and manage your client consultations.</p>
        <p className="lawyer-requests-note"><strong>Note:</strong> These are sample consultations for demonstration.</p>
      </header>

      <div className="lawyer-request-grid">
        {consultations.map((consultation) => (
          <article className="lawyer-card lawyer-request-card" key={consultation.id}>
            <div className="lawyer-request-heading">
              <div>
                <h2>{consultation.clientName}</h2>
                <p className="lawyer-request-id">Consultation ID: {consultation.id}</p>
              </div>
              <span className={`lawyer-request-status status-${consultation.status.toLowerCase()}`}>
                {consultation.status}
              </span>
            </div>

            <dl className="lawyer-request-details">
              <div><dt>Date</dt><dd>{consultation.date}</dd></div>
              <div><dt>Time</dt><dd>{consultation.time}</dd></div>
              <div><dt>Type</dt><dd>{consultation.type}</dd></div>
            </dl>

            {consultation.status !== 'Cancelled' && consultation.status !== 'Completed' && (
              <div className="lawyer-request-actions">
                {consultation.status === 'Pending' && (
                  <button
                    className="lawyer-request-accept"
                    onClick={() => updateStatus(consultation.id, 'Scheduled')}
                  >
                    Confirm
                  </button>
                )}
                <button
                  className="lawyer-request-reject"
                  onClick={() => updateStatus(consultation.id, 'Cancelled')}
                >
                  Cancel
                </button>
                <button
                  className="lawyer-request-reject"
                  onClick={() => updateStatus(consultation.id, 'Completed')}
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

export default Consultations