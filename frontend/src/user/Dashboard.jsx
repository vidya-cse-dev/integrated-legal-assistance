
import { useEffect, useState } from "react";
import { requireAuth, getAccessToken, logout } from "./authUtils";
import RequestStatusList from "./RequestStatusList";
import "./Dashboard.css";

const API = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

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
  {
    icon: "user",
    title: "My Profile",
    description: "Manage your profile, queries, consultations and more.",
    action: "View Profile",
    href: "/profile.html",
    color: "purple",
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
    settings: (
      <>
        <circle cx="12" cy="12" r="3" />
        <path d="m19.4 15 .1.1 1.4 1.1-1.5 2.6-1.7-.6a8 8 0 0 1-1.8 1l-.3 1.8h-3l-.3-1.8a8 8 0 0 1-1.8-1l-1.7.6-1.5-2.6 1.4-1.1a7 7 0 0 1 0-2l-1.4-1.1 1.5-2.6 1.7.6a8 8 0 0 1 1.8-1l.3-1.8h3l.3 1.8a8 8 0 0 1 1.8 1l1.7-.6 1.5 2.6-1.4 1.1a7 7 0 0 1 0 2Z" />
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

function BrandLogo({ size = 42 }) {
  return (
    <svg
      viewBox="0 0 48 48"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth="2.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M24 5V41" />
      <path d="M10 12H38" />
      <path d="M24 5L10 12M24 5L38 12" />
      <path d="M10 12L3 27H17L10 12Z" />
      <path d="M38 12L31 27H45L38 12Z" />
      <path d="M3 27Q10 34 17 27" />
      <path d="M31 27Q38 34 45 27" />
      <path d="M16 41H32" />
    </svg>
  );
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
          const requests = Array.isArray(consultationData.requests)
            ? consultationData.requests
            : [];
          setConsultationRequests(requests);
          setConsultationCount(Number(consultationData.count) || requests.length);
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

    return () => {
      active = false;
    };
  }, []);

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
      const requests = Array.isArray(consultationData.requests)
        ? consultationData.requests
        : [];
      setConsultationRequests(requests);
      setConsultationCount(Number(consultationData.count) || requests.length);
    } catch (err) {
      setError(err.message || "Unable to refresh dashboard data.");
    }
  }

  if (!user) {
    return (
      <div className="dashboard-loading">
        <BrandLogo size={42} />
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

  return (
    <div className="user-dashboard dashboard-without-sidebar">
      <header className="dashboard-topbar">
        <a className="mobile-brand" href="/" aria-label="NyayaMarga home">
          <BrandLogo size={36} />
          <span className="dashboard-brand-copy">
            <strong>NyayaMarga</strong>
            <small>Your Legal Companion</small>
          </span>
        </a>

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
              {pendingQueries > 0 && (
                <span className="notification-badge">{pendingQueries}</span>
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
                    : "You're all caught up."}
                </p>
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
                <a href="/profile.html">
                  <Icon name="settings" size={18} />
                  Settings
                </a>
                <button onClick={logout}>
                  <Icon name="logout" size={18} />
                  Logout
                </button>
              </div>
            )}
          </div>

          <button
            className="topbar-logout"
            onClick={logout}
            aria-label="Logout"
            title="Logout"
          >
            <Icon name="logout" size={22} />
          </button>
        </div>
      </header>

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
            number={loading ? "…" : pendingQueries}
            title="Notifications"
            subtitle="Query updates to check"
          />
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
                    {query.answer && <p className="query-answer">{query.answer}</p>}
                  </div>
                  <span className="query-status">
                    {query.status || "Submitted"}
                  </span>
                </article>
              ))}
            </div>
          )}
        </section>

        <section className="recent-queries">
          <div className="section-heading-row">
            <h2>My consultation requests</h2>
            <button type="button" onClick={refreshQueries}>Refresh status</button>
          </div>
          <RequestStatusList
            requests={consultationRequests}
            onRefresh={(updated) => {
              setConsultationRequests((current) =>
                current.map((item) => item.id === updated.id ? updated : item)
              );
            }}
          />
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
