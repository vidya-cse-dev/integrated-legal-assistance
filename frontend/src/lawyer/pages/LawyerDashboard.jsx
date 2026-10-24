import { useState } from 'react'
import CaseRequests from './CaseRequests'
import MyCases from './MyCases'
import Consultations from './Consultations'
import LawyerProfile from './LawyerProfile'
import '../LawyerDashboard.css'

function LawyerDashboard() {
  const [activePage, setActivePage] = useState('dashboard')

  if (activePage !== 'dashboard') {
    const pages = {
      requests: <CaseRequests />,
      cases: <MyCases />,
      consultations: <Consultations />,
      profile: <LawyerProfile />,
    }

    return (
      <div className="lawyer-dashboard">
        <button onClick={() => setActivePage('dashboard')}>
          ← Back to Dashboard
        </button>

        {pages[activePage]}
      </div>
    )
  }

  return (
    <div className="lawyer-dashboard">
      <header className="lawyer-header">
        <h1>Lawyer Dashboard</h1>
        <p>Welcome to the Integrated Legal Assistance Platform.</p>
      </header>

      <div className="lawyer-cards">
        <div className="lawyer-card">
          <h2>Case Requests</h2>
          <p>View and respond to incoming case requests.</p>
          <button onClick={() => setActivePage('requests')}>
            View Requests
          </button>
        </div>

        <div className="lawyer-card">
          <h2>My Cases</h2>
          <p>Manage your ongoing and pending cases.</p>
          <button onClick={() => setActivePage('cases')}>
            View Cases
          </button>
        </div>

        <div className="lawyer-card">
          <h2>Consultations</h2>
          <p>Manage your client consultations.</p>
          <button onClick={() => setActivePage('consultations')}>
            View Consultations
          </button>
        </div>

        <div className="lawyer-card">
          <h2>My Profile</h2>
          <p>View and manage your professional profile.</p>
          <button onClick={() => setActivePage('profile')}>
            View Profile
          </button>
        </div>
      </div>
    </div>
  )
}

export default LawyerDashboard