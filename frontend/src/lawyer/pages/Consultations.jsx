function Consultations() {
  const consultations = []

  return (
    <div>
      <h1>My Consultations</h1>
      <p>View and manage your client consultations.</p>

      {consultations.length === 0 ? (
        <p>No consultations scheduled yet.</p>
      ) : (
        <div>
          {consultations.map((consultation) => (
            <div key={consultation.id}>
              <h3>{consultation.clientName}</h3>
              <p>Date: {consultation.date}</p>
              <p>Time: {consultation.time}</p>
              <p>Type: {consultation.type}</p>
              <p>Status: {consultation.status}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default Consultations