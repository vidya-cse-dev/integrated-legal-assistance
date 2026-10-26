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
    <div>
      <h1>My Consultations</h1>
      <p>View and manage your client consultations.</p>
      <p><strong>Note:</strong> These are sample consultations for demonstration.</p>

      {consultations.map((consultation) => (
        <div
          key={consultation.id}
          style={{
            border: '1px solid #ddd',
            borderRadius: '8px',
            padding: '16px',
            marginBottom: '16px',
          }}
        >
          <h3>{consultation.clientName}</h3>

          <p><strong>Consultation ID:</strong> {consultation.id}</p>
          <p><strong>Date:</strong> {consultation.date}</p>
          <p><strong>Time:</strong> {consultation.time}</p>
          <p><strong>Type:</strong> {consultation.type}</p>
          <p><strong>Status:</strong> {consultation.status}</p>

          {consultation.status !== 'Cancelled' &&
            consultation.status !== 'Completed' && (
              <div>
                {consultation.status === 'Pending' && (
                  <button
                    onClick={() => updateStatus(consultation.id, 'Scheduled')}
                  >
                    Confirm
                  </button>
                )}

                {' '}

                <button
                  onClick={() => updateStatus(consultation.id, 'Cancelled')}
                >
                  Cancel
                </button>

                {' '}

                <button
                  onClick={() => updateStatus(consultation.id, 'Completed')}
                >
                  Mark as Completed
                </button>
              </div>
            )}
        </div>
      ))}
    </div>
  )
}

export default Consultations