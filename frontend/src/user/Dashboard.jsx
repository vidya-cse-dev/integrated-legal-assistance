
import { useEffect, useState } from "react";
import { requireAuth, getAccessToken, logout } from "./authUtils";
import PlatformNavbar, { BrandMark } from "../components/PlatformNavbar";
import PreferenceControls from "../components/PreferenceControls";
import { API_BASE as API } from "./apiBase.js";
import "./Dashboard.css";

const services = [
  {
    icon: "chat",
    title: "AI Legal Assistant",
    description: "Get instant answers to your legal questions using AI.",
    action: "Ask a Question",
    href: "/legal-query.html",
    color: "blue",
  },
  {
    icon: "search",
    title: "Find a Lawyer",
    description: "Search and connect with verified legal professionals.",
    action: "Search Lawyers",
    href: "/lawyers.html",
    color: "green",
  },
  {
    icon: "calendar",
    title: "Consultations",
    description: "Request and schedule a consultation with a lawyer.",
    action: "Book a Consultation",
    href: "/consultation.html",
    color: "orange",
  },
];

function Icon({ name, size = 24 }) {
  const common = {
    width: size,
    height: size,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.8,
    strokeLinecap: "round",
    strokeLinejoin: "round",
    "aria-hidden": true,
  };

  const paths = {
    scale: (
      <>
        <path d="M12 3v18M5 6h14M7 6l-4 8h8L7 6Zm10 0-4 8h8l-4-8ZM8 21h8" />
      </>
    ),
    chat: (
      <>
        <path d="M21 11.5a7.5 7.5 0 0 1-7.5 7.5H7l-4 2v-5.5A7.5 7.5 0 1 1 21 11.5Z" />
        <path d="M8 9h8M8 13h5" />
      </>
    ),
    file: (
      <>
        <path d="M6 3h8l5 5v13H6z" />
        <path d="M14 3v6h5M9 13h7M9 17h7" />
      </>
    ),
    calendar: (
      <>
        <rect x="3" y="5" width="18" height="16" rx="2" />
        <path d="M16 3v4M8 3v4M3 10h18M8 14h2M14 14h2M8 17h2" />
      </>
    ),
    search: (
      <>
        <circle cx="10.5" cy="10.5" r="7" />
        <path d="m16 16 5 5" />
      </>
    ),
    user: (
      <>
        <circle cx="12" cy="7" r="4" />
        <path d="M4 21v-2a8 8 0 0 1 16 0v2" />
      </>
    ),
    bell: (
      <>
        <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" />
        <path d="M10 21h4" />
      </>
    ),
    logout: (
      <>
        <path d="M10 17l5-5-5-5M15 12H3" />
        <path d="M12 3h7a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-7" />
      </>
    ),
    arrow: (
      <>
        <path d="M4 12h15M13 5l7 7-7 7" />
      </>
    ),
  };

  return <svg {...common}>{paths[name] || paths.scale}</svg>;
}

function StatCard({ icon, color, number, title, subtitle }) {
  return (
    <article className="stat-card">
      <div className={`stat-icon ${color}`}>
        <Icon name={icon} size={30} />
      </div>
      <div className="stat-details">
        <strong className="stat-number">{number}</strong>
        <h3>{title}</h3>
        <p>{subtitle}</p>
      </div>
    </article>
  );
}

export default function Dashboard() {
  const [user, setUser] = useState(null);
  const [queries, setQueries] = useState([]);
  const [consultationCount, setConsultationCount] = useState(0);
  const [consultationRequests, setConsultationRequests] = useState([]);
  const [courtCases, setCourtCases] = useState([]);
  const [courtCasesError, setCourtCasesError] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [profileOpen, setProfileOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);

  useEffect(() => {
    let active = true;

    async function initialize() {
      try {
        const currentUser = await requireAuth(["public_user"]);
        if (!active || !currentUser) return;

        setUser(currentUser);

        const headers = {
          Authorization: `Bearer ${getAccessToken()}`,
        };

        const [queryResponse, consultationResponse] = await Promise.all([
          fetch(`${API}/api/v1/legal-queries/my`, { headers }),
          fetch(`${API}/api/v1/consultations/my`, { headers }),
        ]);

        if (queryResponse.status === 401 || consultationResponse.status === 401) {
          logout();
          return;
        }

        if (!queryResponse.ok) {
          throw new Error("Unable to load your legal queries.");
        }

        if (!consultationResponse.ok) {
          throw new Error("Unable to load your consultation count.");
        }

        const queryData = await queryResponse.json();
        const consultationData = await consultationResponse.json();

        if (active) {
          setQueries(
            Array.isArray(queryData) ? queryData : queryData.queries ?? []
          );
          setConsultationCount(Number(consultationData.count) || 0);
          setConsultationRequests(consultationData.consultations || []);
        }
      } catch (err) {
        if (active) {
          setError(err.message || "Could not connect to the server.");
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    initialize();
    const statusRefresh = window.setInterval(async () => {
      if (!getAccessToken()) {
        window.clearInterval(statusRefresh);
        return;
      }
      try {
        const response = await fetch(`${API}/api/v1/consultations/my`, {
          headers: { Authorization: `Bearer ${getAccessToken()}` },
        });
        if (response.status === 401) {
          window.clearInterval(statusRefresh);
          logout();
          return;
        }
        if (!response.ok) return;
        const consultationData = await response.json();
        if (active) {
          setConsultationCount(Number(consultationData.count) || 0);
          setConsultationRequests(consultationData.consultations || []);
        }
      } catch {
        // Keep the last known consultation status when the network is unavailable.
      }
    }, 10000);

    return () => {
      active = false;
      window.clearInterval(statusRefresh);
    };
  }, []);

  useEffect(() => {
    if (!user) return undefined;
    let active = true;
    async function refreshCourtCases() {
      const token = getAccessToken();
      if (!token) return;
      try {
        const response = await fetch(`${API}/api/v1/cases/my-uploaded`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (response.status === 401) {
          logout();
          return;
        }
        const body = await response.json().catch(() => null);
        if (!response.ok) {
          throw new Error(body?.detail || "Unable to load your court case updates.");
        }
        if (active) {
          setCourtCases(body?.cases || []);
          setCourtCasesError("");
        }
      } catch (failure) {
        if (active) setCourtCasesError(failure.message || "Unable to load your court case updates.");
      }
    }

    refreshCourtCases();
    const intervalId = window.setInterval(refreshCourtCases, 15000);
    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, [user]);

  async function refreshQueries() {
    try {
      setError("");

      const headers = {
        Authorization: `Bearer ${getAccessToken()}`,
      };

      const [queryResponse, consultationResponse] = await Promise.all([
        fetch(`${API}/api/v1/legal-queries/my`, { headers }),
        fetch(`${API}/api/v1/consultations/my`, { headers }),
      ]);

      if (queryResponse.status === 401 || consultationResponse.status === 401) {
        logout();
        return;
      }

      if (!queryResponse.ok || !consultationResponse.ok) {
        throw new Error("Unable to refresh dashboard data.");
      }

      const queryData = await queryResponse.json();
      const consultationData = await consultationResponse.json();

      setQueries(
        Array.isArray(queryData) ? queryData : queryData.queries ?? []
      );
      setConsultationCount(Number(consultationData.count) || 0);
      setConsultationRequests(consultationData.consultations || []);
    } catch (err) {
      setError(err.message || "Unable to refresh dashboard data.");
    }
  }

  if (!user) {
    return (
      <div className="dashboard-loading">
        <BrandMark size={42} />
        <p>Loading your NyayaMarga dashboard...</p>
        {error && <p className="dashboard-error">{error}</p>}
      </div>
    );
  }

  const name = user.full_name || user.name || "User";
  const firstName = name.split(" ")[0];

  const pendingQueries = queries.filter(
    (q) => (q.status || "").toLowerCase() !== "answered"
  ).length;
  const updatedConsultations = consultationRequests.filter(
    (request) => request.status !== 'Pending'
  );
  const notificationCount = pendingQueries + updatedConsultations.length;

  return (
    <div className="user-dashboard dashboard-without-sidebar">
      <PlatformNavbar className="dashboard-topbar">
        <div className="topbar-actions">
          <div className="dashboard-action-wrapper">
            <button
              className="topbar-icon"
              aria-label="Notifications"
              aria-expanded={notificationsOpen}
              onClick={() => {
                setNotificationsOpen(!notificationsOpen);
                setProfileOpen(false);
              }}
            >
              <Icon name="bell" size={25} />
              {notificationCount > 0 && (
                <span className="notification-badge">{notificationCount}</span>
              )}
            </button>

            {notificationsOpen && (
              <div className="notification-dropdown">
                <strong>Notifications</strong>
                <p>
                  {pendingQueries
                    ? `You have ${pendingQueries} ${
                        pendingQueries === 1 ? "query" : "queries"
                      } awaiting an update.`
                    : updatedConsultations.length
                      ? `You have ${updatedConsultations.length} consultation status ${updatedConsultations.length === 1 ? 'update' : 'updates'}.`
                      : "You're all caught up."}
                </p>
                {updatedConsultations.slice(0, 5).map((request) => (
                  <p className="consultation-notification" key={request.id}>
                    {request.lawyer_name || 'A lawyer'} {request.status.toLowerCase()} your request.
                  </p>
                ))}
                <a href="/legal-query.html">View legal queries →</a>
              </div>
            )}
          </div>

          <div className="dashboard-action-wrapper">
            <button
              className="profile-trigger"
              aria-label="Open profile menu"
              aria-expanded={profileOpen}
              onClick={() => {
                setProfileOpen(!profileOpen);
                setNotificationsOpen(false);
              }}
            >
              <span className="avatar-small">
                {firstName[0]?.toUpperCase()}
              </span>
            </button>

            {profileOpen && (
              <div className="profile-dropdown">
                <div className="dropdown-user">
                  <span className="avatar-small">
                    {firstName[0]?.toUpperCase()}
                  </span>
                  <div>
                    <strong>{name}</strong>
                    <small>{user.email}</small>
                  </div>
                </div>

                <a href="/profile.html">
                  <Icon name="user" size={18} />
                  My Profile
                </a>
                <button onClick={logout}>
                  <Icon name="logout" size={18} />
                  Logout
                </button>
              </div>
            )}
          </div>

          <PreferenceControls />

          <button
            className="topbar-logout"
            onClick={logout}
            aria-label="Logout"
            title="Logout"
          >
            <Icon name="logout" size={30} />
          </button>
        </div>
      </PlatformNavbar>

      <main className="dashboard-body">
        <section className="dashboard-welcome">
          <h1>
            Welcome back, <span>{firstName}!</span>
          </h1>
          <p>
            Get legal guidance, connect with lawyers and manage your legal
            matters all in one place.
          </p>
        </section>

        {error && <p className="dashboard-error">{error}</p>}

        <section className="stats-grid">
          <StatCard
            icon="file"
            color="blue"
            number={loading ? "…" : queries.length}
            title="Legal Queries"
            subtitle="Total submitted queries"
          />
          <StatCard
            icon="calendar"
            color="green"
            number={loading ? "…" : consultationCount}
            title="Consultations"
            subtitle="Upcoming & past"
          />
          <StatCard
            icon="scale"
            color="orange"
            number="—"
            title="Ongoing Cases"
            subtitle="Cases in progress"
          />
          <StatCard
            icon="bell"
            color="purple"
            number={loading ? "…" : notificationCount}
            title="Notifications"
            subtitle="Query updates to check"
          />
        </section>

        <section className="consultation-updates" aria-labelledby="consultation-updates-title">
          <div className="section-heading-row">
            <h2 id="consultation-updates-title">Your consultation requests</h2>
            <button type="button" className="consultation-refresh" onClick={refreshQueries}>
              Refresh status
            </button>
          </div>
          {consultationRequests.length === 0 ? (
            <p className="consultation-updates-empty">Your submitted consultation requests will appear here.</p>
          ) : (
            <div className="consultation-update-list">
              {consultationRequests.map((request) => (
                <article className="consultation-update-row" key={request.id}>
                  <div>
                    <strong>{request.lawyer_name || 'General consultation'}</strong>
                    <p>{request.subject}</p>
                    <small>{new Date(request.requested_date).toLocaleString()}</small>
                  </div>
                  <span className={`consultation-update-status status-${request.status.toLowerCase()}`}>
                    {request.status}
                  </span>
                </article>
              ))}
            </div>
          )}
        </section>

        <section className="consultation-updates" aria-labelledby="court-case-updates-title">
          <div className="section-heading-row">
            <h2 id="court-case-updates-title">Court case updates</h2>
          </div>
          {courtCasesError ? (
            <p className="dashboard-error" role="alert">{courtCasesError}</p>
          ) : courtCases.length === 0 ? (
            <p className="consultation-updates-empty">Court cases explicitly linked to your account will appear here.</p>
          ) : (
            <div className="consultation-update-list">
              {courtCases.map((caseItem) => (
                <article className="consultation-update-row" key={`${caseItem.dataset_filename}:${caseItem.case_number}`}>
                  <div>
                    <strong>{caseItem.title}</strong>
                    <p>{caseItem.case_number} · {caseItem.case_type} · {caseItem.court_name}</p>
                    <small>{caseItem.decision_date ? `Decision date: ${caseItem.decision_date}` : `Dataset: ${caseItem.dataset_filename}`}</small>
                  </div>
                  <span className={`consultation-update-status status-${caseItem.status}`}>
                    {caseItem.status === 'closed' ? 'Closed' : caseItem.status.replaceAll('_', ' ')}
                  </span>
                </article>
              ))}
            </div>
          )}
        </section>

        <section className="services-section">
          <div className="section-heading-row">
            <h2>Our Services</h2>
          </div>

          <div className="service-grid">
            {services.map((service) => (
              <article className="service-card" key={service.title}>
                <div className={`service-icon ${service.color}`}>
                  <Icon name={service.icon} size={34} />
                </div>
                <h3>{service.title}</h3>
                <p>{service.description}</p>
                <a
                  href={service.href}
                  className={`service-action ${service.color}`}
                >
                  {service.action} <Icon name="arrow" size={17} />
                </a>
              </article>
            ))}
          </div>
        </section>

        <section className="legal-banner legal-banner-centered">
          <div className="legal-banner-content">
            <span className="banner-eyebrow">KNOW YOUR RIGHTS</span>
            <h2>
              Legal Guidance Made <span>Simple</span>
            </h2>
            <p>
              Access reliable legal information, find trusted lawyers and get
              professional guidance — all in one place.
            </p>
            <a href="/legal-query.html" className="banner-button">
              Explore Services <Icon name="arrow" size={18} />
            </a>
          </div>
        </section>

        <section className="recent-queries">
          <div className="section-heading-row">
            <h2>My Recent Queries</h2>
            <button onClick={refreshQueries}>Refresh ↻</button>
          </div>

          {loading ? (
            <p className="muted-text">Loading queries...</p>
          ) : queries.length === 0 ? (
            <div className="recent-empty">
              <p>You haven't submitted any legal queries yet.</p>
              <a href="/legal-query.html">Ask your first question →</a>
            </div>
          ) : (
            <div className="recent-query-list">
              {queries.slice(0, 3).map((query, index) => (
                <article className="recent-query" key={query.id ?? index}>
                  <div>
                    <strong>{query.category || "General"}</strong>
                    <p>
                      {query.question ||
                        query.description ||
                        "Legal query submitted"}
                    </p>
                  </div>
                  <span className="query-status">
                    {query.status || "Submitted"}
                  </span>
                </article>
              ))}
            </div>
          )}
        </section>

        <footer className="dashboard-footer">
          <strong>
            <Icon name="scale" size={19} /> NyayaMarga
          </strong>
          <span>
            General legal information. AI-generated information is not a
            substitute for advice from a qualified lawyer.
          </span>
        </footer>
      </main>
    </div>
  );
}
