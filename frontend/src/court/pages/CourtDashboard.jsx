
import '../CourtDashboard.css'

function CourtDashboard() {
  const services = [
    {
      icon: '▤',
      title: 'Case Management',
      description: 'View and manage registered court cases.',
      action: 'View cases',
    },
    {
      icon: '▦',
      title: 'Hearing Schedule',
      description: 'Organize upcoming hearings and court dates.',
      action: 'View schedule',
    },
    {
      icon: '⚖',
      title: 'Court Access',
      description: 'Submit and track court access requests.',
      action: 'Manage access',
    },
    {
      icon: '▥',
      title: 'Case Analytics',
      description: 'Review case activity and court statistics.',
      action: 'View analytics',
    },
  ]

  return (
    <div className="court-dashboard">
      <header className="court-header">
        <a className="court-brand" href="#home">
          <span className="court-brand-icon">⚖</span>
          <span>
            <strong>NyayaSetu</strong>
            <small>COURT MANAGEMENT PORTAL</small>
          </span>
        </a>

        <nav className="court-navigation">
          <a className="active" href="#home">Dashboard</a>
          <a href="#cases">Cases</a>
          <a href="#hearings">Hearings</a>
          <a href="#analytics">Analytics</a>
        </nav>

        <div className="court-profile">
          <span className="court-avatar">C</span>
          <span className="court-profile-label">Court Portal</span>
        </div>
      </header>

      <main className="court-main" id="home">
        <section className="court-welcome">
          <div>
            <p className="court-eyebrow">INTEGRATED LEGAL ASSISTANCE SYSTEM</p>
            <h1>Welcome to the Court Portal</h1>
            <p className="court-welcome-description">
              Manage court information, access requests, and case-related
              services from one centralized workspace.
            </p>
          </div>
          <div className="court-emblem" aria-hidden="true">⚖</div>
        </section>

        <section className="court-section">
          <div className="court-section-heading">
            <div>
              <p className="court-eyebrow">YOUR WORKSPACE</p>
              <h2>Court Services</h2>
            </div>
            <p>Select a service to get started.</p>
          </div>

          <div className="court-service-grid">
            {services.map((service) => (
              <article className="court-service-card" key={service.title}>
                <div className="court-service-icon">{service.icon}</div>
                <h3>{service.title}</h3>
                <p>{service.description}</p>
                <a href="#cases" className="court-service-link">
                  {service.action} <span>→</span>
                </a>
              </article>
            ))}
          </div>
        </section>

        <section className="court-notice">
          <span className="court-notice-icon">i</span>
          <div>
            <h3>System information</h3>
            <p>
              This dashboard is the initial interface. Live case information,
              hearing schedules, and service actions will be connected as the
              corresponding backend features are integrated.
            </p>
          </div>
        </section>
      </main>

      <footer className="court-footer">
        <span>NyayaSetu · Court Management Portal</span>
        <span>Integrated Legal Assistance &amp; Case Analytics</span>
      </footer>
    </div>
  )
}

export default CourtDashboard
